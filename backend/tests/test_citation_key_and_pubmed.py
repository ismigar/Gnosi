"""Unit tests for Citation Key generation (P0) and PubMed mapping (P3).

Pure functions — no live backend required.

    docker exec gnosi_backend python -m pytest backend/tests/test_citation_key_and_pubmed.py -v
"""
from __future__ import annotations

import pytest

from backend.api.vault_routes import (
    generate_citation_key,
    _alpha_suffix,
    _first_author_family,
    _normalize_pmid,
    _pubmed_author_to_canonical,
    _pubmed_to_recursos,
    _identifiers_from_text,
    _pdf_embedded_metadata,
    _pdf_fallback_to_recursos,
    _title_from_filename,
    _zotero_creators_to_authors,
    _zotero_item_to_recursos,
)


# --- P0: Citation Key -------------------------------------------------------


def test_structured_authors_basic():
    authors = [{"nom": "Sinéad", "cognom1": "Murphy", "cognom2": ""}]
    assert generate_citation_key(authors, 2017) == "murphy2017"


def test_string_authors_comma_format():
    assert generate_citation_key("Murphy, Sinéad", 2017) == "murphy2017"


def test_both_surnames_key_the_same_from_either_field():
    """The structured field and the legacy string describe the same author, so
    they must produce the same key. Taking only `cognom1` from the structured
    branch keyed them as `garcia…` vs `garciafernandez…`."""
    structured = [{"nom": "Ismael", "cognom1": "García", "cognom2": "Fernández"}]
    assert generate_citation_key(structured, 2026) == "garciafernandez2026"
    assert generate_citation_key("García Fernández, Ismael", 2026) == "garciafernandez2026"


def test_institutional_author_collapses_to_acronym():
    """Entities are cited by acronym; the whole name makes an unusable key."""
    rae = [{"nom": "", "cognom1": "Real Academia Española", "cognom2": ""}]
    assert generate_citation_key(rae, 2025) == "rae2025"


def test_two_word_surname_is_a_person_not_an_entity():
    """Word count, not length: 'Cormenzana Victoria' is 18 chars but a person,
    and must NOT collapse to `cv`."""
    person = [{"nom": "", "cognom1": "Cormenzana", "cognom2": "Victoria"}]
    assert generate_citation_key(person, 2020) == "cormenzanavictoria2020"


def test_string_authors_multiple_semicolon():
    # Primer autor mana
    assert generate_citation_key("Margulis, Lynn; Sagan, Dorion", 1986) == "margulis1986"


def test_diacritics_stripped():
    assert generate_citation_key([{"cognom1": "Görür"}], 2001) == "gorur2001"


def test_collision_suffix():
    existing = {"murphy2017"}
    assert generate_citation_key("Murphy, S.", 2017, existing=existing) == "murphy2017a"
    existing |= {"murphy2017a", "murphy2017b"}
    assert generate_citation_key("Murphy, S.", 2017, existing=existing) == "murphy2017c"


def test_no_year_uses_nd():
    assert generate_citation_key("Murphy, S.", None) == "murphynd"
    assert generate_citation_key("Murphy, S.", "") == "murphynd"


def test_no_author_falls_back_to_title():
    assert generate_citation_key(None, 2020, title="The Great Gatsby") == "great2020"


def test_no_author_no_title_uses_ref():
    assert generate_citation_key(None, None, title="") == "refnd"
    assert generate_citation_key("", 2020, title="") == "ref2020"


def test_year_as_string_or_float():
    assert generate_citation_key("Murphy, S.", "2017") == "murphy2017"
    assert generate_citation_key("Murphy, S.", 2017.0) == "murphy2017"


@pytest.mark.parametrize("i,expected", [(0, "a"), (1, "b"), (25, "z"), (26, "aa"), (27, "ab")])
def test_alpha_suffix(i, expected):
    assert _alpha_suffix(i) == expected


def test_first_author_family_structured_literal_only():
    # author with only a first name (no surname) → last token of the name
    assert _first_author_family([{"nom": "Plató"}]) == "Plató"


# --- P3: PubMed -------------------------------------------------------------


