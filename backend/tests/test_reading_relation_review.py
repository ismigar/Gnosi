import json

import pytest

from backend.services.reading_relation_review import Claim, review


def test_open_and_incompatible_are_distinct_after_reshuffling():
    calls = []
    claims = [Claim("El vaixell ja ha arribat.", "a"), Claim("Tots han arribat.", "b")]
    sources = {"a": dict(page=3, quote="S'espera el vaixell."),
               "b": dict(page=7, quote="Dos no han arribat.")}

    def ask(prompt, schema):
        assert "test-secret" not in prompt
        calls.append(prompt)
        votes = []
        for item in reversed(json.loads(prompt.splitlines()[-1])):
            code = "U" if item["claim"] == claims[0].text else "C"
            votes.append(f'{item["id"]}|{next(iter(item["source"]))}|{code}|test-secret')
        return json.dumps(dict(results=votes))

    rows = review(claims, sources, ask, seed=10)
    assert len(calls) == 2 and calls[0] != calls[1]
    assert [r["verdict"] for r in rows] == ["insufficient", "contradicted"]
    assert rows[1]["second"]["spans"][0]["quote"] == sources["b"]["quote"]


@pytest.mark.parametrize("vote", ["1|1.1|S/U|why", "1|1.1|C|", "1|1.1|U|x|y", "1|2.1|U|x", False])
def test_bad_compact_vote_blocks(vote):
    with pytest.raises(ValueError):
        review([Claim("A", "k")], {"k": dict(page=1, quote="B")},
               lambda *_: json.dumps(dict(results=[vote])), seed=2)


def test_different_negative_categories_still_block():
    codes = iter(["C", "U"])
    rows = review([Claim("A", "k")], {"k": dict(page=1, quote="B")},
                  lambda *_: json.dumps(dict(results=[f"1|1.1|{next(codes)}|reason"])), seed=5)
    assert rows[0]["verdict"] == "unresolved"


def test_foreign_fragment_stops_before_followup():
    calls = []

    def ask(prompt, schema):
        calls.append(prompt)
        return json.dumps(dict(results=["1|2.1|U|missing evidence", "2|2.1|C|explicit negation"]))

    with pytest.raises(ValueError, match="unbound"):
        review([Claim("A", "k"), Claim("B", "l")],
               {"k": dict(page=1, quote="A"), "l": dict(page=2, quote="B")}, ask, seed=3)
    assert len(calls) == 1
