"""Vault page-index discovery, refresh and snapshot services."""

from __future__ import annotations

import logging
import os
import sys
import time
from _thread import LockType
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, tzinfo
from pathlib import Path
from threading import Lock
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import BackgroundTasks

from backend.services.library_paths import is_library_path
from backend.domains.vault.pages.index_entries import PageCacheEntry as PageCacheEntry
from backend.domains.vault.pages.index_entries import newer_index_entry
from backend.domains.vault.registry.records import is_object_list, is_record
from backend.domains.vault.registry.state import RegistryData
from backend.domains.vault.schemas.pages import PageInfo
from backend.utils.open_values import float_value, integer_value


Metadata = RegistryData

SKIP_DIRECTORIES = frozenset({"assets", "drawings", "mail", ".history", ".trash"})
ALLOWED_HIDDEN_DIRECTORIES = frozenset({".dashboards"})
EXCLUDED_RELATIVE_DIRECTORIES = frozenset({"Calendar/External"})
SIDEBAR_FOLDER_PREFIXES = ("Wiki", ".Dashboards")


def _system_timezone() -> tzinfo | None:
    """Resolve the local IANA zone once, avoiding macOS per-call TZ lookup."""
    candidates: list[str] = []
    configured = os.environ.get("TZ", "").lstrip(":")
    if configured:
        candidates.append(configured)
    try:
        resolved = str(Path("/etc/localtime").resolve())
        marker = "/zoneinfo/"
        if marker in resolved:
            candidates.append(resolved.split(marker, 1)[1])
    except OSError:
        pass
    for candidate in candidates:
        try:
            return ZoneInfo(candidate)
        except (ZoneInfoNotFoundError, ValueError):
            continue
    return None


_LOCAL_TIMEZONE = _system_timezone()


def _local_timestamp_iso(timestamp: float) -> str:
    """Keep the legacy local-naive ISO contract through a fast timezone path."""
    if _LOCAL_TIMEZONE is None:
        return datetime.fromtimestamp(timestamp).isoformat()
    return datetime.fromtimestamp(timestamp, _LOCAL_TIMEZONE).replace(tzinfo=None).isoformat()


@dataclass(frozen=True)
class PageIndexDependencies:
    """Ports and shared state required by the page index."""

    active_vault_path: Callable[[], Path | None]
    get_path: Callable[[str], Path]
    load_from_disk: Callable[[str], bool]
    save_to_disk: Callable[[str], None]
    build_entry: Callable[[Path, os.stat_result], PageCacheEntry]
    build_entry_from_memory: Callable[[Path, os.stat_result, Metadata, str], PageCacheEntry]
    is_metadata_stub: Callable[[Metadata], bool]
    vault_cache_key: Callable[[], str]
    cache_get: Callable[[str], list[PageInfo] | None]
    cache_set: Callable[[str, list[PageInfo]], None]
    load_registry: Callable[[], RegistryData]
    table_vault_dir: Callable[[RegistryData, RegistryData], Path | None]
    build_table_folder_index: Callable[[RegistryData], dict[str, str]]
    resolve_table_id: Callable[[Metadata, str, dict[str, str], list[str] | None], str | None]
    enabled_calendar_tables: Callable[[], list[str]]
    hidden_event_ids: Callable[[], set[str]]
    update_path_resolver: Callable[[Path, dict[object, str], list[Path]], None]
    get_last_vault_sync: Callable[[], float]
    set_last_vault_sync: Callable[[float], None]
    index_lock: LockType
    index_entries: dict[str, dict[str, PageCacheEntry]]
    index_initialized: dict[str, bool]
    id_to_path: dict[str, dict[object, str]]
    index_version: dict[str, int]
    body_cache_lock: LockType
    body_cache: dict[str, tuple[int, str]]
    last_stale_check: dict[str, float]
    vault_sync_cooldown_seconds: float
    stale_check_ttl: float
    logger: logging.Logger
    refresh_locks: dict[str, LockType] = field(default_factory=dict)
    full_index_vaults: set[str] = field(default_factory=set)
    recovery_started: dict[str, float] = field(default_factory=dict)


_dependencies: PageIndexDependencies | None = None


def configure(dependencies: PageIndexDependencies) -> None:
    """Bind the index ports from the application composition root."""
    global _dependencies
    if _dependencies is not None and _dependencies != dependencies:
        raise RuntimeError("Page index service is already configured")
    _dependencies = dependencies


