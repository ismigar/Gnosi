import pytest

from support_audit import audit, digest


def test_separate_judgments_on_one_rejected_proposal():
    pages = {1: "first", 2: "continuation"}
    unit = dict(ideas=["a", "b"], positions=[0], text="proposal")
    attempt = dict(ideas=["a", "b"], status="unsupported", draft_position=0)
    note = dict(body_md="proposal", citations=[dict(page=1)])
    result = dict(attempts=[attempt], draft=dict(edits=[note]))
    editions = {"A": (dict(units=[unit]), result)}
    a, b = [digest(["A", i, unit, attempt, note, pages]) for i in unit["ideas"]]
    reviews = {a: ("supported", [1], "direct"), b: ("extend", [1, 2], "page break")}
    report = audit(editions, {"A": pages}, reviews)
    assert report["proposals"] == 1 and not report["automatic_approval"]
    assert report["counts"] == {"supported": 1, "extend": 1}
    with pytest.raises(ValueError, match="beyond"):
        audit(editions, {"A": pages}, {**reviews, b: ("supported", [2], "outside")})
    pages[1] = "changed"
    with pytest.raises(KeyError):
        audit(editions, {"A": pages}, reviews)
