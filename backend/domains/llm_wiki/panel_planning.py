"""Repartition pending PDF interpretations without losing any already visible page."""
from __future__ import annotations

from collections.abc import Callable
from itertools import accumulate
from typing import Any

from backend.domains.llm_wiki.adaptive_sections import _breaks, _load, _panels, _ranges
from backend.domains.llm_wiki.pdf_visual_pages import _MAX_PAGES_PER_PANEL, VISUAL_PAGE_INSTRUCTION
from backend.domains.llm_wiki.reading_hierarchy import Chunk
from backend.domains.llm_wiki.visual_schedule import Visual

State = tuple[int, int, int]  # end, requests, images
Layout = tuple[list[list[Any]], dict[object, list[int]]]
Price = Callable[[int, int, list[int]], int]


def panel_request(payload: dict[str, Any], pages: list[int], reasons: dict[int, tuple[str, ...]],
                  digest: str, parts: list[str]) -> dict[str, Any]:
    manifest: dict[str, Any] = {"kind": "visual_pages", "pages": pages, "png_sha256": digest,
                                "reasons": {str(n): list(reasons.get(n, ())) for n in pages}}
    instruction = VISUAL_PAGE_INSTRUCTION
    if len(parts) > 1:
        manifest["panel_sha256"] = parts
        instruction += (" Read both images in order. The first shows the first four listed pages." if len(parts) == 2
                        else " Read all three images in order. Each except the last shows four listed pages.")
    return {**payload, "visual_pages": manifest, "instruction": payload["instruction"] + instruction}


def _priced_paths(finals: list[State], parents: dict[State, list[State]],
                  pages: dict[tuple[int, int], list[int]], price: Price) -> list[tuple[int, ...]]:
    """Price all tied routes in the non-dominated families, sharing common prefixes."""
    from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge

    active = set(finals)
    pending = list(finals)
    while pending:
        for prior in parents.get(pending.pop(), []):
            if prior not in active:
                active.add(prior)
                pending.append(prior)
    best: dict[State, tuple[int, tuple[int, ...]]] = {(0, 0, 0): (0, ())}
    for state in sorted(active):
        end = state[0]
        for prior in parents.get(state, []):
            if prior not in best:
                continue
            cost, path = best[prior]
            try:
                extra = price(prior[0], end, pages[prior[0], end])
            except ReadingInputTooLarge:
                continue
            option = cost + extra, (*path, end)
            if state not in best or option < best[state]:
                best[state] = option
    return [best[state][1] for state in finals if state in best]


def _families(pages: dict[tuple[int, int], list[int]], interior: set[int], bounds: list[int],
              price: Price) -> list[tuple[int, ...]]:
    # Keep every predecessor that ties in calls, panels and interior breaks.
    tables: list[dict[tuple[int, int], int]] = [{} for _ in range(bounds[-1] + 1)]
    tables[0][0, 0] = 0
    parents: dict[State, list[State]] = {}
    edges: dict[int, list[int]] = {}
    for i, j in pages:
        edges.setdefault(i, []).append(j)
    for i, table in enumerate(tables):
        frontier: dict[tuple[int, int], int] = {}
        for (n, m), cuts in sorted(table.items()):
            if any(k <= m and c <= cuts for (_, k), c in frontier.items()):
                continue
            frontier[n, m] = cuts
            if n >= len(bounds):
                continue
            for j in edges.get(i, []):
                panels = (len(pages[i, j]) + _MAX_PAGES_PER_PANEL - 1) // _MAX_PAGES_PER_PANEL
                key = n + 1, m + panels
                target = j, *key
                value = cuts + int(j in interior)
                if key not in tables[j] or value < tables[j][key]:
                    tables[j][key] = value
                    parents[target] = []
                if value == tables[j][key]:
                    parents[target].append((i, n, m))
    max_cuts = len(interior.intersection(bounds))
    finals = [(bounds[-1], n, m) for (n, m), c in frontier.items() if c <= max_cuts]
    return _priced_paths(finals, parents, pages, price)


def alternatives(run: list[Chunk], groups: list[list[Any]], visual: Visual,
                 count: Callable[[str], int], budget: int, price: Price) -> list[Layout]:
    """Minimize cost within each non-dominated resource envelope."""
    visible = _panels(run, groups, visual)
    if not visible:
        return []
    views = [item for group in groups for item in group]
    interior = _breaks(run)
    bounds = list(accumulate(map(len, groups)))
    if not interior.intersection(bounds):
        return []
    required = _required_pages(views, visible)
    loads = [_load(c) for c in run]
    pages: dict[tuple[int, int], list[int]] = {}
    for i in range(len(run)):
        for j, _ in _ranges(run, views, count, budget // 5, i, loads):
            shown = list(dict.fromkeys(p for row in required[i:j] for p in row))
            if len(shown) > 2 * _MAX_PAGES_PER_PANEL:
                break
            pages[i, j] = shown
    return [_layout(run, views, pages, path) for path in _families(pages, interior, bounds, price)]


def _required_pages(views: list[Any], visible: set[tuple[int, int]]) -> list[list[int]]:
    required: list[list[int]] = [[] for _ in views]
    for i, view in enumerate(views):
        required[i] = list(dict.fromkeys(p["location"]["page"] for p in view["passages"]
                           if (i, p["location"].get("page")) in visible))
    return required


def _layout(run: list[Chunk], views: list[Any], pages: dict[tuple[int, int], list[int]],
            path: tuple[int, ...]) -> Layout:
    batches = [(i, j) for i, j in zip((0, *path), path)]
    return [views[i:j] for i, j in batches], {run[i]["id"]: pages[i, j] for i, j in batches}


def whole_evidence(chunks: list[Chunk], selected: list[Chunk], evidence: list[Chunk],
                   payload: dict[str, Any], budget: int) -> tuple[dict[str, Any], list[Chunk]]:
    """Full same-section text is context only. Never expand output ownership."""
    from backend.domains.llm_wiki.chunking import encoded, records
    from backend.domains.llm_wiki.reading_hierarchy import route
    from backend.domains.llm_wiki.semantic_context import source_view
    from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge

    paths = {route(c) for c in selected if len(route(c)) >= 2}
    ids = {c["id"] for c in selected}
    existing = {encoded(source_view(s)) for s in evidence}
    more = []
    size = 0
    for chunk in chunks:
        if chunk["id"] in ids or route(chunk) not in paths:
            continue
        for segment in records(chunk["segments"]):
            item = {**segment, "origin_label": chunk.get("origin_label")}
            key = encoded(source_view(item))
            if key not in existing:
                size += len(key.encode())
                if size > budget:
                    raise ReadingInputTooLarge("Whole section exceeds the navigation allowance")
                more.append(item)
                existing.add(key)
    payload = {**payload, "compact_reading_units": True}
    if more:
        payload["retrieved_originals"] = [*payload["retrieved_originals"], *map(source_view, more)]
        payload["instruction"] += (" Read each section in source order. Extract only primary passages."
                                   " Cite supporting context for examples, exceptions and qualifications.")
    return payload, [*evidence, *more]
