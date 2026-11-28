import asyncio
from types import SimpleNamespace

from fastapi import BackgroundTasks, HTTPException
import pytest

from backend.domains.literature.evidence import contains_quote
from backend.domains.literature.schemas import EvidenceCellRequest
from backend.services import literature_review_service as service
from backend.services.workspace_service import WorkspaceContext


def test_review_and_evidence_persist_in_a_fresh_vault(isolated_validation_runtime):
    from backend.api.vault_routes import load_registry

    async def exercise():
        context = WorkspaceContext("workspace", "reader", "owner", isolated_validation_runtime / "vault")
        tasks = BackgroundTasks()
        review = await service.create_review({"question": "How many participants?"}, tasks, context)
        mutation = await service.add_candidates(review["id"], [{
            "id": "fixture", "title": "Example study", "abstract": "The study enrolled 25 participants.",
        }], tasks, context)
        candidate = mutation["added"][0]
        request = EvidenceCellRequest(field="sample", cell={"value": "25", "excerpt": "enrolled 25 participants"})
        await service.update_evidence_cell(review["id"], candidate["id"], request, tasks, context)
        assert service.list_candidates(review["id"], context)[0]["evidence_cells"]["sample"]["value"] == "25"
        tables = await service.ensure_tables()
        ids = [table["id"] for table in load_registry()["tables"]]
        assert len(tables) == 4
        assert all(ids.count(table_id) == 1 for table_id in tables.values())

    asyncio.run(exercise())


def test_quote_must_match_the_original_text_with_normalized_whitespace():
    assert contains_quote("The study used\n25 participants.", "used 25 participants")
    assert not contains_quote("The study used 25 participants.", "used 50 participants")


def test_cell_write_is_scoped_to_review_and_updates_only_its_own_field(monkeypatch):
    original = {"id": "study", "Review ID": "review", "Evidence Design": '{"value":"RCT"}',
                "Work Snapshot": '{"abstract":"25 participants","locations":[{"landing_page_url":"https://example.org"}]}'}
    writes = []

    async def patch(page_id, metadata, *_):
        writes.append((page_id, metadata))
        original.update(metadata)

    async def ensure():
        return {}

    monkeypatch.setattr(service, "get_review", lambda _: {})
    monkeypatch.setattr(service, "_record", lambda *_: original)
    monkeypatch.setattr(service, "_patch_record", patch)
    monkeypatch.setattr(service, "ensure_tables", ensure)
    request = EvidenceCellRequest(field="sample", cell={"value": "25", "excerpt": "25 participants"})
    args = ("study", request, BackgroundTasks(), SimpleNamespace())
    with pytest.raises(HTTPException) as denied:
        asyncio.run(service.update_evidence_cell("other", *args))
    assert denied.value.status_code == 404
    saved = asyncio.run(service.update_evidence_cell("review", *args))
    assert set(writes[0][1]) == {"Evidence Sample"}
    assert saved["evidence_cells"]["sample"]["value"] == "25"
    assert saved["evidence_cells"]["design"]["value"] == "RCT"
    asyncio.run(service.update_evidence_cell(
        "review", "study", EvidenceCellRequest(field="sample", cell=None), BackgroundTasks(),
        SimpleNamespace(),
    ))
    assert "sample" not in service._candidate_public(original)["evidence_cells"]



def test_unverified_model_positions_are_explicitly_unclear():
    from backend.services.literature_ai_service import _grounded_findings

    works = [{"id": "a", "abstract": "No change."}, {"id": "b", "abstract": "Unrelated."}]
    response = {"positions": [
        {"id": "a", "position": "no", "excerpt": "No change."},
        {"id": "b", "position": "yes", "excerpt": "Fabricated."},
    ]}
    assert _grounded_findings("positions", response, works)["positions"] == [
        {"id": "a", "position": "no", "excerpt": "No change."},
        {"id": "b", "position": "unclear", "excerpt": ""},
    ]
