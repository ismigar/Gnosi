"""Atomic AcademicWork import into the designated Resources table."""
from __future__ import annotations

import asyncio
import json
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any, AsyncIterator, Awaitable, Callable, Iterable, cast

from fastapi import BackgroundTasks, HTTPException

from backend.utils.metadata_io import MetadataUnavailable, is_native_vault_file, read_vault_text
from backend.domains.vault.registry.records import RecordReader, is_record
from backend.platform.files import get_files_provider
from backend.platform.files.coordinated import is_cloud_placeholder
from backend.services.context_vars import active_vault_path, get_primary_vault_path
from backend.services.literature_models import (
    canonical_work,
    deterministic_key,
    normalize_arxiv,
    normalize_doi,
    normalize_isbn13,
    normalize_pmcid,
    normalize_pmid,
    normalize_title,
)
from backend.services.reference_exchange import canonical_metadata
from backend.services.reference_metadata import bibliographic_values
from backend.services.reference_dates import date_text, issued_date
from backend.services.reference_names import author_names, to_csl_names
from backend.services.workspace_service import WorkspaceContext


if TYPE_CHECKING:
    from backend.domains.vault.citations.export_contracts import ReferenceTable
    from backend.domains.vault.pages.index_service import PageCacheEntry


_IMPORT_LOCK = threading.Lock()
_RESOURCE_CACHE_LOCK = threading.RLock()
# Maps (folder_path, id(parse_frontmatter)) -> {file_path: (mtime_ns, size, ctime_ns, key, entry)}
_RESOURCE_FILE_CACHE: dict[
    tuple[str, int], dict[str, tuple[int, int, int, str, dict[str, Any] | None]]
] = {}


def _object(value: object) -> dict[str, Any]:
    """Narrow one dynamic academic/provider object to a mapping."""
    return cast(dict[str, Any], value) if isinstance(value, dict) else {}


def suggested_resource_to_work(
    suggested: dict[str, Any], *, provider: str, provider_id: str,
) -> dict[str, Any]:
    """Convert the existing identifier-lookup suggestion into AcademicWork."""
    extras = _object(suggested.get("Zotero Extras"))
    suggested = bibliographic_values(suggested)
    authors_value = to_csl_names(author_names(suggested)) or suggested.get("Authors") or []
    authors = [part.strip() for part in str(authors_value).split(";") if part.strip()] if isinstance(authors_value, str) else authors_value
    item_type = str(suggested.get("Item Type") or "").casefold()
    if "article" in item_type or "article" in str(extras.get("itemType") or "").casefold():
        canonical_type = "journal-article"
    elif any(value in item_type for value in ("book", "llibre", "libro", "livre")):
        canonical_type = "book"
    elif any(value in item_type for value in ("thesis", "tesi", "tesis", "thèse")):
        canonical_type = "thesis"
    elif "preprint" in item_type:
        canonical_type = "preprint"
    else:
        canonical_type = "other"
    url = str(suggested.get("URL") or extras.get("url") or "")
    open_access = suggested.get("Open Access") is True
    isbn_values = [value.strip() for value in str(suggested.get("ISBN") or "").replace(",", ";").split(";") if value.strip()]
    return canonical_work(
        provider,
        provider_id,
        title=suggested.get("Title"),
        bibliography=canonical_metadata(suggested),
        authors=authors,
        dates={"issued": date_text(issued_date(suggested)), "online": "", "print": ""},
        year=suggested.get("Any"),
        abstract=suggested.get("Abstract") or extras.get("abstractNote") or "",
        type=canonical_type,
        publication={
            "container_title": suggested.get("Llibre/Revista") or "",
            "publisher": suggested.get("Editorial") or "",
            "volume": suggested.get("Volum") or "",
            "issue": suggested.get("Número") or "",
            "pages": suggested.get("Pàgines") or "",
        },
        language=suggested.get("Idioma") or "",
        identifiers={
            "doi": suggested.get("DOI"),
            "pmid": suggested.get("PMID"),
            "pmcid": suggested.get("PMCID"),
            "arxiv": suggested.get("arXiv"),
            "isbn13": isbn_values,
            "provider": {},
        },
        open_access={
            "is_oa": open_access if "Open Access" in suggested else None,
            "license": suggested.get("License") or extras.get("rights") or "",
            "best_location": {"url": url, "landing_page_url": url, "pdf_url": "", "is_oa": open_access, "license": ""} if url else None,
        },
        locations=[{"url": url, "landing_page_url": url, "pdf_url": "", "is_oa": open_access, "license": ""}] if url else [],
    )


