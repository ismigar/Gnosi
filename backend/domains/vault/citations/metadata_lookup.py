"""Read-only metadata resolution for external reference identifiers."""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Literal, TypedDict, cast
from urllib.parse import urlencode
from xml.etree.ElementTree import Element, ParseError

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from backend.domains.vault.citations.cover_metadata import (
    add_page_cover,
    html_cover,
    image_url,
    openlibrary_cover,
)

from backend.domains.vault.citations.normalizers.names import (
    pubmed_name_to_creator,
    split_full_name,
)
from backend.services.zotero_to_recursos_mapper import zotero_item_to_recursos

Metadata = dict[str, object]
LookupSource = Literal["crossref", "arxiv", "pubmed", "openlibrary", "bne", "googlebooks", "url"]


class LookupResponse(TypedDict):
    """Stable response returned by the metadata lookup endpoint."""

    source: LookupSource | None
    identifier: str | None
    suggested: Metadata
    error: str | None


@dataclass(frozen=True)
class MetadataLookupDependencies:
    """Provider, normalization, and citation-key ports used by lookup."""

    normalize_doi: Callable[[str], str | None]
    normalize_arxiv: Callable[[str], str | None]
    normalize_pmid: Callable[[str], str | None]
    normalize_isbn: Callable[[str], str | None]
    http_get: Callable[[str], str | None]
    http_get_public: Callable[[str], str | None]
    google_books_get: Callable[[str], str | None]
    crossref_to_metadata: Callable[[Metadata], Metadata]
    arxiv_to_metadata: Callable[[str], Metadata]
    pubmed_to_metadata: Callable[[Metadata], Metadata]
    openlibrary_to_metadata: Callable[[Metadata], Metadata]
    html_to_metadata: Callable[[str, str], Metadata]
    inject_citation_key: Callable[[Metadata], Metadata]
    normalize_item_type: Callable[[Metadata], Metadata]


def _json_object(body: str) -> Metadata | None:
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError:
        return None
    return cast(Metadata, parsed) if isinstance(parsed, dict) else None


def _suggested(metadata: Metadata, dependencies: MetadataLookupDependencies) -> Metadata:
    with_key = dependencies.inject_citation_key(metadata)
    return dependencies.normalize_item_type(with_key)


def _failure(source: LookupSource, identifier: str, error: str) -> LookupResponse:
    return {
        "source": source,
        "identifier": identifier,
        "suggested": {},
        "error": error,
    }


async def _lookup_crossref(
    doi: str,
    dependencies: MetadataLookupDependencies,
) -> LookupResponse:
    body = await asyncio.to_thread(
        dependencies.http_get,
        f"https://api.crossref.org/works/{doi}",
    )
    parsed = _json_object(body) if body else None
    work = parsed.get("message") if parsed else None
    if isinstance(work, dict) and work:
        suggested = _suggested(dependencies.crossref_to_metadata(cast(Metadata, work)), dependencies)
        resource = work.get("resource")
        primary = resource.get("primary") if isinstance(resource, dict) else None
        page_url = primary.get("URL") if isinstance(primary, dict) else None
        await asyncio.to_thread(
            add_page_cover, suggested, page_url or work.get("URL"), dependencies.http_get_public,
        )
        return {
            "source": "crossref",
            "identifier": doi,
            "suggested": suggested,
            "error": None,
        }
    return _failure("crossref", doi, "CrossRef returned no valid data")


async def _lookup_arxiv(
    arxiv_id: str,
    dependencies: MetadataLookupDependencies,
) -> LookupResponse:
    body = await asyncio.to_thread(
        dependencies.http_get,
        f"http://export.arxiv.org/api/query?id_list={arxiv_id}",
    )
    suggested = _suggested(dependencies.arxiv_to_metadata(body), dependencies) if body else {}
    if suggested:
        await asyncio.to_thread(
            add_page_cover, suggested, suggested.get("URL"), dependencies.http_get_public,
        )
        return {
            "source": "arxiv",
            "identifier": arxiv_id,
            "suggested": suggested,
            "error": None,
        }
    return _failure("arxiv", arxiv_id, "arXiv returned no data")


