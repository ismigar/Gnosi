"""Plan section breaks subject to the original visual and request budgets."""
from __future__ import annotations

from collections.abc import Callable
from itertools import accumulate
from typing import Any

from backend.domains.llm_wiki.reading_hierarchy import Chunk

Visual = dict[str, dict[int, tuple[str, ...]]]
# Requests, page slots, PNG panels -> interior cuts, sum of squared sizes, next boundary.
Table = dict[tuple[int, int, int], tuple[int, int, int]]


def visual_schedule(run: list[Chunk], views: list[Any], count: Callable[[str], int], limit: int,
                    ordinary: list[list[Any]], visual: Visual, interior: set[int],
                    loads: list[int]) -> list[list[Any]]:
    from backend.domains.llm_wiki.adaptive_sections import _panels, _ranges

    required: list[set[int]] = [set() for _ in run]
    for i, page in _panels(run, ordinary, visual):
        required[i].add(page)
    bounds = [0, *accumulate(map(len, ordinary))]
    sizes = [len(set().union(*required[a:b])) for a, b in zip(bounds, bounds[1:])]
    cap = sum(sizes)
    panels = sum(bool(size) for size in sizes)
    best: list[Table] = [{} for _ in range(len(run) + 1)]
    best[-1][0, 0, 0] = (0, 0, len(run))
    slots: dict[tuple[int, int], int] = {}
    for i in reversed(range(len(run))):
        for j, weight in _ranges(run, views, count, limit, i, loads):
            shown = _panels(run[i:j], [views[i:j]], visual)
            if any((k - i, p) not in shown for k in range(i, j) for p in required[k]):
                continue
            cost = slots[i, j] = len({p for _, p in shown})
            for (calls, pages, images), (cuts, volume, _) in best[j].items():
                if calls >= len(ordinary) or pages + cost > cap or images + bool(cost) > panels:
                    continue
                key = calls + 1, pages + cost, images + bool(cost)
                candidate = cuts + int(j in interior), volume + weight**2, j
                if key not in best[i] or candidate < best[i][key]:
                    best[i][key] = candidate
        if not best[i]:
            continue
        # A suffix using more resources for an equal or worse objective cannot win.
        frontier: Table = {}
        for key in sorted(best[i]):
            cuts, volume, end = best[i][key]
            if any(p <= key[1] and m <= key[2] and (c, n, v) <= (cuts, key[0], volume)
                   for (n, p, m), (c, v, _) in frontier.items()):
                continue
            frontier[key] = cuts, volume, end
        best[i] = frontier
    if not best[0]:
        return ordinary
    cuts, calls, _, pages, images = min((c, n, v, p, m) for (n, p, m), (c, v, _) in best[0].items())
    if (cuts, calls) >= (len(interior.intersection(bounds)), len(ordinary)):
        return ordinary
    result = []
    start = 0
    while calls:
        end = best[start][calls, pages, images][2]
        result.append(views[start:end])
        images -= bool(slots[start, end])
        pages -= slots[start, end]
        calls -= 1
        start = end
    return result
