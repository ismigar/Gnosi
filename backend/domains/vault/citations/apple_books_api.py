"""Desktop-only Apple Books selection and import into a reference table."""
from __future__ import annotations

import asyncio
import hashlib
import os
import re
import secrets
import stat
import sys
import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.params import Depends as Dependency
from pydantic import BaseModel, Field

from backend.domains.vault.citations import apple_books as library
from backend.domains.vault.citations import apple_reading as reading
from backend.domains.vault.citations.authors import normalize_authors_field
from backend.domains.vault.citations.book_files import book_authors, book_stem, store_book
from backend.domains.vault.citations.export_contracts import Metadata, ReferenceTable
from backend.domains.vault.citations.import_templates import ImportTemplates
from backend.domains.vault.citations.io_api import ReferencesIoDependencies, _create_imported_page, _read_reference
from backend.domains.vault.citations.keys import generate_citation_key
from backend.domains.vault.citations.normalizers.identifiers import normalize_isbn
from backend.domains.vault.files import api as files_api
from backend.domains.vault.files.property_service import file_response_payload, normalize_storage_folder, resolve_storage_dir
from backend.domains.vault.schemas.pages import PagePatchRequest, PageSaveRequest
from backend.services.reference_field_names import reference_field_name, with_reference_field_names
from backend.services.workspace_service import WorkspaceContext, get_workspace_context


class BooksSelection(BaseModel):
    table_id: str = Field(min_length=1)
    selected: list[str] = Field(default_factory=list, max_length=500)
    mode: Literal["auto", "reference", "copy"] = "auto"
    download: bool = False
    covers: bool = True
    catalog: bool | None = None
    inventory: Literal["purchases", "files"] | None = None


class BookResult(BaseModel):
    source: str
    title: str
    author: str
    kind: str
    status: str
    duplicate: bool
    watch_id: str | None = None
    outcome: Literal["preview", "duplicate", "reference", "copied", "failed", "changed"] = "preview"


def _norm(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value or "").casefold())
    return "".join(c for c in text if c.isalnum())


def _isbn(value: object) -> str:
    number = normalize_isbn(str(value or "").upper()) or ""
    if len(number) == 10:
        prefix = "978" + number[:9]
        return prefix + str(-sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(prefix)) % 10)
    return number


def _authors(value: object) -> str:
    text = normalize_authors_field(value)
    return " ".join(sorted(word for token in re.split(r"[\s,;]+", text) if (word := _norm(token))))


class Matches:
    def __init__(self) -> None:
        self.sources: set[str] = set()
        self.digests: set[str] = set()
        self.isbns: set[str] = set()
        self.titles: dict[str, set[tuple[str, str]]] = {}

        self.store_pages: dict[str, set[str]] = {}
        self.bound: set[str] = set()

    def add(self, data: Metadata, page_id: str = "") -> None:
        # Existing resources may have secondary ISBNs and an exact store identity.
        editions = data.get("bookshop_editions")
        if isinstance(editions, list):
            for entry in editions:
                if not isinstance(entry, dict):
                    continue
                self.add({"ISBN": entry.get("isbn"), "Title": entry.get("title"), "Authors": entry.get("author")})
                if entry.get("vendor") == "Apple Books" and entry.get("code"):
                    self.store_pages.setdefault(str(entry["code"]), set()).add(page_id)
        if data.get("apple_books_source") or data.get("apple_books_asset") or data.get("apple_books_reading"):
            self.bound.add(page_id)
        if data.get("apple_books_digest"):
            self.digests.add(str(data["apple_books_digest"]))
        if data.get("apple_books_source"):
            self.sources.add(str(data["apple_books_source"]))
        if isbn := _isbn(data.get("ISBN")):
            self.isbns.add(isbn)
        title = _norm(data.get("Title") or data.get("title"))
        if title:
            author = _authors(data.get("Authors") or data.get("Autoría") or data.get("Autoria"))
            self.titles.setdefault(title, set()).add((isbn, author))

    def link_target(self, store: str) -> str:
        pages = self.store_pages.get(store, set())
        if len(pages) == 1 and not pages.intersection(self.bound):
            return next(iter(pages))
        return ""

    def has(self, book: library.Book) -> bool:
        isbn = _isbn(book.isbn)
        if book.digest in self.digests or book.name in self.sources or isbn in self.isbns:
            return True
        author = _authors(book.author)
        return any(not (isbn and previous) and (not author or not writer or author == writer)
                   for previous, writer in self.titles.get(_norm(book.title), set()))


