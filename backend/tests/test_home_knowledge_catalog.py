"""Home navigation, from the first request in a completely cold Vault."""

import os
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.services.context_vars import active_vault_path
from backend.services.workspace_service import WorkspaceContext, get_workspace_context


@pytest.fixture
def home_vault(isolated_validation_runtime):
    from backend.api import vault_routes

    vault = isolated_validation_runtime / "vault"
    app = FastAPI()
    app.dependency_overrides[get_workspace_context] = lambda: WorkspaceContext("w", "reader", "viewer", vault)
    app.include_router(vault_routes.router, prefix="/api/vault")
    token = active_vault_path.set(vault)
    try:
        with TestClient(app) as client:
            yield vault, client
    finally:
        active_vault_path.reset(token)


def note(vault, name, page_id, body="", when=1700000000):
    path = vault / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\nid: {page_id}\ntitle: {path.stem}\ntags: [fixture]\n---\n{body}\n", encoding="utf-8")
    os.utime(path, (when, when))
    return path


@contextmanager
def source_reads(vault):
    from backend.api import vault_routes

    opened = []
    original = Path.open

    def record(path, *args, **kwargs):
        if path.is_relative_to(vault) and path.suffix == ".md":
            opened.append(path)
        return original(path, *args, **kwargs)

    with patch.object(Path, "open", record), patch.object(os, "walk", side_effect=AssertionError("Vault walk")), \
         patch.object(Path, "rglob", side_effect=AssertionError("Vault search")), \
         patch.object(vault_routes, "get_files_provider", side_effect=AssertionError("Unexpected materialization")):
        yield opened


def test_first_get_cold_partial_and_fully_indexed_empty_vault(home_vault):
    from backend.domains.vault.pages.index_service import get_cached_page_entries

    vault, client = home_vault
    local = note(vault, "Wiki/Local.md", "local")
    calendar = note(vault, "Calendar/Appointment.md", "appointment")
    with source_reads(vault) as opened:
        assert client.get("/api/vault/home-knowledge-catalog").json() == {"pages": [], "complete": False}
        assert not opened
    get_cached_page_entries(search_paths=[calendar.parent], force_refresh=True)
    with source_reads(vault) as opened:
        partial = client.get("/api/vault/home-knowledge-catalog").json()
        assert partial["complete"] is False and partial["pages"] == []
        assert not opened
    get_cached_page_entries(force_refresh=True)
    with source_reads(vault) as opened:
        full = client.get("/api/vault/home-knowledge-catalog").json()
        assert full["complete"] and {row["id"] for row in full["pages"]} == {"local"}
        assert not opened
    local.unlink()
    calendar.unlink()
    get_cached_page_entries(force_refresh=True)
    with source_reads(vault) as opened:
        assert client.get("/api/vault/home-knowledge-catalog").json() == {"pages": [], "complete": True}
        assert not opened


def test_coverage_survives_restart_only_for_the_exact_full_vault_snapshot(home_vault):
    from backend.domains.vault.pages import index_service, runtime
    from backend.domains.vault.pages.disk_cache import coverage_path
    from backend.domains.vault.pages.state import page_state

    vault, client = home_vault
    key = str(vault)
    note(vault, "Wiki/Local.md", "local")
    folder = note(vault, "Calendar/Event.md", "event").parent
    def restart():
        page_state.index_initialized.pop(key, None)
        page_state.index_entries.pop(key, None)
        page_state.full_index_vaults.discard(key)
        with source_reads(vault) as opened:
            result = client.get("/api/vault/home-knowledge-catalog").json()
            assert not opened
            return result

    index_service.get_cached_page_entries(search_paths=[folder], force_refresh=True)
    assert restart()["complete"] is False
    index_service.get_cached_page_entries(force_refresh=True)
    assert restart()["complete"] is True
    path = runtime.get_page_index_cache_path(key)
    raw = path.read_text()
    path.write_text(raw + "\n")
    assert restart()["complete"] is False
    path.write_text(raw)
    marker = coverage_path(path)
    marker.write_text(marker.read_text().replace(str(vault), str(vault.parent / "other")))
    assert restart()["complete"] is False
    marker.unlink()
    assert restart()["complete"] is False
    for source in vault.rglob("*.md"):
        source.unlink()
    index_service.get_cached_page_entries(force_refresh=True)
    assert restart() == {"pages": [], "complete": True}


