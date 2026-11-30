"""Pure DOI and ISBN normalization for citation capture."""

from __future__ import annotations

import re

DOI_RE = re.compile(r"10\.\d{4,9}/[-._;()/:A-Z0-9]+", re.IGNORECASE)

_ISBN_DASHES = r"\-\u2010-\u2013\u2212"
_ISBN_SEPARATOR = rf"[\s{_ISBN_DASHES}]{{0,3}}"
_ISBN_13 = rf"9{_ISBN_SEPARATOR}7{_ISBN_SEPARATOR}[89](?:{_ISBN_SEPARATOR}[0-9]){{10}}"
_ISBN_10 = rf"[0-9](?:{_ISBN_SEPARATOR}[0-9]){{8}}{_ISBN_SEPARATOR}[0-9X]"
_LABELLED_ISBN_RE = re.compile(
    rf"\b[EP]?ISBN(?:[ \t{_ISBN_DASHES}]*(?P<length>10|13)\b)?"
    rf"\s*(?:\([^()\r\n]{{1,32}}\)\s*)?[:：]?\s*"
    rf"(?P<number>{_ISBN_13}|{_ISBN_10})(?!\w|[./{_ISBN_DASHES}][0-9X])",
    re.IGNORECASE,
)
_BARE_ISBN_RE = re.compile(rf"(?<![\w./{_ISBN_DASHES}]){_ISBN_13}(?!\w|[./{_ISBN_DASHES}][0-9])")
_ISBN_SEPARATORS_RE = re.compile(rf"[\s{_ISBN_DASHES}]")


def normalize_doi(raw: str) -> str | None:
    if not raw:
        return None
    match = DOI_RE.search(raw)
    return match.group(0) if match else None


def normalize_isbn(raw: str) -> str | None:
    if not raw:
        return None
    cleaned = re.sub(r"[-\s]", "", raw)
    match = re.search(r"97[89]\d{10}|\d{9}[\dX]", cleaned)
    return match.group(0) if match else None


def _valid_isbn(number: str) -> bool:
    if len(number) == 13:
        return sum(int(digit) * (1 if index % 2 == 0 else 3) for index, digit in enumerate(number)) % 10 == 0
    checksum = sum(int(digit) * (10 - index) for index, digit in enumerate(number[:-1]))
    return (checksum + (10 if number[-1] == "X" else int(number[-1]))) % 11 == 0


def find_isbn_in_text(text: str) -> str | None:
    """Find a checksum-valid labelled ISBN, or a standalone ISBN-13."""
    # A DOI suffix can contain an ISBN-shaped number, including in parentheses.
    text = DOI_RE.sub("\0", text)
    labelled_starts = set()
    for match in _LABELLED_ISBN_RE.finditer(text):
        labelled_starts.add(match.start("number"))
        number = _ISBN_SEPARATORS_RE.sub("", match["number"]).upper()
        if (not match["length"] or len(number) == int(match["length"])) and _valid_isbn(number):
            return number
    for match in _BARE_ISBN_RE.finditer(text):
        if match.start() in labelled_starts:
            continue
        number = _ISBN_SEPARATORS_RE.sub("", match.group())
        if _valid_isbn(number):
            return number
    return None


__all__ = ["DOI_RE", "find_isbn_in_text", "normalize_doi", "normalize_isbn"]
