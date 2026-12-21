from copy import deepcopy

import pytest

from semantic_receipts import apply, request, stage

pytest_plugins = ("backend.tests.test_reading_edition",)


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


def test_rejected_retry_keeps_prior_finding_without_another_call(monkeypatch):
    import semantic_receipts as trial

    base = dict(sample(), issues=[])
    replies = {"patch": dict(changes=[]), "check0": dict(issues=[dict(page=2, reason="Missing condition")]),
               "repair1": dict(changes=[dict(page=2, body="Unsupported", ids=[2])])}

    def check(base, edition, row, plan):
        bad = edition["edits"][1]["body_md"] == "Unsupported"
        return dict(issues=["unsupported note 2"] if bad else [],
                    notes=[{}, dict(review_status="pending" if bad else "ok")])

    monkeypatch.setattr(trial, "validate", check)
    monkeypatch.setattr(trial, "mismatched_fields", lambda *_: [])
    result = trial.cycle(base, dict(notes=[{}, {}]), {}, lambda tag: lambda *_: replies[tag])
    assert not result["clean"] and result["edition"] == base["edition"]
    assert result["history"][-1]["rejected_retry"] == [2]
    assert result["history"][-1]["findings"] == {2: "Missing condition"}


def test_ambiguous_retry_keeps_verified_edition_and_rechecks_source(case):
    from backend.domains.llm_wiki.reading_identity import canonical_hash
    from semantic_receipts import cycle, validate

    plan, edition, origin, pdf, digest, language = case
    plan["notes"] = plan["notes"][:1]
    plan["notes"][0].pop("review_status")
    edition["edits"][0].update(pages=[1], replaces=[1], attributions=[])
    repeated = "Ordinary surrounding prose supplies context for selective reading without highlighting everything. "
    origin["segments"][0]["text"] += ". " + repeated * 2
    edition.update(plan_hash=canonical_hash(plan), origin_hash=canonical_hash(origin))
    base = dict(edition=edition, source=origin, issues=[], running_heads=["Head"])
    row = dict(pdf=pdf, sha256=digest, language=language)
    assert not validate(base, edition, row, plan)["issues"]
    replies = {"patch": dict(changes=[]), "check0": dict(issues=[dict(page=1, reason="Check context")]),
               "repair1": dict(changes=[dict(page=1, body=edition["edits"][0]["body_md"], ids=[2])])}
    before = deepcopy(edition)
    result = cycle(base, plan, row, lambda tag: lambda *_: replies[tag])
    assert not result["clean"] and result["edition"] == before
    assert result["history"][-1]["rejected_retry"] == [1]
    assert result["history"][-1]["findings"] == {1: "Check context"}
    pdf.write_bytes(b"Changed")
    with pytest.raises(ValueError, match="Source PDF changed"):
        cycle(base, plan, row, lambda tag: lambda *_: replies[tag])
