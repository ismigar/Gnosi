from copy import deepcopy

import pytest

from reading_hybrid_gate import canonical_hash, score


def test_gate_rejects_any_wrong_or_unverified_answer():
    labels = ["supported", "contradicted", "insufficient", "supported"] * 6
    key = canonical_hash(["bound", labels])
    data = dict(input="bound", results=[dict(first=dict(relation=r), second=dict(relation=r),
                                            warning="", verdict=r) for r in labels])
    assert score(data, canonical_hash(data), labels, key)["passed"]
    for change in (dict(verdict="unresolved"), dict(second=None), dict(verdict="supported")):
        bad = deepcopy(data)
        bad["results"][1].update(change)
        assert not score(bad, canonical_hash(bad), labels, key)["passed"]
    with pytest.raises(ValueError):
        score(data, "changed", labels, key)
    with pytest.raises(ValueError):
        score(data, canonical_hash(data), labels[::-1], key)


def test_inspection_tracks_nonliteral_evidence_and_disallows_duplicate_votes():
    import json
    from reading_hybrid_replay import inspect_votes

    items = [dict(id=1, source="La reunió és oberta."), dict(id=2, source="Però no al matí.")]
    rows = [dict(id=2, quote="Pero no", contrast="Canvi", relation="insufficient"),
            dict(id=1, quote="La reunió", contrast="Coincideix", relation="supported")]
    result = inspect_votes(items, json.dumps(dict(results=rows)))
    assert result[1]["literal"] and not result[2]["literal"]
    for invalid in [rows[:1], rows[:1] * 2, [rows[0], dict(rows[1], quote="")]]:
        with pytest.raises(ValueError):
            inspect_votes(items, json.dumps(dict(results=invalid)))


def test_literal_but_irrelevant_fragment_blocks_the_pilot():
    from reading_hybrid_gate import score_fragments

    labels = ["supported", "contradicted", "insufficient", "supported"] * 6
    batch = [dict(source="First. Second.", note=1) for _ in labels]
    rows = []
    for i, relation in enumerate(labels):
        vote = dict(relation=relation, citation=str(i), page=1, fragments=["a"],
                    spans=[dict(fragment="a", start=7, end=14, quote="Second.")])
        rows.append(dict(first=vote, second=deepcopy(vote), verdict=relation, warning=""))
    report = dict(input=canonical_hash(batch), results=rows)
    locations = [[1] for _ in rows]

    def evaluate():
        return score_fragments(batch, report, canonical_hash(report), labels,
                               canonical_hash([report["input"], labels]), locations, canonical_hash(locations))

    assert evaluate()["passed"]
    rows[3]["second"]["spans"][0].update(start=0, end=6, quote="First.")
    assert evaluate()["location_errors"] == [[3, "second"]]
    assert not evaluate()["passed"]


