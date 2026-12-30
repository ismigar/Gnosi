"""In-process E2E: BibTeX import writes CATALOG labels, export reads them back.

Full cycle of the Item Type write-space normalization: a .bib import into a
table whose 'Item Type' select speaks Catalan must persist 'Llibre'/'Tesi'
(not 'book'/'thesis') in the frontmatter, and the BibTeX export must resolve
those labels back to '@book'/'@phdthesis' instead of degrading to '@misc'.

Runs against an isolated TEST vault (never the real one) and WITHOUT lifespan
(TestClient without context manager → neither scheduler nor MCP):

    GNOSI_REFS_E2E=1 DIGITAL_BRAIN_VAULT_PATH=/tmp/testvault-refs \\
    GNOSI_DATA_DIR=/tmp/testdata-refs \\
    python -m pytest backend/tests/test_e2e_import_references_item_type.py -v
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("GNOSI_REFS_E2E") != "1"
    or not os.environ.get("DIGITAL_BRAIN_VAULT_PATH", "").startswith("/tmp/"),
    reason="Isolated E2E: requires GNOSI_REFS_E2E=1 and a test vault under /tmp",
)

VAULT = Path(os.environ.get("DIGITAL_BRAIN_VAULT_PATH", "/tmp/testvault-refs"))

_FM_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)

BIB = """
@book{marx1867, title = {El Capital}, author = {Marx, Karl}, year = {1867}}
@phdthesis{turing1938, title = {Systems of Logic}, author = {Turing, Alan}, year = {1938}}
@article{turkle2015, title = {Reclaiming Conversation}, author = {Turkle, Sherry},
         journal = {Tech Review}, year = {2015}}
"""


def _frontmatters() -> list[dict]:
    import yaml

    out = []
    for md_file in VAULT.rglob("*.md"):
        match = _FM_RE.match(md_file.read_text(encoding="utf-8"))
        if match:
            out.append(yaml.safe_load(match.group(1)) or {})
    return out


@pytest.fixture(scope="module")
def client():
    shutil.rmtree(VAULT, ignore_errors=True)
    (VAULT / "BD").mkdir(parents=True)
    (VAULT / "BD" / "vault_db_registry.json").write_text(
        json.dumps({
            "databases": [{"id": "db1", "name": "Test DB"}],
            "tables": [],
            "views": [],
        }),
        encoding="utf-8",
    )
    from fastapi.testclient import TestClient
    from backend.server import app

    # WITHOUT a context manager: the lifespan doesn't fire (scheduler/MCP).
    c = TestClient(app)
    c.headers.update({"X-User-ID": "ismael-legacy"})
    return c


@pytest.fixture(scope="module")
def table(client):
    """References-like table: Citation Key column + Catalan Item Type catalog."""
    payload = {
        "id": "tbl-refs-e2e",
        "name": "RecursosRefsE2E",
        "folder": "RecursosRefsE2E",
        "database_id": "db1",
        "properties": [
            {"id": "fld_title00", "name": "Title", "type": "title"},
            {"id": "fld_citkey0", "name": "Citation Key", "type": "text"},
            {"id": "fld_ittype0", "name": "Item Type", "type": "select",
             "config": {"options": ["Llibre", "Tesi", "Article de revista acadèmica"]}},
        ],
    }
    r = client.post("/api/vault/tables", json=payload)
    assert r.status_code == 200, r.text
    return r.json()


def test_import_writes_catalog_labels(client, table):
    r = client.post(
        f"/api/vault/import-references?table_id={table['id']}&fmt=auto",
        files={"file": ("refs.bib", io.BytesIO(BIB.encode("utf-8")), "text/plain")},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["created"] == 3, data
    by_key = {m.get("Citation Key"): m for m in _frontmatters() if m.get("Citation Key")}
    assert by_key["marx1867"]["Item Type"] == "Llibre"
    assert by_key["turing1938"]["Item Type"] == "Tesi"
    assert by_key["turkle2015"]["Item Type"] == "Article de revista acadèmica"


def test_export_resolves_labels_back_to_bibtex_types(client, table):
    r = client.get(f"/api/vault/export-references?table_id={table['id']}&fmt=bibtex")
    assert r.status_code == 200, r.text
    bib = r.text
    assert "@book{marx1867," in bib
    assert "@phdthesis{turing1938," in bib
    assert "@article{turkle2015," in bib
    assert "@misc" not in bib


def test_zotero_import_retains_collection_paths_in_the_saved_resource(client, table):
    zotero = b"""<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
  xmlns:z="http://www.zotero.org/namespaces/export#" xmlns:dc="http://purl.org/dc/elements/1.1/"
  xmlns:dcterms="http://purl.org/dc/terms/" xmlns:bib="http://purl.org/net/biblio#">
  <z:Collection rdf:about="#c1"><dc:title>Reading</dc:title><dcterms:hasPart rdf:resource="#c2"/></z:Collection>
  <z:Collection rdf:about="#c2"><dc:title>Research</dc:title><dcterms:hasPart rdf:resource="#i"/></z:Collection>
  <bib:Book rdf:about="#i"><z:itemType>book</z:itemType><dc:title>Zotero E2E book</dc:title></bib:Book>
