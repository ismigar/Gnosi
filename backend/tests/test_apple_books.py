"""Desktop book discovery and selection with a disposable reference table."""
from __future__ import annotations

import asyncio
import hashlib
import io
import zipfile
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import APIRouter, BackgroundTasks, FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfWriter

from backend.api import vault_routes  # noqa: F401 - initialize the vault facade before the page runtime
from backend.domains.vault.citations import apple_books as library
from backend.domains.vault.citations import apple_books_api as api
from backend.domains.vault.schemas.pages import PageSaveRequest
from backend.services.workspace_service import WorkspaceContext, get_workspace_context
from backend.tests.test_citation_io_response_contract import _dependencies


def package(path: Path) -> None:
    (path / "META-INF").mkdir(parents=True)
    (path / "mimetype").write_text("application/epub+zip")
    (path / "META-INF/container.xml").write_text('<container><rootfile full-path="package.opf"/></container>')
    (path / "package.opf").write_text(
        '<package><metadata><title>La plaça</title><creator>A Writer</creator>'
        '<identifier>urn:isbn:9780306406157</identifier></metadata>'
        '<manifest><item id="cover" href="cover.png" media-type="image/png"/></manifest></package>')
    (path / "page.html").write_text("<p>Test chapter</p>")
    (path / "iTunesMetadata.plist").write_text("private")
    Image.new("RGB", (4, 6)).save(path / "cover.png")


def test_package_copy_and_protected_content(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "ROOT", tmp_path)
    path = tmp_path / "example.epub"
    package(path)
    (tmp_path / "link.pdf").symlink_to(path / "page.html")
    [(source, member)] = library.inventory().items()
    book = library.inspect_book(source, member, copy=True, cover=True)
    assert book.cover and book.content and book.author == "A Writer"
    with zipfile.ZipFile(io.BytesIO(book.content)) as archive:
        assert archive.namelist()[0] == "mimetype"
        assert archive.read("page.html") == b"<p>Test chapter</p>"
        assert "iTunesMetadata.plist" not in archive.namelist()
    (path / "META-INF/encryption.xml").write_text('<encryption><CipherReference URI="page.html"/></encryption>')
    restricted = library.inspect_book(source, member, copy=True)
    assert restricted.status == "protected" and restricted.content is None
    (path / "alias").symlink_to(tmp_path)
    assert library.inspect_book(source, member, copy=True).status == "unavailable"