async def _lookup_pubmed(
    pmid: str,
    dependencies: MetadataLookupDependencies,
) -> LookupResponse:
    body = await asyncio.to_thread(
        dependencies.http_get,
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
        f"esummary.fcgi?db=pubmed&id={pmid}&retmode=json&version=2.0",
    )
    parsed = _json_object(body) if body else None
    result = parsed.get("result") if parsed else None
    document = result.get(pmid) if isinstance(result, dict) else None
    if isinstance(document, dict) and document and not document.get("error"):
        suggested = _suggested(dependencies.pubmed_to_metadata(cast(Metadata, document)), dependencies)
        await asyncio.to_thread(
            add_page_cover, suggested, suggested.get("URL"), dependencies.http_get_public,
        )
        return {
            "source": "pubmed",
            "identifier": pmid,
            "suggested": suggested,
            "error": None,
        }
    return _failure("pubmed", pmid, "PubMed returned no data")


async def _lookup_openlibrary(
    isbn: str,
    dependencies: MetadataLookupDependencies,
) -> LookupResponse:
    body = await asyncio.to_thread(
        dependencies.http_get,
        f"https://openlibrary.org/api/books?bibkeys=ISBN:{isbn}&format=json&jscmd=data",
    )
    parsed = _json_object(body) if body else None
    if parsed is None:
        return _failure("openlibrary", isbn, "isbn_lookup_unavailable")
    book = parsed.get(f"ISBN:{isbn}")
    if isinstance(book, dict) and book:
        suggested = _suggested(dependencies.openlibrary_to_metadata(cast(Metadata, book)), dependencies)
        cover = openlibrary_cover(book)
        if cover:
            suggested.setdefault("cover", cover)
        return {
            "source": "openlibrary",
            "identifier": isbn,
            "suggested": suggested,
            "error": None,
        }
    return _failure("openlibrary", isbn, "isbn_no_match")


_MARC = {"marc": "http://www.loc.gov/MARC21/slim"}
_SRU = {"sru": "http://www.loc.gov/zing/srw/"}


def _marc_values(record: Element, field: str, subfield: str) -> list[str]:
    path = f'marc:datafield[@tag="{field}"]/marc:subfield[@code="{subfield}"]'
    return [node.text.strip() for node in record.findall(path, _MARC) if node.text]


def _bne_book(record: Element, isbn: str) -> Metadata | None:
    if not any(
        re.sub(r"[-\s]", "", value).upper() == isbn
        for value in _marc_values(record, "020", "a")
    ):
        return None
    titles = _marc_values(record, "245", "a")
    if not titles:
        return None
    title = titles[0].rstrip(" /:")
    subtitles = _marc_values(record, "245", "b")
    if not title:
        return None
    if subtitles:
        title = f"{title}: {subtitles[0].rstrip(' /')}"
    return {
        "itemType": "book",
        "title": title,
        "creators": [
            creator for name in _marc_values(record, "100", "a")
            if (creator := pubmed_name_to_creator(name.rstrip(",")))
        ],
        "publisher": next(iter(_marc_values(record, "264", "b") or _marc_values(record, "260", "b")), None),
        "date": next(iter(_marc_values(record, "264", "c") or _marc_values(record, "260", "c")), None),
        "ISBN": isbn,
    }


async def _lookup_bne(isbn: str, dependencies: MetadataLookupDependencies) -> LookupResponse:
    query = urlencode({
        "version": "1.2",
        "operation": "searchRetrieve",
        "query": f'alma.isbn="{isbn}"',
        "recordSchema": "marcxml",
        "maximumRecords": 10,
    })
    body = await asyncio.to_thread(
        dependencies.http_get, f"https://catalogo.bne.es/view/sru/34BNE_INST?{query}",
    )
    if not body:
        return _failure("bne", isbn, "isbn_lookup_unavailable")
    try:
        root = ElementTree.fromstring(body)
    except (ParseError, DefusedXmlException):
        return _failure("bne", isbn, "isbn_lookup_unavailable")
    if root.find("sru:numberOfRecords", _SRU) is None or root.find("sru:diagnostics", _SRU) is not None:
        return _failure("bne", isbn, "isbn_lookup_unavailable")
    for record in root.findall(".//marc:record", _MARC):
        book = _bne_book(record, isbn)
        if book:
            suggested = _suggested(zotero_item_to_recursos(book), dependencies)
            return {"source": "bne", "identifier": isbn, "suggested": suggested, "error": None}
    return _failure("bne", isbn, "isbn_no_match")