</rdf:RDF>"""
    endpoint = f"/api/vault/import-references?table_id={table['id']}&fmt=auto"

    first = client.post(endpoint, files={"file": ("library.rdf", zotero, "application/rdf+xml")})
    assert first.status_code == 200, first.text
    assert first.json()["format"] == "zotero-rdf"
    assert first.json()["created"] == 1
    [record] = [item for item in _frontmatters() if item.get("title") == "Zotero E2E book"]
    assert record["Zotero Extras"]["collectionPaths"] == [["Reading", "Research"]]

    repeat = client.post(endpoint, files={"file": ("library.rdf", zotero, "application/rdf+xml")})
    assert repeat.status_code == 200, repeat.text
    assert repeat.json()["created"] == 0
    assert repeat.json()["skipped"] == 1


def test_import_applies_matching_template(client, table):
    template = client.post("/api/vault/pages", json={
        "title": "Book model", "content": "## Reading notes",
        "metadata": {"table_id": table["id"], "database_table_id": table["id"],
                     "is_template": True, "Item Type": "Llibre", "icon": "📚"},
    })
    assert template.status_code == 200, template.text
    result = client.post(
        f"/api/vault/import-references?table_id={table['id']}&fmt=auto",
        files={"file": ("sample.bib", b"@book{newbook, title={Example volume}}", "text/plain")},
    ).json()
    assert result["created"] == 1, result
    page = client.get("/api/vault/pages/" + result["items"][0]["id"]).json()
    assert page["content"].strip() == "## Reading notes", page
    assert page["metadata"]["icon"] == "📚"
    assert not page["metadata"].get("is_template")


def test_upload_recognizes_report_and_epub(client, table, tmp_path):
    from pypdf import PdfWriter

    from backend.tests.test_apple_books import package
    from backend.domains.vault.citations.apple_books import inspect_book
    from backend.services.csl_type_resolver import resolve_zotero_type

    pdf = PdfWriter()
    pdf.add_blank_page(120, 160)
    pdf.add_metadata({"/Title": "Informe anual de mobilitat"})
    pdf.write(tmp_path / "edition.pdf")
    package(tmp_path / "edition.epub")
    for filename, media, kind in (("edition.pdf", "application/pdf", "report"),
                                  ("edition.epub", "application/epub+zip", "book")):
        inspected = inspect_book("example", tmp_path / filename, copy=True)
        assert inspected.item_type == kind
        result = client.post("/api/vault/recognize-pdf", files={"file": (filename, inspected.content, media)})
        assert result.status_code == 200, result.text
        suggestion = result.json()["suggested"]
        assert resolve_zotero_type(suggestion["Item Type"]) == kind
        assert suggestion["Title"] == inspected.title
        if kind == "book":
            assert suggestion["ISBN"] == "9780306406157"


def test_apple_books_selects_templates_before_creating_records(client, table, tmp_path, monkeypatch):
    from types import SimpleNamespace

    from pypdf import PdfWriter

    from backend.api import vault_routes
    from backend.domains.vault.citations import apple_books, apple_books_api

    monkeypatch.setattr(vault_routes, "get_reference_table_id", lambda: table["id"])
    monkeypatch.setattr(apple_books, "ROOT", tmp_path)
    monkeypatch.setattr(apple_books_api, "sys", SimpleNamespace(platform="darwin"))
    monkeypatch.setenv("GNOSI_APPLE_BOOKS_SECRET", "synthetic")
    for label in ("Informe", "Llibre"):
        response = client.post("/api/vault/pages", json={
            "title": f"Model {label}", "content": "## Reading notes" if label == "Llibre" else "## Findings",
            "metadata": {"database_table_id": table["id"], "table_id": table["id"],
                         "Item Type": label, "is_template": True},
        })
        assert response.status_code == 200, response.text

    pdf = PdfWriter()
    pdf.add_blank_page(120, 160)
    pdf.add_metadata({"/Title": "Informe de mobilitat"})
    pdf.write(tmp_path / "mobility.pdf")
    selection = {"table_id": table["id"], "selected": list(apple_books.inventory()),
                 "mode": "reference", "covers": False}
    headers = {"x-gnosi-apple-books": "synthetic"}
    response = client.post("/api/vault/apple-books", json=selection, headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()[0]["outcome"] == "reference"
    assert client.post("/api/vault/apple-books", json=selection, headers=headers).json()[0]["outcome"] == "duplicate"

    # A template with the same title is not a previous acquisition.
    pdf.add_metadata({"/Title": "Model Llibre"})
    pdf.write(tmp_path / "model.pdf")
    selection["selected"] = [key for key, path in apple_books.inventory().items() if path.name == "model.pdf"]
    imported = client.post("/api/vault/apple-books", json=selection, headers=headers)
    assert imported.status_code == 200, imported.text
    assert imported.json()[0]["outcome"] == "reference"
    assert client.post("/api/vault/apple-books", json=selection, headers=headers).json()[0]["outcome"] == "duplicate"

    from backend.tests.test_apple_books import package

    package(tmp_path / "reading.epub")
    selection["selected"] = [key for key, path in apple_books.inventory().items() if path.name == "reading.epub"]
    result = client.post("/api/vault/apple-books", json=selection, headers=headers)
    assert result.status_code == 200, result.text
    assert result.json()[0]["outcome"] == "reference"
    assert client.post("/api/vault/apple-books", json=selection, headers=headers).json()[0]["outcome"] == "duplicate"
    for title, label, content in (("La plaça", "Llibre", "## Reading notes"),
                                  ("Informe de mobilitat", "Informe", "## Findings")):
        record, = [item for item in _frontmatters() if item.get("title") == title]
        assert record["Item Type"] == label
        assert not record.get("is_template")
        reopened = client.get("/api/vault/pages/" + record["id"])
        assert reopened.status_code == 200, reopened.text
        assert reopened.json()["content"].strip() == content