def _deps() -> PageIndexDependencies:
    if _dependencies is None:
        raise RuntimeError("Page index service has not been configured")
    return _dependencies


def bump_page_index_version(vault_key: str) -> None:
    """Mark one vault index as changed while its index lock is held."""
    dependencies = _deps()
    dependencies.index_version[vault_key] = dependencies.index_version.get(vault_key, 0) + 1
    from backend.domains.vault.pages.cache import invalidate_vault_page_responses
    invalidate_vault_page_responses(vault_key)


def refresh_page_index_entry(
    file_path: Path,
    metadata: Metadata,
    body: str,
) -> None:
    """Refresh the in-memory index immediately after a page write."""
    dependencies = _deps()
    try:
        vault_path = dependencies.active_vault_path()
        if not vault_path or is_library_path(vault_path, file_path):
            return
        vault_key = str(vault_path)
        new_entry = dependencies.build_entry_from_memory(
            file_path,
            file_path.stat(),
            metadata,
            body or "",
        )
        with dependencies.index_lock:
            dependencies.index_entries.setdefault(vault_key, {})[str(file_path)] = new_entry
            entry_id = new_entry.get("id") or metadata.get("id")
            if entry_id:
                dependencies.id_to_path.setdefault(vault_key, {})[str(entry_id)] = str(file_path)
            bump_page_index_version(vault_key)
        with dependencies.body_cache_lock:
            dependencies.body_cache.pop(str(file_path), None)
    except Exception as error:
        dependencies.logger.debug("refresh index entry failed for %s: %s", file_path, error)


def _read_refresh_target(
    target: tuple[PageInfo, Path],
) -> tuple[PageInfo, Path, PageCacheEntry | None]:
    page, file_path = target
    dependencies = _deps()
    try:
        return page, file_path, dependencies.build_entry(file_path, file_path.stat())
    except Exception as error:
        dependencies.logger.debug("refresh read fail %s: %s", file_path.name, error)
        return page, file_path, None


def refresh_table_pages_metadata(
    pages: list[PageInfo], *, read_selected: Callable[[Path], PageCacheEntry] | None = None,
) -> None:
    """Hydrate metadata stubs concurrently and update their cached entries."""
    dependencies = _deps()
    vault_path = dependencies.active_vault_path()
    if not vault_path:
        return
    vault_key = str(vault_path)
    targets = [
        (page, Path(page.path))
        for page in pages
        if dependencies.is_metadata_stub(page.metadata or {})
        and page.path
        and Path(page.path).exists()
    ]
    if not targets:
        return

    results: list[tuple[PageInfo, Path, PageCacheEntry | None]]
    if read_selected is not None:
        # Selected cloud pages are already bound to the requesting vault's worker.
        results = [(page, path, read_selected(path)) for page, path in targets]
    else:
        with ThreadPoolExecutor(max_workers=min(16, len(targets))) as executor:
            results = list(executor.map(_read_refresh_target, targets))

    for page, file_path, entry in results:
        if entry is None or entry.pop("_parse_failed", False):
            continue
        raw_metadata = entry.get("metadata")
        metadata = raw_metadata if is_record(raw_metadata) else {}
        if dependencies.is_metadata_stub(metadata):
            continue
        page.id = str(entry.get("id") or page.id)
        page.metadata = metadata
        parent_id = entry.get("parent_id")
        page.parent_id = str(parent_id) if parent_id is not None else None
        page.is_database = bool(entry.get("is_database", False))
        if entry.get("title"):
            page.title = str(entry["title"])
        with dependencies.index_lock:
            cached = dependencies.index_entries.setdefault(vault_key, {}).get(str(file_path))
            if cached is not None:
                cached.update(entry)
                cached.pop("_cloud_pending", None)
                cached.pop("_navigation_pending", None)
                dependencies.id_to_path.setdefault(vault_key, {})[page.id] = str(file_path)
                bump_page_index_version(vault_key)


def _filter_by_search_paths(
    entries: Iterable[PageCacheEntry],
    search_paths: list[Path] | None,
) -> list[PageCacheEntry]:
    if not search_paths:
        return list(entries)
    roots = [Path(path) for path in search_paths]
    return [
        entry
        for entry in entries
        if entry.get("path") and any(Path(str(entry["path"])).is_relative_to(root) for root in roots)
    ]


