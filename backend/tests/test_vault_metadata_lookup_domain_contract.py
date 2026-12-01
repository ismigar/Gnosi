"""Behavior and architecture contracts for reference metadata lookup."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from backend.domains.vault.citations import metadata_lookup, reference_configuration


def _dependencies(
    responses: dict[str, str | None],
    calls: list[str],
) -> metadata_lookup.MetadataLookupDependencies:
    def http_get(url: str) -> str | None:
        calls.append(url)
        return responses.get(url)

    def http_get_public(url: str) -> str | None:
        calls.append(f"public:{url}")
        return responses.get(f"public:{url}")

    return metadata_lookup.MetadataLookupDependencies(
        normalize_doi=lambda raw: raw.removeprefix("doi:") if raw.startswith("doi:") else None,
        normalize_arxiv=lambda raw: (
            raw.removeprefix("arxiv:") if raw.startswith("arxiv:") else None
        ),
        normalize_pmid=lambda raw: raw.removeprefix("pmid:") if raw.startswith("pmid:") else None,
        normalize_isbn=lambda raw: raw.removeprefix("isbn:") if raw.startswith("isbn:") else None,
        http_get=http_get,
        http_get_public=http_get_public,
        google_books_get=http_get,
        crossref_to_metadata=lambda work: {"Title": work["title"]},
        arxiv_to_metadata=lambda body: {"Title": body},
        pubmed_to_metadata=lambda document: {"Title": document["title"]},
        openlibrary_to_metadata=lambda book: {"Title": book["title"]},
        html_to_metadata=lambda body, url: {"Title": body, "URL": url},
        inject_citation_key=lambda metadata: {**metadata, "Citation Key": "stable-key"},
        normalize_item_type=lambda metadata: {**metadata, "Item Type": "document"},
    )


def test_lookup_preserves_identifier_priority_and_normalizes_suggestion() -> None:
    calls: list[str] = []
    doi_url = "https://api.crossref.org/works/10.1/example"
    dependencies = _dependencies(
        {doi_url: json.dumps({"message": {"title": "CrossRef title"}})},
        calls,
    )

    result = asyncio.run(
        metadata_lookup.resolve_metadata(
            {
                "doi": "doi:10.1/example",
                "arxiv": "arxiv:2401.00001",
                "pmid": "pmid:123",
                "isbn": "isbn:9780000000000",
            },
            dependencies,
        )
    )

    assert result == {
        "source": "crossref",
        "identifier": "10.1/example",
        "suggested": {
            "Title": "CrossRef title",
            "Citation Key": "stable-key",
            "Item Type": "document",
        },
        "error": None,
    }
    assert calls == [doi_url]


def test_lookup_uses_ssrf_hardened_port_for_user_url() -> None:
    calls: list[str] = []
    url = "https://example.test/article"
    dependencies = _dependencies({f"public:{url}": "HTML title"}, calls)

    result = asyncio.run(metadata_lookup.resolve_metadata({"url": url}, dependencies))

    assert result["source"] == "url"
    assert result["identifier"] == url
    assert result["suggested"]["URL"] == url
    assert calls == [f"public:{url}"]


def test_lookup_returns_provider_specific_error_for_malformed_response() -> None:
    calls: list[str] = []
    doi_url = "https://api.crossref.org/works/10.1/broken"
    dependencies = _dependencies({doi_url: "not-json"}, calls)

    result = asyncio.run(metadata_lookup.resolve_metadata({"doi": "doi:10.1/broken"}, dependencies))

    assert result == {
        "source": "crossref",
        "identifier": "10.1/broken",
        "suggested": {},
        "error": "CrossRef returned no valid data",
    }


def test_lookup_rejects_payload_without_supported_identifier() -> None:
    result = asyncio.run(metadata_lookup.resolve_metadata({}, _dependencies({}, [])))

    assert result["source"] is None
    assert result["identifier"] is None
    assert result["suggested"] == {}
    assert result["error"] == "No valid identifier (DOI/arXiv/PMID/ISBN/URL)"


def test_metadata_lookup_domain_does_not_import_http_facade() -> None:
    for module in (metadata_lookup, reference_configuration):
        source_path = Path(module.__file__ or "")
        assert source_path.is_file()
        assert "backend.api.vault_routes" not in source_path.read_text(encoding="utf-8")


def test_isbn_lookup_includes_real_edition_cover() -> None:
    url = "https://openlibrary.org/api/books?bibkeys=ISBN:9780306406157&format=json&jscmd=data"
    cover = "https://covers.openlibrary.org/b/id/42-L.jpg"
    dependencies = _dependencies({url: json.dumps({"ISBN:9780306406157": {
        "title": "Book", "cover": {"large": cover},
    }})}, [])
    result = asyncio.run(metadata_lookup.resolve_metadata({"isbn": "isbn:9780306406157"}, dependencies))
    assert result["suggested"]["cover"] == cover
    assert result["suggested"]["Citation Key"] == "stable-key"


def test_doi_lookup_uses_primary_publisher_page_for_cover() -> None:
    calls: list[str] = []
    doi_url = "https://api.crossref.org/works/10.1/cover"
    publisher = "https://publisher.example/article"
    dependencies = _dependencies({
        doi_url: json.dumps({"message": {
            "title": "Paper", "URL": "https://doi.org/10.1/cover",
            "resource": {"primary": {"URL": publisher}},
        }}),
        f"public:{publisher}": '<meta property="og:image" content="/paper.jpg">',
    }, calls)
    result = asyncio.run(metadata_lookup.resolve_metadata({"doi": "doi:10.1/cover"}, dependencies))
    assert result["suggested"]["cover"] == "https://publisher.example/paper.jpg"
    assert result["suggested"]["Title"] == "Paper"
    assert calls == [doi_url, f"public:{publisher}"]


def test_url_cover_reuses_downloaded_html() -> None:
    calls: list[str] = []
    url = "https://example.org/report"
    dependencies = _dependencies({
        f"public:{url}": '<meta name="twitter:image" content="/report.png">',
    }, calls)
    result = asyncio.run(metadata_lookup.resolve_metadata({"url": url}, dependencies))
    assert result["suggested"]["cover"] == "https://example.org/report.png"
    assert calls == [f"public:{url}"]


@pytest.mark.parametrize("publication_field", ["264", "260"])
def test_isbn_lookup_falls_back_to_bne_without_calling_google_books(publication_field: str) -> None:
    isbn = "9788408301073"
    open_library = f"https://openlibrary.org/api/books?bibkeys=ISBN:{isbn}&format=json&jscmd=data"
    bne = (
        "https://catalogo.bne.es/view/sru/34BNE_INST?version=1.2&operation=searchRetrieve"
        f"&query=alma.isbn%3D%22{isbn}%22&recordSchema=marcxml&maximumRecords=10"
    )
    marc = f"""
    <searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/">
      <numberOfRecords>1</numberOfRecords>
      <records><record><recordData><record xmlns="http://www.loc.gov/MARC21/slim">
        <datafield tag="020"><subfield code="a">978-84-08-30107-3</subfield></datafield>
        <datafield tag="100"><subfield code="a">López, Encarnación</subfield></datafield>
        <datafield tag="245"><subfield code="a">Adiós a la ansiedad</subfield></datafield>
        <datafield tag="{publication_field}"><subfield code="b">Zenith</subfield><subfield code="c">2025</subfield></datafield>
      </record></recordData></record></records>
    </searchRetrieveResponse>
    """
    calls: list[str] = []
    dependencies = _dependencies({open_library: "{}", bne: marc}, calls)

    result = asyncio.run(metadata_lookup.resolve_metadata({"isbn": f"isbn:{isbn}"}, dependencies))

    assert result["source"] == "bne"
    assert result["error"] is None
    assert result["suggested"]["Title"] == "Adiós a la ansiedad"
    assert result["suggested"]["Authors"] == "López, Encarnación"
    assert result["suggested"]["ISBN"] == isbn
    assert result["suggested"]["Editorial"] == "Zenith"
    assert result["suggested"]["Any"] == 2025
    assert calls == [open_library, bne]


def test_google_books_requires_exact_edition_and_distinguishes_unavailable_catalog() -> None:
    from urllib.parse import urlencode

    isbn = "9788408301073"
    open_library = f"https://openlibrary.org/api/books?bibkeys=ISBN:{isbn}&format=json&jscmd=data"
    bne_query = urlencode({
        "version": "1.2", "operation": "searchRetrieve", "query": f'alma.isbn="{isbn}"',
        "recordSchema": "marcxml", "maximumRecords": 10,
    })
    bne = f"https://catalogo.bne.es/view/sru/34BNE_INST?{bne_query}"
    google = f"https://www.googleapis.com/books/v1/volumes?q=isbn%3A{isbn}"
    empty_sru = (
        '<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/">'
        '<numberOfRecords>0</numberOfRecords></searchRetrieveResponse>'
    )
    wrong = {"volumeInfo": {"title": "Ebook", "industryIdentifiers": [
        {"type": "ISBN_13", "identifier": "9788408304722"},
    ]}}
    exact = {"volumeInfo": {"title": "Print edition", "industryIdentifiers": [
        {"type": "ISBN_13", "identifier": isbn},
    ]}}
    responses = {open_library: "{}", bne: empty_sru, google: json.dumps({"totalItems": 2, "items": [wrong, exact]})}
    calls: list[str] = []
    dependencies = _dependencies(responses, calls)
    payload = {"isbn": f"isbn:{isbn}"}

    result = asyncio.run(metadata_lookup.resolve_metadata(payload, dependencies))
    assert result["source"] == "googlebooks"
    assert result["suggested"]["Title"] == "Print edition"
    assert calls == [open_library, bne, google]

    responses[google] = json.dumps({"totalItems": 1, "items": [wrong]})
    assert asyncio.run(metadata_lookup.resolve_metadata(payload, dependencies))["error"] == "isbn_no_match"

    responses[bne] = '<!DOCTYPE xml [<!ENTITY bad "unsafe">]><xml>&bad;</xml>'
    assert (
        asyncio.run(metadata_lookup.resolve_metadata(payload, dependencies))["error"]
        == "isbn_lookup_unavailable"
    )