def _existing(deps: ReferencesIoDependencies, table_id: str, root: Path) -> Matches:
    matches = Matches()
    for page in deps.page_snapshot():
        if getattr(page, "resolved_table_id", None) != table_id:
            continue
        data = _read_reference(str(getattr(page, "id", "")), getattr(page, "path", None), root, deps)
        if data is None:
            data = getattr(page, "metadata", None) or {}
        if data.get("is_template"):
            continue
        matches.add({"title": getattr(page, "title", ""), **with_reference_field_names(data)}, str(getattr(page, "id", "")))
    return matches


def _store(directory: Path, stem: str, suffix: str, payload: bytes, identity: str) -> Path:
    """Claim an immutable import path. A retry may reuse only verified identical bytes."""
    directory.mkdir(parents=True, exist_ok=True)
    label = Path(stem).name.encode("utf-8")[:160].decode("utf-8", "ignore")
    digest = hashlib.sha256(payload).hexdigest()
    token = hashlib.sha256((identity + digest).encode()).hexdigest()[:24]
    target = directory / f"{label}-{token}{suffix}"
    try:
        stream = target.open("xb")
    except FileExistsError:
        info = target.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size != len(payload):
            raise
        with os.fdopen(os.open(target, os.O_RDONLY | os.O_NOFOLLOW), "rb") as saved:
            if hashlib.file_digest(saved, "sha256").hexdigest() != digest:
                raise
    else:
        with stream:
            stream.write(payload)
    return target


def _attach(book: library.Book, table: ReferenceTable, data: Metadata) -> None:
    props = [p for p in table.get("properties", []) if p.get("type") == "files"]
    props.sort(key=lambda p: reference_field_name(p.get("name", "")) != "Arxiu/s")
    if not props or not book.content:
        raise ValueError("Missing attachment target")
    field = props[0]
    config = {**field.get("config", {}), **field}
    storage = normalize_storage_folder(str(config.get("storage_folder") or "assets"))
    if storage not in {"library", "assets"} or config.get("file_mode") == "link":
        raise ValueError("Unsupported attachment target")
    pattern = str(config.get("name_pattern") or "")
    files = files_api._deps().property_files
    target, database = files.resolve_table(table["id"], files.load_registry())
    folder, kind = resolve_storage_dir(storage, target, database, field["name"], "", files)
    stem = book_stem(pattern, data, book.title or Path(book.name).stem)
    destination = store_book(folder, stem, "." + book.kind, book.content)
    uploaded = file_response_payload(destination, kind, files)
    data[field["name"]] = uploaded.get("url") or uploaded["path"]
    data["apple_books_library"] = data[field["name"]]
    data["apple_books_library_sha256"] = hashlib.sha256(book.content).hexdigest()


async def _save(book: library.Book, table: ReferenceTable, templates: ImportTemplates, keys: set[str],
                deps: ReferencesIoDependencies, tasks: BackgroundTasks, context: WorkspaceContext) -> Metadata:
    key = generate_citation_key(book.author, book.year, book.title, keys)
    data: Metadata = {
        "Title": book.title, "Item Type": book.item_type, "Citation Key": key,
        "table_id": table["id"], "database_table_id": table["id"],
        "apple_books_source": book.name, "Catàleg": "Apple Books",
        "Localització a l’arxiu": book.name,
    }
    for field, value in (("Authors", book.author), ("ISBN", book.isbn), ("Editorial", book.publisher),
                         ("Idioma", book.language), ("Any", book.year), ("apple_books_identifier", book.identifier)):
        if value:
            data[field] = value
    if book.author:
        data["Autoria"] = book_authors(book.author)
    if book.status == "catalog":
        data["apple_books_asset"] = book.identifier
    if book.digest:
        data["apple_books_digest"] = book.digest
    if book.content:
        await asyncio.to_thread(_attach, book, table, data)
    if book.cover:
        files = files_api._deps().property_files
        cover = await asyncio.to_thread(_store, files.get_path("ASSETS") / "Covers", "book", ".jpg",
                                        book.cover, table["id"] + book.name)
        data["cover"] = cover.relative_to(files.get_path("VAULT")).as_posix()
    page = PageSaveRequest(title=book.title, content="", metadata=data)
    result = await _create_imported_page(deps.resolve_create_page(), await asyncio.to_thread(templates.apply, page), tasks, context)
    if not result.get("id"):
        raise ValueError("Page creation failed")
    keys.add(key)
    return data


