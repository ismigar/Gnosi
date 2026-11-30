"""Find Open Library editions from PDF bibliographic metadata."""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from http.client import HTTPException
from urllib.parse import urlencode

from backend.domains.vault.citations.normalizers.identifiers import find_isbn_in_text

Metadata = dict[str, object]
_LIMIT = 20
_API = "https://openlibrary.org/search/editions.json"
_FIELDS = "key,title,subtitle,author_name,publish_date,publisher,isbn,language,cover_i,physical_format"
_BOOK_KEY = re.compile(r"/books/OL[0-9]+M")
_GENERIC_TITLES = {"document", "untitled", "pdf", "scan", "microsoft word"}


@dataclass(frozen=True)
class PdfBookEdition:
    key: str
    metadata: Metadata
    author_matches: bool


@dataclass(frozen=True)
class PdfBookSearch:
    editions: list[PdfBookEdition]
    complete: bool

    def clear_match(self) -> PdfBookEdition | None:
        if self.complete and len(self.editions) == 1 and self.editions[0].author_matches:
            return self.editions[0]
        return None


def _words(value: str) -> list[str]:
    text = unicodedata.normalize("NFKD", value.casefold())
    return re.findall(r"[^\W_]+", "".join(char for char in text if not unicodedata.combining(char)))


def _author_key(name: str) -> tuple[str, ...]:
    family, separator, given = name.partition(",")
    return tuple(_words(f"{given} {family}" if separator else name))


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _texts(value: object) -> list[str]:
    values = value if isinstance(value, list) else [value]
    return [text for item in values if (text := _text(item))]


def _first(value: object) -> str:
    return next(iter(_texts(value)), "")


def _edition_metadata(edition: Metadata, key: str, title: str, subtitle: str, authors: list[str]) -> Metadata:
    subtitle_words = _words(subtitle)
    title_includes_subtitle = bool(subtitle_words) and _words(title)[-len(subtitle_words):] == subtitle_words
    display_title = f"{title}: {subtitle}" if subtitle and not title_includes_subtitle else title
    metadata: Metadata = {
        "title": display_title,
        "authors": [{"name": name} for name in authors],
        "publish_date": _first(edition.get("publish_date")),
        "publishers": [{"name": name} for name in _texts(edition.get("publisher"))],
        "url": f"https://openlibrary.org{key}",
        "language": _first(edition.get("language")),
        "format": _first(edition.get("physical_format")),
    }
    isbns = [number for raw in _texts(edition.get("isbn")) if (number := find_isbn_in_text(f"ISBN: {raw}"))]
    metadata["identifiers"] = {"isbn_13": [i for i in isbns if len(i) == 13], "isbn_10": [i for i in isbns if len(i) == 10]}
    cover_id = edition.get("cover_i")
    if type(cover_id) is int and cover_id > 0:
        metadata["cover"] = {"large": f"https://covers.openlibrary.org/b/id/{cover_id}-L.jpg"}
    return metadata


def search_pdf_book_editions(title: str, author: str, http_get: Callable[[str], str | None]) -> PdfBookSearch:
    """Require a matching edition title and confirm its authors before auto-selecting."""
    title_words = _words(title)
    title_key = " ".join(title_words)
    if not title_key or len(title) > 250 or title_key in _GENERIC_TITLES or not any(c.isalpha() for c in title_key):
        return PdfBookSearch([], False)

    if len(author) > 250:
        author = ""
    author_keys = {_author_key(name) for name in author.split(";")} - {()}
    author_term = max(_words(author), key=lambda word: (len(word), word), default="")
    main_title = " ".join(_words(title.partition(":")[0])) or title_key
    query = f'title:"{main_title}"'
    if author_term:
        query += f' AND author_name:"{author_term}"'
    url = _API + "?" + urlencode({"q": query, "fields": _FIELDS, "limit": _LIMIT})
    try:
        body = http_get(url)
    except (OSError, HTTPException):
        return PdfBookSearch([], False)
    if not body:
        return PdfBookSearch([], False)
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        return PdfBookSearch([], False)
    docs = payload.get("docs") if isinstance(payload, dict) else None
    if not isinstance(docs, list):
        return PdfBookSearch([], False)

    unique: dict[str, PdfBookEdition] = {}
    for edition in docs[:_LIMIT]:
        if not isinstance(edition, dict):
            continue
        key, name, subtitle = (_text(edition.get(field)) for field in ("key", "title", "subtitle"))
        if not _BOOK_KEY.fullmatch(key) or not name or key in unique:
            continue
        if title_words not in (_words(name), _words(f"{name} {subtitle}")):
            continue
        names = _texts(edition.get("author_name"))
        edition_authors = {_author_key(value) for value in names} - {()}
        if author_keys and edition_authors and not author_keys.issubset(edition_authors):
            continue
        unique[key] = PdfBookEdition(key, _edition_metadata(edition, key, name, subtitle, names), bool(author_keys) and author_keys == edition_authors)

    count = payload.get("numFound", payload.get("num_found"))
    complete = (
        payload.get("numFoundExact") is True and type(count) is int and count == len(docs) <= _LIMIT
    )
    return PdfBookSearch(list(unique.values()), complete)