def work_to_zotero(work: dict[str, Any]) -> dict[str, Any]:
    """Translate the canonical academic contract to the shared Zotero mapper."""
    publication = _object(work.get("publication"))
    identifiers = _object(work.get("identifiers"))
    open_access = _object(work.get("open_access"))
    locations = work.get("locations")
    first_location = locations[0] if isinstance(locations, list) and locations else {}
    location = _object(open_access.get("best_location") or first_location)
    dates = _object(work.get("dates"))
    type_map = {
        "journal-article": "journalArticle", "article": "journalArticle", "book": "book",
        "book-chapter": "bookSection", "chapter": "bookSection", "conference-paper": "conferencePaper",
        "proceedings-article": "conferencePaper", "thesis": "thesis", "dissertation": "thesis",
        "report": "report", "dataset": "dataset", "preprint": "preprint",
        "newspaper-article": "newspaperArticle",
    }
    creators = []
    for author in work.get("authors") or []:
        if not isinstance(author, dict):
            creators.append({"creatorType": "author", "name": str(author)})
            continue
        entry: dict[str, Any] = {"creatorType": "author"}
        if author.get("family"):
            entry.update({"lastName": author.get("family"), "firstName": author.get("given") or ""})
        else:
            entry["name"] = author.get("literal") or ""
        creators.append(entry)
    isbn_values = [normalize_isbn13(value) for value in identifiers.get("isbn13") or []]
    item = {
        "itemType": type_map.get(str(work.get("type") or "").lower(), "document"),
        "title": work.get("title") or "",
        "creators": creators,
        "date": dates.get("issued") or work.get("year") or "",
        "abstractNote": work.get("abstract") or "",
        "publicationTitle": publication.get("container_title") or "",
        "publisher": publication.get("publisher") or "",
        "volume": publication.get("volume") or "",
        "issue": publication.get("issue") or "",
        "pages": publication.get("pages") or "",
        "DOI": normalize_doi(identifiers.get("doi")),
        "ISBN": "; ".join(value for value in isbn_values if value),
        "url": location.get("landing_page_url") or location.get("url") or "",
        "language": work.get("language") or "",
        "rights": open_access.get("license") or "",
    }
    return {key: value for key, value in item.items() if value not in (None, "", [])}


def work_to_resources(work: dict[str, Any]) -> dict[str, Any]:
    """Use the existing central Zotero mapper and citation-key generator."""
    from backend.api.vault_routes import _inject_citation_key, _normalize_suggested_item_type
    from backend.services.zotero_to_recursos_mapper import zotero_item_to_recursos

    identifiers = _object(work.get("identifiers"))
    open_access = _object(work.get("open_access"))
    preserved = canonical_metadata(_object(work.get("bibliography")))
    suggested = {**preserved, **zotero_item_to_recursos(work_to_zotero(work))}
    # These structured values retain surname boundaries and the original Zotero type.
    for key in ("Autoría", "Item Type"):
        if preserved.get(key):
            suggested[key] = preserved[key]
    suggested.update({
        "PMID": normalize_pmid(identifiers.get("pmid")),
        "PMCID": normalize_pmcid(identifiers.get("pmcid")),
        "arXiv": normalize_arxiv(identifiers.get("arxiv")),
        "Open Access": bool(open_access.get("is_oa")),
        "Literature Sources": json.dumps(work.get("sources") or [], ensure_ascii=False, separators=(",", ":")),
        "Literature Work Key": deterministic_key(work),
    })
    normalized = _normalize_suggested_item_type(
        _inject_citation_key(
            {key: value for key, value in suggested.items() if value not in (None, "", [])}
        )
    )
    return cast(dict[str, Any], normalized)


def _resource_key(metadata: RecordReader) -> str:
    if normalize_doi(metadata.get("DOI")):
        return f"doi:{normalize_doi(metadata.get('DOI'))}"
    if normalize_pmid(metadata.get("PMID")):
        return f"pmid:{normalize_pmid(metadata.get('PMID'))}"
    if normalize_pmcid(metadata.get("PMCID")):
        return f"pmcid:{normalize_pmcid(metadata.get('PMCID'))}"
    if normalize_arxiv(metadata.get("arXiv")):
        return f"arxiv:{normalize_arxiv(metadata.get('arXiv'))}"
    for isbn in str(metadata.get("ISBN") or "").replace(",", ";").split(";"):
        normalized = normalize_isbn13(isbn)
        if normalized:
            return f"isbn13:{normalized}"
    title = normalize_title(metadata.get("Title") or metadata.get("title"))
    year = str(metadata.get("Any") or "")[:4]
    authors = str(metadata.get("Authors") or "")
    family = normalize_title(authors.split(";", 1)[0].split(",", 1)[0])
    return f"tay:{title}|{year}|{family}" if title and year.isdigit() and family else ""


