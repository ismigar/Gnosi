import pytest

from cross_note_coverage import reconcile, review_key


def test_cross_note_witness_is_version_scoped_and_preserves_partial():
    notes = {"A": ["original", "found here"], "B": ["original", "elsewhere"]}
    item = dict(reading="A", note=1, warning="w", id="a", text="idea", local="partial")
    key = review_key(item, notes)
    proof = dict(target=2, quote="found here", reason="same proposition")
    result = reconcile([item], notes, {key: proof})["w"]
    assert result["complete"] and not result["automatic_approval"]
    assert result["items"][0]["local"] == "partial"
    assert not reconcile([item, dict(item, id="b", text="other")], notes, {key: proof})["w"]["complete"]
    for change in (dict(target=1, quote="original"), dict(quote="elsewhere"), dict(quote="")):
        with pytest.raises(ValueError):
            reconcile([item], notes, {key: dict(proof, **change)})
    notes["A"][0] = "edited"
    with pytest.raises(ValueError):
        reconcile([item], notes, {key: proof})