async def _link_purchase(page_id: str, table_id: str, asset: reading.Asset,
                         tasks: BackgroundTasks, context: WorkspaceContext) -> None:
    from backend.domains.vault.api.pages_queries import get_page
    from backend.domains.vault.pages.preview_routes import patch_page

    page = await get_page(page_id)
    data, etag = page.get("metadata"), page.get("etag")
    if (page.get("id") != page_id or page.get("resolved_table_id") != table_id
            or not isinstance(data, dict) or data.get("is_template") or not isinstance(etag, str) or not etag):
        raise ValueError("Resource changed")
    current = Matches()
    current.add(data, page_id)
    if current.link_target(asset.store) != page_id:
        raise ValueError("Purchase no longer matches")
    await patch_page(page_id, PagePatchRequest(expected_etag=etag, metadata={
        "apple_books_source": f"Apple Books · {asset.key}", "apple_books_asset": asset.key,
        "apple_books_store": asset.store,
    }), tasks, context)


async def _inventory(selection: BooksSelection) -> tuple[dict[str, Path], dict[str, reading.Asset]]:
    # Manual previews hide overlapping files. Store-only snapshots and explicit
    # store references must remain independent of download state.
    store_only = selection.inventory == "purchases" or (
        selection.catalog and selection.mode == "reference" and selection.selected
        and all(token.startswith("store-") for token in selection.selected)
    )
    try:
        paths = {} if store_only else await asyncio.to_thread(library.inventory)
    except (OSError, ValueError) as error:
        if not selection.catalog and selection.inventory != "purchases":
            raise HTTPException(409, "Apple Books library unavailable") from error
        paths = {}
    try:
        extra = await asyncio.to_thread(reading.store_books, paths) if selection.catalog or selection.inventory == "purchases" else {}
    except reading.ReadingUnavailable as error:
        raise HTTPException(409, "Apple Books catalog unavailable") from error
    return paths, extra