def _normalized_sync_name(value: str) -> str:
    return value.lower().replace("_", "").replace(".", "")


def _is_redundant_directory(parts: tuple[str, ...]) -> bool:
    if len(parts) < 2:
        return False
    parent = _normalized_sync_name(parts[-2])
    current = _normalized_sync_name(parts[-1])
    return parent == current and len(parent) > 3


def _is_redundant_file_path(parts: tuple[str, ...]) -> bool:
    if len(parts) < 3 or "calendar" in {part.lower() for part in parts}:
        return False
    directory_parts = parts[:-1]
    return any(
        _normalized_sync_name(parent) == _normalized_sync_name(current)
        and len(_normalized_sync_name(parent)) > 3
        for parent, current in zip(directory_parts, directory_parts[1:])
    )


def _discover_candidate_files(
    vault_path: Path,
    search_paths: list[Path] | None,
) -> list[Path]:
    dependencies = _deps()
    dashboard_path = dependencies.get_path("DASHBOARDS")
    candidates: list[Path] = []

    def unavailable(error: OSError) -> None:
        # An unreadable cloud directory is not an empty directory. Abort this
        # refresh without replacing the last known index with a partial tree.
        raise error

    for root in search_paths or [vault_path]:
        if is_library_path(vault_path, root) or not root.exists():
            continue
        for directory, directory_names, file_names in os.walk(root, onerror=unavailable):
            relative_directory = Path(directory).relative_to(vault_path)
            directory_names[:] = [
                name
                for name in directory_names
                if (not name.startswith(".") or name.lower() in ALLOWED_HIDDEN_DIRECTORIES)
                and name.lower() not in SKIP_DIRECTORIES
                and not is_library_path(vault_path, Path(directory) / name)
                and (relative_directory / name).as_posix() not in EXCLUDED_RELATIVE_DIRECTORIES
            ]
            if _is_redundant_directory(relative_directory.parts):
                directory_names[:] = []
                continue
            for file_name in file_names:
                file_path = Path(directory) / file_name
                if file_name.startswith("."):
                    continue
                if file_name.endswith(".md"):
                    candidates.append(file_path)
                elif file_name.endswith(".json") and str(directory).startswith(str(dashboard_path)):
                    candidates.append(file_path)
    dependencies.logger.info("Indexer found %d candidate files.", len(candidates))
    return candidates


def _is_indexable_candidate(file_path: Path, vault_path: Path) -> bool:
    try:
        parts = file_path.relative_to(vault_path).parts
    except ValueError:
        return False
    if any(
        part.startswith(".") and part.lower() not in ALLOWED_HIDDEN_DIRECTORIES for part in parts
    ):
        return False
    return not _is_redundant_file_path(parts)


def _unchanged_entry(
    cached: PageCacheEntry | None,
    stat_result: os.stat_result,
) -> bool:
    return bool(
        cached
        and not cached.get("_cloud_pending")
        and not cached.get("_navigation_pending")
        and cached.get("mtime_ns") == stat_result.st_mtime_ns
        and cached.get("size") == stat_result.st_size
    )


def _updated_entries(
    candidate_files: list[Path],
    vault_path: Path,
    cached_snapshot: dict[str, PageCacheEntry],
    missing: list[Path] | None = None,
) -> dict[str, PageCacheEntry]:
    dependencies = _deps()
    updated: dict[str, PageCacheEntry] = {}
    for file_path in candidate_files:
        if not _is_indexable_candidate(file_path, vault_path):
            continue
        path_key = str(file_path)
        try:
            stat_result = file_path.stat()
        except OSError:
            # Provider errors are not evidence of deletion. Retain a previous
            # entry and let a later refresh retry the inaccessible file.
            if path_key in cached_snapshot:
                updated[path_key] = cached_snapshot[path_key]
            elif missing is not None:
                missing.append(file_path)
            continue
        cached = cached_snapshot.get(path_key)
        if _unchanged_entry(cached, stat_result):
            if cached is not None:
                updated[path_key] = cached
            continue
        built = dependencies.build_entry(file_path, stat_result)
        parse_failed = bool(built.pop("_parse_failed", False))
        cached_metadata = cached.get("metadata") if cached else None
        cached_metadata = cached_metadata if is_record(cached_metadata) else {}
        if parse_failed and cached and not dependencies.is_metadata_stub(cached_metadata):
            updated[path_key] = cached
        else:
            if parse_failed:
                built["_navigation_pending"] = True
            updated[path_key] = built
    return updated