def test_selection_rechecks_existing_table_and_batch(tmp_path, monkeypatch):
    from backend.domains.vault.pages import runtime

    flushed = []
    monkeypatch.setattr(runtime, "_save_page_index_to_disk", flushed.append)
    monkeypatch.setattr(library, "ROOT", tmp_path)
    monkeypatch.setattr(api, "sys", SimpleNamespace(platform="darwin"))
    monkeypatch.setenv("GNOSI_APPLE_BOOKS_SECRET", "fixture")
    package(tmp_path / "example.epub")
    pdf = PdfWriter()
    pdf.add_blank_page(120, 160)
    pdf.add_metadata({"/Author": "A Writer"})
    for title in ("Same", "Sáme!", "Unselected", "Reference"):
        pdf.add_metadata({"/Subject": title})
        pdf.write(tmp_path / f"{title}.pdf")
    sample = library.inspect_book("sample", tmp_path / "Same.pdf", cover=True)
    assert sample.author == "A Writer" and sample.cover is not None
    pages: list[Any] = []
    folder = tmp_path / "Assets" / "books"
    files = SimpleNamespace(
        get_path=lambda key: tmp_path / "Assets" if key == "ASSETS" else tmp_path,
        load_registry=dict, resolve_table=lambda *_: ({}, None), property_assets_dir=lambda *_: folder,
        sanitize_segment=lambda name, default: name,
    )
    monkeypatch.setattr(api.files_api, "_deps", lambda: SimpleNamespace(property_files=files))
    attempts = []

    async def create(req: PageSaveRequest, tasks: BackgroundTasks) -> dict[str, Any]:
        attempts.append(req.title)
        if req.title == "Same" and attempts.count("Same") == 1:
            raise OSError("test interrupted page write")
        pages.append(SimpleNamespace(id=str(len(pages)), resolved_table_id="refs", metadata=req.metadata))
        return {"id": pages[-1].id}

    deps = replace(_dependencies(tmp_path), page_snapshot=lambda: list(pages),
                   load_registry=lambda: {"tables": [{"id": "refs", "properties": [{"type": "files", "name": "Files"}]}]},
                   resolve_create_page=lambda: create)
    router = APIRouter()
    api.register(router, deps, [], lambda: "refs")
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_workspace_context] = lambda: WorkspaceContext("ws", "user", "editor", tmp_path)
    with TestClient(app) as client:
        body = {"table_id": "refs"}
        assert client.post("/apple-books", json=body).status_code == 403
        client.headers.update({"x-gnosi-apple-books": "fixture"})

        assert client.post("/apple-books", json={"table_id": "other"}).status_code == 409

        def post(**params):
            response = client.post("/apple-books", json={**body, **params})
            assert response.status_code == 200, response.text
            return response.json()

        ids = {b["title"]: b["source"] for b in post()}
        assert len(ids) == 5 and not pages and not folder.exists()
        before = {row["watch_id"] for row in post(inventory="files")}
        assert len(before) == 5 and None not in before
        (tmp_path / "Same.pdf").touch()
        assert {row["watch_id"] for row in post(inventory="files")} == before
        assert client.post("/apple-books", json={**body, "inventory": "files",
                                                "selected": [ids["Same"]]}).status_code == 422
        assert not pages and not folder.exists()
        broken = tmp_path / "broken.epub"
        package(broken)
        (broken / "package.opf").write_bytes(b'<?xml version="1.0" encoding="UnknownCodec"?><package/>')
        assert any(row["status"] == "unavailable" for row in post())
        pages.append(SimpleNamespace(id="old", resolved_table_id="refs", metadata={"ISBN": "0-306-40615-2"}))
        (tmp_path / "Renamed.pdf").write_bytes((tmp_path / "Same.pdf").read_bytes())
        ids = {b["title"]: b["source"] for b in post()}
        assert post(selected=[ids["Same"]])[0]["outcome"] == "failed"
        selected = [ids[k] for k in ("La plaça", "Same", "Sáme!", "Renamed")]
        assert [b["outcome"] for b in post(selected=selected)] == ["duplicate", "copied", "duplicate", "duplicate"]
        assert flushed == [str(tmp_path)]
        assert all(b["duplicate"] for b in post(selected=selected))
        assert post(selected=[ids["Reference"]], mode="reference", covers=False)[0]["outcome"] == "reference"
        assert len(pages) == 3
        [saved] = folder.iterdir()
        assert saved.read_bytes() == (tmp_path / "Same.pdf").read_bytes()
        assert pages[1].metadata["apple_books_library_sha256"] == hashlib.sha256(saved.read_bytes()).hexdigest()
        assert pages[1].metadata["apple_books_library"] == pages[1].metadata["Files"]
        assert pages[1].metadata["Files"] == "/api/vault/assets/books/" + saved.name
        assert list((tmp_path / "Assets/Covers").iterdir()) == [tmp_path / pages[1].metadata["cover"]]
        assert "Files" not in pages[2].metadata
        assert post(selected=["../../unknown"])[0]["outcome"] == "changed"

        purchase = api.reading.Asset("123", "Same.pdf", "", "Store title", "Writer", "123", None, None)
        monkeypatch.setattr(api.reading, "catalog", lambda: [purchase])
        assert all(row["status"] != "catalog" for row in post(catalog=True))
        [store] = post(inventory="purchases")
        local = tmp_path / "Same.pdf"
        local.rename(tmp_path / "offline")
        assert post(inventory="purchases") == [store]
        (tmp_path / "offline").rename(local)
        request = dict(selected=[store["source"]], catalog=True, mode="reference")
        assert post(**request)[0]["outcome"] == "reference"
        assert post(**request)[0]["outcome"] == "duplicate"
        assert pages[-1].metadata["apple_books_asset"] == "123" and "Files" not in pages[-1].metadata


def test_different_author_or_edition_is_not_a_title_duplicate():
    existing = api.Matches()
    existing.add({"Title": "The Wind", "Authors": "River, Jane", "ISBN": "9780306406157"})
    book = library.Book("one", "one.epub", "The wind!", "local", author="Jane River")
    assert existing.has(book)
    assert not existing.has(replace(book, author="Another Writer"))
    assert not existing.has(replace(book, isbn="9788491050296"))


def test_offline_migration_retains_snapshot_and_other_edition(tmp_path, monkeypatch):
    from scripts import centralize_apple_books as move

    folder = tmp_path / "Library"
    folder.mkdir()
    backup = tmp_path / "backup"
    backup.mkdir()
    package(tmp_path / "local.epub")
    page = tmp_path / "resource.md"
    raw = (b"---\ntable_id: refs\napple_books_source: local.epub\n"
           b"apple_books_reading: {asset: abc, progress: 0.6}\nArxiu/s: other.pdf\n---\nMy text")
    page.write_bytes(raw)
    monkeypatch.setattr(move, "ROOT", tmp_path)
    monkeypatch.setattr(move, "asset", lambda _: "other")
    assert move.migrate(page, folder, backup, "refs") == "unverified"
    monkeypatch.setattr(move, "asset", lambda _: "abc")
    assert move.migrate(page, folder, None, "refs") == "copy"
    assert page.read_bytes() == raw and not list(folder.iterdir())
    assert move.migrate(page, folder, backup, "refs") == "copy"
    after = page.read_bytes()
    assert after.endswith(raw[4:]) and (backup / page.name).read_bytes() == raw
    assert move.migrate(page, folder, backup, "refs") == "verified"
    assert len(list(folder.iterdir())) == 1 and page.read_bytes() == after


