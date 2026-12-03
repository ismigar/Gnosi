"""Keep the two original passages at a physical PDF page break separately attributable."""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterator, Set
from dataclasses import dataclass
import unicodedata

from backend.domains.llm_wiki.chunking import record, records
from backend.domains.llm_wiki.semantic_context import source_view
from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key, source_key

PageEdge = tuple[dict[str, object], dict[str, object]]


def _page(source: dict[str, object]) -> int:
    page = record(source.get("locator")).get("page")
    return page if type(page) is int and page > 0 else 0


def _pdf_segments(chunks: list[dict[str, object]]) -> Iterator[tuple[str, dict[str, object]]]:
    for chunk in chunks:
        origin = str(chunk.get("origin_id") or "")
        if not origin or str(chunk.get("kind", "")).lower() != "pdf":
            continue
        for raw in records(chunk.get("segments")):
            yield origin, {**raw, "origin_label": chunk.get("origin_label", "")}


def _margin_text(source: dict[str, object]) -> str:
    locator = record(source.get("locator"))
    text = str(source["text"])
    if "char_start" in locator or len(text) > 240:
        return ""
    return "".join(unicodedata.normalize("NFKC", text).casefold().split())


def running_pdf_margins(chunks: list[dict[str, object]]) -> set[str]:
    """Identify recurring PDF margins for context selection. Keep the originals and locators."""
    by_origin: dict[str, dict[int, list[dict[str, object]]]] = defaultdict(lambda: defaultdict(list))
    for origin, source in _pdf_segments(chunks):
        if page := _page(source):
            by_origin[origin][page].append(source)
    margins = set()
    for pages in by_origin.values():
        candidates = [(_margin_text(page[index]), index, page[index])
                      for page in pages.values() if len(page) > 1 for index in (0, -1)]
        counts = Counter((text, index) for text, index, _ in candidates)
        interior = {_margin_text(source) for page in pages.values() for source in page[1:-1]}
        # A long repeated line is stronger layout evidence than a short heading.
        margins.update(segment_source_key(source) for text, index, source in candidates
                       if text and counts[text, index] >= (2 if len(text) >= 60 else 3) and text not in interior)
    return margins


def page_edges(chunks: list[dict[str, object]], *, margins: Set[str] | None = None) -> dict[str, list[PageEdge]]:
    margins = running_pdf_margins(chunks) if margins is None else margins
    edges: dict[str, list[PageEdge]] = defaultdict(list)
    previous: dict[str, dict[str, object]] = {}
    for origin, current in _pdf_segments(chunks):
        if margins and segment_source_key(current) in margins:
            continue
        last = previous.get(origin)
        previous[origin] = current
        left = _page(last) if last is not None else 0
        if last is not None and left and _page(current) == left + 1:
            edge = (last, current)
            edges[str(last["id"])].append(edge)
            edges[str(current["id"])].append(edge)
    return dict(edges)


def ambiguous_pdf_segments(chunks: list[dict[str, object]]) -> set[str]:
    """Only same-labelled PDFs can supply an identical visible passage from different files."""
    origins: dict[str, set[str]] = defaultdict(set)
    for c in chunks:
        if c.get("kind") == "pdf":
            origins[str(c.get("origin_label", ""))].add(str(c["origin_id"]))
    duplicates = {label for label, ids in origins.items() if len(ids) > 1}
    owners: dict[str, set[tuple[str, str]]] = defaultdict(set)
    for c in chunks:
        label = str(c.get("origin_label", ""))
        if label in duplicates and c.get("kind") == "pdf":
            for raw in records(c.get("segments")):
                s = {**raw, "origin_label": label}
                owners[source_key(source_view(s))].add((str(c["origin_id"]), segment_source_key(s)))
    return {key for entries in owners.values() if len(entries) > 1 for _, key in entries}