@pytest.mark.parametrize("raw,expected", [
    ("12345678", "12345678"),
    ("PMID: 12345", "12345"),
    ("pmid:9", "9"),
    ("  42 ", "42"),
    ("not-a-pmid", None),
    ("", None),
    ("978-0-13-110362-7", None),  # ISBN must not be confused with PMID
])
def test_normalize_pmid(raw, expected):
    assert _normalize_pmid(raw) == expected


def test_pubmed_author_canonical():
    assert _pubmed_author_to_canonical("Murphy SA") == "Murphy, SA"
    assert _pubmed_author_to_canonical("Van Der Berg AB") == "Van Der Berg, AB"
    assert _pubmed_author_to_canonical("Murphy, S.") == "Murphy, S."  # already has a comma


def test_pubmed_mapping_and_citable():
    doc = {
        "uid": "31000000",
        "title": "A study on something.",
        "authors": [
            {"name": "Smith JA", "authtype": "Author"},
            {"name": "Doe RB", "authtype": "Author"},
        ],
        "pubdate": "2020 May 3",
        "fulljournalname": "Journal of Things",
        "volume": "12",
        "issue": "4",
        "pages": "100-110",
        "articleids": [{"idtype": "doi", "value": "10.1/abc"}],
        "lang": ["eng"],
    }
    out = _pubmed_to_recursos(doc)
    assert out["Title"] == "A study on something"
    assert out["Authors"] == "Smith, JA; Doe, RB"
    assert out["Any"] == 2020
    assert out["Llibre/Revista"] == "Journal of Things"
    assert out["Volum"] == "12"
    assert out["Número"] == "4"
    assert out["Pàgines"] == "100-110"
    assert out["DOI"] == "10.1/abc"
    assert out["PMID"] == "31000000"
    assert out["Item Type"] == "journalArticle"
    # and the key generated from these authors must be correct
    assert generate_citation_key(out["Authors"], out["Any"]) == "smith2020"


# --- P4: identifiers from the text of a PDF -------------------------------


def test_pdf_text_doi():
    text = "Some article. https://doi.org/10.1234/abcd.5678 Published 2020."
    assert _identifiers_from_text(text) == {"doi": "10.1234/abcd.5678"}


def test_pdf_text_arxiv_requires_prefix():
    # With prefix → detected
    assert _identifiers_from_text("Preprint arXiv:2103.00020v2 ...") == {"arxiv": "2103.00020v2"}
    # Without a prefix, a number that matches the pattern must NOT be a false positive
    assert _identifiers_from_text("Revenue grew 2103.00020 in Q4") == {}


def test_pdf_text_none():
    assert _identifiers_from_text("No identifiers here at all.") == {}


@pytest.mark.parametrize("text, isbn", [
    ("ISBN-13: 978-0-306-40615-7", "9780306406157"),
    ("ISBN 10: 0-8044-2957-x", "080442957X"),
    ("eISBN: 0-306-40615-2", "0306406152"),
    ("ISBN (paperback): 0-306-40615-2", "0306406152"),
    ("ISBN-10 (hardcover): 0-306-40615-2", "0306406152"),
    ("ISBN:\n978‑0‑306‑40615‑7", "9780306406157"),
    ("Printed barcode 9780306406157", "9780306406157"),
    ("ISBN 978-0-306-40615-8\nISBN 0-306-40615-2", "0306406152"),
    ("9780306406157 in references\nISBN: 0-8044-2957-X", "080442957X"),
])
def test_pdf_text_isbn(text, isbn):
    assert _identifiers_from_text(text) == {"isbn": isbn}


@pytest.mark.parametrize("text", [
    "ISBN 978-0-306-40615-8",
    "ISBN 0306406153",
    "Order number 0306406152",
    "Account 19780306406157",
    "ISBN 9780306406157-5",
    "ISBN-10: 9780306406157",
    "ISBN 9780306406157.5",
    "Price 12.9780306406157",
])
def test_pdf_text_rejects_invalid_isbn_or_unrelated_number(text):
    assert _identifiers_from_text(text) == {}


@pytest.mark.parametrize("suffix", ["9780306406157", "(9780306406157)"])
def test_pdf_text_does_not_treat_a_doi_suffix_as_a_separate_isbn(suffix):
    doi = f"10.1234/{suffix}"
    assert _identifiers_from_text(f"DOI: {doi}") == {"doi": doi}