def test_local_pin_and_newest_duplicate_work_beside_an_offline_placeholder(home_vault, monkeypatch):
    from backend.domains.vault.pages import index_entries, index_service
    from backend.domains.vault.pages.runtime import _load_page_index_from_disk, _save_page_index_to_disk
    from backend.domains.vault.pages.state import page_state

    vault, client = home_vault
    newer = note(vault, "Wiki/Newer copy.md", "center", "[[target]]", when=1750000000)
    older = note(vault, "Wiki/Older copy.md", "center", "[[unrelated]]")
    note(vault, "Wiki/Target.md", "target")
    note(vault, "Wiki/Unrelated.md", "unrelated")
    offline = note(vault, "Wiki/Offline.md", "unavailable")
    monkeypatch.setattr(index_entries, "is_cloud_placeholder", lambda path, _stat: path == offline)
    index_service.get_cached_page_entries(force_refresh=True)
    rows = page_state.index_entries[str(vault)]
    rows[str(newer)] = rows.pop(str(newer))
    rows[str(older)] = rows.pop(str(older))

    def check():
        with source_reads(vault) as opened:
            response = client.get("/api/vault/home-knowledge-catalog").json()
            assert response["complete"] is False
            assert [row["title"] for row in response["pages"] if row["id"] == "center"] == ["Newer copy"]
            assert all(row["title"] != "Offline" for row in response["pages"])
            assert not opened
            graph = client.get("/api/vault/link-neighborhood", params={"page_id": "center"}).json()
            assert graph["outgoing"] == ["target"] and graph["incoming_complete"] is False
            assert opened == [newer]
        detail = client.get("/api/vault/pages/center")
        assert detail.status_code == 200 and "[[target]]" in detail.json()["content"]

    check()
    _save_page_index_to_disk(str(vault))
    assert _load_page_index_from_disk(str(vault))
    check()


@pytest.mark.parametrize("use_navigation_index", [True, False])
def test_warm_graph_and_incremental_updates_follow_canonical_duplicate_notes(home_vault, monkeypatch, use_navigation_index):
    from dataclasses import replace

    from backend.domains.vault.links import index_service as reverse_index
    from backend.domains.vault.links.api import neighborhood
    from backend.domains.vault.links.runtime import _LINK_INDEX_DEPENDENCIES
    from backend.domains.vault.links.state import LinkIndexState
    from backend.domains.vault.pages.index_service import get_cached_page_entries
    from backend.domains.vault.pages.runtime import _load_page_index_from_disk

    vault, client = home_vault
    center = note(vault, "Wiki/Current.md", "center", "[[target]]", when=1800000000)
    old_center = note(vault, "Copies/Older.md", "center", "[[obsolete]]")
    source = note(vault, "Wiki/Incoming.md", "source", "[[center]]", when=1800000000)
    old_source = note(vault, "Copies/Former source.md", "source", "[[obsolete]]")
    note(vault, "Wiki/Target.md", "target")
    note(vault, "Wiki/Obsolete.md", "obsolete")
    note(vault, "Wiki/Moved link.md", "moved-link", "[[target]]", when=1800000000)
    note(vault, "Copies/Former link.md", "moved-link", "[[center]]")
    get_cached_page_entries(force_refresh=True)
    get_cached_page_entries(search_paths=[old_center.parent], force_refresh=True)
    assert _load_page_index_from_disk(str(vault))

    state = LinkIndexState()
    monkeypatch.setattr(neighborhood, "link_index_state", state)
    monkeypatch.setattr(reverse_index, "schedule_link_index_persist", lambda *_args: None)
    ports = replace(_LINK_INDEX_DEPENDENCIES, get_cache_path=lambda: vault.parent / "links-cache.json")
    if not use_navigation_index:
        ports = replace(ports, indexed_path=lambda _page_id, _vault: None)

    def assert_current():
        graph = client.get("/api/vault/link-neighborhood", params={"page_id": "center"})
        assert graph.status_code == 200
        assert graph.json() == {"incoming": ["source"], "outgoing": ["target"], "incoming_complete": True}
        assert state.page_meta_by_id["center"]["path"] == str(center)
        assert state.page_meta_by_id["source"]["path"] == str(source)

    for _ in range(2):
        reverse_index.rebuild_link_index(state, ports)
        assert_current()
    assert reverse_index.load_link_index(state, ports)
    for copy in [old_center, old_source]:
        reverse_index.update_link_index_for_page(copy, state, ports)
        assert_current()


