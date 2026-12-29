"""Resolve a store edition to one reference, serialized with Apple Books imports."""
from __future__ import annotations

import asyncio
import logging
import re
import unicodedata
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from contextvars import copy_context
from hashlib import sha256
from pathlib import Path
from threading import Event, Lock
from types import SimpleNamespace
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.domains.vault.citations import bookshop_proofs as proofs
from backend.domains.vault.citations.authors import normalize_authors_field
from backend.domains.vault.citations.book_files import book_authors
from backend.domains.vault.citations.import_templates import ImportTemplates
from backend.domains.vault.citations.io_api import ReferencesIoDependencies, _create_imported_page, _read_reference, _read_reference_path
from backend.domains.vault.citations.keys import generate_citation_key
from backend.domains.vault.pages.index_entries import is_metadata_stub
from backend.domains.vault.schemas.pages import PageSaveRequest
from backend.platform.files import snapshots
from backend.platform.files.availability import MetadataUnavailable
from backend.services.reference_field_names import with_reference_field_names
from backend.services.workspace_service import WorkspaceContext, require_role
from backend.utils.metadata_io import NativeStampBatch, is_native_vault_file


class Edition(BaseModel):
    title: str = Field(min_length=1, max_length=400)
    author: str = Field(max_length=400)
    year: str = Field(max_length=4)
    isbn: str = Field(pattern=r"^([0-9]{9}[0-9X]|[0-9]{13})?$")
    vendor: str = Field(min_length=1, max_length=80, pattern=r"^[^\x00-\x1f\x7f]+$")
    format: Literal["EPUB", "PDF", "Kindle", "ebook", "paper", "unknown"]
    code: str = Field(pattern=r"^[a-zA-Z0-9_-]{0,80}$")


class Acquisition(BaseModel):
    table_id: str = Field(min_length=1)
    edition: Edition


class ShelfBook(BaseModel):
    id: str
    title: str
    author: str
    isbn: str
    apple: str
    editions: list[Edition]


class Shelf(BaseModel):
    table_id: str
    books: list[ShelfBook]


def norm(value: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", value.casefold()) if c.isalnum())


def author_key(value: str) -> list[str]:
    return sorted(filter(None, (norm(w) for w in re.split(r"[\s,;]+", value))))


def isbn_key(value: str) -> str:
    if re.fullmatch(r"[0-9]{9}[0-9X]", value):
        prefix = "978" + value[:9]
        return prefix + str(-sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(prefix)) % 10)
    return value


def _match(edition: Edition, entry: ShelfBook) -> Literal["exact", "similar"] | None:
    entries = [(entry.title, entry.author, entry.isbn), *((e.title, e.author, e.isbn) for e in entry.editions)]
    if (edition.code and ((edition.vendor == "Apple Books" and edition.code == entry.apple)
            or any(e.vendor == edition.vendor and e.code == edition.code for e in entry.editions))
            or edition.isbn and any(isbn_key(edition.isbn) == isbn_key(isbn) for _, _, isbn in entries)):
        return "exact"
    if any(norm(edition.title) == norm(title) and (not author or not edition.author
           or author_key(author) == author_key(edition.author)) for title, author, _ in entries):
        return "similar"
    return None


def identify(edition: Edition, books: list[ShelfBook]) -> ShelfBook | None:
    exact, similar = [], []
    for entry in books:
        match = _match(edition, entry)
        if match == "exact":
            exact.append(entry)
        elif match == "similar":
            similar.append(entry)
    matched = exact or similar
    if len(matched) > 1 or (not exact and similar and not (edition.author and similar[0].author)):
        raise HTTPException(409, "Ambiguous work")
    return matched[0] if matched else None


