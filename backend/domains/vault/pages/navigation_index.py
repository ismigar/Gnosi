"""Pure selection of canonical pages and knowledge rows from a Vault snapshot."""

from pathlib import Path

from backend.domains.vault.pages.index_entries import PageCacheEntry, newer_index_entry
from backend.domains.vault.registry.records import is_record
from backend.services.library_paths import is_library_path


RESOURCE_ROOTS = frozenset({
    "Assets", "Calendar", "Contacts", "Drawings", "Images", "Library", "Mail",
    "Newsletters", "Plantilles", "Templates", "Tools", "data", "system",
})


def _knowledge_row(relative: Path, entry: PageCacheEntry, include_boards: bool) -> bool:
    """Project notes from the shared resource cache using the actual Vault path."""
    root = relative.parts[0] if len(relative.parts) > 1 else ""
    if root in RESOURCE_ROOTS:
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


def reverse_id_map(entries: dict[str, PageCacheEntry]) -> dict[object, str]:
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


def project_navigation(
    vault: Path, entries: dict[str, PageCacheEntry], *, complete: bool, include_boards: bool,
) -> tuple[dict[str, PageCacheEntry], bool]:
    """Filter the snapshot before resolving duplicates and pending rows."""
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
    for page_id, selected_path in reverse_id_map(scoped).items():
        entry = scoped[selected_path]
        if entry.get("_cloud_pending") or entry.get("_parse_failed") or entry.get("_navigation_pending"):
            complete = False
        else:
            known[str(page_id)] = entry
    return known, complete
