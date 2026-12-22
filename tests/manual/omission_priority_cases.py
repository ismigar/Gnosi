import pytest

from omission_priority import classify, digest


def test_minor_details_cannot_mask_one_lost_qualification():
    a = dict(reading="A", note=1, warning="w", id="a", retained=False, local="partial")
    b = dict(a, id="b", local="missing")
    groups = {"w": dict(items=[a, b, dict(a, id="c", retained=True)])}
    notes = {"A": ["one", "two"]}
    decisions = {digest([a, notes["A"]]): ("qualification", "scope"),
                 digest([b, notes["A"]]): ("illustration", "second example")}
    row = classify(groups, notes, decisions)["w"]
    assert row["needs_edit"] and len(row["decisions"]) == 2 and not row["automatic_approval"]
    decisions[digest([a, notes["A"]])] = ("precision", "already gives the range")
    row = classify(groups, notes, decisions)["w"]
    assert not row["needs_edit"] and not row["automatic_approval"] and not a["retained"]
    with pytest.raises(ValueError):
        classify(groups, {"A": ["one", "changed"]}, decisions)
    with pytest.raises(ValueError):
        classify(groups, notes, {})