def test_antecedents_are_required_and_unrelated_neighbors_stay_excluded():
    from reading_evidence_audit import audit_evidence

    labels = ["supported", "contradicted", "insufficient", "supported"] * 6
    batch = [dict(source="Two dogs ran. Neither fell. It rained.", note=1) for _ in labels]
    context = dict(fragment="a", start=0, end=13, quote="Two dogs ran.")
    core = dict(fragment="b", start=14, end=27, quote="Neither fell.")
    distractor = dict(fragment="c", start=28, end=38, quote="It rained.")
    rows = []
    for i, label in enumerate(labels):
        vote = dict(relation=label, citation=str(i), page=1, fragments=["a", "b"], spans=[context, core])
        rows.append(dict(first=vote, second=deepcopy(vote), verdict=label, warning=""))
    report = dict(input=canonical_hash(batch), results=rows)
    locations = [[1] for _ in rows]
    lock = dict(input=report["input"], locations=canonical_hash(locations),
                key=canonical_hash([report["input"], labels]))
    ref = dict(protocol="minimal-antecedents-v1", input=lock["input"], original=lock["locations"],
               antecedents=[[0] for _ in rows])
    pin = canonical_hash(ref)

    def evaluate(key=pin):
        return audit_evidence(batch, report, canonical_hash(report), labels, lock, locations, ref, key)

    result = evaluate()
    assert result["diagnostic_only"] and not result["original"]["passed"] and result["revised"]["passed"]
    rows[0]["second"].update(fragments=["b"], spans=[core])
    rows[1]["first"].update(fragments=["a"], spans=[context])
    rows[2]["second"].update(fragments=["a", "b", "c"], spans=[context, core, distractor])
    rows[3]["first"]["relation"] = "insufficient"
    result = evaluate()
    assert result["introduced"] == [(0, "second")]
    assert result["revised"]["location_errors"] == [[0, "second"], [1, "first"], [2, "second"]]
    assert result["revised"]["errors"] == [3]
    assert not result["revised"]["passed"]
    ref["antecedents"][0] = []
    with pytest.raises(ValueError):
        evaluate()
    for bad in ([1], [3], [False], [-1], [0, 0]):
        ref["antecedents"][0] = bad
        with pytest.raises(ValueError):
            evaluate(canonical_hash(ref))
    ref["antecedents"].pop()
    with pytest.raises(ValueError):
        evaluate(canonical_hash(ref))


def test_binary_agreement_does_not_certify_reasons_or_hide_mixed_votes():
    from reading_agreement_audit import audit_agreement

    def audit(a, b, faithful, *, spans=True, warning="", verdict=None):
        def vote(relation):
            return dict(relation=relation, spans=[{"quote": "Example."}] if spans else [])
        row = dict(first=vote(a), second=vote(b) if b else None, warning=warning,
                   verdict=verdict or (a if not b or a == b else "unresolved"))
        report = dict(input="test", results=[row])
        labels = [dict(faithful=faithful)]
        return audit_agreement(report, canonical_hash(report), labels, canonical_hash(["test", labels]))

    s, c, u = "supported", "contradicted", "insufficient"
    for a, b in ((c, u), (u, c)):
        result = audit(a, b, False)
        assert result["binary_correct"] == 1 and result["reason_splits"] == [0]
        assert result["paired_rejections"] == 1 and "passed" not in result
        assert audit(a, b, True)["lost"] == [0]
    for a, b in ((s, c), (u, s)):
        result = audit(a, b, False)
        assert result["support_splits"] == [0] and result["binary_correct"] == 0
    assert audit(s, None, True)["repeated"] == 0
    assert audit(s, s, False)["false_approvals"] == [0]
    assert audit(u, u, False)["reason_splits"] == []
    with pytest.raises(ValueError):
        audit(c, None, False)
    with pytest.raises(ValueError):
        audit(s, None, True, warning="structure")
    with pytest.raises(ValueError):
        audit(c, u, False, verdict=c)
    with pytest.raises(ValueError):
        audit(c, u, False, spans=False)


def test_independent_categories_cover_every_vote_pair_and_reference():
    from itertools import product
    from reading_agreement_audit import audit_categories

    s, c, u = "supported", "contradicted", "insufficient"
    for first, second, ref in product((s, c, u), repeat=3):
        row = dict(first=dict(relation=first, spans=[1]), second=dict(relation=second, spans=[1]),
                   verdict=first if first == second else "unresolved")
        report = dict(input="source", results=[row])
        pin = canonical_hash(["source", [ref]])
        r = audit_categories(report, canonical_hash(report), [ref], pin)
        assert r["votes"] == 2 and len(r["wrong_votes"]) == (first != ref) + (second != ref)
        assert bool(r["withheld"]) == (first != second)
        assert bool(r["wrong_categories"]) == (first == second != ref)
        assert r["stated_reasons"] == int(first == second and first in (c, u))
        assert r["binary_correct"] == int((first == s) == (second == s) == (ref == s))
        assert bool(r["reason_splits"]) == ({first, second} == {c, u})
        assert bool(r["support_splits"]) == ((first == s) != (second == s))
        assert "passed" not in r
    with pytest.raises(ValueError):
        audit_categories(report, canonical_hash(report), [s], pin)
    with pytest.raises(ValueError):
        audit_categories(report, "bad seal", [ref], pin)