# --- P4b: id-less PDF fallback (register from embedded metadata / filename) --


def _make_pdf(*, title=None, author=None, creation_date=None, text=None) -> bytes:
    """A minimal one-page PDF carrying the given document-info fields."""
    import io

    from pypdf import PdfWriter

    w = PdfWriter()
    page = w.add_blank_page(width=200, height=200)
    if text is not None:
        from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

        font = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        })
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
        })
        content = DecodedStreamObject()
        content.set_data(f"BT /F1 12 Tf 10 100 Td ({text}) Tj ET".encode("ascii"))
        page[NameObject("/Contents")] = content
    meta = {}
    if title is not None:
        meta["/Title"] = title
    if author is not None:
        meta["/Author"] = author
    if creation_date is not None:
        meta["/CreationDate"] = creation_date
    if meta:
        w.add_metadata(meta)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def test_title_from_filename_cleans_and_strips_extension():
    assert _title_from_filename("Tras_la_virtud.pdf") == "Tras la virtud"
    assert _title_from_filename("/var/data/Report.PDF") == "Report"  # path + case
    assert _title_from_filename("e-learning-2020.pdf") == "e-learning-2020"  # hyphens kept
    assert _title_from_filename("") == ""
    assert _title_from_filename("   .pdf") == ""


def test_pdf_embedded_metadata_reads_docinfo():
    pdf = _make_pdf(
        title="Crítica de la razón pura",
        author="Immanuel Kant",
        creation_date="D:20210517093000+02'00'",
    )
    assert _pdf_embedded_metadata(pdf) == {
        "title": "Crítica de la razón pura",
        "author": "Immanuel Kant",
        "year": "2021",
    }


def test_pdf_embedded_metadata_unreadable_is_empty():
    # Not a PDF → best-effort empty dict, never raises.
    assert _pdf_embedded_metadata(b"not a pdf at all") == {}


def test_pdf_fallback_uses_embedded_metadata():
    pdf = _make_pdf(title="Paz por medios pacíficos", author="Johan Galtung",
                    creation_date="D:19960101000000")
    rec = _pdf_fallback_to_recursos(pdf, "Galtung - anything.pdf")
    assert rec["Item Type"] == "document"
    assert rec["Title"] == "Paz por medios pacíficos"
    assert rec["Authors"] == "Galtung, Johan"
    assert rec["Any"] == 1996
    assert rec["Citation Key"] == "galtung1996"


def test_pdf_fallback_multi_author_separators():
    # '<a> and <b> & <c>' must split into three creators.
    pdf = _make_pdf(title="Shared", author="John Smith and Jane Doe & WHO")
    rec = _pdf_fallback_to_recursos(pdf, "x.pdf")
    assert rec["Authors"] == "Smith, John; Doe, Jane; WHO"


def test_pdf_fallback_title_from_filename_when_no_metadata():
    # A scanned book with no document-info: the filename still yields a citable record.
    pdf = _make_pdf()
    rec = _pdf_fallback_to_recursos(pdf, "New_Age.pdf")
    assert rec["Title"] == "New Age"
    assert rec["Item Type"] == "document"
    assert rec["Citation Key"]  # citable even with only a title


def test_pdf_fallback_nothing_derivable_is_empty():
    # No metadata and no filename → nothing to register.
    assert _pdf_fallback_to_recursos(b"garbage", "") == {}


def test_pdf_fallback_keeps_detected_identifiers():
    # DOI detected in the text but the online lookup failed: the id must survive.
    pdf = _make_pdf(title="Some paper")
    rec = _pdf_fallback_to_recursos(pdf, "x.pdf", {"doi": "10.1234/abcd.5678"})
    assert rec["DOI"] == "10.1234/abcd.5678"
    rec = _pdf_fallback_to_recursos(pdf, "x.pdf", {"arxiv": "2103.00020"})
    assert rec["URL"] == "https://arxiv.org/abs/2103.00020"