def shelf(deps: ReferencesIoDependencies, table_id: str, fresh: bool = False, *,
          edition: Edition | None = None, stop: Event | None = None, validated: set[bytes] | None = None) -> Shelf:
    root = deps.active_vault_path()
    table = next((t for t in deps.load_registry().get("tables", []) if t.get("id") == table_id), None)
    if not table or not root:
        raise HTTPException(409, "Resources table unavailable")
    result = Shelf(table_id=table_id, books=[])
    preparing = stop is not None
    if preparing:
        from backend.domains.vault.pages.index_service import get_available_page_entries

        pages: list[object] = []
        for entry in get_available_page_entries(Path(root)) or []:
            meta = entry.get("metadata")
            if isinstance(meta, dict) and table_id in (meta.get("table_id"), meta.get("database_table_id")):
                pages.append(SimpleNamespace(id=entry.get("id"), path=entry.get("path"),
                                             title=entry.get("title"), metadata=meta))
    else:
        pages = [page for page in deps.page_snapshot() if getattr(page, "resolved_table_id", None) == table_id]
    vault = Path(root)

    index: proofs.IdentityIndex | None = None
    schema = sha256(repr((table_id, table.get("properties"))).encode()).digest()

    def project(page: object, raw: dict[str, object]) -> ShelfBook | None:
        page_id = str(getattr(page, "id", ""))
        if raw.get("is_template"):
            return None
        data = with_reference_field_names({**raw, **{p["name"]: raw[p["id"]] for p in table.get("properties", [])
                                          if p.get("id") and p.get("id") in raw and p.get("name")}})
        editions = []
        values = data.get("bookshop_editions")
        for value in values if isinstance(values, list) else []:
            try:
                editions.append(Edition.model_validate(value))
            except ValueError:
                continue
        return ShelfBook(
            id=page_id, title=str(data.get("Title") or getattr(page, "title", "") or data.get("title") or ""),
            author=normalize_authors_field(data.get("Authors") or data.get("Autoria") or data.get("Autoría")),
            isbn=re.sub(r"[\s-]", "", str(data.get("ISBN") or "")).upper(),
            apple=str(data.get("apple_books_asset") or ""), editions=editions)

    def read(page: object, pool: ThreadPoolExecutor | None = None,
             batch: NativeStampBatch | None = None) -> ShelfBook | Future[ShelfBook | None] | None:
        nonlocal index
        raw = getattr(page, "metadata", None) or {}
        page_id = str(getattr(page, "id", ""))
        indexed = getattr(page, "path", None)
        if not fresh:
            if is_metadata_stub(raw):
                from backend.utils.metadata_io import local_reads_only

                token = local_reads_only.set(True)
                try:
                    raw = _read_reference(page_id, indexed, vault, deps) or raw
                except MetadataUnavailable as error:
                    if error.reason != "pending":
                        raise
                finally:
                    local_reads_only.reset(token)
            return project(page, raw)
        if preparing and (not indexed or Path(indexed).suffix.lower() != ".md"):
            return None
        path = indexed if preparing else deps.find_page(page_id)
        if not path:
            return project(page, raw if preparing else _read_reference(page_id, indexed, vault, deps) or raw)
        path = Path(path)
        public = project(page, raw)
        identity = repr((getattr(page, "title", None), public.model_dump_json() if public else None))
        evidence = proofs.content_evidence(vault, path, page_id, schema, identity, batch) if batch else None
        if evidence and index is None:
            index = proofs.IdentityIndex(vault)
        candidate = edition is not None and (not public or is_metadata_stub(raw) or _match(edition, public) is not None)
        if evidence and index and not candidate:
            if evidence.exact in index.known:
                for stable in evidence.exclusions.values():
                    if stable not in index.known:
                        index.add(stable)
                return public
            if edition is not None and raw.get("id") == page_id and evidence.excludes(index.known):
                if not batch or evidence != proofs.content_evidence(vault, path, page_id, schema, identity, batch):
                    raise HTTPException(409, "Reference moved during duplicate check")
                stable = evidence.exclusions[evidence.evicted]
                if stable not in index.known:
                    index.add(stable)
                return public
        # A previous stat-only comparison cannot validate a new generation
        # (or compensate for an unavailable native content identifier).
        native = evidence is not None or is_native_vault_file(path)
        before = None if native and not preparing else proofs.fingerprint(vault, path, page_id, schema, identity)
        if preparing and before is None:
            return public
        if not candidate and not native and before and proofs.verified(before):
            if validated is not None:
                validated.add(before)
            return public

        def resolve() -> ShelfBook | None:
            # A cloud read may have queued behind slower downloads. Never
            # consult an old location if the live resolver has since moved it.
            if pool is not None and deps.find_page(page_id) != path:
                raise HTTPException(409, "Reference moved during duplicate check")
            current = _read_reference_path(path, vault, deps)
            book = project(page, current or raw)
            consistent = bool(current and current.get("id") == page_id and book == public)
            if consistent and evidence and index:
                with NativeStampBatch(vault) as check:
                    after = proofs.content_evidence(vault, path, page_id, schema, identity, check)
                    if after and check.current():
                        if evidence.exact == after.exact:
                            index.add(evidence.exact)
                        for mask, stable in evidence.exclusions.items():
                            if stable == after.exclusions.get(mask) and (
                                    evidence.exact == after.exact or evidence.evicted == mask):
                                index.add(stable)
            if (not native and before and consistent
                    and before == proofs.fingerprint(vault, path, page_id, schema, identity)):
                proofs.remember(before)
                if validated is not None:
                    validated.add(before)
            return book

        if pool is not None:
            return pool.submit(copy_context().run, resolve)
        return resolve()

    if stop is not None:
        with snapshots.reads.metadata_batch(), NativeStampBatch(vault) as batch:
            for page in pages:
                if stop.is_set():
                    break
                try:
                    read(page, batch=batch)
                except (OSError, ValueError, MetadataUnavailable):
                    continue
            if index and batch.current() and not stop.is_set():
                index.commit()
        return result
    # Revision checks are cheap. Dispatch only actual coordinated reads,
    # retaining the two native slots, request context and original order.
    pending: list[ShelfBook | Future[ShelfBook | None] | None] = []
    if fresh:
        with snapshots.reads.metadata_batch(), NativeStampBatch(vault) as batch, ThreadPoolExecutor(max_workers=2) as pool:
            try:
                for page in pages:
                    pending.append(read(page, pool, batch))
                books = [item.result() if isinstance(item, Future) else item for item in pending]
                if not batch.current():
                    raise HTTPException(409, "Reference directory moved during duplicate check")
                if index:
                    index.commit()
            finally:
                for item in pending:
                    if isinstance(item, Future):
                        item.cancel()
    else:
        books = [book for page in pages if isinstance(book := read(page), ShelfBook)]
    result.books = [book for book in books if book is not None]
    return result