def _reverse_id_map(entries: dict[str, PageCacheEntry]) -> dict[object, str]:
    result: dict[object, str] = {}
    for path_key, entry in entries.items():
        raw_page_id = entry.get("id")
        if not raw_page_id:
            continue
        page_id = str(raw_page_id)
        existing_path = result.get(page_id)
        if newer_index_entry(entry, entries.get(existing_path or "")):
            result[page_id] = path_key
    return result


def _merge_index(
    vault_path: Path,
    updated: dict[str, PageCacheEntry],
    search_paths: list[Path] | None,
    *, covered: bool = True,
) -> None:
    dependencies = _deps()
    vault_key = str(vault_path)
    with dependencies.index_lock:
        if not covered:
            dependencies.full_index_vaults.discard(vault_key)
        if not search_paths:
            dependencies.index_entries[vault_key] = updated
            if covered:
                dependencies.full_index_vaults.add(vault_key)
                dependencies.recovery_started.pop(vault_key, None)
            id_map = _reverse_id_map(updated)
            dependencies.id_to_path[vault_key] = id_map
            dependencies.update_path_resolver(
                vault_path,
                id_map,
                [Path(path) for path in updated],
            )
        else:
            entries = dependencies.index_entries.setdefault(vault_key, {})
            # A scoped refresh replaces that scope, including external deletions.
            # Keep sibling folders and other tables untouched.
            for entry in _filter_by_search_paths(list(entries.values()), search_paths):
                entries.pop(str(entry["path"]), None)
            entries.update(updated)
            id_map = _reverse_id_map(entries)
            dependencies.id_to_path[vault_key] = id_map
            dependencies.update_path_resolver(
                vault_path,
                id_map,
                [Path(path) for path in entries],
            )
        dependencies.index_initialized[vault_key] = True
        bump_page_index_version(vault_key)


def get_cached_page_entries(
    search_paths: list[Path] | None = None,
    force_refresh: bool = False,
    require_refresh: bool = False,
) -> list[PageCacheEntry]:
    """Return cached entries, refreshing the requested vault scope when needed."""
    dependencies = _deps()
    vault_path = dependencies.active_vault_path()
    if not vault_path or not vault_path.exists():
        return []
    vault_key = str(vault_path)
    with dependencies.index_lock:
        refresh_lock = dependencies.refresh_locks.setdefault(vault_key, Lock())
    if not refresh_lock.acquire(blocking=False):
        if require_refresh:
            raise RuntimeError("vault_index_refresh_in_progress")
        # Other requests may use the last snapshot immediately, without a
        # second walk or a request thread waiting for a cloud filesystem.
        with dependencies.index_lock:
            return _filter_by_search_paths(
                dependencies.index_entries.get(vault_key, {}).values(), search_paths,
            )
    try:
        return _refresh_cached_page_entries(vault_path, search_paths, force_refresh)
    finally:
        refresh_lock.release()


def _refresh_cached_page_entries(
    vault_path: Path, search_paths: list[Path] | None, force_refresh: bool,
) -> list[PageCacheEntry]:
    dependencies = _deps()
    vault_key = str(vault_path)
    if not dependencies.index_initialized.get(vault_key):
        if not dependencies.load_from_disk(vault_key):
            with dependencies.index_lock:
                dependencies.index_entries.setdefault(vault_key, {})
            force_refresh = True
    if not force_refresh:
        with dependencies.index_lock:
            return _filter_by_search_paths(
                dependencies.index_entries.get(vault_key, {}).values(),
                search_paths,
            )

    candidates = _discover_candidate_files(vault_path, search_paths)
    with dependencies.index_lock:
        cached_snapshot = dict(dependencies.index_entries.setdefault(vault_key, {}))
    missing: list[Path] = []
    updated = _updated_entries(candidates, vault_path, cached_snapshot, missing)
    covered = all(p.relative_to(vault_path).parts[0] in _RESOURCE_ROOTS for p in missing)
    _merge_index(vault_path, updated, search_paths, covered=covered)
    dependencies.save_to_disk(vault_key)
    return _filter_by_search_paths(updated.values(), search_paths)