@pytest.mark.parametrize("has_doi, book_found", [(False, True), (True, True), (False, False)])
def test_pdf_recognition_looks_up_book_and_retains_isbn(monkeypatch, has_doi, book_found):
    import asyncio
    import io
    import json

    from fastapi import UploadFile

    from backend.api import vault_routes
    from backend.domains.vault.citations import lookup_routes

    isbn = "9780306406157"
    book_url = f"https://openlibrary.org/api/books?bibkeys=ISBN:{isbn}&format=json&jscmd=data"
    bne_url = (
        "https://catalogo.bne.es/view/sru/34BNE_INST?version=1.2&operation=searchRetrieve"
        f"&query=alma.isbn%3D%22{isbn}%22&recordSchema=marcxml&maximumRecords=10"
    )
    google_url = f"https://www.googleapis.com/books/v1/volumes?q=isbn%3A{isbn}"
    doi = "10.1234/missing"
    doi_url = f"https://api.crossref.org/works/{doi}"
    calls = []

    def http_get(url):
        calls.append(url)
        if url == book_url and book_found:
            return json.dumps({f"ISBN:{isbn}": {
                "title": "Example Book", "authors": [{"name": "Ada Smith"}],
                "publishers": [{"name": "Example Press"}], "publish_date": "2025",
            }})
        if url == book_url:
            return "{}"
        if url == bne_url:
            return (
                '<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/">'
                '<numberOfRecords>0</numberOfRecords></searchRetrieveResponse>'
            )
        return None

    def google_get(url):
        calls.append(url)
        assert url == google_url
        return '{"totalItems":0}'

    monkeypatch.setattr(lookup_routes, "_google_books_get", google_get)
    monkeypatch.setattr(vault_routes, "_http_get", http_get)
    monkeypatch.setattr(vault_routes, "_existing_citation_keys", set)
    monkeypatch.setattr(vault_routes, "_normalize_suggested_item_type", lambda metadata: metadata)
    text = "ISBN-13: 978-0-306-40615-7"
    if has_doi:
        text = f"DOI: {doi} {text}"
    pdf = UploadFile(io.BytesIO(_make_pdf(text=text)), filename="Example_scan.pdf")
    result = asyncio.run(lookup_routes.recognize_pdf(pdf))

    assert result["identifiers"] == {"isbn": isbn, **({"doi": doi} if has_doi else {})}
    expected_calls = [doi_url, book_url] if has_doi else [book_url]
    if not book_found:
        expected_calls.extend((bne_url, google_url))
    assert calls == expected_calls
    assert result["error"] is None
    suggested = result["suggested"]
    assert suggested["ISBN"] == isbn
    if book_found:
        assert result["source"] == "openlibrary"
        assert suggested["Item Type"] == "book"
        assert suggested["Title"] == "Example Book"
        assert suggested["Autoría"][0]["cognom1"] == "Smith"
        assert suggested["Editorial"] == "Example Press"
        assert suggested["Any"] == 2025
    else:
        assert result["source"] == "pdf"
        assert suggested["Title"] == "Example scan"


