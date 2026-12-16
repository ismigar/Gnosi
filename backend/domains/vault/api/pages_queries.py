"""Read-only HTTP adapters for vault pages and previews."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.params import Depends as DependsParameter

from backend.domains.vault.pages.index_entries import is_metadata_stub
from backend.domains.vault.pages.index_service import SIDEBAR_FOLDER_PREFIXES, cached_navigation_entries
from backend.domains.vault.pages.revision import read_page_revision
from backend.domains.vault.pages.state import PreviewDocument, PreviewPayload
from backend.domains.vault.registry.state import RegistryData
from backend.domains.vault.registry.records import is_record
from backend.domains.vault.schemas.pages import (
    BulkPreviewWarmResponse,
    HomeKnowledgeCatalog,
    PageDetailResponse,
    PageInfo,
    PageIndexerStatusResponse,
    PagePreviewResponse,
    PageReference,
    SidebarPageInfo,
    SidebarTreePageInfo,
    TablePagesSnapshot,
    _BulkWarmPayload,
)
from backend.domains.vault.views.candidates import (
    TableCandidateQuery, TableCandidates, ViewCandidateQuery, ViewCandidates, candidates, table_candidates,
)
from backend.services.workspace_service import WorkspaceContext, get_workspace_context
from backend.utils.metadata_io import MetadataUnavailable, is_native_vault_file

log = logging.getLogger(__name__)


# The compact sidebar response is an opt-in projection.  Keep the legacy
# response unchanged when ``compact`` is false: external 2.x consumers may use
# the open metadata document even though the endpoint was designed for the UI.
_COMPACT_SIDEBAR_METADATA_KEYS = frozenset({
    "Processat pel Cervell",
    "arrayCycle",
    "cycle",
    "database_table_id",
    "date",
    "favorite",
    "handler",
    "icon",
    "id",
    "is_dashboard",
    "is_default_template",
    "is_template",
    "note_type",
    "processat pel cervell",
    "resolved_table_id",
    "source",
    "table_id",
    "tags",
    "translation_lang",
})


def _compact_sidebar_metadata(metadata: dict[object, object]) -> dict[object, object]:
    """Retain only metadata consumed before a full page/table is requested."""
    return {
        key: value
        for key, value in metadata.items()
        if key in _COMPACT_SIDEBAR_METADATA_KEYS
    }


def _sparse_sidebar_metadata(page: PageInfo) -> dict[object, object]:
    """Remove values duplicated by canonical top-level sidebar fields."""
    metadata = _compact_sidebar_metadata(page.metadata)
    if metadata.get("id") == page.id:
        metadata.pop("id")
    if page.resolved_table_id is not None:
        for key in ("table_id", "database_table_id", "resolved_table_id"):
            if metadata.get(key) == page.resolved_table_id:
                metadata.pop(key)
    return metadata


class SnapshotReader(Protocol):
    def __call__(
        self,
        only_calendar: bool = False,
        background_tasks: BackgroundTasks | None = None,
    ) -> list[PageInfo]: ...


class PageFinder(Protocol):
    def __call__(
        self,
        page_id: str,
        *,
        allow_full_scan: bool = True,
    ) -> Path | None: ...


@dataclass(frozen=True)
class PageQueryDependencies:
    """Narrow read operations required by page query endpoints."""

    get_pages_snapshot: SnapshotReader
    refresh_pages_metadata: Callable[[list[PageInfo]], None]
    refresh_native_page: Callable[[PageInfo], None]
    page_index_cache_path: Callable[[], Path | None]
    get_pages_for_table: Callable[[str], list[PageInfo]]
    enrich_table_pages: Callable[[str, list[PageInfo]], None]
    visible_table_pages: Callable[[str, list[PageInfo]], list[PageInfo]]
    active_vault_path: Callable[[], Path | None]
    get_indexer_status: Callable[[str], dict[str, object]]
    cached_entry_count: Callable[[str], int]
    find_page: PageFinder
    materialize_page: Callable[[Path, str], Awaitable[None]]
    parse_dashboard: Callable[[str, Path], tuple[RegistryData, str]]
    is_dashboard: Callable[[Path], bool]
    parse_frontmatter: Callable[[str, Path | None], tuple[RegistryData, str]]
    enrich_single_page: Callable[
        [RegistryData, str, Path],
        tuple[RegistryData, str, str | None],
    ]
    fetch_preview: Callable[
        [Path, str],
        Awaitable[PreviewDocument],
    ]
    warm_preview: Callable[[str], Awaitable[str]]
    preview_concurrency: int
    preview_timeout_seconds: float
    resolve_title: Callable[[RegistryData, Path], object] | None = None
    remove_page_index: Callable[[str, Path | None], None] | None = None


_dependencies: PageQueryDependencies | None = None


def configure(dependencies: PageQueryDependencies) -> None:
    global _dependencies
    if _dependencies is not None and _dependencies != dependencies:
        raise RuntimeError("Vault page query API is already configured")
    _dependencies = dependencies


def _deps() -> PageQueryDependencies:
    if _dependencies is None:
        raise RuntimeError("Vault page query API has not been configured")
    return _dependencies


async def list_pages(
    background_tasks: BackgroundTasks,
    only_calendar: bool = Query(False),
    folder: str | None = Query(
        None,
        description="If provided, only pages whose folder starts with this prefix are returned.",
    ),
    limit: int | None = Query(
        None,
        ge=1,
        le=10000,
        description="Maximum number of pages to return. Default: no limit.",
    ),
    offset: int = Query(0, ge=0),
) -> list[PageInfo]:
    """Lists all pages in the root flatly by iterating through UUID.md files.
    Returns cached data instantly and triggers a background refresh.

    The vault can hold thousands of pages (calendar events, mail metadata,
    test fixtures…). Without `folder`/`limit`/`offset` filters, naive callers
    get the full snapshot — useful for the sidebar tree, expensive otherwise.
    """
    dependencies = _deps()
    pages = await asyncio.to_thread(
        dependencies.get_pages_snapshot,
        only_calendar=only_calendar,
        background_tasks=background_tasks,
    )
    if not pages and not folder and offset == 0:
        try:
            cache_path = dependencies.page_index_cache_path()
            if cache_path and cache_path.exists() and cache_path.stat().st_size > 2:
                raise HTTPException(
                    status_code=503,
                    detail="Page index is warming up; retry shortly.",
                    headers={"Retry-After": "2"},
                )
        except HTTPException:
            raise
        except OSError:
            pass
    if folder:
        prefix = folder.strip("/")
        pages = [page for page in pages if (page.folder or "").startswith(prefix)]
    if limit is not None:
        pages = pages[offset : offset + limit]
    elif offset:
        pages = pages[offset:]
    return pages


async def _materialize_metadata_pages(pages: list[PageInfo]) -> None:
    """Request metadata only for this visible scope, with a bounded worker set."""
    dependencies = _deps()
    targets = iter(page for page in pages if page.path and is_metadata_stub(page.metadata))

    async def worker() -> None:
        for page in targets:
            path = Path(str(page.path))
            if await asyncio.to_thread(is_native_vault_file, path):
                await asyncio.to_thread(dependencies.refresh_native_page, page)
                continue
            await dependencies.materialize_page(path, page.id)
            # Publish each completed entry immediately; later attempts do not
            # need to download or parse earlier entries again.
            await asyncio.to_thread(dependencies.refresh_pages_metadata, [page])

    workers = [asyncio.create_task(worker()) for _ in range(min(2, len(pages)))]
    try:
        await asyncio.gather(*workers)
    finally:
        for task in workers:
            if not task.done():
                task.cancel()
        await asyncio.gather(*workers, return_exceptions=True)


async def list_pages_by_table(
    table_id: str,
    include_templates: bool = Query(True),
) -> list[PageInfo]:
    """Returns only pages from a specific table to avoid loading the entire Vault.

    Fast-path via `_get_pages_for_table`: `PageInfo` is only built for
    the entries of the requested table, not for the ~4200 of the entire vault
    (saving ~1s/call). Before, moreover, there was a RESIDUAL call to
    `_get_pages_by_table_id` (the previous per-table index mechanism) whose
    result was discarded on the following line: since its
    cache was invalidated on every version bump (every PATCH/create), the first
    call after an edit would rebuild the index for ALL tables just to throw it away.
    """
    dependencies = _deps()
    pages = await asyncio.to_thread(dependencies.get_pages_for_table, table_id)
    await _materialize_metadata_pages(pages)
    if not include_templates:
        pages = [page for page in pages if not page.metadata.get("is_template")]
    await asyncio.to_thread(dependencies.enrich_table_pages, table_id, pages)
    return pages


async def query_view_candidates(table_id: str, query: ViewCandidateQuery) -> ViewCandidates:
    """Filter the same enriched, vault-scoped rows as a full table read."""
    pages = await list_pages_by_table(table_id, include_templates=True)
    return await asyncio.to_thread(candidates, pages, query)


async def list_page_references_by_table(
    table_id: str,
    include_templates: bool = Query(True),
) -> list[PageReference]:
    """Return every selectable page without transferring unused metadata."""
    # Use the same refresh and template filtering as a full table read. In
    # particular, metadata-stub hydration can also update the displayed title.
    pages = await list_pages_by_table(table_id, include_templates)
    return [PageReference(id=page.id, title=page.title) for page in pages]


async def _snapshot_rows(table_id: str) -> tuple[list[PageInfo], list[PageInfo]]:
    dependencies = _deps()
    raw_pages = await asyncio.to_thread(dependencies.get_pages_for_table, table_id)
    await _materialize_metadata_pages(raw_pages)
    visible_pages = dependencies.visible_table_pages(table_id, raw_pages)
    await asyncio.to_thread(
        dependencies.enrich_table_pages,
        table_id,
        visible_pages,
    )
    return raw_pages, visible_pages


async def query_table_snapshot(table_id: str, query: TableCandidateQuery) -> TableCandidates:
    raw, visible = await _snapshot_rows(table_id)
    return await asyncio.to_thread(table_candidates, table_id, raw, visible, query)


async def list_pages_by_table_snapshot(table_id: str) -> TablePagesSnapshot:
    """Returns canonical snapshot per table: raw + real visible.

    This route avoids divergences between frontend sessions and establishes
     a single source of truth for the count of visible records.
    """
    raw_pages, visible_pages = await _snapshot_rows(table_id)
    return TablePagesSnapshot(
        table_id=table_id,
        raw_count=len(raw_pages),
        visible_count=len(visible_pages),
        pages=visible_pages,
    )


async def get_indexer_status_endpoint() -> PageIndexerStatusResponse:
    """Expose the page-index warmup status so the UI can show 'indexing…'.

    States:
      - idle:    no indexing has been requested yet
      - running: warmup in progress (UI may still receive partial results
                 from the cache; full scan ongoing)
      - ready:   index is complete and serving requests
      - error:   warmup failed (see `error`)
    """
    dependencies = _deps()
    vault_path = dependencies.active_vault_path()
    if not vault_path:
        return PageIndexerStatusResponse(state="no_vault", files_indexed=0)
    vault_key = str(vault_path)
    status = dependencies.get_indexer_status(vault_key)
    status["cached_entries"] = dependencies.cached_entry_count(vault_key)
    return PageIndexerStatusResponse.model_validate(status)


async def _sidebar_pages() -> list[PageInfo]:
    """Recover incomplete navigation entries through the active files provider."""
    dependencies = _deps()
    pages = await asyncio.to_thread(dependencies.get_pages_snapshot)
    targets = [
        page for page in pages
        if page.path and is_metadata_stub(page.metadata)
        and (not page.folder or page.folder.startswith(SIDEBAR_FOLDER_PREFIXES))
    ]
    if not targets:
        return pages

    await _materialize_metadata_pages(targets)
    # Hydration can replace filename fallbacks with real IDs. Rebuild from the
    # updated index so deduplication and the versioned snapshot stay canonical.
    return await asyncio.to_thread(dependencies.get_pages_snapshot)


async def list_sidebar_summary(
    compact: bool = Query(False),
) -> list[SidebarPageInfo]:
    """Returns a lightweight summary of pages for the sidebar.

    ``compact`` is opt-in so existing API consumers continue receiving the
    complete metadata mapping. Knowledge only needs navigation, classification,
    favorites, tags, and icon fields until it requests a page or table.
    """
    pages = await _sidebar_pages()
    return [
        SidebarPageInfo.model_validate({
            "id": page.id,
            "title": page.title,
            "parent_id": page.parent_id,
            "is_database": page.is_database,
            "metadata": (
                _compact_sidebar_metadata(page.metadata)
                if compact
                else page.metadata
            ),
            "last_modified": page.last_modified,
            "folder": page.folder,
            "resolved_table_id": page.resolved_table_id,
        })
        for page in pages
    ]


async def list_sidebar_tree() -> list[SidebarTreePageInfo]:
    """Return the sparse initial Knowledge tree without changing legacy APIs."""
    pages = await _sidebar_pages()
    return [
        SidebarTreePageInfo(
            id=page.id,
            title=page.title,
            last_modified=page.last_modified,
            parent_id=page.parent_id,
            is_database=True if page.is_database else None,
            metadata=_sparse_sidebar_metadata(page) or None,
            folder=page.folder or None,
            resolved_table_id=page.resolved_table_id,
        )
        for page in pages
    ]


def get_home_knowledge_catalog(context: WorkspaceContext = Depends(get_workspace_context)) -> HomeKnowledgeCatalog:
    """Project known rows from the selected Vault without materializing missing notes."""
    try:
        entries, complete = cached_navigation_entries(context.vault_path)
    except (MetadataUnavailable, OSError) as exc:
        raise HTTPException(503, "The Vault navigation cache is temporarily unavailable") from exc
    pages: list[SidebarTreePageInfo] = []
    for page_id, entry in entries.items():
        path = Path(str(entry["path"]))
        raw = entry.get("metadata")
        metadata = _compact_sidebar_metadata(raw) if is_record(raw) else {}
        if is_record(raw):
            for key in ("is_drawing", "is_canvas"):
                if raw.get(key) is True:
                    metadata[key] = True
        modified = entry.get("mtime")
        try:
            timestamp = datetime.fromtimestamp(modified, timezone.utc).isoformat() if isinstance(modified, (int, float)) else ""
        except (ValueError, OverflowError, OSError):
            timestamp = ""
        relative_folder = path.parent.relative_to(context.vault_path).as_posix()
        folder = str(entry.get("folder") or relative_folder)
        pages.append(SidebarTreePageInfo(
            id=page_id, title=str(entry.get("title") or path.stem), last_modified=timestamp,
            parent_id=str(entry["parent_id"]) if entry.get("parent_id") else None,
            is_database=True if entry.get("is_database") else None, metadata=metadata or None,
            folder=folder if folder != "." else None,
        ))
    return HomeKnowledgeCatalog(pages=pages, complete=complete)


def _evict_missing_page(
    page_id: str,
    file_path: Path | None,
    dependencies: PageQueryDependencies,
) -> None:
    if dependencies.remove_page_index is None:
        return
    if file_path is not None:
        try:
            file_path.stat()
            return
        except FileNotFoundError:
            pass
        except OSError:
            return
    dependencies.remove_page_index(page_id, file_path)


async def get_page(page_id: str) -> dict[str, object]:
    """Returns the full content of a page by ID."""
    dependencies = _deps()
    file_path = await asyncio.to_thread(dependencies.find_page, page_id)
    if not file_path or not file_path.exists():
        await asyncio.to_thread(_evict_missing_page, page_id, file_path, dependencies)
        raise HTTPException(
            status_code=404,
            detail=f"Page not found (ID: {page_id})",
        )
    native = await asyncio.to_thread(is_native_vault_file, file_path)
    if not native:
        await dependencies.materialize_page(file_path, page_id)

    def _read_and_parse() -> tuple[RegistryData, str, str | None]:
        dashboard = dependencies.is_dashboard(file_path)
        delays = [0.05, 0.1, 0.2, 0.4, 0.8, 1.0, 1.0, 1.0]
        last_error: OSError | None = None
        for attempt in range(len(delays) + 1):
            try:
                parse = dependencies.parse_dashboard if dashboard else dependencies.parse_frontmatter
                metadata, body, _, etag = read_page_revision(
                    file_path, parse, root=dependencies.active_vault_path() if native else None
                )
                return metadata, body, etag
            except OSError as exc:
                last_error = exc
                if exc.errno == 35 and attempt < len(delays):
                    time.sleep(delays[attempt])
                    continue
                raise
        if last_error:
            raise last_error
        return {}, "", None

    try:
        metadata, body, etag = await asyncio.to_thread(_read_and_parse)
        title = (
            await asyncio.to_thread(dependencies.resolve_title, metadata, file_path)
            if dependencies.resolve_title is not None else metadata.get("title", "")
        )
        metadata, folder, table_id = dependencies.enrich_single_page(
            metadata,
            page_id,
            file_path,
        )
        return {
            "id": str(metadata.get("id") or page_id),
            "title": title,
            "metadata": metadata,
            "content": body.strip(),
            "folder": folder,
            "resolved_table_id": table_id,
            "etag": etag,
        }
    except MetadataUnavailable:
        raise
    except FileNotFoundError:
        await asyncio.to_thread(_evict_missing_page, page_id, file_path, dependencies)
        raise HTTPException(
            status_code=404,
            detail=f"Page not found (ID: {page_id})",
        )
    except Exception as exc:
        log.error("Error reading page %s: %s", page_id, exc)
        raise HTTPException(status_code=500, detail="Error reading target file") from exc


async def get_page_preview(page_id: str, full: bool = False) -> PreviewPayload:
    """Preview of a page (title + excerpt/body + icon/cover + images).

    By default returns only `excerpt` (for wikilink tooltips).
    With `?full=true`, it also returns `body_md` (full markdown for rendering
    in the feed) and `images` (list of image URLs from the body).

    In-memory cache invalidated by mtime + in-flight dedup per id:
      - The first call pays the real cost (warmup + read + parse, ~ms if
        already local, ~seconds if still online-only).
      - Subsequent calls are instantaneous until the .md is modified.
      - If two concurrent requests ask for the same id, they share
        the same work (not duplicated).

    OneDrive's Errno 35 degrades to empty (preview is not critical).
    """
    dependencies = _deps()
    file_path = await asyncio.to_thread(dependencies.find_page, page_id)
    if not file_path or not file_path.exists():
        await asyncio.to_thread(_evict_missing_page, page_id, file_path, dependencies)
        raise HTTPException(
            status_code=404,
            detail=f"Page not found (ID: {page_id})",
        )
    try:
        short, full_response, _ = await dependencies.fetch_preview(file_path, page_id)
        return full_response if full else short
    except MetadataUnavailable:
        raise
    except OSError as exc:
        if exc.errno == 35:
            response: PreviewPayload = {
                "id": page_id,
                "title": "",
                "excerpt": "",
                "icon": None,
                "cover": None,
            }
            if full:
                response["body_md"] = ""
                response["images"] = []
            return response
        log.error("Error reading preview for page %s: %s", page_id, exc)
        raise HTTPException(status_code=500, detail="Error reading preview") from exc
    except Exception as exc:
        log.error("Error generating preview for %s: %s", page_id, exc)
        raise HTTPException(
            status_code=500,
            detail="Error generating page preview",
        ) from exc


async def bulk_warm_previews(payload: _BulkWarmPayload) -> dict[str, int]:
    """Parallel pre-warmup of previews for a list of ids.

    Use case: the frontend, when mounting a view (feed/table/gallery) with
    dozens of items, calls this endpoint once with all the ids. The
    backend triggers OneDrive warmup + read + parse + cache for each item
    in parallel (limited concurrency). The individual `/preview`
    requests the frontend makes afterward will be instantaneous (cache
    hit) instead of waiting ~5s each.

    Robust against:
      - **Orphan/stale ids** (pointing to already-deleted files):
        `allow_full_scan=False` avoids a full vault rglob for each one
        — a single deleted id doesn't block the whole batch.
      - **Slow/stuck materializations**: per-item timeout
        (`_PREVIEW_WARM_PER_ITEM_TIMEOUT_S`). The daemon has its own
        timeout but this is its upper bound at the backend.
      - **Individual errors**: each warmup fails silently (`failed += 1`);
        never propagates to the batch or changes the HTTP status.
      - **Concurrent calls**: in-flight dedup per id (see
        `_bulk_warm_one`).

    Returns counters: total requested, cached (skip), successfully
    warmed, failed.
    """
    dependencies = _deps()
    page_ids = list(dict.fromkeys(payload.ids or []))
    if not page_ids:
        return {"requested": 0, "cached": 0, "warmed": 0, "failed": 0}
    semaphore = asyncio.Semaphore(dependencies.preview_concurrency)

    async def _bounded(page_id: str) -> str:
        async with semaphore:
            try:
                return await asyncio.wait_for(
                    dependencies.warm_preview(page_id),
                    timeout=dependencies.preview_timeout_seconds,
                )
            except TimeoutError:
                log.warning(
                    "bulk warmup timeout per %s (>%ss)",
                    page_id,
                    dependencies.preview_timeout_seconds,
                )
                return "failed"
            except Exception as exc:
                log.debug("bulk warmup outer failed for %s: %s", page_id, exc)
                return "failed"

    results = await asyncio.gather(*[_bounded(page_id) for page_id in page_ids])
    return {
        "requested": len(page_ids),
        "cached": results.count("cached"),
        "warmed": results.count("warmed"),
        "failed": results.count("failed"),
    }


def register_catalog_routes(router: APIRouter) -> None:
    router.add_api_route(
        "/pages",
        list_pages,
        methods=["GET"],
        response_model=list[PageInfo],
    )
    router.add_api_route(
        "/pages/by-table/{table_id}",
        list_pages_by_table,
        methods=["GET"],
        response_model=list[PageInfo],
    )
    router.add_api_route(
        "/pages/by-table/{table_id}/candidates",
        query_view_candidates,
        methods=["POST"],
        response_model=ViewCandidates,
    )
    router.add_api_route(
        "/pages/by-table/{table_id}/references",
        list_page_references_by_table,
        methods=["GET"],
        response_model=list[PageReference],
    )
    router.add_api_route(
        "/pages/by-table/{table_id}/snapshot",
        query_table_snapshot,
        methods=["POST"],
        response_model=TableCandidates,
    )
    router.add_api_route(
        "/pages/by-table/{table_id}/snapshot",
        list_pages_by_table_snapshot,
        methods=["GET"],
        response_model=TablePagesSnapshot,
    )


def register_status_routes(router: APIRouter) -> None:
    router.add_api_route(
        "/home-knowledge-catalog", get_home_knowledge_catalog, methods=["GET"],
        response_model=HomeKnowledgeCatalog, response_model_exclude_none=True,
    )
    router.add_api_route(
        "/indexer-status",
        get_indexer_status_endpoint,
        methods=["GET"],
        response_model=PageIndexerStatusResponse,
        response_model_exclude_unset=True,
    )
    router.add_api_route(
        "/sidebar/summary",
        list_sidebar_summary,
        methods=["GET"],
        response_model=list[SidebarPageInfo],
    )
    router.add_api_route(
        "/sidebar/tree",
        list_sidebar_tree,
        methods=["GET"],
        response_model=list[SidebarTreePageInfo],
        response_model_exclude_none=True,
    )


def register_page_route(router: APIRouter) -> None:
    router.add_api_route(
        "/pages/{page_id}",
        get_page,
        methods=["GET"],
        response_model=PageDetailResponse,
    )


def register_preview_routes(router: APIRouter) -> None:
    router.add_api_route(
        "/pages/{page_id}/preview",
        get_page_preview,
        methods=["GET"],
        response_model=PagePreviewResponse,
    )
    router.add_api_route(
        "/pages/preview/warm",
        bulk_warm_previews,
        methods=["POST"],
        response_model=BulkPreviewWarmResponse,
    )


__all__ = [
    "PageQueryDependencies",
    "bulk_warm_previews",
    "configure",
    "get_indexer_status_endpoint",
    "get_page",
    "get_page_preview",
    "list_pages",
    "list_pages_by_table",
    "list_page_references_by_table",
    "list_pages_by_table_snapshot",
    "list_sidebar_summary",
    "register_catalog_routes",
    "register_page_route",
    "register_preview_routes",
    "register_status_routes",
]
