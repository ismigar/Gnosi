"""Keep the two original passages at a physical PDF page break separately attributable."""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterator, Sequence, Set
from dataclasses import dataclass
from hashlib import file_digest
from itertools import pairwise
from math import hypot
from pathlib import Path
import re
import unicodedata
from typing import cast

from backend.domains.llm_wiki.chunking import record, records
from backend.domains.llm_wiki.semantic_context import source_view
from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key, source_key

PageEdge = tuple[dict[str, object], dict[str, object]]
PrintedLine = tuple[str, float, float]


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


def _printed_edge(lines: list[PrintedLine], bottom: float, top: float, *, header: bool) -> str:
    # A running margin needs a visible gap to the body. Text set on the normal
    # page inset can repeat and still belong to the document's argument.
    ordered = lines if header else list(reversed(lines))
    band = (top - bottom) / 8
    low, high = (top - band, top) if header else (bottom, bottom + band)
    margin: list[str] = []
    for (text, height, size), (_, neighbour, neighbour_size) in pairwise(ordered):
        if not low <= height <= high:
            break
        opposite = neighbour <= bottom + band if header else neighbour >= top - band
        distance = top - height if header else height - bottom
        if opposite and distance > band / 2:
            break
        margin.append(text)
        gap = height - neighbour if header else neighbour - height
        if gap >= 2.5 * max(size, neighbour_size):
            return "\n".join(margin if header else reversed(margin))
    return ""


def printed_pdf_margins(path: Path, digest: str, pages: Set[int]) -> dict[int, tuple[str, str]]:
    """Read physically marginal lines only from the same PDF bytes as the extraction."""
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    margins = {}
    try:
        with path.open("rb") as stream:
            if file_digest(stream, "sha256").hexdigest() != digest:
                return {}
            stream.seek(0)
            document = PdfReader(stream)
            for number in sorted(pages):
                page = document.pages[number - 1]
                if page.rotation:
                    continue
                top, bottom = float(page.cropbox.top), float(page.cropbox.bottom)
                lines: list[PrintedLine] = []

                def collect(text: str, user: Sequence[float], position: Sequence[float], _font: object, size: float) -> None:
                    height = user[1] * position[4] + user[3] * position[5] + user[5]
                    scale = hypot(user[0] * position[2] + user[2] * position[3],
                                  user[1] * position[2] + user[3] * position[3])
                    lines.extend((" ".join(line.split()), height, max(abs(size) * scale, 1.0))
                                 for line in text.splitlines() if line.strip())

                page.extract_text(visitor_text=collect)
                margins[number] = (_printed_edge(lines, bottom, top, header=True),
                                   _printed_edge(lines, bottom, top, header=False))
            stream.seek(0)
            return margins if file_digest(stream, "sha256").hexdigest() == digest else {}
    except (OSError, ValueError, IndexError, KeyError, TypeError, PdfReadError):
        return {}


def _literal_margin_candidates(pages: dict[int, list[dict[str, object]]]) -> set[str]:
    candidates = [(_margin_text(page[index]), index, page[index])
                  for page in pages.values() if len(page) > 1 for index in (0, -1)]
    counts = Counter((text, index) for text, index, _ in candidates)
    interior = {_margin_text(source) for page in pages.values() for source in page[1:-1]}
    return {segment_source_key(source) for text, index, source in candidates
            if text and counts[text, index] >= 2 and text not in interior}


def _origin_printed_margins(origin: dict[str, object], pages: Set[int]) -> dict[int, tuple[str, str]]:
    recorded = origin.get("_pdf_printed_margins")
    if isinstance(recorded, dict):
        return cast(dict[int, tuple[str, str]], recorded)
    path, digest = origin.get("_annotation_pdf_path"), origin.get("_annotation_pdf_sha256")
    return printed_pdf_margins(Path(path), digest, pages) if isinstance(path, str) and isinstance(digest, str) else {}


def _edge_lengths(texts: list[str], page: str, margin: str, *, header: bool) -> dict[int, int]:
    match = page.startswith(margin + " ") if header else page.endswith(" " + margin)
    if not margin or not match:
        return {}
    lengths: dict[int, int] = {}
    remaining = len(margin) + 1
    positions = range(len(texts))
    for index in positions if header else reversed(positions):
        if remaining <= 0:
            break
        length = len(texts[index])
        lengths[index] = min(remaining, length)
        remaining -= length + 1
    return lengths