def get_available_page_entries(vault_path: Path) -> list[PageCacheEntry] | None:
    """Read an existing vault index without initiating filesystem discovery."""
    if _dependencies is None:
        return None
    dependencies = _dependencies
    vault_key = str(vault_path)
    if not dependencies.index_initialized.get(vault_key):
        if not dependencies.load_from_disk(vault_key):
            return None
    with dependencies.index_lock:
        return list(dependencies.index_entries.get(vault_key, {}).values())


_RESOURCE_ROOTS = frozenset({
    "Assets", "Calendar", "Contacts", "Drawings", "Images", "Library", "Mail",
    "Newsletters", "Plantilles", "Templates", "Tools", "data", "system",
})


def _knowledge_row(relative: Path, entry: PageCacheEntry, include_boards: bool) -> bool:
    """Project notes from the shared resource cache using the actual Vault path."""
    root = relative.parts[0] if len(relative.parts) > 1 else ""
    if root in _RESOURCE_ROOTS:
        return False
    raw = entry.get("metadata")
    meta = raw if is_record(raw) else {}
    if meta.get("is_template") is True:
        return False
    if root in {".Dashboards", "Dashboard"} or meta.get("is_dashboard") is True:
        return include_boards
    if relative.suffix.lower() != ".md":
        return False
    if entry.get("is_database") or any(meta.get(k) is True for k in ("is_database", "is_canvas", "is_drawing")):
        return False
    if root == "Daily Notes" or str(meta.get("note_type")).strip().lower() == "daily":
        return True
    table = meta.get("table_id") or meta.get("database_table_id")
    source = str(meta.get("source")).strip().lower()
    return not (meta.get("date") and (not table or source in {"gnosi", "gnosi vault"}))


def cached_navigation_entries(vault: Path, *, include_boards: bool = True) -> tuple[dict[str, PageCacheEntry], bool]:
    """Select canonical rows without opening notes, walking directories or hydrating placeholders."""
    dependencies = _deps()
    key = str(vault)
    if not dependencies.index_initialized.get(key) and not dependencies.load_from_disk(key):
        return {}, False
    with dependencies.index_lock:
        entries = dict(dependencies.index_entries.get(key, {}))
        complete = key in dependencies.full_index_vaults
    scoped: dict[str, PageCacheEntry] = {}
    for path_key, entry in entries.items():
        path = Path(path_key)
        if is_library_path(vault, path):
            continue
        if not path.is_relative_to(vault) or ".." in path.parts or entry.get("path") != path_key:
            complete = False
            continue
        if not _knowledge_row(path.relative_to(vault), entry, include_boards):
            continue
        if not entry.get("id"):
            complete = False
            continue
        scoped[path_key] = entry
    known: dict[str, PageCacheEntry] = {}
    for page_id, selected_path in _reverse_id_map(scoped).items():
        entry = scoped[selected_path]
        if entry.get("_cloud_pending") or entry.get("_parse_failed") or entry.get("_navigation_pending"):
            complete = False
        else:
            known[str(page_id)] = entry
    return known, complete


def _calendar_scope(
    only_calendar: bool,
    registry: RegistryData,
) -> tuple[list[Path] | None, set[str]]:
    if not only_calendar:
        return None, set()
    dependencies = _deps()
    enabled_tables = set(dependencies.enabled_calendar_tables())
    search_paths = [dependencies.get_path("CALENDAR")]
    raw_tables = registry.get("tables", [])
    tables = raw_tables if is_object_list(raw_tables) else []
    for raw_table in tables:
        if not is_record(raw_table) or raw_table.get("id") not in enabled_tables:
            continue
        table_directory = dependencies.table_vault_dir(raw_table, registry)
        if table_directory:
            search_paths.append(table_directory)
    return search_paths, enabled_tables


def _recover_partial_index(vault: Path) -> None:
    dependencies = _deps()
    for _ in range(20):
        if dependencies.active_vault_path() != vault:
            return
        with dependencies.index_lock:
            if str(vault) in dependencies.full_index_vaults:
                return
        try:
            get_cached_page_entries(force_refresh=True, require_refresh=True)
            return
        except RuntimeError as error:
            if str(error) != "vault_index_refresh_in_progress":
                raise
            time.sleep(0.25)