def test_binary_stop_isolates_only_reasons_after_complete_replay():
    from reading_agreement_audit import review_binary_stop

    batch = [dict(note=1, source="Text.") for _ in range(24)]
    labels = [dict(faithful=i >= 2) for i in range(24)]
    rows = []
    for i, label in enumerate(labels):
        vote = dict(citation=str(i), page=1, spans=[dict(start=0, end=5, quote="Text.")],
                    relation="supported" if label["faithful"] else "insufficient")
        rows.append(dict(first=vote, second=deepcopy(vote), verdict=vote["relation"], warning=""))
    report = dict(input=canonical_hash(batch), results=rows)

    def evaluate():
        return review_binary_stop(batch, report, canonical_hash(report), labels,
                                  canonical_hash([report["input"], labels]))

    assert not evaluate()["strict_stop"]
    rows[0]["second"]["relation"] = "contradicted"
    rows[0]["verdict"] = "unresolved"
    result = evaluate()
    assert result["strict_stop"] and not result["binary_stop"]
    assert result["reason_splits"] == [0] and "passed" not in result
    labels[0]["faithful"] = True
    assert evaluate()["binary_stop"]
    labels[0]["faithful"] = False
    rows[0]["second"]["relation"] = "supported"
    assert evaluate()["binary_stop"]
    rows[0]["second"]["relation"] = "contradicted"
    labels[2]["faithful"] = False
    assert evaluate()["binary_stop"]
    labels[2]["faithful"] = True
    rows[0]["first"]["spans"][0]["quote"] = "Other"
    with pytest.raises(ValueError):
        evaluate()
    rows[0]["first"]["spans"][0]["quote"] = "Text."
    for row in rows[2:]:
        row["second"] = None
    with pytest.raises(ValueError):
        evaluate()


def test_collection_requires_scoped_independent_release():
    from reading_agreement_audit import historical_collection

    batch = [dict(note=1, source="Text.") for _ in range(24)]
    labels = [dict(faithful=i >= 12) for i in range(24)]
    rows = []
    for i, label in enumerate(labels):
        vote = dict(citation=str(i), page=1, spans=[dict(start=0, end=5, quote="Text.")],
                    relation="supported" if label["faithful"] else "insufficient")
        rows.append(dict(first=vote, second=deepcopy(vote), verdict=vote["relation"], warning=""))
    rows[0]["second"]["relation"] = "contradicted"
    rows[0]["verdict"] = "unresolved"
    report = dict(input=canonical_hash(batch), results=rows)
    binding = canonical_hash([report["input"], labels])
    release = dict(profile="profile", scope="historical-binary-v1", exact=True, challenges=True,
                   validation_seal="receipt", blocks={report["input"]: binding})

    def evaluate(a, pin):
        return historical_collection(batch, report, canonical_hash(report), labels, binding,
                                     activation=a, pin=pin, profile="profile")

    pin = canonical_hash(release)
    assert evaluate(release, pin) == dict(stop=False, original_stop=True, pending_reasons=[0], diagnostic_only=True)
    for change in (dict(profile="other"), dict(blocks={}), dict(exact=False),
                   dict(challenges=False), dict(scope="qualification"), dict(validation_seal="")):
        altered = dict(release, **change)
        with pytest.raises(ValueError):
            evaluate(altered, canonical_hash(altered))
    with pytest.raises(ValueError):
        evaluate(release, "stale")
    rows[0]["second"]["relation"] = "supported"
    assert evaluate(release, pin)["stop"]
