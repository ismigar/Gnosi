from copy import deepcopy
import json

import pytest

from replay_selected_passages import fingerprint, selected


def trial(**override):
    edition = dict(edits=[dict(pages=[8], body_md="First", citations=[], selected=["First"])])
    frozen = deepcopy(edition)
    row = dict(page=8, tag="edit-A", body="Revised", original=fingerprint("First"), ids=[1], fragment="passage")
    row.update(override)
    receipts = {"edit-A": dict(text=json.dumps(dict(changes=[dict(page=8, body="Source passage")]))),
                "check-A": dict(text=json.dumps(dict(issues=[dict(page=8, reason="Review passage")])))}
    result = selected("A", edition, [row], [8], receipts, [dict(page=8, quote="Original"), dict(page=9)])
    assert edition == frozen
    return result["edits"][0]


@pytest.mark.parametrize("tag", ["edit-A", "check-A"])
def test_separate_provenance(tag):
    note = trial(tag=tag)
    assert note["body_md"] == "Revised" and "selected" not in note
    assert tag in note["reason"] and note["citations"][0]["quote"] == "Original"


@pytest.mark.parametrize("change", [dict(ids=[True]), dict(ids=[2]), dict(ids=[]), dict(original="stale"),
                                    dict(fragment="invented"), dict(tag="edit-B"), dict(page=9)])
def test_bad_provenance(change):
    with pytest.raises(ValueError):
        trial(**change)