def _schedule_background_syncs(
    background_tasks: BackgroundTasks | None,
    search_paths: list[Path] | None,
) -> None:
    if background_tasks is None:
        return
    dependencies = _deps()
    now = time.monotonic()
    # A recent Calendar-only sync does not cover the rest of the Vault.
    # Allow one full recovery per Vault without repeatedly walking a failing mount.
    if not search_paths and (vault := dependencies.active_vault_path()):
        key = str(vault)
        with dependencies.index_lock:
            if key not in dependencies.full_index_vaults:
                started = dependencies.recovery_started.get(key)
                if started is not None and now - started < 60:
                    return
                dependencies.recovery_started[key] = now
                background_tasks.add_task(_recover_partial_index, vault)
                return
    if now - dependencies.get_last_vault_sync() > dependencies.vault_sync_cooldown_seconds:
        dependencies.set_last_vault_sync(now)
        background_tasks.add_task(get_cached_page_entries, search_paths, True)
        dependencies.logger.info("Background sync triggered for page index.")


def _remove_stale_entries(stale_paths: list[str]) -> None:
    if not stale_paths:
        return
    dependencies = _deps()
    vault_path = dependencies.active_vault_path()
    if not vault_path:
        return
    vault_key = str(vault_path)
    pruned = False
    with dependencies.index_lock:
        entries = dependencies.index_entries.get(vault_key, {})
        id_map = dependencies.id_to_path.get(vault_key, {})
        for path_key in stale_paths:
            entry = entries.pop(path_key, None)
            if entry:
                id_map.pop(str(entry.get("id") or ""), None)
                pruned = True
        if pruned:
            bump_page_index_version(vault_key)
    if pruned:
        dependencies.set_last_vault_sync(0.0)
        dependencies.logger.info("Pruned %d stale page entries from cache.", len(stale_paths))


def _without_stale_entries(
    raw_entries: list[PageCacheEntry],
) -> list[PageCacheEntry]:
    dependencies = _deps()
    now = time.monotonic()
    if now - dependencies.last_stale_check["ts"] <= dependencies.stale_check_ttl:
        return list(raw_entries)
    vault_path = dependencies.active_vault_path()
    if (
        vault_path is not None
        and sys.platform == "darwin"
        and "/Library/CloudStorage/" in str(vault_path)
    ):
        # A mass exists()/stat() pass can synchronously hydrate online-only
        # files or wedge on EDEADLK.  The periodic background index refresh is
        # the authoritative stale-entry cleanup for File Provider mounts.
        dependencies.last_stale_check["ts"] = now
        return list(raw_entries)
    entries: list[PageCacheEntry] = []
    stale_paths: list[str] = []
    for entry in raw_entries:
        path_value = str(entry.get("path") or "")
        if path_value and not Path(path_value).exists():
            stale_paths.append(path_value)
        else:
            entries.append(entry)
    dependencies.last_stale_check["ts"] = now
    _remove_stale_entries(stale_paths)
    return entries


def _calendar_relevant(
    metadata: Metadata,
    resolved_table_id: str | None,
    enabled_tables: set[str],
) -> bool:
    table_id = resolved_table_id or metadata.get("table_id") or metadata.get("database_table_id")
    if table_id and str(table_id) in enabled_tables:
        return True
    if metadata.get("date"):
        return True
    source = str(metadata.get("source") or "").strip().lower()
    return bool(source and source not in {"gnosi", "gnosi vault"})


def _page_from_entry(
    entry: PageCacheEntry,
    folder_to_table: dict[str, str],
    sorted_folders: list[str],
) -> tuple[str, Metadata, PageInfo]:
    dependencies = _deps()
    raw_metadata = entry.get("metadata")
    metadata = raw_metadata if is_record(raw_metadata) else {}
    folder = str(entry.get("folder") or "")
    resolved_table_id = dependencies.resolve_table_id(
        metadata,
        folder,
        folder_to_table,
        sorted_folders,
    )
    page_id = str(entry["id"])
    modified = float_value(entry["mtime"])
    raw_created = entry.get("created_mtime") or modified
    created = float_value(raw_created)
    page = PageInfo.model_construct(
        id=page_id,
        title=str(entry["title"]),
        parent_id=entry["parent_id"],
        is_database=bool(entry["is_database"]),
        metadata=metadata,
        last_modified=_local_timestamp_iso(modified),
        created_time=_local_timestamp_iso(created),
        size=integer_value(entry["size"]),
        folder=folder,
        path=str(entry.get("path")) if entry.get("path") else None,
        resolved_table_id=resolved_table_id,
    )
    return page_id, metadata, page