async def _lookup_google_books(
    isbn: str,
    dependencies: MetadataLookupDependencies,
) -> LookupResponse:
    query = urlencode({"q": f"isbn:{isbn}"})
    body = await asyncio.to_thread(
        dependencies.google_books_get,
        f"https://www.googleapis.com/books/v1/volumes?{query}",
    )
    parsed = _json_object(body) if body else None
    if parsed is None or "error" in parsed or not isinstance(parsed.get("totalItems"), int):
        return _failure("googlebooks", isbn, "isbn_lookup_unavailable")
    volumes = parsed.get("items")
    for volume in volumes if isinstance(volumes, list) else []:
        info = volume.get("volumeInfo") if isinstance(volume, dict) else None
        if not isinstance(info, dict):
            continue
        identifiers = info.get("industryIdentifiers")
        if not isinstance(identifiers, list) or not any(
            isinstance(entry, dict)
            and entry.get("type") == f"ISBN_{len(isbn)}"
            and entry.get("identifier") == isbn
            for entry in identifiers
        ):
            continue
        title = info.get("title")
        if not isinstance(title, str) or not title.strip():
            continue
        authors = info.get("authors")
        creators = [
            creator for author in (authors if isinstance(authors, list) else [])
            if isinstance(author, str) and (creator := split_full_name(author))
        ]
        item = {
            "itemType": "book",
            "title": title,
            "creators": creators,
            "publisher": info.get("publisher"),
            "date": info.get("publishedDate"),
            "numPages": info.get("pageCount"),
            "language": info.get("language"),
            "ISBN": isbn,
        }
        suggested = _suggested(zotero_item_to_recursos(item), dependencies)
        images = info.get("imageLinks")
        if isinstance(images, dict) and (cover := image_url(images.get("thumbnail"))):
            suggested["cover"] = cover
        return {"source": "googlebooks", "identifier": isbn, "suggested": suggested, "error": None}
    return _failure("googlebooks", isbn, "isbn_no_match")


async def _lookup_url(
    url: str,
    dependencies: MetadataLookupDependencies,
) -> LookupResponse:
    body = await asyncio.to_thread(dependencies.http_get_public, url)
    if body:
        suggested = _suggested(dependencies.html_to_metadata(body, url), dependencies)
        cover = html_cover(body, url)
        if cover:
            suggested.setdefault("cover", cover)
        return {
            "source": "url",
            "identifier": url,
            "suggested": suggested,
            "error": None,
        }
    return _failure("url", url, "Could not download the page")


async def resolve_metadata(
    payload: Mapping[str, object],
    dependencies: MetadataLookupDependencies,
) -> LookupResponse:
    """Resolve one identifier using the established provider priority."""
    raw_url = cast(str, payload.get("url") or "")
    url = raw_url.strip()
    doi = dependencies.normalize_doi(cast(str, payload.get("doi") or ""))
    doi = doi or dependencies.normalize_doi(raw_url)
    arxiv_id = dependencies.normalize_arxiv(cast(str, payload.get("arxiv") or ""))
    arxiv_id = arxiv_id or dependencies.normalize_arxiv(raw_url)
    pmid = dependencies.normalize_pmid(cast(str, payload.get("pmid") or ""))
    isbn = dependencies.normalize_isbn(cast(str, payload.get("isbn") or ""))

    if doi:
        return await _lookup_crossref(doi, dependencies)
    if arxiv_id:
        return await _lookup_arxiv(arxiv_id, dependencies)
    if pmid:
        return await _lookup_pubmed(pmid, dependencies)
    if isbn:
        unavailable = False
        for lookup in (_lookup_openlibrary, _lookup_bne, _lookup_google_books):
            result = await lookup(isbn, dependencies)
            if result["error"] is None:
                return result
            unavailable |= result["error"] == "isbn_lookup_unavailable"
        return {
            "source": None,
            "identifier": isbn,
            "suggested": {},
            "error": "isbn_lookup_unavailable" if unavailable else "isbn_no_match",
        }
    if url.startswith(("http://", "https://")):
        return await _lookup_url(url, dependencies)
    return {
        "source": None,
        "identifier": None,
        "suggested": {},
        "error": "No valid identifier (DOI/arXiv/PMID/ISBN/URL)",
    }


__all__ = [
    "LookupResponse",
    "Metadata",
    "MetadataLookupDependencies",
    "resolve_metadata",
]