def _trim_printed_page(sources: list[dict[str, object]], header: str, footer: str,
                       omissions: set[str], slices: dict[str, dict[str, object]]) -> None:
    texts = [str(source["text"]) for source in sources]
    page = " ".join(texts)
    starts = _edge_lengths(texts, page, header, header=True)
    ends = _edge_lengths(texts, page, footer, header=False)
    for index in starts.keys() | ends.keys():
        source, text = sources[index], texts[index]
        start, end = starts.get(index, 0), len(text) - ends.get(index, 0)
        key = segment_source_key(source)
        if start >= end:
            omissions.add(key)
            continue
        locator = record(source.get("locator"))
        offset = locator.get("char_start", 0)
        if type(offset) is int:
            slices[key] = {**source, "text": text[start:end], "locator": {
                **locator, "char_start": offset + start, "char_end": offset + end}}


def _margin_pattern(block: str) -> tuple[str | None, ...]:
    return tuple(None if line.isdecimal() else line for line in block.splitlines())


def pdf_margin_layout(chunks: list[dict[str, object]], origins: list[dict[str, object]],
                      ) -> tuple[set[str], dict[str, dict[str, object]]]:
    """Keep printed body text and exact offsets separately from recurring layout."""
    owners = {str(origin.get("origin_id")): origin for origin in origins}
    by_origin: dict[str, dict[int, list[dict[str, object]]]] = defaultdict(lambda: defaultdict(list))
    for origin, source in _pdf_segments(chunks):
        if page := _page(source):
            by_origin[origin][page].append(source)
    omissions: set[str] = set()
    slices: dict[str, dict[str, object]] = {}
    for origin, pages in by_origin.items():
        owner = owners.get(origin, {})
        printed = _origin_printed_margins(owner, pages.keys()) if len(pages) > 1 else {}
        if not printed:
            if not any(owner.get(field) for field in ("_pdf_printed_margins", "_annotation_pdf_sha256")):
                omissions.update(_literal_margin_candidates(pages))
            continue
        headers = Counter(_margin_pattern(block) for block, _ in printed.values() if block)
        footers = Counter(_margin_pattern(block) for _, block in printed.values() if block)
        literal_candidates = _literal_margin_candidates(pages)
        for page, (header, footer) in printed.items():
            if page in pages:
                start = " ".join(header.splitlines()) if headers[_margin_pattern(header)] > 1 else ""
                end = " ".join(footer.splitlines()) if footers[_margin_pattern(footer)] > 1 else ""
                before_omissions, before_slices = len(omissions), len(slices)
                _trim_printed_page(pages[page], start, end, omissions, slices)
                # When pypdf proves a physical recurring margin on this page but the
                # extracted edge text differs slightly (e.g. a dropped word), fall back
                # to the recurring literal edge candidate so page breaks stay linked.
                if start and len(omissions) == before_omissions and len(slices) == before_slices:
                    first_key = segment_source_key(pages[page][0])
                    if first_key in literal_candidates:
                        omissions.add(first_key)
                if end and len(omissions) == before_omissions and len(slices) == before_slices:
                    last_key = segment_source_key(pages[page][-1])
                    if last_key in literal_candidates:
                        omissions.add(last_key)
    return omissions, slices


def next_pdf_body_passages(chunks: list[dict[str, object]], margins: Set[str],
                           body_slices: dict[str, dict[str, object]]) -> dict[str, dict[str, object]]:
    """Index the next substantive paragraph within the same physical page and PDF."""
    following: dict[str, dict[str, object]] = {}
    previous: dict[str, dict[str, object]] = {}
    for origin, raw in _pdf_segments(chunks):
        key = segment_source_key(raw)
        if key in margins:
            continue
        current = body_slices.get(key, raw)
        last = previous.get(origin)
        previous[origin] = current
        if last is not None and _page(current) and _page(last) == _page(current):
            following[segment_source_key(last)] = current
    return following


def running_pdf_margins(chunks: list[dict[str, object]]) -> set[str]:
    return pdf_margin_layout(chunks, [])[0]


