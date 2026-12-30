"""Automatic creation uses source evidence and the destination schema."""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from backend.domains.vault.citations.import_templates import ImportTemplates
from backend.domains.vault.schemas.pages import PageSaveRequest
from backend.services.csl_type_resolver import normalize_item_type
from backend.services.resource_kind import resource_kind
from backend.tests.test_citation_io_response_contract import _dependencies


@pytest.mark.parametrize(("data", "opening", "expected"), [
    ({"Item Type": "bookSection", "ISBN": "9780306406157"}, "", "bookSection"),
    ({"Title": "Informe de seguiment", "ISBN": "9780306406157"}, "", "report"),
    ({"Item Type": "document"}, "Research centre\nDoctoral thesis", "thesis"),
    ({"Title": "Una història", "ISBN": "9780306406157"}, "", "book"),
    ({"Title": "A study", "arXiv": "2512.01234"}, "", "preprint"),
    ({"Title": "A story about a report"}, "", "document"),
])
def test_kind(data, opening, expected):
    assert resource_kind(data, opening=opening) == expected


def test_import_respects_source_and_renamed_columns(tmp_path):
    table = {"id": "resources", "properties": [
        {"name": "Kind", "aliases": ["Item Type"], "id": "fld_kind"},
        {"name": "Status", "id": "fld_status"}, {"name": "DOI"},
    ]}
    pages = []
    for name in ("default", "matching", "other"):
        (tmp_path / name).write_text(name)
        pages.append(SimpleNamespace(id=name, metadata={"is_template": True, "is_default_template": name == "default",
                                              "fld_kind": "book" if name == "default" else "report"},
                                     resolved_table_id="other" if name == "other" else "resources"))

    def parse(raw, path):
        assert raw != "other"
        return {"table_id": "resources", "is_template": True, "is_default_template": raw == "default",
                "fld_kind": "book" if raw == "default" else "report", "DOI": "sample",
                "fld_status": "To read", "id": "model", "cover": "template.jpg"}, raw

    deps = replace(_dependencies(tmp_path), page_snapshot=lambda: pages, find_page=lambda key: tmp_path / key,
                   parse_frontmatter=parse, normalize_item_type=normalize_item_type)
    templates = ImportTemplates(table, deps, ["Llibre", "Informe", "Tesi"])
    for kind, body, label in (("report", "matching", "Informe"), ("thesis", "default", "Tesi")):
        page = templates.apply(PageSaveRequest(title="Example", content="Abstract", metadata={
            "Item Type": kind, "DOI": "source", "cover": "original.jpg",
        }))
        assert page.content == body + "\n\nAbstract"
        assert page.metadata == {"Kind": label, "DOI": "source", "Status": "To read", "cover": "original.jpg"}


@pytest.mark.parametrize(("declared", "expected"), [
    ("thesis", "thesis"), ("journalArticle", "journalArticle"), ("Llibre", "book"), ("Text", "report"),
])
def test_declared_epub_type_precedes_title_in_both_flows(tmp_path, declared, expected):
    from backend.domains.vault.citations.apple_books import inspect_book, uploaded_epub
    from backend.tests.test_apple_books import package

    path = tmp_path / "source.epub"
    package(path)
    opf = path / "package.opf"
    opf.write_text(opf.read_text().replace("La plaça</title>", f"Informe anual</title><type>{declared}</type>"))
    local = inspect_book("example", path, copy=True)
    assert local.content and local.item_type == expected
    assert uploaded_epub(path.name, local.content).item_type == expected
