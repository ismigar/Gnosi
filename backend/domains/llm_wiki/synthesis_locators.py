"""Conservative copy edit of redundant, source-verified Catalan locators."""
from __future__ import annotations

import re
from typing import Any

from .chunking import records


def compact(summary: str, reviewed: list[tuple[dict[str, Any], dict[str, Any]]]) -> str:
    """Only for a single source. The caller must recheck the complete new text."""
    if len(reviewed) != 1 or not summary.strip():
        return summary
    chunk, plan = reviewed[0]
    pages: dict[int, str] = {}
    for segment in records(chunk.get("segments")):
        locator = segment.get("locator")
        page = locator.get("page") if isinstance(locator, dict) else None
        if type(page) is not int or page in pages:
            return summary
        pages[page] = str(segment.get("text") or "")
    if not pages:
        return summary
    start = re.match(r"A les pp\. (\d{1,6})[–-](\d{1,6}), (?=[A-Z])", summary)
    if start:
        first, last = map(int, start.groups())
        if min(pages) == first and max(pages) == last and len(pages) == last - first + 1:
            summary = summary[start.end():]

    def caption(match: re.Match[str]) -> str:
        number, location = match.groups()
        text = pages.get(int(location), "")
        if (re.match(r"^Figura " + re.escape(number) + r"\.(?=\s)", text)
                and len(re.findall(r"\b[Ff]igura \d+(?:-\d+)?\.\s", " ".join(pages.values()))) == 1):
            return "El peu de la figura"
        return match[0]

    summary = re.sub(r"El peu de la figura (\d{1,5}-\d{1,5}) \(p\. (\d{1,6})\)(?= [a-z])", caption, summary)
    quotes = [str(c.get("quote", "")) for note in records(plan.get("notes"))
              for c in records(note.get("citations"))]
    for number in re.findall(r"\bremès al capítol (\d{1,5})(?=,)", summary):
        if any(re.search(r"\b(?:capítol|capítulo) " + number + r"(?=[.,;](?:\s|$)|$)", q) for q in quotes):
            summary = summary.replace(f"remès al capítol {number},", "remès al capítol indicat,")
    return summary
