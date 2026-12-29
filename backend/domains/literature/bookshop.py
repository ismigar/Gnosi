"""Public book catalogues. Explicit searches only, no account credentials or checkout."""
from __future__ import annotations

import asyncio
import json
import math
import re
from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.services import academic_connectors

Source = Literal["Apple Books", "Google Books", "Open Library"]


class BookQuery(BaseModel):
    query: str = Field(min_length=1, max_length=180)
    sources: list[Source] = Field(default_factory=list, max_length=3)


class BookOffer(BaseModel):
    source: Source
    code: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")
    title: str = Field(min_length=1, max_length=400)
    author: str = Field(max_length=400)
    year: str = Field(max_length=4)
    isbn: str = Field(max_length=13)
    price: float | None = Field(ge=0, le=1000000)
    ebook: bool


class BookSearch(BaseModel):
    offers: list[BookOffer]
    unavailable: list[Source]


def clean(value: object, size: int = 400) -> str:
    return " ".join(str(value or "").split())[:size]


def parse(source: Source, item: dict[str, Any]) -> BookOffer:
    price = None
    isbn = ""
    if source == "Apple Books":
        code, title = item["trackId"], item["trackName"]
        author, year = item.get("artistName"), item.get("releaseDate")
        ebook = True
        if item.get("currency") == "EUR":
            price = item.get("price")
    elif source == "Google Books":
        info, sale = item["volumeInfo"], item.get("saleInfo", {})
        code, title = item["id"], info["title"]
        author, year = ", ".join(info.get("authors", [])), info.get("publishedDate")
        codes = [v["identifier"] for v in info.get("industryIdentifiers", []) if v.get("type") in ("ISBN_13", "ISBN_10")]
        isbn = max(codes, key=len, default="")
        ebook = sale.get("isEbook") is True
        retail = sale.get("retailPrice", {})
        if ebook and sale.get("country") == "ES" and sale.get("saleability") == "FOR_SALE" and retail.get("currencyCode") == "EUR":
            price = retail.get("amount")
    else:
        code, title = item["key"].removeprefix("/works/"), item["title"]
        author, year = ", ".join(item.get("author_name", [])), item.get("first_publish_year")
        ebook = False
    if (not isinstance(price, (int, float)) or isinstance(price, bool)
            or not 0 <= price <= 1000000 or not math.isfinite(price)):
        price = None
    return BookOffer(source=source, code=str(code), title=clean(title), author=clean(author),
                     year=clean(year, 4), isbn=isbn if re.fullmatch(r"[0-9]{9}[0-9X]|[0-9]{13}", isbn) else "",
                     price=price, ebook=ebook)


async def search(query: str, selected: list[Source]) -> BookSearch:
    term = clean(query, 180)
    number = re.sub(r"[\s-]", "", term).upper()
    isbn = number if re.fullmatch(r"[0-9]{9}[0-9X]|[0-9]{13}", number) else ""
    sources: dict[Source, tuple[str, dict[str, object], str]] = {
        "Apple Books": ("https://itunes.apple.com/search",
                        {"term": isbn or term, "country": "ES", "media": "ebook", "limit": 16}, "results"),
        "Google Books": ("https://www.googleapis.com/books/v1/volumes",
                         {"q": f"isbn:{isbn}" if isbn else term, "country": "ES", "maxResults": 16}, "items"),
        "Open Library": ("https://openlibrary.org/search.json",
                         {"isbn" if isbn else "q": isbn or term, "limit": 16,
                          "fields": "key,title,author_name,first_publish_year"}, "docs"),
    }

    async def lookup(source: Source) -> list[BookOffer]:
        url, params, key = sources[source]
        async with asyncio.timeout(9):
            body, _, _ = await academic_connectors.safe_get_bytes(
                url, params=params, max_bytes=2_000_000, allow_redirects=False,
                accepted_types=("application/json", "text/javascript", "text/plain", "application/javascript"))
        data = json.loads(body)
        rows = data.get(key, [] if data.get("totalItems") == 0 else None)
        if not isinstance(rows, list):
            raise ValueError("Invalid catalogue")
        result = []
        for raw in rows[:16]:
            try:
                offer = parse(source, raw)
                if source == "Open Library" and isbn:
                    offer.isbn = isbn
                result.append(offer)
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
        if rows and not result:
            raise ValueError("No readable titles")
        return result

    requested = list(dict.fromkeys(selected))
    answers = await asyncio.gather(*(lookup(source) for source in requested), return_exceptions=True)
    response = BookSearch(offers=[], unavailable=[])
    for source, answer in zip(requested, answers, strict=True):
        if isinstance(answer, BaseException):
            response.unavailable.append(source)
        else:
            response.offers.extend(answer)
    return response