def _available_resource_entries(folder: Path) -> dict[str, PageCacheEntry]:
    """Use canonical cached metadata without starting a vault-wide scan."""
    from backend.domains.vault.pages.index_service import get_available_page_entries

    root = active_vault_path.get()
    if root is None or not folder.is_relative_to(root):
        return {}
    return {
        raw: row
        for row in get_available_page_entries(root) or ()
        if isinstance(raw := row.get("path"), str) and Path(raw).parent == folder
        and not (row.get("_cloud_pending") or row.get("_navigation_pending") or row.get("_parse_failed"))
    }


def _existing_resources(table_id: str, *, best_effort: bool = False) -> dict[str, dict[str, Any]]:
    from backend.api.vault_routes import _resolve_table_folder_from_metadata, parse_frontmatter

    folder = _resolve_table_folder_from_metadata({"database_table_id": table_id})
    existing: dict[str, dict[str, Any]] = {}
    if not folder or not folder.exists():
        return existing
    cache_bucket_key = (str(folder), id(parse_frontmatter))
    with _RESOURCE_CACHE_LOCK:
        previous_bucket = dict(_RESOURCE_FILE_CACHE.get(cache_bucket_key) or {})

    next_bucket: dict[str, tuple[int, int, int, str, dict[str, Any] | None]] = {}
    indexed: dict[str, PageCacheEntry] | None = None
    provider = get_files_provider() if best_effort else None
    legacy_provider = (provider if provider and provider.name != "local"
                       and getattr(provider, "warmup_mode", None) != "coordinated" else None)
    for path in folder.glob("*.md"):
        path_key = str(path)
        try:
            info = path.stat()
        except OSError:
            continue
        stamp = (info.st_mtime_ns, info.st_size, info.st_ctime_ns)
        cached = previous_bucket.get(path_key)
        if cached is not None and cached[:3] == stamp:
            next_bucket[path_key] = cached
            key, entry = cached[3], cached[4]
            if key and entry is not None:
                existing[key] = entry
            continue
        # Browsing only needs a best-effort annotation, not an import-time
        # deduplication decision. A cold File Provider scan would otherwise
        # serialize a coordinated snapshot per unrelated Resources document.
        if best_effort and (
            is_cloud_placeholder(path, info) or is_native_vault_file(path, info, provider=provider)
            or (legacy_provider is not None and legacy_provider.is_online_only(path, info))
        ):
            if indexed is None:
                indexed = _available_resource_entries(folder)
            row = indexed.get(path_key)
            if row and row.get("mtime_ns") == info.st_mtime_ns and row.get("size") == info.st_size:
                indexed_metadata = row.get("metadata")
                if is_record(indexed_metadata) and indexed_metadata.get("id"):
                    key = str(indexed_metadata.get("Literature Work Key") or _resource_key(indexed_metadata))
                    if key:
                        existing[key] = {
                            "id": indexed_metadata.get("id"),
                            "title": indexed_metadata.get("title") or indexed_metadata.get("Title"),
                            "metadata": indexed_metadata,
                        }
            # Never put index-derived values in the cache used by strict import.
            continue
        try:
            metadata, _ = parse_frontmatter(read_vault_text(path, encoding="utf-8"), path)
        except MetadataUnavailable:
            if best_effort:
                continue
            raise
        except Exception:  # noqa: BLE001
            continue
        key = str(metadata.get("Literature Work Key") or _resource_key(metadata))
        entry = (
            {
                "id": metadata.get("id"),
                "title": metadata.get("title") or metadata.get("Title"),
                "metadata": metadata,
            }
            if key
            else None
        )
        next_bucket[path_key] = (*stamp, key, entry)
        if key and entry is not None:
            existing[key] = entry

    with _RESOURCE_CACHE_LOCK:
        _RESOURCE_FILE_CACHE[cache_bucket_key] = next_bucket
    return existing


@asynccontextmanager
async def _serialized_import() -> AsyncIterator[None]:
    # A threading.RLock is reentrant for all coroutines on the ASGI thread.
    # Do not let a second request scan for duplicates while the first saves.
    while not _IMPORT_LOCK.acquire(blocking=False):
        await asyncio.sleep(0.025)
    try:
        yield
    finally:
        _IMPORT_LOCK.release()


