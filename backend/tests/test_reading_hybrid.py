"""No inference. Documentary integrity and selective review on synthetic text."""
import json

import pytest

from backend.services.reading_hybrid_review import Claim, assess


def judge(prompt, schema):
    items = json.loads(prompt.splitlines()[-1])
    return json.dumps(dict(results=[dict(id=x["id"], quote=x["source"], contrast="Afirmació equivalent",
                                         relation="supported") for x in reversed(items)]))


def test_selective_check_changes_context_and_rebinds_ids():
    claims = [Claim(f"Text {i}", str(i)) for i in range(20)]
    citations = {str(i): dict(page=i+1, quote=c.text) for i, c in enumerate(claims)}
    prompts = []

    def review(prompt, schema):
        assert "Afirmació equivalent" not in prompt
        prompts.append(prompt)
        return judge(prompt, schema)

    rows = assess(claims, citations, review, seed=2)
    assert len(prompts) == 2 and sum(bool(row["second"]) for row in rows) == 2
    for i, row in enumerate(rows):
        assert row["first"]["page"] == i+1
        if row["second"]:
            assert row["second"]["citation"] == str(i)


@pytest.mark.parametrize("reply", ["supported", "contradicted"])
def test_warning_is_not_a_verdict(reply):
    calls = []

    def review(prompt, schema):
        calls.append(prompt)
        return judge(prompt, schema).replace("supported", reply if len(calls) == 2 else "supported")

    rows = assess([Claim("El gos corre.", "p")], {"p": dict(quote="El gos no corre.", page=2)}, review, seed=4)
    assert rows[0]["warning"] and len(calls) == 2
    assert rows[0]["verdict"] == ("supported" if reply == "supported" else "unresolved")


@pytest.mark.parametrize("bad", ["quote", "id", "relation", "contrast", "missing"])
def test_invalid_proof_never_passes(bad):
    def broken(prompt, schema):
        rows = json.loads(judge(prompt, schema))["results"]
        if bad == "missing":
            rows.pop()
        else:
            rows[0][bad] = {"id": rows[1]["id"], "quote": "absent", "relation": "yes", "contrast": " "}[bad]
        return json.dumps(dict(results=rows))

    with pytest.raises(ValueError):
        assess([Claim("A", "k"), Claim("B", "k")], {"k": dict(quote="A and B", page=2)}, broken, seed=8)


def test_missing_citation_blocks_before_model():
    with pytest.raises(ValueError):
        assess([Claim("Text", "p")], {}, None, seed=1)
