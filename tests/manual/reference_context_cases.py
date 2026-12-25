import pytest

from reference_context import apply_review, digest


def test_repeated_reference_rebound_without_approving_or_mutating():
    key = ("A", "idea")
    original = {key: "old"}
    cases = [dict(reading="A", claims=[], pending=[key], excluded=[]) for _ in range(2)]
    pages = {("A", 3): ("pdf", "original")}
    row = dict(state="corrected", before=digest([key, "old"]), replacement="new", reason="negation",
               evidence=[[3, digest(["A", "pdf", 3, "original"])]])
    result = apply_review(cases, original, pages, {key: row})
    assert all(c["claims"] == [[key, "new"]] and c["invalidate"] and not c["automatic_approval"] for c in result)
    assert cases[0]["pending"] == [key]
    for changes in ({}, {key: dict(row, state="metadata")}, {key: dict(row, before="wrong")}):
        with pytest.raises(ValueError):
            apply_review(cases, original, pages, changes)
    pending = apply_review(cases, original, pages, {key: dict(row, state="interpretation", replacement="")})
    assert pending[0]["pending"] == [key] and not pending[0]["claims"]
    pages["A", 3] = ("different pdf", "original")
    with pytest.raises(ValueError):
        apply_review(cases, original, pages, {key: row})