def prepare_identities(vault: Path, stop: Event) -> None:
    """Only check allocated references of the configured vault, off the startup path."""
    from backend.api import vault_routes
    from backend.domains.vault.pages.runtime import get_page_index_cache_path
    from backend.services import reference_table_config as config
    from backend.services.context_vars import active_vault_path
    from backend.utils.metadata_io import local_reads_only

    scope = active_vault_path.set(vault)
    local = local_reads_only.set(True)
    try:
        table = (config.load_json(config.CONFIG_PATH, {}) or {}).get("target_table")
        if isinstance(table, str) and table and not stop.is_set():
            index = get_page_index_cache_path(str(vault))
            cache = index.with_suffix(".book-identities-v1.txt")
            previous = proofs.load(cache)
            validated: set[bytes] = set()
            shelf(vault_routes._REFERENCES_IO_DEPENDENCIES, table, fresh=True, stop=stop, validated=validated)
            if not stop.is_set() and previous != validated:
                proofs.save(cache, validated)
    except Exception:
        logging.getLogger(__name__).warning("Book identity validation deferred", exc_info=True)
    finally:
        local_reads_only.reset(local)
        active_vault_path.reset(scope)


_preparing: set[Path] = set()
_preparation_lock = Lock()


def _prepare_acquisition(deps: ReferencesIoDependencies, table: str, vault: Path) -> None:
    """Overlap cold index reads with form entry. Never reserve a key or select a match here."""
    from backend.utils.metadata_io import local_reads_only

    active = deps.active_vault_path()
    if not active or Path(active) != vault:
        return
    with _preparation_lock:
        if vault in _preparing:
            return
        _preparing.add(vault)
    try:
        # Merely opening the shelf must not hydrate unrelated references.
        # Only the acquisition knows which edition is being checked.
        token = local_reads_only.set(True)
        try:
            shelf(deps, table, fresh=True, stop=Event())
        finally:
            local_reads_only.reset(token)
    except Exception:
        logging.getLogger(__name__).debug("Bookshop preparation deferred", exc_info=True)
    finally:
        with _preparation_lock:
            _preparing.discard(vault)


def register(router: APIRouter, deps: ReferencesIoDependencies, reference_table: Callable[[], str | None],
             lock: asyncio.Lock) -> None:
    @router.get("/bookshop/shelf")
    def list_books(tasks: BackgroundTasks, context: WorkspaceContext = Depends(require_role("viewer"))) -> Shelf:
        result = shelf(deps, reference_table() or "")
        if context.role.lower() in {"editor", "admin", "owner"}:
            tasks.add_task(_prepare_acquisition, deps, result.table_id, context.vault_path)
        return result

    @router.post("/bookshop/acquisitions")
    async def acquire(payload: Acquisition, tasks: BackgroundTasks,
                      context: WorkspaceContext = Depends(require_role("editor"))) -> ShelfBook:
        edition = payload.edition
        if not norm(edition.title):
            raise HTTPException(422, "Missing title")
        async with lock:
            table_id = payload.table_id
            if await asyncio.to_thread(reference_table) != table_id:
                raise HTTPException(409, "Resources table changed")
            existing = identify(edition, (await asyncio.to_thread(shelf, deps, table_id, True, edition=edition)).books)
            if existing:
                return existing
            keys = await asyncio.to_thread(deps.resolve_existing_keys())
            key = generate_citation_key(edition.author, edition.year, edition.title, keys)
            registry = await asyncio.to_thread(deps.load_registry)
            table = next((t for t in registry.get("tables", []) if t.get("id") == table_id), None)
            if not table or await asyncio.to_thread(reference_table) != table_id:
                raise HTTPException(409, "Resources table changed")
            templates = ImportTemplates(table, deps, deps.item_type_catalog_names(table, registry))
            data = {"Title": edition.title, "Authors": edition.author, "Autoria": book_authors(edition.author), "ISBN": edition.isbn, "Any": edition.year,
                    "Item Type": "book", "Citation Key": key, "table_id": table_id, "database_table_id": table_id,
                    "bookshop_editions": [edition.model_dump()]}
            with snapshots.reads.metadata_batch():
                page = PageSaveRequest(title=edition.title, content="", metadata=data)
                saved = await _create_imported_page(deps.resolve_create_page(), await asyncio.to_thread(templates.apply, page), tasks, context)
            if not saved.get("id"):
                raise HTTPException(409, "Resource not saved")
            deps.resolve_invalidate_index()()
            root = deps.active_vault_path()
            if root:
                from backend.domains.vault.pages.runtime import _save_page_index_to_disk

                await asyncio.to_thread(_save_page_index_to_disk, str(root))
            return ShelfBook(id=str(saved["id"]), title=edition.title, author=edition.author, isbn=edition.isbn,
                             apple="", editions=[edition])