def identifies_legacy_primaries(chunks: list[dict[str, object]], request: dict[str, object]) -> bool:
    """Test provenance only when a paid, unscoped checkpoint actually exists."""
    primaries = records(request.get("primary_passages")) or [
        record(n["primary"]) for n in records(request.get("notes")) if n.get("primary")]
    if not primaries and request.get("original"):
        primaries = [record(request["original"])]
    owners: dict[str, set[str]] = {source_key(p): set() for p in primaries}
    labels = {p.get("document") for p in primaries}
    for chunk in chunks:
        label = chunk.get("origin_label", "")
        if label in labels:
            for raw in records(chunk.get("segments")):
                key = source_key(source_view({**raw, "origin_label": label}))
                if key in owners:
                    owners[key].add(str(chunk["origin_id"]))
    return bool(owners) and all(len(origins) == 1 for origins in owners.values())


def _overlap(anchor: dict[str, object], original: dict[str, object]) -> bool:
    """A compact preview must overlap the real page edge at its exact character offsets."""
    if anchor["id"] != original["id"] or anchor.get("origin_label") != original.get("origin_label"):
        return False
    left, right = (dict(record(s.get("locator"))) for s in (anchor, original))
    a, b = (str(s["text"]) for s in (anchor, original))
    start_a, start_b = left.pop("char_start", 0), right.pop("char_start", 0)
    if type(start_a) is not int or type(start_b) is not int or min(start_a, start_b) < 0:
        return False
    end_a, end_b = start_a + len(a), start_b + len(b)
    if left.pop("char_end", end_a) != end_a or right.pop("char_end", end_b) != end_b or left != right:
        return False
    start, stop = max(start_a, start_b), min(end_a, end_b)
    return start < stop and a[start - start_a:stop - start_a] == b[start - start_b:stop - start_b]


@dataclass(frozen=True)
class PageContext:
    additions: list[dict[str, object]]
    pairs: list[tuple[int, int]]
    bindings: tuple[tuple[str, str], ...] = ()
    audit_sources: tuple[tuple[str, str], ...] = ()

    def prompt(self, payload: dict[str, object], *, audit: bool = False) -> dict[str, object]:
        if not self.pairs:
            return payload
        field = "support" if audit else "retrieved_originals"
        return {**payload, field: [*records(payload.get(field)), *(source_view(s) for s in self.additions)],
                **({"pdf_quote_sources": self.audit_sources} if audit else {}),
                "pdf_page_pairs": self.pairs,
                "instruction": str(payload.get("instruction", "")) + (
                    " Each pdf_page_pairs entry links the last body passage of one physical page and the"
                    " first body passage of the next in the same PDF, in reading order. Repeated running margins"
                    " can appear in the supplied originals between them. Read both body passages before deciding whether"
                    " wording, attribution or a qualification continues. A page edge alone does not prove the"
                    " sentences belong together. Cite each supporting original separately, preserving its exact"
                    " wording and locator. Explain the substantive claims retained in the assessment or reason."
                    " Report any missing evidence that prevents a supported interpretation.")
                + (" The numbers refer to the original (1) followed by the support entries." if audit else "")}


def page_context(edges: dict[str, list[PageEdge]], evidence: list[dict[str, object]],
                 anchors: list[dict[str, object]]) -> PageContext:
    """Include only edges of the cited/primary originals, once, without walking the book."""
    if not edges:
        return PageContext([], [])
    positions = {segment_source_key(s): i for i, s in enumerate(evidence, 1)}
    extra: list[dict[str, object]] = []
    pairs: dict[tuple[int, int], None] = {}
    for anchor in anchors:
        if segment_source_key(anchor) not in positions:
            continue
        for before, after in edges.get(str(anchor["id"]), []):
            if not (_overlap(anchor, before) or _overlap(anchor, after)):
                continue
            left, right = segment_source_key(before), segment_source_key(after)
            for key, source in ((left, before), (right, after)):
                if key not in positions:
                    extra.append(source)
                    positions[key] = len(evidence) + len(extra)
            pairs[positions[left], positions[right]] = None
    originals = [*evidence, *extra]
    bindings = tuple((segment_source_key(originals[a - 1]), segment_source_key(originals[b - 1])) for a, b in pairs)
    audit_sources = tuple((source_key(source_view(s)), segment_source_key(s)) for s in originals) if pairs else ()
    return PageContext(extra, list(pairs), bindings, audit_sources)