def _build_pages(
    entries: list[PageCacheEntry],
    registry: RegistryData,
    only_calendar: bool,
    enabled_tables: set[str],
) -> list[PageInfo]:
    dependencies = _deps()
    folder_to_table = dependencies.build_table_folder_index(registry)
    sorted_folders = sorted(folder_to_table, key=len, reverse=True)
    hidden_ids = dependencies.hidden_event_ids()
    pages_by_id: dict[str, PageInfo] = {}
    duplicate_ids: set[str] = set()
    for entry in entries:
        page_id = str(entry["id"])
        if page_id in hidden_ids:
            continue
        page_id, metadata, page = _page_from_entry(
            entry,
            folder_to_table,
            sorted_folders,
        )
        if only_calendar and not _calendar_relevant(
            metadata,
            page.resolved_table_id,
            enabled_tables,
        ):
            continue
        existing = pages_by_id.get(page_id)
        if existing is None or page.last_modified > existing.last_modified:
            pages_by_id[page_id] = page
        if existing is not None:
            duplicate_ids.add(page_id)
    if duplicate_ids:
        dependencies.logger.debug(
            "Deduplicated %d pages with repeated ID in the Vault",
            len(duplicate_ids),
        )
    return sorted(
        pages_by_id.values(),
        key=lambda page: page.last_modified,
        reverse=True,
    )


def _refresh_sidebar_metadata(pages: list[PageInfo]) -> None:
    dependencies = _deps()
    targets = [
        page for page in pages if not page.folder or page.folder.startswith(SIDEBAR_FOLDER_PREFIXES)
    ]
    if not targets:
        return
    try:
        refresh_table_pages_metadata(targets)
    except Exception as error:
        dependencies.logger.debug("sidebar metadata refresh skipped: %s", error)


def get_pages_snapshot(
    only_calendar: bool = False,
    background_tasks: BackgroundTasks | None = None,
) -> list[PageInfo]:
    """Build the canonical, deduplicated page snapshot for one vault."""
    dependencies = _deps()
    vault_key = dependencies.vault_cache_key()
    registry: RegistryData | None = None
    if only_calendar:
        registry = dependencies.load_registry()
        try:
            search_paths, enabled_tables = _calendar_scope(True, registry)
        except Exception as error:
            dependencies.logger.warning(
                "Could not prepare selective search paths for calendar: %s", error
            )
            search_paths, enabled_tables = (None, set())
    else:
        search_paths, enabled_tables = (None, set())
    _schedule_background_syncs(background_tasks, search_paths)
    with dependencies.index_lock:
        index_version = dependencies.index_version.get(vault_key, 0)
    cache_key = (
        f"snapshot:{vault_key}:{'cal' if only_calendar else 'all'}:v{index_version}"
    )
    cached = dependencies.cache_get(cache_key)
    if cached is not None:
        return cached
    if registry is None:
        registry = dependencies.load_registry()
    raw_entries = get_cached_page_entries(search_paths=search_paths)
    if not raw_entries:
        return []
    entries = _filter_by_search_paths(
        _without_stale_entries(raw_entries),
        search_paths,
    )
    pages = _build_pages(entries, registry, only_calendar, enabled_tables)
    _refresh_sidebar_metadata(pages)
    dependencies.cache_set(cache_key, pages)
    return pages


def cached_page_entry_count(vault_key: str) -> int:
    """Return the number of cached page entries for one vault."""
    dependencies = _deps()
    with dependencies.index_lock:
        return len(dependencies.index_entries.get(vault_key, {}))


# Mechanical-extraction names retained for idempotent recovery and old imports.
_refresh_page_index_entry = refresh_page_index_entry
_refresh_table_pages_metadata = refresh_table_pages_metadata
_get_cached_page_entries = get_cached_page_entries
_bump_page_index_version = bump_page_index_version
_get_pages_snapshot = get_pages_snapshot


__all__ = [
    "Metadata",
    "PageCacheEntry",
    "PageIndexDependencies",
    "bump_page_index_version",
    "cached_page_entry_count",
    "configure",
    "get_cached_page_entries",
    "get_available_page_entries",
    "get_pages_snapshot",
    "refresh_page_index_entry",
    "refresh_table_pages_metadata",
]