async def run(selection: BooksSelection, deps: ReferencesIoDependencies,
              tasks: BackgroundTasks, context: WorkspaceContext) -> list[BookResult]:
    root = deps.active_vault_path()
    registry = await asyncio.to_thread(deps.load_registry)
    table = next((t for t in registry.get("tables", []) if t.get("id") == selection.table_id), None)
    if not root or not table:
        raise HTTPException(404, "Reference table not found")
    if selection.inventory and selection.selected:
        raise HTTPException(422, "Inventory cannot import books")
    paths, extra = await _inventory(selection)
    # Poll names only. Downloads and metadata edits change the import token, not the baseline.
    if selection.inventory == "files":
        return [BookResult(source=source, title="", author="", kind=path.suffix.lower()[1:],
                           watch_id=hashlib.sha256(unicodedata.normalize("NFC", path.name).encode()).hexdigest(),
                           status="file", duplicate=False) for source, path in paths.items()]
    if selection.inventory == "purchases":
        return [BookResult(source=source, title="", author="", kind="", watch_id=source,
                           status="catalog", duplicate=False) for source in extra]
    matches = await asyncio.to_thread(_existing, deps, selection.table_id, Path(root))
    keys = await asyncio.to_thread(deps.resolve_existing_keys()) if selection.selected else set()
    templates = ImportTemplates(table, deps, deps.item_type_catalog_names(table, registry))
    results: list[BookResult] = []
    for source in dict.fromkeys(selection.selected or [*paths, *extra]):
        if source not in paths and source not in extra:
            results.append(BookResult(source=source, title="", author="", kind="", status="unavailable",
                                      duplicate=False, outcome="changed"))
            continue
        importing = bool(selection.selected)
        copy = importing and selection.mode != "reference"
        if source in extra:
            asset = extra[source]
            book = library.Book(source, f"Apple Books · {asset.key}", asset.title, "catalog",
                                author=asset.author, identifier=asset.key)
        else:
            book = await asyncio.to_thread(library.inspect_book, source, paths[source], copy=copy,
                                           cover=importing and selection.covers, download=copy and selection.download)
        store = extra[source].store if source in extra else ""
        target = matches.link_target(store) if book.name not in matches.sources else ""
        duplicate = not target and (matches.has(book) or store in matches.store_pages)
        result = BookResult(source=source, title=book.title, author=book.author, kind=book.kind,
                            status=book.status, duplicate=duplicate)
        results.append(result)
        if not importing:
            continue
        if result.duplicate:
            result.outcome = "duplicate"
        elif not book.content and (selection.mode == "copy" or (copy and book.status == "unavailable")):
            result.outcome = "failed"
        else:
            try:
                if target:
                    await _link_purchase(target, selection.table_id, extra[source], tasks, context)
                    matches.bound.add(target)
                    matches.sources.add(book.name)
                else:
                    data = await _save(book, table, templates, keys, deps, tasks, context)
                    matches.add(data)
                result.outcome = "copied" if book.content else "reference"
            except Exception:
                result.outcome = "failed"
    if selection.selected:
        deps.resolve_invalidate_index()()
        if any(row.outcome in {"copied", "reference"} for row in results):
            from backend.domains.vault.pages.runtime import _save_page_index_to_disk

            await asyncio.to_thread(_save_page_index_to_disk, str(root))
    return results


def register(router: APIRouter, deps: ReferencesIoDependencies, editors: list[Dependency],
             reference_table: Callable[[], str | None], import_lock: asyncio.Lock | None = None) -> None:
    lock = import_lock or asyncio.Lock()

    def authorize(request: Request) -> None:
        secret = os.environ.get("GNOSI_APPLE_BOOKS_SECRET")
        if (sys.platform != "darwin" or not secret
                or not secrets.compare_digest(request.headers.get("x-gnosi-apple-books", ""), secret)):
            raise HTTPException(403, "Requires the local macOS desktop")

    @router.post("/apple-books/reading", dependencies=editors)
    async def apple_reading(payload: reading.ReadingRequest, request: Request,
                            context: WorkspaceContext = Depends(get_workspace_context)) -> reading.ReadingResponse:
        authorize(request)

        def resolve() -> reading.ReadingResponse:
            root = deps.active_vault_path()
            if not root or reference_table() != payload.table_id:
                raise HTTPException(409, "Reference table changed")
            page = next((p for p in deps.page_snapshot()
                         if getattr(p, "id", None) == payload.page_id
                         and getattr(p, "resolved_table_id", None) == payload.table_id), None)
            if not page:
                raise HTTPException(404, "Reference unavailable")
            from backend.utils.metadata_io import MetadataUnavailable, local_reads_only

            background = request.headers.get("x-gnosi-local-only") == "1"
            token = local_reads_only.set(background or local_reads_only.get())
            try:
                data = _read_reference(payload.page_id, getattr(page, "path", None), Path(root), deps)
            except MetadataUnavailable:
                if background:
                    return reading.ReadingResponse(status="unavailable", snapshot=None)
                raise
            finally:
                local_reads_only.reset(token)
            if not data or not data.get("apple_books_source"):
                raise HTTPException(404, "Reference is not linked to Apple Books")
            return reading.read(data, payload.action)

        return await asyncio.to_thread(resolve)

    @router.post("/apple-books", dependencies=editors)
    async def apple_books(selection: BooksSelection, request: Request, background_tasks: BackgroundTasks,
                          context: WorkspaceContext = Depends(get_workspace_context)) -> list[BookResult]:
        authorize(request)
        async with lock:
            if await asyncio.to_thread(reference_table) != selection.table_id:
                raise HTTPException(409, "Reference table changed")
            return await run(selection, deps, background_tasks, context)
