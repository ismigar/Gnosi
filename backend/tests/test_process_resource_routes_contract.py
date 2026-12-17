"""Typed contracts for starting and polling durable Brain ingests."""

from __future__ import annotations

import asyncio

import pytest
from fastapi.routing import APIRoute


def _routes() -> dict[str, APIRoute]:
    from backend.domains.vault.knowledge import jobs_routes

    return {
        route.endpoint.__name__: route
        for route in jobs_routes.router.routes
        if isinstance(route, APIRoute)
    }


def test_process_resource_routes_publish_typed_contracts() -> None:
    from backend.domains.vault.knowledge import jobs_routes

    routes = _routes()

    assert (
        routes["llm_wiki_process"].response_model
        is jobs_routes.LlmWikiProcessStartResponse
    )
    assert routes["llm_wiki_process"].response_model_exclude_unset is True
    assert routes["llm_wiki_status"].response_model is jobs_routes.LlmWikiJobResponse
    assert routes["llm_wiki_status"].response_model_exclude_unset is True


def test_process_resource_routes_preserve_start_and_status_shapes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from backend.domains.vault.knowledge import jobs_routes
    from backend.services import llm_wiki_actions

    job = {
        "job_id": "job-1",
        "source_table_id": "resources",
        "resource_id": "resource-1",
        "running": True,
        "phase": "reading",
        "progress": 0,
        "created": [],
        "updated": [],
    }
    started = {
        "status": "started",
        "item_id": "resource-1",
        "resource_id": "resource-1",
        "source_table_id": "resources",
        "job_id": "job-1",
        "job": job,
    }

    def fake_start(
        resource_id: str,
        *,
        source_table_id: str,
        force: bool,
        language: str,
        max_cost_usd: float,
        batch_size: int,
        granularity: str,
        estimate_id: str,
        delete_existing_notes: bool,
    ) -> dict[str, object]:
        assert resource_id == "resource-1"
        assert source_table_id == "resources"
        assert force is True
        assert language == "Catalan"
        assert max_cost_usd == 5.0
        assert batch_size == 4
        assert granularity == "balanced"
        assert estimate_id == ""
        assert delete_existing_notes is False
        return started

    def fake_status(resource_id: str, *, source_table_id: str) -> dict[str, object]:
        assert resource_id == "job-1"
        assert source_table_id == "resources"
        return job

    monkeypatch.setattr(llm_wiki_actions, "start_source_process", fake_start)
    monkeypatch.setattr(llm_wiki_actions, "process_status", fake_status)

    start_result = asyncio.run(
        jobs_routes.llm_wiki_process(
            jobs_routes.LlmWikiProcessRequest(
                resource_id="resource-1",
                source_table_id="resources",
                force=True,
                language="Catalan",
            )
        )
    )
    status_result = asyncio.run(
        jobs_routes.llm_wiki_status("job-1", source_table_id="resources")
    )

    assert start_result == started
    assert status_result == job


def test_linked_brain_notes_and_trash_only_match_owned_or_exclusive_notes(
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace
    from backend.domains.llm_wiki import legacy_ports
    from backend.services import llm_wiki_actions, llm_wiki_storage

    owned = tmp_path / "owned.md"
    exclusive = tmp_path / "exclusive.md"
    shared = tmp_path / "shared.md"
    system_idx = tmp_path / "index.md"
    other = tmp_path / "other.md"
    for p in (owned, exclusive, shared, system_idx, other):
        p.write_text("# Note\n", encoding="utf-8")

    pages = [
        SimpleNamespace(id="n-owned", path=owned, metadata={"llm_wiki_resource_id": "res-1"}),
        SimpleNamespace(id="n-exclusive", path=exclusive, metadata={"Font · Recursos": ["[[Book|res-1]]"]}),
        SimpleNamespace(id="n-shared", path=shared, metadata={"Font · Recursos": ["[[Book|res-1]]", "[[Other|res-2]]"]}),
        SimpleNamespace(id="n-index", path=system_idx, metadata={"llm_wiki_role": "resource-index", "llm_wiki_resource_id": "res-1"}),
        SimpleNamespace(id="n-other", path=other, metadata={"Font · Recursos": ["[[Other|res-2]]"]}),
    ]
    monkeypatch.setattr(legacy_ports, "table_by_id", lambda _tid: {"id": "brain", "properties": []})
    monkeypatch.setattr(legacy_ports, "table_pages", lambda _tid: pages)
    monkeypatch.setattr(llm_wiki_storage, "page_metadata", lambda page: dict(page.metadata))

    matched = llm_wiki_actions.linked_brain_notes("res-1", "brain")
    assert [pid for pid, _ in matched] == ["n-owned", "n-exclusive"]

    trashed_calls: list[str] = []
    removed_links: list[str] = []
    removed_index: list[str] = []
    emitted: list[str] = []
    from backend.api import vault_routes as legacy_vault_routes
    from backend.domains.vault.files import route_composition
    monkeypatch.setattr(legacy_vault_routes, "_move_page_to_trash", lambda pid, _fp: trashed_calls.append(pid) or {})
    monkeypatch.setattr(legacy_vault_routes, "remove_from_link_index", lambda pid: removed_links.append(pid))
    monkeypatch.setattr(route_composition, "_remove_page_from_index_cache", lambda pid, _fp: removed_index.append(pid))
    monkeypatch.setattr(route_composition, "_emit_page_deleted_event", lambda pid: emitted.append(pid))

    trashed = llm_wiki_actions.trash_linked_brain_notes("res-1", "brain")
    assert trashed == ["n-owned", "n-exclusive"]
    assert trashed_calls == ["n-owned", "n-exclusive"]
    assert removed_links == ["n-owned", "n-exclusive"]
    assert removed_index == ["n-owned", "n-exclusive"]
    assert emitted == ["n-owned", "n-exclusive"]
