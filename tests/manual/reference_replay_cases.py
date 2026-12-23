import pytest

from reference_replay import compare, digest, resolve


def test_rebuild_and_blind():
    case = dict(reading="a", warning="w", claims=[], pending=[], note="note", excluded=[])
    change = dict(before=digest(case), targets=["idea"], pages=[[2, digest(["a", "pdf", 2, "text"])]])
    with pytest.raises(ValueError):
        resolve([case], {"w": change}, {("a", 2): ("pdf", "changed")})
    out = resolve([case], {"w": change}, {("a", 2): ("pdf", "text")})
    assert not case["claims"]
    row, = compare(out, {"a": ["text"]}, lambda *args: args, str.split)
    assert row["results"] == [(["text"], "idea", ["note"])] and not row["automatic_approval"]


def test_comment_does_not_replace_an_idea():
    key = ["a", "id"]
    case = dict(reading="a", warning="w", claims=[[["a", "other"], "idea"]], pending=[key], excluded=[])
    change = dict(before=digest(case), comment="meta", binding=digest([key, "meta"]))
    fixed, = resolve([case], {"w": change}, {})
    assert fixed["claims"] == case["claims"] and not fixed["pending"] and fixed["excluded"] == [key]
    with pytest.raises(ValueError):
        resolve([case], {"w": dict(change, comment="other")}, {})