def page_edges(chunks: list[dict[str, object]], *, margins: Set[str] | None = None,
               body_slices: dict[str, dict[str, object]] | None = None) -> dict[str, list[PageEdge]]:
    margins = running_pdf_margins(chunks) if margins is None else margins
    edges: dict[str, list[PageEdge]] = defaultdict(list)
    previous: dict[str, dict[str, object]] = {}
    for origin, original in _pdf_segments(chunks):
        key = segment_source_key(original) if margins or body_slices else ""
        if key in margins:
            continue
        current = body_slices.get(key, original) if body_slices else original
        last = previous.get(origin)
        previous[origin] = current
        left = _page(last) if last is not None else 0
        if last is not None and left and _page(current) == left + 1:
            edge = (last, current)
            edges[str(last["id"])].append(edge)
            edges[str(current["id"])].append(edge)
    return dict(edges)


def ambiguous_pdf_segments(chunks: list[dict[str, object]],
                           body_slices: dict[str, dict[str, object]] | None = None) -> set[str]:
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
                if body_slices and (body := body_slices.get(segment_source_key(s))):
                    owners[source_key(source_view(body))].add((str(c["origin_id"]), segment_source_key(body)))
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
    original_evidence: tuple[dict[str, object], ...] = ()
    anchors: tuple[dict[str, object], ...] = ()

    def prompt(self, payload: dict[str, object], *, audit: bool = False) -> dict[str, object]:
        if not (self.pairs or self.additions):
            return payload
        field = "support" if audit else "retrieved_originals"
        return {**payload, field: [*records(payload.get(field)), *(source_view(s) for s in self.additions)],
                **({"pdf_quote_sources": self.audit_sources} if audit else {}),
                **({"pdf_page_pairs": self.pairs} if self.pairs else {}),
                "instruction": str(payload.get("instruction", "")) + (
                    " Each pdf_page_pairs entry links the last body passage of one physical page and the"
                    " first body passage of the next in the same PDF, in reading order. Repeated running margins"
                    " can appear in the supplied originals between them. A body slice omits a printed recurring margin"
                    " and retains exact source offsets. Read both body passages before deciding whether"
                    " wording, attribution or a qualification continues. When one page breaks mid-word or"
                    " mid-sentence and the next page's body passage directly continues it, interpret them as"
                    " continuous prose, not separate ideas. Make one note for a continuous claim; the page"
                    " break is not a second claim. Explain it in your own words, with attribution and qualifications."
                    " Cite each page's original separately, preserving its exact wording and locator."
                    " Do not repeat dangling literal fragments in the body just to preserve a citation."
                    " Never silently correct the original wording or invent a join across a heading or unrelated"
                    " passage. If the meaning is supported despite a grammatical defect, keep the exact evidence"
                    " and explain the meaning without claiming an emendation. If missing evidence materially changes"
                    " the reading, report the specific unresolved claim instead of inventing a continuation.")
                + (" The numbers refer to the original (1) followed by the support entries." if audit else "")}


def _possible_continuation(left: dict[str, object], right: dict[str, object]) -> bool:
    """A page turn is context, not evidence that two passages form one sentence."""
    a, b = record(left.get("locator")), record(right.get("locator"))
    if (_page(right) != _page(left) + 1 or left.get("origin_label") != right.get("origin_label")
            or any(loc.get("is_heading") or loc.get("is_footnote")
                   or loc.get("role") in ("heading", "footnote", "header", "footer") for loc in (a, b))):
        return False
    for field in ("heading_id", "column", "column_id"):
        if a.get(field) is not None and b.get(field) is not None and a[field] != b[field]:
            return False
    left_path, right_path = (tuple(node.get("key") for node in records(loc.get("section_path"))) for loc in (a, b))
    if left_path and right_path and left_path != right_path:
        return False
    head = str(right["text"]).strip()
    if not head:
        return False
    # Some layouts store the heading text in the first body slot.
    def normalized(text: str) -> str:
        return " ".join(re.findall(r"[^\W\d_]+", text.casefold()))
    heading = str(b.get("section") or "").strip()
    if heading and normalized(head) == normalized(heading):
        return False
    return True


