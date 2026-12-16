"""Plan PDF review boundaries over the deepest identifiable section of each draft."""
from __future__ import annotations

from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import accumulate, groupby
from typing import Any, TYPE_CHECKING

from backend.domains.llm_wiki.chunking import record
from backend.domains.llm_wiki.pdf_hierarchy import recover_pdf_hierarchy
from backend.domains.llm_wiki.review_planning import Layout, _printed_boundaries
from backend.domains.llm_wiki.review_sizing import review_output_limit, rewrite_cost
from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key
from backend.domains.llm_wiki.semantic_review_evidence import originals
from backend.domains.llm_wiki.source_structure import section_path

if TYPE_CHECKING:
    from backend.domains.llm_wiki.contextual_reading import ContextualReader
    from backend.domains.llm_wiki.semantic_review_execution import Target

Row = dict[str, Any]
Span = tuple[int, int]
Path = tuple[tuple[str, str], ...]


def _path(source: Row) -> Path:
    return tuple((str(n["key"]), str(n["title"])) for n in section_path(source.get("locator")))


def _paths(reader: ContextualReader, origin: str, sources: list[Row]) -> list[Path]:
    paths = list(map(_path, sources))
    if not any(k.startswith("pdf-typo:") for path in paths for k, _ in path):
        return paths
    # Reconstruct printed subdivisions on copies only. Never erase a native
    # bookmark, use a title as an identity, or change a citation locator.
    if any(not k.startswith("pdf-typo:") for path in paths for k, _ in path):
        return paths
    copies = [{**s, "locator": {k: v for k, v in record(s.get("locator")).items()
                                if k not in ("section", "section_path")}} for s in sources]
    recover_pdf_hierarchy(copies, {}, {})
    boundaries = _printed_boundaries(reader)
    # A missing path is only recoverable up to the first unsupported
    # heading. Keep uncertain notes inside their original review window.
    return [(_path(c) or visual) if visual or boundaries.get((origin, c["id"]), (-1, False))[1] else ()
            for c, visual in zip(copies, paths, strict=True)]


@dataclass(frozen=True)
class Section:
    start: int
    end: int
    titles: tuple[str, ...]
    sources: tuple[str, ...] = ()
    chapter: str = ""


def _occurrences(paths: list[Path], visual: list[Path], keys: list[str], indices: list[int]) -> list[Section]:
    # Refine in both directions. A broad printed chapter may contain visual
    # children, just as a single visual heading can span printed subsections.
    children: dict[Path, set[Path]] = defaultdict(set)
    for path, native in zip(paths, visual, strict=True):
        if native:
            children[path].add(native)
    result = []
    start = 0
    for (path, native), members in groupby(zip(paths, visual, strict=True)):
        stop = start + sum(1 for _ in members)
        a, b = bisect_left(indices, start), bisect_left(indices, stop)
        if a < b:
            titles = tuple(t for _, t in path)
            if len(children[path]) > 1:
                titles += tuple(t for _, t in native if t not in titles)
            # Audit can introduce a note on a previously draftless source.
            # Bind every physical source in this occurrence, including both ends.
            result.append(Section(a, b, titles, tuple(keys[start:stop]), path[0][0] if path else ""))
        start = stop
    return result


def sections(reader: ContextualReader, targets: list[Target], layout: Layout) -> list[Section]:
    """Contiguous occurrences, including gaps between consecutive primary notes."""
    if not targets or set(layout) != set(range(len(targets))) or len({o for o, _ in layout.values()}) != 1:
        return []
    origin = layout[0][0]
    sources = originals([c for c in reader.chunks if c.get("origin_id") == origin and c.get("kind") == "pdf"])
    pos = {segment_source_key(s): i for i, s in enumerate(sources)}
    indices = [pos.get(segment_source_key(t[3]), -1) for t in targets]
    if len(pos) != len(sources) or -1 in indices or indices != sorted(indices):
        return []
    if any(reader.chunks[t[0]].get("origin_id") != origin or
           layout.get(i) != (origin, record(t[3].get("locator")).get("page")) for i, t in enumerate(targets)):
        return []
    paths = _paths(reader, origin, sources)
    return _occurrences(paths, list(map(_path, sources)), list(pos), indices)


def windows(state: Row, count: int) -> list[Span]:
    result = []
    pos = 0
    while pos < count:
        slot = state["review_pool"].get(str(pos))
        width = sum(slot["widths"]) if slot else state.get("review_baseline", {}).get(str(pos), [0])[0]
        if width <= 0 or pos + width > count:
            return []
        result.append((pos, pos + width))
        pos += width
    return result


def allowance(width: int, cost: int) -> int:
    return max(review_output_limit(width), (115 * (960 + cost) + 99) // 100)


def cuts(groups: list[Span], units: list[Section]) -> Counter[int]:
    """Count interior cuts separately for every occurrence, even for equal headings."""
    owner = {i: s.start for s in units if s.titles for i in range(s.start + 1, s.end)}
    return Counter(owner[i] for i, _ in groups if i in owner)


def _edges(entries: list[Row], layout: Layout, units: list[Section], old: list[Span],
           locked: set[Span]) -> dict[int, list[int]]:
    cost = list(accumulate(map(rewrite_cost, entries), initial=0))
    frozen = {i for a, b in locked for i in range(a, b)}
    split = cuts(old, units)
    interior = {i for s in units if s.start not in split for i in range(s.start + 1, s.end)}
    allowed = {i for i in range(1, len(entries)) if i not in interior and layout[i] != layout[i - 1]}
    allowed.update((0, len(entries)))
    edges = {a: [b] for a, b in old}
    for a in sorted(allowed):
        pages = set()
        for b in range(a + 1, min(len(entries), a + 12) + 1):
            pages.add(layout[b - 1])
            if b - 1 in frozen or len(pages) > 4:
                break
            if b in allowed and allowance(b - a, cost[b] - cost[a]) <= 16384:
                edges.setdefault(a, []).append(b)
    return edges


def propose(entries: list[Row], layout: Layout, units: list[Section], old: list[Span],
            locked: set[Span]) -> list[Span]:
    """Count a divided section just once, when leaving it after its last internal cut."""
    edges = _edges(entries, layout, units, old, locked)
    exits = {i: s.end for s in units if s.titles for i in range(s.start + 1, s.end)}
    starts = {s.start for s in units}
    previous = set(old)
    best = {len(entries): (0, 0, 0, 0, 0)}
    following: dict[int, int] = {}
    for a in sorted(edges, reverse=True):
        for b in sorted(edges[a]):
            if b not in best:
                continue
            splits, inside, calls, changes, mixed = best[b]
            score = (splits + int(a in exits and b >= exits[a]), inside + int(a in exits), calls + 1,
                     changes + int((a, b) not in previous), mixed + int(any(i in starts for i in range(a + 1, b))))
            if a not in best or score < best[a]:
                best[a], following[a] = score, b
    plan = []
    i = 0
    while i < len(entries):
        plan.append((i, following[i]))
        i = following[i]
    return plan