@pytest.mark.parametrize("scenario", [
    "clear", "multiple", "no_author", "truncated", "wrong_author", "wrong_author_order",
    "no_match", "unavailable", "incomplete_response",
])
def test_pdf_recognition_searches_title_and_author_and_preserves_edition_choices(monkeypatch, scenario):
    import asyncio
    import io
    import json
    from http.client import IncompleteRead
    from urllib.parse import parse_qs, urlsplit

    from fastapi import UploadFile

    from backend.api import vault_routes
    from backend.domains.vault.citations.lookup_routes import recognize_pdf

    edition = {
        "key": "/books/OL123M", "title": "El jardí blau", "author_name": ["Ada Smith"],
        "publisher": ["Example Press"], "publish_date": ["2025"], "isbn": ["9780306406157"],
        "language": ["cat"], "physical_format": "Paperback", "cover_i": 42,
    }
    docs = [] if scenario == "no_match" else [edition]
    if scenario == "multiple":
        docs.append({**edition, "key": "/books/OL456M", "publisher": ["Other Press"], "publish_date": ["1999"]})
    if scenario == "wrong_author":
        docs[0] = {**edition, "author_name": ["Sam Jones"]}
    if scenario == "wrong_author_order":
        docs[0] = {**edition, "author_name": ["Smith Ada"]}
    calls = []

    def http_get(url):
        parts = urlsplit(url)
        assert (parts.netloc, parts.path) == ("openlibrary.org", "/search/editions.json")
        calls.append(parse_qs(parts.query)["q"][0])
        if scenario == "unavailable":
            return None
        if scenario == "incomplete_response":
            raise IncompleteRead(b'{"docs": [', 42)
        return json.dumps({"numFoundExact": True, "numFound": 40 if scenario == "truncated" else len(docs), "docs": docs})

    monkeypatch.setattr(vault_routes, "_http_get", http_get)
    monkeypatch.setattr(vault_routes, "_existing_citation_keys", set)
    monkeypatch.setattr(vault_routes, "_normalize_suggested_item_type", lambda metadata: metadata)
    data = _make_pdf(title="El jardí blau", author=None if scenario == "no_author" else "Smith, Ada")
    result = asyncio.run(recognize_pdf(UploadFile(io.BytesIO(data), filename="example.pdf")))

    expected_query = 'title:"el jardi blau"'
    if scenario != "no_author":
        expected_query += ' AND author_name:"smith"'
    assert calls == [expected_query]
    assert result["identifiers"] == {} and result["error"] is None
    suggested = result["suggested"]
    if scenario == "clear":
        assert result["source"] == "openlibrary" and "candidates" not in result
    else:
        assert result["source"] == "pdf" and suggested["Item Type"] == "document"
        if scenario in {"wrong_author", "wrong_author_order", "no_match", "unavailable", "incomplete_response"}:
            assert "candidates" not in result
            return
        candidates = result["candidates"]
        assert [candidate["id"] for candidate in candidates] == (["/books/OL123M", "/books/OL456M"] if scenario == "multiple" else ["/books/OL123M"])
        if scenario == "multiple":
            assert candidates[1]["suggested"]["Any"] == 1999
        suggested = candidates[0]["suggested"]
    assert suggested["Item Type"] == "book" and suggested["ISBN"] == "9780306406157"
    assert suggested["Title"] == "El jardí blau" and suggested["Any"] == 2025
    assert suggested["Editorial"] == "Example Press" and suggested["Autoría"][0]["cognom1"] == "Smith"
    assert suggested["URL"] == "https://openlibrary.org/books/OL123M"


# --- P2: Zotero item mapping (translation-server) -------------------------


def test_zotero_creators():
    creators = [
        {"firstName": "Sherry", "lastName": "Turkle", "creatorType": "author"},
        {"firstName": "Ed", "lastName": "Itor", "creatorType": "editor"},  # ignorat
        {"name": "World Health Organization", "creatorType": "author"},
    ]
    assert _zotero_creators_to_authors(creators) == "Turkle, Sherry; World Health Organization"


def test_zotero_item_mapping_and_citable():
    item = {
        "itemType": "journalArticle",
        "title": "Reclaiming Conversation",
        "creators": [{"firstName": "Sherry", "lastName": "Turkle", "creatorType": "author"}],
        "date": "2015-10-06",
        "publicationTitle": "Tech Review",
        "volume": "5",
        "issue": "2",
        "pages": "10-20",
        "DOI": "10.5/xyz",
        "ISSN": "1234-5678",
        "url": "https://example.com/x",
        "language": "en",
    }
    out = _zotero_item_to_recursos(item)
    assert out["Item Type"] == "journalArticle"
    assert out["Title"] == "Reclaiming Conversation"
    assert out["Authors"] == "Turkle, Sherry"
    assert out["Any"] == 2015
    assert out["Llibre/Revista"] == "Tech Review"
    assert out["Volum"] == "5"
    assert out["Pàgines"] == "10-20"
    assert out["DOI"] == "10.5/xyz"
    assert out["URL"] == "https://example.com/x"
    assert generate_citation_key(out["Authors"], out["Any"]) == "turkle2015"


def test_zotero_item_book_container():
    item = {"itemType": "bookSection", "title": "A chapter", "bookTitle": "The Book", "date": "1999"}
    out = _zotero_item_to_recursos(item)
    assert out["Item Type"] == "bookSection"
    assert out["Llibre/Revista"] == "The Book"
    assert out["Any"] == 1999


# --- Create-from-source: Authors (text) → Autoría (structured) --------------