@pytest.mark.parametrize(
    "content", ["Transcript\n" * 10000, "\n# Una nota\n\n---\nText", "", "  \n"],
    ids=["transcript", "markdown", "empty", "whitespace"],
)
def test_plain_markdown_recovers_in_catalog_without_rewriting_source(home_vault, content):
    from backend.domains.vault.pages.index_service import get_cached_page_entries
    from backend.domains.vault.pages.state import page_state

    vault, client = home_vault
    path = vault / "Apunts.md"
    path.write_text(content, encoding="utf-8")
    before = path.stat().st_mtime_ns
    get_cached_page_entries(force_refresh=True)
    entry = page_state.index_entries[str(vault)][str(path)]
    with source_reads(vault) as opened:
        catalog = client.get("/api/vault/home-knowledge-catalog").json()
        assert catalog["complete"]
        assert [(p["id"], p["title"]) for p in catalog["pages"]] == [("Apunts", "Apunts")]
        assert not opened
    assert entry["metadata"]["description"] == (content.strip()[:500] if content else None)
    assert path.read_text(encoding="utf-8") == content
    assert path.stat().st_mtime_ns == before


def test_unreadable_markdown_stays_pending_until_successful_read(home_vault, monkeypatch):
    from backend.domains.vault.pages.index_service import get_cached_page_entries

    vault, client = home_vault
    path = vault / "Draft.md"
    path.write_text("A draft", encoding="utf-8")
    original = Path.open

    def denied(source, *args, **kwargs):
        if source == path:
            raise PermissionError("offline")
        return original(source, *args, **kwargs)

    with monkeypatch.context() as scoped:
        scoped.setattr(Path, "open", denied)
        get_cached_page_entries(force_refresh=True)
        assert client.get("/api/vault/home-knowledge-catalog").json() == {"pages": [], "complete": False}
    get_cached_page_entries(force_refresh=True)
    result = client.get("/api/vault/home-knowledge-catalog").json()
    assert result["complete"] and [page["id"] for page in result["pages"]] == ["Draft"]


def test_library_is_attachment_only_even_on_cold_or_scoped_scan(home_vault):
    from backend.domains.vault.pages import index_service, resolver
    from backend.services.path_resolver import path_resolver

    vault, client = home_vault
    attachment = note(vault, "Library/course/Lecture.md", "attachment-id", "[[lesson]]")
    plain = vault / "Library" / "Transcript.md"
    plain.write_text("Transcript without frontmatter", encoding="utf-8")
    nested = vault / "Wiki" / "Library" / "Lesson.md"
    nested.parent.mkdir(parents=True)
    nested.write_text("# Notes", encoding="utf-8")

    assert resolver.find_page_path("attachment-id") is None
    assert set(path_resolver.list_all_files(vault)) == {nested}
    for scope in (None, [attachment.parent], [plain.parent]):
        index_service.get_cached_page_entries(search_paths=scope, force_refresh=True)
        catalog = client.get("/api/vault/home-knowledge-catalog").json()
        assert catalog["complete"]
        assert [p["title"] for p in catalog["pages"]] == ["Lesson"]
    assert client.get("/api/vault/pages/attachment-id").status_code == 404
    assert client.get("/api/vault/library/course/Lecture.md").content == attachment.read_bytes()
    assert client.get("/api/vault/library/Transcript.md").content == plain.read_bytes()


