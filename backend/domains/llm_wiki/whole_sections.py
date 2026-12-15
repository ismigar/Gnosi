"""Spend saved interpretation capacity only on complete, source-bound sections."""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable
from copy import copy
from itertools import accumulate
from typing import Any

from backend.domains.llm_wiki.adaptive_sections import _breaks, _load, _panels, _ranges
from backend.domains.llm_wiki.panel_planning import _required_pages
from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge
from backend.domains.llm_wiki.pdf_visual_pages import _MAX_PAGES_PER_PANEL
from backend.domains.llm_wiki.reading_hierarchy import Chunk, route
from backend.domains.llm_wiki.section_links import saved_citations, section_links

Edge = tuple[int, int, int]  # start, exclusive end, response slots
Edges = dict[Edge, list[int]]


def split_count(run: list[Chunk], groups: list[list[Any]]) -> int:
    return len(_breaks(run).intersection(accumulate(map(len, groups))))


def _extensions(engine: Any, run: list[Chunk], views: list[Any], required: list[list[int]],
                interior: set[int], allow_double: bool) -> Edges:
    count, limit = engine.deps.count_tokens, engine.reader.budget // 5
    loads = list(map(_load, run))
    lengths = Counter(map(route, engine.reader.chunks))
    pages: Edges = {}
    for i, chunk in enumerate(run):
        for j, _ in _ranges(run, views, count, limit, i, loads, extra_page=i not in interior):
            if j in interior and len({p["location"].get("page") for v in views[i:j] for p in v["passages"]}) > 12:
                continue
            shown = list(dict.fromkeys(p for row in required[i:j] for p in row))
            if len(shown) > 2 * _MAX_PAGES_PER_PANEL:
                break
            pages[i, j, 1] = shown
        # The ordinary range test does not include the per-passage output
        # contract. Keep both wire formats until we know their actual sizes.
        key = route(chunk)
        j = i + lengths[key]
        if (not allow_double or i in interior or j in interior or j > len(run)
                or len(key) < 2 or any(route(c) != key for c in run[i:j])):
            continue
        shown = list(dict.fromkeys(p for row in required[i:j] for p in row))
        if (len(shown) <= 3 * _MAX_PAGES_PER_PANEL
                and any(end == j for end, _ in _ranges(run, views, count, limit, i, loads, slots=2))):
            pages[i, j, 2] = shown
    return pages


def _capacity(reader: Any, metadata: dict[str, Any]) -> bool:
    # Reading inputs reserve a quarter of the context window. Respect a
    # smaller advertised maximum even when the context window is large.
    maximum = metadata.get("max_output_tokens")
    return (reader.budget >= 3 * 32768 and (not maximum or int(maximum) >= 32768)
            and (not metadata.get("context_window") or int(metadata["context_window"]) >= reader.budget + 32768))


Path = tuple[Edge, ...]
Table = dict[tuple[int, int], tuple[int, Path]]  # (cuts, response slots) -> price and boundaries


def _extend(before: Table, after: Table, edge: Edge, cut: int, remaining: int,
            max_cuts: int, ceiling: int, charge: int) -> None:
    for (cuts, used), (amount, path) in before.items():
        key = cuts + cut, used + edge[2]
        if key[0] > max_cuts or key[1] > remaining or amount + charge > ceiling:
            continue
        option = amount + charge, (*path, edge)
        if key not in after or option < after[key]:
            after[key] = option


def _funded_path(pages: Edges, interior: set[int], bounds: list[int],
                 max_cuts: int, ceiling: int, price: Callable[[Edge], int]) -> Path:
    """Only prune on guaranteed response requirements before checking each edge's actual input."""
    last, limit = bounds[-1], len(bounds)
    edges: dict[int, list[tuple[int, int]]] = defaultdict(list)
    for i, j, slots in pages:
        if max_cuts or (i not in interior and j not in interior):
            edges[i].append((j, slots))
    minimum = [limit + 1] * last + [0]
    for i in reversed(sorted(edges)):
        minimum[i] = min(slots + minimum[j] for j, slots in edges[i])
    tables: list[Table] = [{} for _ in range(last + 1)]
    tables[0][0, 0] = 0, ()
    for i in sorted(edges):
        if not tables[i]:
            continue
        for j, slots in edges[i]:
            remaining = limit - minimum[j]
            cut = int(j in interior)
            if not any(n + slots <= remaining and k + cut <= max_cuts for k, n in tables[i]):
                continue
            try:
                charge = price((i, j, slots))
            except ReadingInputTooLarge:
                continue
            _extend(tables[i], tables[j], (i, j, slots), cut, remaining, max_cuts, ceiling, charge)
        tables[i].clear()
    if not tables[last]:
        return ()
    # Among intact, affordable plans, avoid an extra output reservation when one slot suffices.
    return min((cuts, slots, cost, path) for (cuts, slots), (cost, path) in tables[last].items())[3]


def improve_layout(engine: Any, run: list[Chunk], original: list[list[Any]], best: list[list[Any]],
                   ceiling: int, measure: Any, metadata: dict[str, Any]) -> list[list[Any]]:
    """Compare to the prior winner, preserving both its price and total response ceiling."""
    from backend.domains.llm_wiki.panel_cost import _estimate

    interior = _breaks(run)
    bounds = list(accumulate(map(len, best)))
    cuts = len(interior.intersection(bounds))
    if not cuts:
        return best
    views = [item for group in original for item in group]
    visible = _panels(run, original, engine.reader.pdf_visual_pages)
    required = _required_pages(views, visible)
    pages = _extensions(engine, run, views, required, interior, _capacity(engine.reader, metadata))
    trial = copy(engine)
    origin = run[0]["origin_id"]
    citations = getattr(engine, "_source_citations", {}) | saved_citations(engine.state)
    trial._section_links = section_links([c for c in engine.reader.chunks if c["origin_id"] == origin], citations)
    caches: dict[int, dict[tuple[object, int, bool], int]] = defaultdict(dict)

    def price(edge: Edge) -> int:
        i, j, slots = edge
        trial._large_sections = {run[i]["id"]} if slots == 2 else set()
        return _estimate(trial, run[i:j], [views[i:j]], measure, {run[i]["id"]: pages[edge]}, caches[slots])

    path = _funded_path(pages, interior, bounds, 0, ceiling, price)
    if not path and cuts > 1:
        path = _funded_path(pages, interior, bounds, cuts - 1, ceiling, price)
    if path:
        best = [views[i:j] for i, j, _ in path]
        engine._planned_pages = {run[i]["id"]: pages[i, j, slots] for i, j, slots in path}
        engine._large_sections = {run[i]["id"] for i, _, slots in path if slots == 2}
        engine._section_links = trial._section_links
    return best