from backend.api.vault_routes import (  # noqa: E402
    _fill_autoria_from_authors,
    _reference_autoria_prop,
)
from backend.services.reference_names import parse_reference_authors  # noqa: E402

_AUTORIA_TABLE = {
    "id": "tbl-ref",
    "properties": [
        {"id": "fld_00000001", "name": "Autoría", "type": "autoria"},
        {"id": "fld_00000002", "name": "Authors", "type": "text"},
        {"id": "fld_00000003", "name": "Title", "type": "title"},
    ],
}


def test_authors_string_to_autoria_single_surname():
    assert parse_reference_authors("Turing, Alan M.") == [
        {"nom": "Alan M.", "cognom1": "Turing", "cognom2": ""}
    ]


def test_authors_string_to_autoria_two_surnames():
    assert parse_reference_authors("García Fernández, Ismael") == [
        {"nom": "Ismael", "cognom1": "García", "cognom2": "Fernández"}
    ]


def test_authors_string_to_autoria_multiple():
    out = parse_reference_authors("Turing, Alan; Turkle, Sherry")
    assert out == [
        {"nom": "Alan", "cognom1": "Turing", "cognom2": ""},
        {"nom": "Sherry", "cognom1": "Turkle", "cognom2": ""},
    ]


def test_authors_string_to_autoria_institution_no_comma():
    assert parse_reference_authors("WHO") == [
        {"nom": "", "cognom1": "WHO", "cognom2": ""}
    ]


def test_authors_string_to_autoria_empty():
    assert parse_reference_authors("") == []
    assert parse_reference_authors(None) == []


def test_reference_autoria_prop_detection():
    assert _reference_autoria_prop(_AUTORIA_TABLE)["name"] == "Autoría"
    assert _reference_autoria_prop({"properties": [{"name": "Authors", "type": "text"}]}) is None
    assert _reference_autoria_prop(None) is None


def test_fill_autoria_routes_authors_to_structured(monkeypatch):
    monkeypatch.setattr("backend.api.vault_routes.get_reference_table_id", lambda: "tbl-ref")
    table = {"properties": [prop for prop in _AUTORIA_TABLE["properties"] if prop["name"] != "Authors"]}
    md = {"table_id": "tbl-ref", "Authors": "Turing, Alan M.", "Title": "X"}
    out = _fill_autoria_from_authors(md, table)
    assert out["Autoría"] == [{"nom": "Alan M.", "cognom1": "Turing", "cognom2": ""}]
    # Consume the compatibility alias when the table has no such column.
    assert "Authors" not in out


def test_fill_autoria_preserves_registered_authors_text(monkeypatch):
    monkeypatch.setattr("backend.api.vault_routes.get_reference_table_id", lambda: "tbl-ref")
    author = {"nom": "Alan M.", "cognom1": "Turing", "cognom2": ""}
    out = _fill_autoria_from_authors({"table_id": "tbl-ref", "Autoría": [author], "Authors": "Turing, Alan M."}, _AUTORIA_TABLE)
    assert out["Autoría"] == [author]
    assert out["Authors"] == "Turing, Alan M."


@pytest.mark.parametrize("name,field_type,value", [
    ("Autoría", "text", "Turing, Alan M."),
    ("Autoría", "autoria", [{"nom": "Alan M.", "cognom1": "Turing", "cognom2": ""}]),
    ("Authors", "text", "Turing, Alan M."),
])
def test_fill_autoria_preserves_exact_match_when_an_equivalent_column_is_registered(monkeypatch, name, field_type, value):
    monkeypatch.setattr("backend.api.vault_routes.get_reference_table_id", lambda: "tbl-ref")
    table = {"properties": [{"name": "Autora", "type": "autoria"}, {"name": name, "type": field_type}]}
    metadata = {"table_id": "tbl-ref", name: value}
    out = _fill_autoria_from_authors(metadata, table)
    assert out[name] == value
    assert "Autora" not in out


def test_fill_autoria_noop_when_not_reference_table(monkeypatch):
    monkeypatch.setattr("backend.api.vault_routes.get_reference_table_id", lambda: "other-tbl")
    md = {"table_id": "tbl-ref", "Authors": "Turing, Alan M."}
    out = _fill_autoria_from_authors(md, _AUTORIA_TABLE)
    assert out.get("Authors") == "Turing, Alan M."
    assert "Autoría" not in out