def _open_inline_edge(left: dict[str, object], right: dict[str, object]) -> bool:
    """Only expand beyond immediate neighbours with positive inline evidence."""
    tail = str(left["text"]).rstrip().rstrip('»”")]}’')
    head = str(right["text"]).lstrip().lstrip('«“"([{‘’')
    return bool(_possible_continuation(left, right) and tail and head and head[0].isalpha()
                and (tail.endswith(("-", "‐", "\u00ad"))
                     or (head[0].islower() and not tail.endswith((".", "!", "?", "…", "。", "！", "？")))))



def _extended_edges(edges: dict[str, list[PageEdge]], before: dict[str, object],
                    after: dict[str, object]) -> list[PageEdge]:
    result: list[PageEdge] = []
    # If an entire next page is still the same running passage,
    # follow up to two additional physical edges in each direction,
    # never a different page with merely a matching title.
    for forward, endpoint in ((True, after), (False, before)):
        for _ in range(2):
            adjacent = next(((a, b) for a, b in edges.get(str(endpoint["id"]), [])
                             if segment_source_key(a if forward else b) == segment_source_key(endpoint)
                             and _open_inline_edge(a, b)), None)
            if adjacent is None:
                break
            result.append(adjacent)
            endpoint = adjacent[1 if forward else 0]
    return result


def _append_page_text(evidence: list[dict[str, object]], extra: list[dict[str, object]],
                      positions: dict[str, int], followups: list[dict[str, object]],
                      body_slices: dict[str, dict[str, object]] | None) -> None:
    for following in followups:
        key = segment_source_key(following)
        if key not in positions:
            extra.append(following)
            positions[key] = len(evidence) + len(extra)
    if body_slices:
        for original in evidence:
            body = body_slices.get(segment_source_key(original))
            if body is not None and (key := segment_source_key(body)) not in positions:
                extra.append(body)
                positions[key] = len(evidence) + len(extra)


def page_context(edges: dict[str, list[PageEdge]], evidence: list[dict[str, object]],
                 anchors: list[dict[str, object]], *,
                 body_slices: dict[str, dict[str, object]] | None = None,
                 next_body: dict[str, dict[str, object]] | None = None,
                 continuation_from: str = "") -> PageContext:
    """Include only edges of the cited/primary originals, once, without walking the book."""
    if not (edges or body_slices):
        return PageContext([], [], original_evidence=tuple(evidence), anchors=tuple(anchors))
    positions = {segment_source_key(s): i for i, s in enumerate(evidence, 1)}
    extra: list[dict[str, object]] = []
    pairs: dict[tuple[int, int], None] = {}
    followups: list[dict[str, object]] = []
    def add_edge(before: dict[str, object], after: dict[str, object]) -> None:
        left, right = segment_source_key(before), segment_source_key(after)
        for key, source in ((left, before), (right, after)):
            if key not in positions:
                extra.append(source)
                positions[key] = len(evidence) + len(extra)
        if _possible_continuation(before, after):
            pairs[positions[left], positions[right]] = None

    for anchor in anchors:
        if segment_source_key(anchor) not in positions:
            continue
        for before, after in edges.get(str(anchor["id"]), []):
            if not (_overlap(anchor, before) or _overlap(anchor, after)):
                continue
            add_edge(before, after)
            right = segment_source_key(after)
            if _open_inline_edge(before, after):
                for adjacent in _extended_edges(edges, before, after):
                    add_edge(*adjacent)
            # The first paragraph can merely finish a sentence; a list item
            # may start in the following paragraph. Keep its locator separate.
            if (next_body and segment_source_key(anchor) == continuation_from
                    and _overlap(anchor, before) and (following := next_body.get(right)) is not None):
                followups.append(following)
    _append_page_text(evidence, extra, positions, followups, body_slices)
    originals = [*evidence, *extra]
    bindings = tuple((segment_source_key(originals[a - 1]), segment_source_key(originals[b - 1])) for a, b in pairs)
    audit_sources = tuple((source_key(source_view(s)), segment_source_key(s)) for s in originals) if pairs else ()
    return PageContext(extra, list(pairs), bindings, audit_sources, tuple(evidence), tuple(anchors))