def test_old_library_rows_cannot_hide_notes_or_mark_catalog_incomplete(home_vault):
    from backend.domains.vault.pages import index_service, runtime
    from backend.domains.vault.pages.state import page_state

    vault, client = home_vault
    key = str(vault)
    real = note(vault, "Wiki/Real.md", "shared")
    index_service.get_cached_page_entries(force_refresh=True)
    attachment = note(vault, "Library/Copy.md", "shared", when=1800000000)
    old = page_state.index_entries[key]
    old[str(attachment)] = dict(old[str(real)], path=str(attachment), title="Copy",
                                mtime=1800000000, _navigation_pending=True)
    runtime._save_page_index_to_disk(key)
    assert runtime._load_page_index_from_disk(key)
    assert set(page_state.index_entries[key]) == {str(real)}
    assert page_state.id_to_path[key]["shared"] == str(real)
    with source_reads(vault) as opened:
        catalog = client.get("/api/vault/home-knowledge-catalog").json()
        assert catalog["complete"] and [p["title"] for p in catalog["pages"]] == ["Real"]
        assert not opened


def test_registering_an_attachment_does_not_replace_a_real_note(home_vault):
    from backend.domains.vault.files.route_composition import _add_page_to_index_cache
    from backend.domains.vault.links.runtime import _compute_id_title_index, register_page_in_index
    from backend.domains.vault.pages import index_service, resolver

    vault, client = home_vault
    real = note(vault, "Wiki/Original.md", "shared")
    index_service.get_cached_page_entries(force_refresh=True)
    copy = note(vault, "Library/Copy.md", "shared", when=1800000000)
    _add_page_to_index_cache(copy)
    register_page_in_index(copy)
    index_service.refresh_page_index_entry(copy, {"id": "shared"}, "Transcript")
    assert resolver.find_page_path("shared") == real
    assert _compute_id_title_index() == {"shared": "Original"}
    result = client.get("/api/vault/home-knowledge-catalog").json()
    assert result["complete"] and [page["title"] for page in result["pages"]] == ["Original"]


def test_knowledge_projection_keeps_resources_in_general_cache(home_vault):
    from backend.domains.vault.pages import index_service
    from backend.domains.vault.pages.state import page_state

    vault, client = home_vault
    resources = ["Contacts", "Calendar", "Templates", "Images"]
    for folder in resources:
        note(vault, f"{folder}/nested/Example.md", folder)
    note(vault, ".Dashboards/Home.md", "home")
    daily = note(vault, "Daily Notes/2026-12-27.md", "daily")
    daily.write_text("---\nid: daily\ndate: 2026-12-27\nnote_type: daily\n---\nHello")
    note(vault, "Wiki/Templates/Example.md", "nested")
    rows = index_service.get_cached_page_entries(force_refresh=True)
    assert set(resources) <= {row["id"] for row in rows}
    cache = page_state.index_entries[str(vault)]
    cache[str(vault / "Images/nested/Example.md")]["_navigation_pending"] = True
    with source_reads(vault) as opened:
        catalog = client.get("/api/vault/home-knowledge-catalog").json()
        assert catalog["complete"]
        assert {p["id"] for p in catalog["pages"]} == {"home", "daily", "nested"}
        notes, complete = index_service.cached_navigation_entries(vault, include_boards=False)
        assert complete and set(notes) == {"daily", "nested"}
        assert not opened


def test_full_request_recovers_after_calendar_only_sync(home_vault, monkeypatch):
    import time
    from backend.domains.vault.pages import index_service
    from backend.domains.vault.pages.state import page_state

    vault, client = home_vault
    note(vault, "Calendar/Appointment.md", "appointment")
    note(vault, "Daily Notes/Day.md", "day")
    index_service.get_cached_page_entries(search_paths=[vault / "Calendar"], force_refresh=True)
    monkeypatch.setattr(page_state, "last_vault_sync_time", time.monotonic())
    assert client.get("/api/vault/home-knowledge-catalog").json() == {"pages": [], "complete": False}
    assert client.get("/api/vault/pages?limit=1").status_code == 200
    catalog = client.get("/api/vault/home-knowledge-catalog").json()
    assert catalog["complete"] and [p["id"] for p in catalog["pages"]] == ["day"]