async def import_works(
    works: Iterable[dict[str, Any]], background_tasks: BackgroundTasks,
    context: WorkspaceContext, *, notebook_id: str = "", notebook_title: str = "",
) -> dict[str, Any]:
    """Deduplicate and import selected works inside one per-process atomic lock."""
    from backend.api.vault_routes import _REFERENCES_IO_DEPENDENCIES, create_page, ensure_reference_table_schema, get_reference_table_id
    from backend.domains.vault.citations.import_templates import ImportTemplates
    from backend.domains.vault.schemas.pages import PageSaveRequest
    from backend.services.notebook_service import add_resources, create_notebook

    # Narrow the legacy facade ports while preserving their substitution seams.
    ensure_schema = cast(Callable[[str], object], ensure_reference_table_schema)
    save_page = cast(
        Callable[[PageSaveRequest, BackgroundTasks, WorkspaceContext], Awaitable[dict[str, Any]]],
        create_page,
    )

    selected = [work for work in works if isinstance(work, dict)][:500]
    if not selected:
        raise HTTPException(status_code=400, detail="Select at least one academic work.")
    primary = get_primary_vault_path() or Path(context.vault_path)
    token = active_vault_path.set(primary)
    try:
        table_id = str(await asyncio.to_thread(get_reference_table_id) or "")
        if not table_id:
            raise HTTPException(status_code=409, detail="Configure a Resources table before importing literature.")
        if notebook_id:
            from backend.domains.notebooks.repository import authorize

            target_notebook = authorize(notebook_id, context, action="manage")
            if str(target_notebook["source_table_id"]) != table_id:
                raise HTTPException(409, "This notebook belongs to a previous Resources table.")
        imported: list[dict[str, Any]] = []
        existing_rows: list[dict[str, Any]] = []
        resource_ids: list[str] = []
        async with _serialized_import():
            # Native File Provider snapshots must be awaited off the ASGI loop.
            # Keep strict deduplication: unavailable metadata is not evidence of absence.
            existing = await asyncio.to_thread(_existing_resources, table_id)
            await asyncio.to_thread(ensure_schema, table_id)
            deps = _REFERENCES_IO_DEPENDENCIES
            registry = await asyncio.to_thread(deps.load_registry)
            fallback: ReferenceTable = {"id": table_id}
            table = next((t for t in registry.get("tables", []) if t.get("id") == table_id), fallback)
            templates = ImportTemplates(table, deps, deps.item_type_catalog_names(table, registry))
            for work in selected:
                key = deterministic_key(work)
                if key and key in existing:
                    row = {"work_id": work.get("id"), "resource_id": existing[key]["id"], "title": existing[key]["title"], "created": False}
                    existing_rows.append(row)
                    if row["resource_id"]:
                        resource_ids.append(str(row["resource_id"]))
                    continue
                metadata = work_to_resources(work)
                page = PageSaveRequest(title=str(work.get("title") or "Untitled academic work")[:500],
                                       content=str(work.get("abstract") or ""),
                                       metadata={**metadata, "database_table_id": table_id, "table_id": table_id})
                created = await save_page(await asyncio.to_thread(templates.apply, page), background_tasks, context)
                row = {"work_id": work.get("id"), "resource_id": created.get("id"), "title": created.get("title") or work.get("title"), "created": True}
                imported.append(row)
                if key:
                    existing[key] = {"id": created.get("id"), "title": row["title"], "metadata": created.get("metadata") or metadata}
                if created.get("id"):
                    resource_ids.append(str(created["id"]))
        notebook = None
        unique_ids = list(dict.fromkeys(resource_ids))
        if unique_ids and notebook_id:
            notebook = add_resources(notebook_id, context, unique_ids)
        elif unique_ids and notebook_title.strip():
            notebook = create_notebook(context, title=notebook_title.strip()[:160], visibility="private", conversation_mode="private_member", resource_ids=unique_ids)
        return {"imported": imported, "existing": existing_rows, "resource_ids": unique_ids, "notebook": notebook, "imported_count": len(imported), "existing_count": len(existing_rows)}
    finally:
        active_vault_path.reset(token)


def mark_resource_membership(works: Iterable[dict[str, Any]], context: WorkspaceContext) -> list[dict[str, Any]]:
    """Annotate search results using the same deterministic Resources keys."""
    items = list(works)
    if not items:
        return []
    from backend.api.vault_routes import get_reference_table_id

    primary = get_primary_vault_path() or Path(context.vault_path)
    token = active_vault_path.set(primary)
    try:
        try:
            table_id = str(get_reference_table_id() or "")
            existing = _existing_resources(table_id, best_effort=True) if table_id else {}
        except MetadataUnavailable:
            existing = {}
        result = []
        for work in items:
            copy = dict(work)
            match = existing.get(deterministic_key(copy))
            copy["in_resources"] = bool(match)
            copy["resource_id"] = match.get("id") if match else None
            result.append(copy)
        return result
    finally:
        active_vault_path.reset(token)