def test_restart_refreshes_reading_only_after_successful_parse(tmp_path, monkeypatch):
    import json

    from backend.domains.vault.pages import runtime

    vault = tmp_path.resolve()
    name = str(vault / "sample.md")
    Path(name).write_text("changed")
    cache = vault / "cache.json"
    old = {"id": "sample", "path": name, "metadata": {
        "apple_books_source": "sample.epub", "apple_books_reading": {"progress": 0.65},
    }}
    cache.write_text(json.dumps({name: old}))
    monkeypatch.setattr(runtime, "get_page_index_cache_path", lambda _: cache)
    monkeypatch.setattr(runtime, "_page_index_entries", {})
    monkeypatch.setattr(runtime, "_page_id_to_path", {})
    monkeypatch.setattr(runtime, "_page_index_initialized", {})
    monkeypatch.setattr(runtime._legacy.path_resolver, "update_index", lambda *_: None)
    for result, expected in [
        ({"id": "sample", "_parse_failed": True, "metadata": {}}, old),
        (dict(old, size=7), dict(old, size=7)),
    ]:
        monkeypatch.setattr(runtime._legacy, "_build_page_cache_entry", lambda *_: result)
        assert runtime._load_page_index_from_disk(str(vault))
        assert runtime._page_index_entries[str(vault)][name] == expected


def test_resource_pattern_and_immutable_book_names(tmp_path):
    from backend.domains.vault.citations.book_files import book_stem, store_book

    pattern = "{Autoria.cognom1} - {Any} - {Title}"
    data = {"Authors": "Jane Writer; Example, Sam", "Any": 2025, "Title": "A: book"}
    name = book_stem(pattern, data, "source")
    assert name == "Writer, Example - 2025 - A book"
    assert book_stem(pattern, {"Title": "Only title"}, "source") == "Only title"
    special = {"Autoria": "", "Authors": "Jane Writer", "Any": 2025, "Title": "Vol. #2"}
    assert book_stem(pattern, special, "source") == "Writer - 2025 - Vol. 2"
    first = store_book(tmp_path, name, ".epub", b"first")
    assert first.name == name + ".epub"
    assert store_book(tmp_path, name, ".epub", b"first") == first
    other = store_book(tmp_path, name, ".epub", b"second")
    assert other.name == name + "-2.epub" and first.read_bytes() == b"first"


def test_library_aliases_do_not_escape_or_shadow_existing_files(tmp_path):
    from backend.domains.vault.files.api import _renamed_epub

    root = tmp_path / "Library"
    root.mkdir()
    config = tmp_path / ".gnosi"
    config.mkdir()
    (config / "epub_renames.json").write_text('{"a.epub":"new.epub","b.epub":"../bad.epub"}')
    assert _renamed_epub(root, "a.epub") == "new.epub"
    assert _renamed_epub(root, "b.epub") == "b.epub"
    (root / "a.epub").touch()
    assert _renamed_epub(root, "a.epub") == "a.epub"


def test_apple_import_matches_secondary_edition_and_binds_only_exact_store_id(monkeypatch, tmp_path):
    from backend.domains.vault.api import pages_queries
    from backend.domains.vault.citations import apple_books_api as apple
    from backend.domains.vault.pages import preview_routes

    data = {"Title": "A", "ISBN": "9780306406157", "bookshop_editions": [
        {"title": "B", "isbn": "9780140328721", "vendor": "Apple Books", "code": "12345"}]}
    matches = apple.Matches()
    matches.add(data, "one")
    assert matches.has(apple.library.Book("new", "new.epub", "A", "local", isbn="9780140328721"))
    assert not matches.link_target("12346")
    assert matches.link_target("12345") == "one"
    matches.add(data, "other")
    assert not matches.link_target("12345")
    calls = []

    async def get_page(page_id):
        return dict(id=page_id, resolved_table_id="refs", metadata=data, etag="before")

    async def patch_page(page_id, request, tasks, context):
        calls.append((page_id, request.expected_etag, request.metadata))

    monkeypatch.setattr(pages_queries, "get_page", get_page)
    monkeypatch.setattr(preview_routes, "patch_page", patch_page)
    asset = apple.reading.Asset("local-key", "", "", "B", "", "12345", None, None)
    args = ("one", "refs", asset, BackgroundTasks(), WorkspaceContext("ws", "user", "editor", tmp_path))
    asyncio.run(apple._link_purchase(*args))
    assert calls == [("one", "before", {"apple_books_source": "Apple Books · local-key",
                                       "apple_books_asset": "local-key", "apple_books_store": "12345"})]
    data["apple_books_reading"] = {"asset": "another", "annotations": [{"note": "prior"}]}
    with pytest.raises(ValueError):
        asyncio.run(apple._link_purchase(*args))
    assert len(calls) == 1
