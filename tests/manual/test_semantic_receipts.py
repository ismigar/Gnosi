from copy import deepcopy

import pytest

from semantic_receipts import apply, request, stage


def sample():
    edits = [dict(pages=[p], title="Note", body_md="Original", citations=[],
                  attributions=[dict(page=1, quote="Context")] if p == 2 else []) for p in (1, 2)]
    segments = [dict(locator=dict(page=p), text=f"Source {p}.") for p in (1, 2)]
    return dict(edition=dict(edits=edits), source=dict(segments=segments), running_heads=[])


def test_context_page_is_evidence_only_and_review_uses_revised_text():
    base = sample()
    original = deepcopy(base)
    revised = stage(base, base["edition"], lambda *_: dict(changes=[dict(page=2, body="Updated", ids=[1, 2])]))
    assert original == base
    assert [c["page"] for c in revised["edits"][1]["citations"]] == [1, 2]
    audit, pages = request(base, revised, audit=True)
    assert "Updated" in audit and pages == {1, 2}
    with pytest.raises(ValueError):
        stage(base, base["edition"], lambda *_: dict(changes=[dict(page=1, body="Other", ids=[1])]))


@pytest.mark.parametrize("ids", [[], [True], [0], [1], [3], [-1]])
def test_requires_local_evidence(ids):
    base = sample()
    with pytest.raises(ValueError):
        apply(base, base["edition"], [dict(page=2, body="Updated", ids=ids)], {2})


def test_repeated_repairs_and_unknown_findings_rejected():
    base = sample()
    with pytest.raises(ValueError):
        stage(base, base["edition"], lambda *_: dict(changes=[dict(page=2, body="Updated", ids=[2])]*2))
    with pytest.raises(ValueError):
        stage(base, base["edition"], lambda *_: dict(issues=[dict(page=9, reason="bad")]), audit=True)


def test_repair_cannot_attach_evidence_from_unseen_page():
    base = sample()
    base["source"]["segments"].append(dict(locator=dict(page=3), text="Unseen information."))
    with pytest.raises(ValueError, match="outside request"):
        stage(base, base["edition"], lambda *_: dict(changes=[dict(page=2, body="Updated", ids=[2, 3])]))


@pytest.mark.parametrize("audit", [True, False])
def test_malformed_empty_response_cannot_pass(audit):
    base = sample()
    with pytest.raises(ValueError, match="Malformed"):
        stage(base, base["edition"], lambda *_: {"issues" if audit else "changes": {}}, audit=audit)
