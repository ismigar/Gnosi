"""Regression tests for evicting deleted or missing pages from vault caches."""

from __future__ import annotations

import asyncio
import errno
from pathlib import Path
from threading import Lock
from typing import Any

import pytest
from fastapi import HTTPException

from backend.api import vault_routes
from backend.domains.vault.api import pages_queries, trash
from backend.domains.vault.files import route_composition
from backend.services import context_vars


def test_move_page_to_trash_evicts_index_and_invalidates_responses(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    page_path = tmp_path / "note.md"
    page_path.write_text("---\nid: deleted-1\ntitle: Deleted\n---\nBody\n", encoding="utf-8")

    index = {str(page_path): {"id": "deleted-1", "path": str(page_path)}}
    ids = {"deleted-1": str(page_path)}
    invalidations: list[str] = []

    monkeypatch.setattr(context_vars, "get_active_vault_path", lambda: tmp_path)
    monkeypatch.setattr(vault_routes, "get_p", lambda _name: tmp_path)
    monkeypatch.setattr(vault_routes, "_page_index_lock", Lock())
    monkeypatch.setattr(vault_routes, "_iter_docs_lock", Lock())
    monkeypatch.setattr(vault_routes, "_id_title_lock", Lock())
    monkeypatch.setattr(vault_routes, "_page_index_entries", {str(tmp_path): index})
    monkeypatch.setattr(vault_routes, "_page_id_to_path", {str(tmp_path): ids})
    monkeypatch.setattr(vault_routes, "_iter_docs_cache", {})
    monkeypatch.setattr(vault_routes, "_id_title_cache", {})
    monkeypatch.setattr(vault_routes.path_resolver, "remove_file", lambda *_args: None)
    monkeypatch.setattr(
        vault_routes, "_pages_cache_invalidate_all", lambda: invalidations.append("pages")
    )

    sidecar = route_composition._move_page_to_trash("deleted-1", page_path)

    assert sidecar["id"] == "deleted-1"
    assert not page_path.exists()
    assert index == {}
    assert ids == {}
    assert invalidations == ["pages"]


@pytest.mark.parametrize("endpoint", ["get_page", "get_page_preview"])
def test_page_query_404_evicts_missing_file_from_index(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, endpoint: str
) -> None:
    missing = tmp_path / "gone.md"
    evicted: list[tuple[str, Path | None]] = []

    deps = pages_queries.PageQueryDependencies(
        get_pages_snapshot=lambda *_a, **_kw: [],
        refresh_pages_metadata=lambda _pages: None,
        refresh_native_page=lambda _page: None,
        page_index_cache_path=lambda: None,
        get_pages_for_table=lambda _table: [],
        enrich_table_pages=lambda _t, _p: None,
        visible_table_pages=lambda _t, pages: pages,
        active_vault_path=lambda: tmp_path,
        get_indexer_status=lambda _k: {},
        cached_entry_count=lambda _k: 0,
        find_page=lambda _pid, *, allow_full_scan=True: missing,
        materialize_page=_noop_async,
        read_dashboard=lambda _p: ({}, ""),
        parse_dashboard=lambda _c, _p: ({}, ""),
        is_dashboard=lambda _p: False,
        parse_frontmatter=lambda _c, _p: ({}, ""),
        enrich_single_page=lambda m, _pid, _p: (m, "", None),
        file_etag=lambda _p: None,
        fetch_preview=_noop_preview,
        warm_preview=_noop_warm,
        preview_concurrency=1,
        preview_timeout_seconds=1.0,
        remove_page_index=lambda page_id, path: evicted.append((page_id, path)),
    )
    monkeypatch.setattr(pages_queries, "_dependencies", deps)

    with pytest.raises(HTTPException) as exc_info:
        if endpoint == "get_page":
            asyncio.run(pages_queries.get_page("ghost-1"))
        else:
            asyncio.run(pages_queries.get_page_preview("ghost-1"))

    assert exc_info.value.status_code == 404
    assert evicted == [("ghost-1", missing)]


def test_evict_missing_page_preserves_index_on_transient_cloud_oserror(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    evicted: list[tuple[str, Path | None]] = []
    target = tmp_path / "cloud-placeholder.md"

    def raise_deadlock(self: Path, *_args: Any, **_kwargs: Any) -> Any:
        if self == target:
            raise OSError(errno.EDEADLK, "Resource deadlock avoided")
        raise FileNotFoundError(self)

    monkeypatch.setattr(Path, "stat", raise_deadlock)
    deps = pages_queries.PageQueryDependencies(
        get_pages_snapshot=lambda *_a, **_kw: [],
        refresh_pages_metadata=lambda _pages: None,
        refresh_native_page=lambda _page: None,
        page_index_cache_path=lambda: None,
        get_pages_for_table=lambda _table: [],
        enrich_table_pages=lambda _t, _p: None,
        visible_table_pages=lambda _t, pages: pages,
        active_vault_path=lambda: tmp_path,
        get_indexer_status=lambda _k: {},
        cached_entry_count=lambda _k: 0,
        find_page=lambda _pid, *, allow_full_scan=True: target,
        materialize_page=_noop_async,
        read_dashboard=lambda _p: ({}, ""),
        parse_dashboard=lambda _c, _p: ({}, ""),
        is_dashboard=lambda _p: False,
        parse_frontmatter=lambda _c, _p: ({}, ""),
        enrich_single_page=lambda m, _pid, _p: (m, "", None),
        file_etag=lambda _p: None,
        fetch_preview=_noop_preview,
        warm_preview=_noop_warm,
        preview_concurrency=1,
        preview_timeout_seconds=1.0,
        remove_page_index=lambda page_id, path: evicted.append((page_id, path)),
    )

    pages_queries._evict_missing_page("cloud-1", target, deps)
    assert evicted == []


def test_delete_page_404_evicts_ghost_entry_from_index(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    missing = tmp_path / "already-gone.md"
    evicted: list[tuple[str, Path | None]] = []

    async def get_lock(_pid: str) -> asyncio.Lock:
        return asyncio.Lock()

    deps = trash.TrashDependencies(
        retention_days=90,
        validate_page_id=lambda pid: pid,
        get_page_write_lock=get_lock,
        find_page=lambda _pid: missing,
        move_page=lambda _pid, _p: {},
        remove_link_index=lambda _pid: None,
        remove_page_index=lambda page_id, path: evicted.append((page_id, path)),
        emit_page_deleted=lambda _pid: None,
        materialize_sidecar=_noop_sidecar,
        restore_page=lambda _pid: {},
        add_page_index=lambda _p: None,
        vault_root=lambda: tmp_path,
        read_entries=lambda: [],
        trash_root=lambda: tmp_path / ".trash",
        purge_entry=lambda _pid: (_ for _ in ()).throw(AssertionError("unused")),
        safe_error_detail=lambda _e, fallback: fallback,
    )
    monkeypatch.setattr(trash, "_dependencies", deps)

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(trash.delete_page("ghost-delete-1"))

    assert exc_info.value.status_code == 404
    assert evicted == [("ghost-delete-1", missing)]


async def _noop_async(_path: Path, _label: str) -> None:
    return None


async def _noop_sidecar(_pid: str) -> None:
    return None


async def _noop_preview(_path: Path, _pid: str) -> tuple[dict[str, Any], dict[str, Any], float]:
    return {}, {}, 0.0


async def _noop_warm(_pid: str) -> str:
    return "ok"
