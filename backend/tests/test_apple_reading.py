"""Disposable Core Data layouts and synthetic resource records, without touching Books."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from backend.domains.vault.citations import apple_books as books, apple_books_api as api, apple_reading as reading
from backend.services.workspace_service import WorkspaceContext, get_workspace_context
from backend.tests.test_citation_io_response_contract import _dependencies


@pytest.fixture
def stores(tmp_path, monkeypatch):
    docs = tmp_path / "Documents"
    library = docs / "BKLibrary" / "BKLibrary-1.sqlite"
    notes = docs / "AEAnnotation" / "AEAnnotation_v1.sqlite"
    library.parent.mkdir(parents=True)
    notes.parent.mkdir(parents=True)
    root = tmp_path / "Cloud"
    root.mkdir()
    monkeypatch.setattr(books, "ROOT", root)
    monkeypatch.setattr(reading, "DOCUMENTS", docs)
    with closing(sqlite3.connect(library)) as db:
        db.executescript("""
        CREATE TABLE ZBKLIBRARYASSET(ZASSETID TEXT, ZEPUBID TEXT, ZTITLE TEXT, ZPATH TEXT,
          ZREADINGPROGRESS REAL, ZISFINISHED INTEGER, ZCONTENTTYPE INTEGER, ZISHIDDEN INTEGER);
        INSERT INTO ZBKLIBRARYASSET VALUES
          ('doc','urn:1','Sample','test.epub',0.42,0,1,0),
          ('12345',NULL,'Another book',NULL,0.7,1,1,0),
          ('23456',NULL,'Audio',NULL,0.4,0,6,0),
          ('34567',NULL,'Hidden',NULL,0.8,0,1,1);
        """)
    with closing(sqlite3.connect(notes)) as db:
        db.executescript("""
        CREATE TABLE ZAEANNOTATION(Z_PK INTEGER PRIMARY KEY, ZANNOTATIONUUID TEXT,
          ZANNOTATIONASSETID TEXT, ZANNOTATIONSELECTEDTEXT TEXT, ZANNOTATIONNOTE TEXT,
          ZANNOTATIONDELETED INTEGER, ZANNOTATIONLOCATION TEXT);
        INSERT INTO ZAEANNOTATION VALUES
          (1,'a','doc','First quote','My note',0,'epubcfi(/6)'),
          (2,'b','doc','Removed','',1,NULL),
          (3,'c','12345','Other book','',0,NULL),
          (4,'d','doc',NULL,'Free note',0,NULL),
          (5,'e','doc',NULL,NULL,0,NULL);
        """)
    return library, notes


def test_progress_note_edits_deletions_and_book_identity(stores):
    library, notes = stores
    original = [p.read_bytes() for p in stores]
    data = {"apple_books_source": "test.epub", "apple_books_identifier": "urn:1"}
    first = reading.read(data, "preview").snapshot
    assert first and first.progress == 0.42 and first.finished is False
    assert [(a.key, a.note, a.quote) for a in first.annotations] == [
        ("a", "My note", "First quote"), ("d", "Free note", "")]
    assert first.annotations[0].location == "epubcfi(/6)"
    assert original == [p.read_bytes() for p in stores]
    data["apple_books_reading"] = first.model_dump()
    with closing(sqlite3.connect(notes)) as db:
        db.executescript("""
          UPDATE ZAEANNOTATION SET ZANNOTATIONNOTE='Updated' WHERE Z_PK=1;
          UPDATE ZAEANNOTATION SET ZANNOTATIONDELETED=1 WHERE Z_PK=4;
        """)
    with closing(sqlite3.connect(library)) as db:
        db.executescript("UPDATE ZBKLIBRARYASSET SET ZREADINGPROGRESS=0.9 WHERE ZASSETID='doc';")
    second = reading.read(data, "preview").snapshot
    assert second.progress == 0.9 and len(second.annotations) == 1 and second.annotations[0].note == "Updated"
    assert reading.read(data, "preview").snapshot == second
    notes.unlink()
    partial = reading.read(data, "preview").snapshot
    assert partial.progress == 0.9 and partial.annotations is None and not notes.exists()
    library.unlink()
    assert reading.read(data, "preview").status == "unavailable"


def test_unmatched_and_changed_editions_are_never_opened(stores, monkeypatch):
    launch = Mock()
    monkeypatch.setattr(reading.subprocess, "run", launch)
    assert reading.read({"apple_books_source": "Sample"}, "preview").status == "unmatched"
    path = books.ROOT / "test.epub"
    path.write_bytes(b"not the same book")
    assert reading.read({"apple_books_source": path.name, "apple_books_digest": "old"}, "open").status == "changed"
    assert reading.read({"apple_books_source": "/tmp/something.pdf"}, "open").status == "unmatched"
    launch.assert_not_called()
    assert reading.read({"apple_books_source": path.name}, "open").status == "opened"
    assert launch.call_args.args[0] == ["/usr/bin/open", "-b", "com.apple.iBooksX", str(path)]
    assert reading.read({"apple_books_asset": "12345"}, "open").status == "opened"
    assert launch.call_args.args[0][-1] == "ibooks://assetid/12345"
    with closing(sqlite3.connect(stores[0])) as db:
        db.executescript("INSERT INTO ZBKLIBRARYASSET SELECT * FROM ZBKLIBRARYASSET WHERE ZASSETID='doc';")
    assert reading.read({"apple_books_source": path.name}, "preview").status == "unmatched"


def test_catalog_import_and_preview_only_for_authorized_resource(stores, tmp_path, monkeypatch):
    monkeypatch.setattr(api, "sys", SimpleNamespace(platform="darwin"))
    monkeypatch.setenv("GNOSI_APPLE_BOOKS_SECRET", "test-token")
    page = tmp_path / "resource.md"
    pages = []

    async def create(req, tasks):
        page.write_text(json.dumps(req.metadata))
        pages.append(SimpleNamespace(id="one", resolved_table_id="resources", path=page))
        return {"id": "one"}

    deps = replace(_dependencies(tmp_path), page_snapshot=lambda: list(pages),
                   parse_frontmatter=lambda text, _: (json.loads(text), ""), resolve_create_page=lambda: create)
    router = APIRouter()
    api.register(router, deps, [], lambda: "resources")
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_workspace_context] = lambda: WorkspaceContext("ws", "user", "editor", tmp_path)
    with TestClient(app) as client:
        preview = {"table_id": "resources", "action": "preview", "page_id": "one"}
        assert client.post("/apple-books/reading", json=preview).status_code == 403
        client.headers.update({"x-gnosi-apple-books": "test-token"})
        body = {"table_id": "resources", "catalog": True}
        [item] = client.post("/apple-books", json=body).json()
        assert item["title"] == "Another book" and item["status"] == "catalog"
        body["selected"] = [item["source"]]
        assert client.post("/apple-books", json=body).json()[0]["outcome"] == "reference"
        assert client.post("/apple-books", json=body).json()[0]["outcome"] == "duplicate"
        original = page.read_bytes()
        assert b"Other book" not in original
        from backend.utils import metadata_io

        with monkeypatch.context() as offline:
            offline.setattr(metadata_io, "is_cloud_placeholder", lambda path, info: path == page)
            response = client.post("/apple-books/reading", json=preview, headers={"X-Gnosi-Local-Only": "1"})
            assert response.json() == {"status": "unavailable", "snapshot": None}
        snapshot = client.post("/apple-books/reading", json=preview).json()["snapshot"]
        assert snapshot["finished"] and snapshot["annotations"][0]["quote"] == "Other book"
        assert page.read_bytes() == original
        assert client.post("/apple-books/reading", json={**preview, "page_id": "another"}).status_code == 404
        assert client.post("/apple-books/reading", json={**preview, "table_id": "other"}).status_code == 409


def test_open_respects_synced_asset_even_when_filename_reused(stores, monkeypatch):
    (books.ROOT / "test.epub").mkdir()
    launch = Mock()
    monkeypatch.setattr(reading.subprocess, "run", launch)
    data = {"apple_books_source": "test.epub", "apple_books_reading": {"asset": "old"}}
    assert reading.read(data, "open").status == "unmatched"
    launch.assert_not_called()
    data["apple_books_reading"]["asset"] = "doc"
    assert reading.read(data, "open").status == "opened"
    launch.assert_called_once()
    with closing(sqlite3.connect(stores[0])) as db:
        db.executescript("UPDATE ZBKLIBRARYASSET SET ZASSETID='other' WHERE ZASSETID='doc';")
    assert reading.read(data, "open").status == "unmatched"
    launch.assert_called_once()


def test_catalog_does_not_collapse_conflicting_assets(stores):
    assert len(reading.store_books({})) == 1
    with closing(sqlite3.connect(stores[0])) as db:
        db.executescript("INSERT INTO ZBKLIBRARYASSET VALUES ('12345',NULL,'Another edition',NULL,0.2,0,1,0);")
    assert not reading.store_books({})
    assert reading.read({"apple_books_asset": "12345"}, "preview").status == "unmatched"
