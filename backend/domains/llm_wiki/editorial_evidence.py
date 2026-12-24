"""Read-only, segment-bound tools for an editorial investigation."""
from __future__ import annotations

from collections import defaultdict
import re
from typing import Any

from .chunking import records
from .editorial_inventory import page_context
from .reading_identity import canonical_hash

Row = dict[str, Any]


def severity(code: str) -> str:
    if code in {"citation", "locator", "annotation", "source", "duplicate_id"}:
        return "block"
    if code in {"style", "redundancy", "sample"}:
        return "notice"
    return "risk"


class Evidence:
    def __init__(self, origins: list[Row]):
        self.segments: dict[str, Row] = {}
        self.source: dict[str, int] = {}
        self.pages: dict[int, dict[int, list[str]]] = {}
        self.ambiguous: set[str] = set()
        for i, origin in enumerate(origins):
            self.pages[i] = defaultdict(list)
            for s in records(origin.get("segments")):
                key = str(s.get("id") or "")
                if not key or key in self.segments:
                    self.ambiguous.add(key)
                    continue
                self.segments[key] = s
                self.source[key] = i
                locator = s.get("locator")
                page = locator.get("page") if isinstance(locator, dict) else None
                if type(page) is int:
                    self.pages[i][page].append(key)
        self.digest = canonical_hash([self.segments, self.source, sorted(self.ambiguous),
                                      [(o.get("origin_id"), o.get("content_hash")) for o in origins]])

    def passage(self, key: str) -> str:
        if key in self.ambiguous or key not in self.segments:
            raise ValueError("Missing or ambiguous source")
        return str(self.segments[key].get("text") or "")

    def issue(self, note: Row) -> str:
        citations = records(note.get("citations"))
        if not citations or len(citations) != len(note["citations"]):
            return "citation"
        for citation in citations:
            key = str(citation.get("segment_id") or "")
            if key not in self.segments or key in self.ambiguous:
                return "source"
            quote = citation.get("quote")
            if not isinstance(quote, str) or not quote.strip() or quote not in self.passage(key):
                return "citation"
            for field in ("locator", "source_locator"):
                if field in citation and citation[field] != self.segments[key].get("locator"):
                    return "locator"
        if note.get("source_segment_id") and not any(
            c["segment_id"] == note["source_segment_id"] for c in citations
        ):
            return "source"
        return ""

    def neighbours(self, key: str) -> list[Any]:
        self.passage(key)
        locator = self.segments[key].get("locator")
        page = locator.get("page") if isinstance(locator, dict) else None
        if type(page) is not int:
            return []
        pages = self.pages[self.source[key]]
        window = [self.segments[k] for n in range(page-1, page+2) for k in pages.get(n, [])
                  if len(pages[n]) == 1 and k not in self.ambiguous]
        if len(pages[page]) != 1:
            return []
        return page_context(page, window)

    def search(self, key: str, phrase: str) -> list[Row]:
        self.passage(key)
        needle = phrase.strip()
        if not needle:
            return []
        hits = []
        for other in self.segments:
            if other in self.ambiguous or self.source[other] != self.source[key]:
                continue
            text = self.passage(other)
            if (match := re.search(re.escape(needle), text, re.I)):
                hits.append(dict(segment=other, excerpt=text[max(0, match.start()-80):match.end()+80]))
                if len(hits) == 3:
                    break
        return hits


def inventory(drafts: list[Row], notes: list[Row]) -> list[Row]:
    """Track every draft sentence. Literal retention alone never certifies meaning."""
    destinations: dict[str, set[int]] = defaultdict(set)
    for i, note in enumerate(notes):
        for citation in records(note.get("citations")):
            destinations[str(citation.get("segment_id"))].add(i)
    result = []
    for pos, draft in enumerate(drafts):
        sources = sorted({str(c.get("segment_id")) for c in records(draft.get("citations"))})
        indices = sorted({n for s in sources for n in destinations[s]})
        draft_id = canonical_hash(draft)
        for j, idea in enumerate(re.split(r"(?<=[.!?])\s+|\n+", str(draft.get("body_md") or "").strip())):
            if not idea:
                continue
            matches = [i for i in indices if idea in notes[i]["body_md"]]
            result.append(dict(id=canonical_hash([draft_id, pos, j, idea]), draft=pos, text=idea,
                               sources=sources, candidates=indices, retained=matches,
                               status="literal" if matches else "unverified" if indices else "unmapped"))
    return result
