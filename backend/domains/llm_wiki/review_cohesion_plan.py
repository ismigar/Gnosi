"""Plan whole chapters' review requests before rendering or reserving any of them."""
from __future__ import annotations

from dataclasses import dataclass
from itertools import accumulate
from typing import Any

from backend.domains.llm_wiki.review_planning import Layout
from backend.domains.llm_wiki.review_section_plan import Section, Span, allowance
from backend.domains.llm_wiki.review_sizing import review_output_limit, rewrite_cost

Row = dict[str, Any]


@dataclass(frozen=True)
class Capacity:
    notes: int
    pages: int
    output: int


@dataclass(frozen=True)
class Decision:
    start: int
    end: int
    context: Span
    output: int

    @property
    def span(self) -> Span:
        return self.start, self.end


def _reserve(state: Row, span: Span) -> int:
    a, b = span
    slot = state["review_pool"].get(str(a))
    if slot:
        return int(slot["output"])
    margin = state.get("review_shortfalls", {}).get(str(a))
    if margin:
        return int(margin["output"] + margin["extra"])
    return review_output_limit(b - a)


class Planner:
    """Choose decision boundaries independently of the pages supplied as evidence."""

    def __init__(self, state: Row, entries: list[Row], units: list[Section], old: list[Span],
                 layout: Layout, outlines: list[Row]) -> None:
        self.layout, self.units = layout, units
        self.cost = list(accumulate(map(rewrite_cost, entries), initial=0))
        self.old = {i: (a, b, _reserve(state, (a, b))) for a, b in old for i in range(a, b)}
        self.links = {i for unit in outlines for group in unit["links"]
                      for i in range(unit["start"] + min(group), unit["start"] + max(group))}
        self.by_note = {i: u for u in units for i in range(u.start, u.end)}

    def output(self, a: int, b: int) -> int:
        # Keep each note's weighted share of its previous response, rounding up
        # only once per intersection. Always allow a complete rewrite as well.
        total, i = 0, a
        while i < b:
            left, right, cap = self.old[i]
            end = min(right, b)
            weight = self.cost[right] - self.cost[left]
            total += (cap * (self.cost[end] - self.cost[i]) + weight - 1) // weight
            i = end
        return max(total, allowance(b - a, self.cost[b] - self.cost[a]))

    def decision(self, a: int, b: int, context: Span, limit: Capacity) -> Decision | None:
        if b - a > limit.notes or len({self.layout[i] for i in range(a, b)}) > limit.pages:
            return None
        cap = self.output(a, b)
        return Decision(a, b, context, cap) if cap <= limit.output else None

    def _divide(self, a: int, b: int, limit: Capacity, blocked: set[Span]) -> list[Decision]:
        """Only split a single oversized section, between pages and outside citation groups."""
        if b - a > 2 * limit.notes:
            return []
        choices = []
        for i in range(a + 1, b):
            if self.layout[i - 1] == self.layout[i] or i in self.links or (a, i) in blocked or (i, b) in blocked:
                continue
            left = self.decision(a, i, (a, b), limit)
            right = self.decision(i, b, (a, b), limit)
            if left and right:
                choices.append((abs((i - a) - (b - i)), max(left.output, right.output), i, [left, right]))
        return min(choices)[-1] if choices else []

    def _blocks(self) -> list[tuple[int, int, str]]:
        blocks: list[tuple[int, int, str]] = []
        for u in self.units:
            if not u.titles:
                # A trailing gap can travel with its existing preceding notes,
                # never create a new boundary inside an unidentified passage.
                if blocks and self.old[u.start][0] < u.start and self.old[u.start][1] == u.end:
                    blocks[-1] = (blocks[-1][0], u.end, blocks[-1][2])
                elif u.start or self.old[0][1] != u.end:
                    return []
                continue
            if (blocks and len(u.titles) > 1 and blocks[-1][2] == (u.chapter or u.titles[0])
                    and self.by_note[blocks[-1][0]].titles == u.titles[:-1]
                    and self.old[u.start - 1] == self.old[u.start]):
                blocks[-1] = (blocks[-1][0], u.end, blocks[-1][2])
            else:
                blocks.append((u.start, u.end, u.chapter or u.titles[0]))
        return blocks

    def _related(self, a: int, b: int) -> bool:
        # Keep the largest responses for a single argument or siblings.
        # Combining different branches uses the smaller decision allowance.
        return b - a <= 32 or len({self.by_note[i].titles[:-1] for i in range(a, b)}) <= 1

    def propose(self, limit: Capacity, blocked: set[Span], *, split: bool) -> list[Decision]:
        blocks = self._blocks()
        if not blocks:
            return []
        end = blocks[-1][1]
        best = {end: (0, 0, 0, 0)}
        path: dict[int, list[Decision]] = {}
        for j in reversed(range(len(blocks))):
            a, stop, chapter = blocks[j]
            shared = int(a > 0 and self.layout[a - 1] == self.layout[a])
            for k in range(j, len(blocks)):
                _, b, root = blocks[k]
                if chapter != root or not self._related(a, b):
                    break
                d = self.decision(a, b, (a, b), limit)
                if d is None:
                    break
                if b not in best or (a, b) in blocked:
                    continue
                cuts, pages, calls, size = best[b]
                score = (cuts, pages + shared, calls + 1, size + (b - a) ** 2)
                if a not in best or score < best[a]:
                    best[a], path[a] = score, [d]
            if split and stop in best and a not in best and self.old[a] != self.old[stop - 1]:
                pair = self._divide(a, stop, limit, blocked)
                if pair:
                    cuts, pages, calls, size = best[stop]
                    best[a] = (cuts + 1, pages + shared, calls + 2, size + (stop - a) ** 2)
                    path[a] = pair
        pos = blocks[0][0]
        if pos not in best:
            return []
        plan = []
        while pos < end:
            plan.extend(path[pos])
            pos = path[pos][-1].end
        return plan