def test_fill_autoria_noop_when_no_autoria_field(monkeypatch):
    monkeypatch.setattr("backend.api.vault_routes.get_reference_table_id", lambda: "tbl-ref")
    table = {"id": "tbl-ref", "properties": [{"name": "Authors", "type": "text"}]}
    md = {"table_id": "tbl-ref", "Authors": "Turing, Alan M."}
    out = _fill_autoria_from_authors(md, table)
    assert out.get("Authors") == "Turing, Alan M."


def test_fill_autoria_preserves_existing_value(monkeypatch):
    monkeypatch.setattr("backend.api.vault_routes.get_reference_table_id", lambda: "tbl-ref")
    existing = [{"nom": "Sherry", "cognom1": "Turkle", "cognom2": ""}]
    md = {"table_id": "tbl-ref", "Autoría": existing, "Authors": "Turing, Alan M."}
    out = _fill_autoria_from_authors(md, _AUTORIA_TABLE)
    # Does not overwrite a value the caller already provided.
    assert out["Autoría"] == existing
    assert out["Authors"] == "Turing, Alan M."


def test_fill_canonical_autoria_consumes_import_aliases(monkeypatch):
    monkeypatch.setattr("backend.api.vault_routes.get_reference_table_id", lambda: "tbl-ref")
    table = {"properties": [
        {"name": "Authors", "type": "text"},
        {"name": "Custom author", "type": "autoria", "config": {"citation_role": "author"}},
        {"name": "Autoría", "type": "autoria"},
        {"name": "Autoria", "type": "autoria"},
    ]}
    author = {"nom": "Encarnación", "cognom1": "López", "cognom2": ""}
    for source in (
        {"Authors": "López, Encarnación"},
        {"Autoría": "López,Encarnación"},
        {"Autoría": " ", "Authors": "López, Encarnación"},
        {"Autoría": [author], "Authors": "López, Encarnación"},
    ):
        metadata = _fill_autoria_from_authors({"table_id": "tbl-ref", **source}, table)
        assert metadata["Autoria"] == [author]
        assert "Autoría" not in metadata
        assert "Authors" not in metadata
        assert _fill_autoria_from_authors(metadata, table) == metadata

    assert "Custom author" not in metadata
    resolved_alias = _fill_autoria_from_authors({"table_id": "tbl-ref", "Autoria": "López, Encarnación"}, table)
    assert resolved_alias["Autoria"] == [author]
    conflicting = _fill_autoria_from_authors(
        {"table_id": "tbl-ref", "Autoría": [author], "Authors": "Different, Name"}, table,
    )
    assert conflicting["Authors"] == "Different, Name"

    from backend.services.references_io import parse_bibtex, parse_ris

    bibtex = '@book{who, title={Guide}, author={{World Health Organization; Official Committee}}, year={2020}}'
    ris = 'TY  - BOOK\nTI  - Guide\nAU  - Smith,John\nER  -\n'
    for imported, expected_author in (
        (parse_bibtex(bibtex)[0], {"nom": "World Health Organization; Official Committee", "cognom1": "", "cognom2": ""}),
        (parse_ris(ris)[0], {"nom": "John", "cognom1": "Smith", "cognom2": ""}),
    ):
        saved = _fill_autoria_from_authors({"table_id": "tbl-ref", **imported}, table)
        assert saved["Autoria"] == [expected_author]
        assert "Authors" not in saved

    from dataclasses import replace

    from backend.api import vault_routes
    from backend.domains.vault.api.core_routes import _prepare_create_table_metadata

    alias_table = {"properties": [{"name": "Autoria", "type": "autoria", "aliases": ["Authors", "Autoría"]}]}
    monkeypatch.setattr(vault_routes, "table_metadata_dependencies", replace(
        vault_routes.table_metadata_dependencies, table_by_id=lambda _table_id: alias_table,
    ))
    stored, _ = _prepare_create_table_metadata({"table_id": "tbl-ref", **parse_bibtex(bibtex)[0]})
    assert stored["Autoria"] == [{"nom": "World Health Organization; Official Committee", "cognom1": "", "cognom2": ""}]
    assert not ({"Authors", "Autoría"} & stored.keys())
