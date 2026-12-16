"""Repartition an unsent visual review only after pricing all affected requests together."""
from __future__ import annotations

from copy import copy
from dataclasses import dataclass, is_dataclass, replace
from functools import lru_cache
from decimal import Decimal
from typing import Any, TYPE_CHECKING

from backend.domains.llm_wiki.citation_continuity import slice_continuities
from backend.domains.llm_wiki.chunking import encoded
from backend.domains.llm_wiki.contextual_reading import ReadingCheckpointUnavailable, fingerprint
from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge
from backend.domains.llm_wiki.review_boundary import _support, _within_limit, restore
from backend.domains.llm_wiki.review_continuity import complete_edges
from backend.domains.llm_wiki.review_planning import Layout
from backend.domains.llm_wiki.review_section_context import guides, outline
from backend.domains.llm_wiki.review_section_plan import Section, Span, allowance, cuts, propose, sections, windows
from backend.domains.llm_wiki.review_sizing import review_output_limit, rewrite_cost
from backend.domains.llm_wiki.semantic_review_evidence import ReviewCheckpointKeys
from backend.domains.llm_wiki.semantic_review_execution import ReviewBatch, Target, _build_batch, prepare_batch

if TYPE_CHECKING:
    from backend.domains.llm_wiki.semantic_reading import SemanticReader
    from backend.services.reading_review_boundary import Quote
    from collections.abc import Iterator

Row = dict[str, Any]
Rejected = (ReadingInputTooLarge, ReadingCheckpointUnavailable, ValueError, OSError)


@dataclass
class Change:
    before: list[Span]
    after: list[Span]
    slots: dict[str, Row]
    prior: Decimal
    proposed: Decimal


def _ranges(old: list[Span], new: list[Span]) -> Iterator[tuple[list[Span], list[Span]]]:
    """Two plans agree at both ends of each independently replaceable range."""
    ends = {b for _, b in old}
    left = right = 0
    for j, (_, end) in enumerate(new, 1):
        if end not in ends:
            continue
        i = left
        while old[i][1] < end:
            i += 1
        before, after = old[left:i + 1], new[right:j]
        if before != after and len(after) <= len(before):
            yield before, after
        left, right = i + 1, j


def _probe(engine: SemanticReader) -> SemanticReader:
    """Share exact counts and geometry only inside this unsent, single-document comparison."""
    probe = copy(engine)
    probe.state = {**engine.state, "review_pool": engine.state["review_pool"].copy(), "review_boundaries": {}}
    probe.reader = copy(engine.reader)
    deps = engine.reader.dependencies
    count = lru_cache(maxsize=4096)(deps.count_tokens)
    excerpts = getattr(deps, "pdf_quote_excerpts", None)
    cache: dict[str, Row] = {}

    def counted(text: str) -> int:
        return count(text) if len(text) <= 8192 else deps.count_tokens(text)

    def geometry(sources: list[Row], origins: list[Row], retained: list[tuple[str, str]]) -> Row:
        key = fingerprint([sources, retained])
        if key not in cache:
            if len(cache) >= 16:
                cache.pop(next(iter(cache)))
            assert excerpts is not None
            cache[key] = excerpts(sources, origins, retained)
        return cache[key]

    if is_dataclass(deps):
        local = replace(deps, count_tokens=counted, pdf_quote_excerpts=geometry if excerpts else None)
    else:
        local = copy(deps)
        local.count_tokens = counted
        if excerpts:
            local.pdf_quote_excerpts = geometry
    probe.reader.dependencies = probe.deps = local
    return probe


class Comparison:
    def __init__(self, engine: SemanticReader, entries: list[Row], targets: list[Target], global_map: str,
                 notes_map: str, repairs: set[int], keys: ReviewCheckpointKeys, layout: Layout,
                 units: list[Section]) -> None:
        self.probe = _probe(engine)
        self.reader = self.probe.reader
        self.entries, self.targets = entries, targets
        self.global_map, self.notes_map = global_map, notes_map
        self.repairs, self.keys, self.layout = repairs, keys, layout
        self.units = units
        self.old = windows(engine.state, len(entries))
        gaps = {i for unit in units if not unit.titles and unit.start for i in range(unit.start, unit.end)}
        self.locked = {(a, b) for a, b in self.old if any(i in gaps for i in range(a, b))
                       or engine.state["review_pool"].get(str(a), {}).get("redistribution")}
        split = cuts(self.old, units)
        self.outlines = [outline(s, targets) for s in units if s.start in split]

    def original(self, span: Span) -> ReviewBatch:
        a, b = span
        batch = prepare_batch(self.probe, self.entries, self.targets, a, self.global_map, self.notes_map,
                              self.repairs, self.keys, self.layout)
        if len(batch.entries) != b - a or not batch.pdf_reviewer:
            raise ReadingInputTooLarge("Original review boundaries changed")
        return complete_edges(self.reader, batch)

    def combine(self, span: Span, old: list[tuple[ReviewBatch, Quote]]) -> tuple[Row, Quote]:
        from backend.services.reading_review_boundary import combined_visual, quote
        a, b = span
        entries = self.entries[a:b]
        cap = allowance(b - a, sum(map(rewrite_cost, entries)))
        if cap > 16384 or self.reader.dependencies.count_tokens(encoded(entries)) > self.reader.budget // 3:
            raise ReadingInputTooLarge("Insufficient section capacity")
        batch = _build_batch(self.probe, entries, self.targets, a, self.global_map, self.notes_map, self.keys, True, True)
        parents = [p for p, _ in old]
        prices = [q for _, q in old]
        widths = [min(b, p.offset + len(p.entries)) - max(a, p.offset) for p in parents]
        saved = _support(self.reader, batch, parents)
        saved.update(visual=combined_visual(prices, self.layout[a][0]), opening=False, section=True)
        slot = {"key": batch.key, "widths": widths, "output": cap, "redistribution": saved}
        try:
            combined = restore(self.reader, batch, slot)
        except RuntimeError as error:
            if not str(error).startswith("reading_quality_unresolved: saved review evidence changed"):
                raise
            raise ReadingInputTooLarge("Cannot reproduce section evidence") from error
        links = slice_continuities(combined.evidence)
        if any(not slice_continuities(p.evidence) <= links for p in parents) or not _within_limit(self.reader, combined):
            raise ReadingInputTooLarge("Incomplete section evidence")
        proposed = quote(self.reader, replace(combined, section_guide=guides(self.outlines, span)))
        if (set(proposed.own) != set(range(a, b)) or set(proposed.primary) != set(range(a, b))
                or not all(proposed.covers(q) for q in prices)):
            raise ReadingInputTooLarge("Lost review quotation")
        return slot, proposed

    def change(self, before: list[Span], after: list[Span]) -> Change:
        from backend.services.reading_review_boundary import quote
        parents = [self.original(w) for w in before]
        old = [(p, quote(self.reader, p)) for p in parents]
        slots = {}
        amount = Decimal(0)
        for a, b in after:
            sources = [(p, q) for p, q in old if a < p.offset + len(p.entries) and p.offset < b]
            slot, price = self.combine((a, b), sources)
            amount += price.amount
            slots[str(a)] = slot
        return Change(before, after, slots, sum((q.amount for _, q in old), Decimal(0)), amount)

    def changes(self) -> Iterator[Change]:
        proposed = propose(self.entries, self.layout, self.units, self.old, self.locked)
        rejected: set[Span] = set()
        occupied = self.locked.copy()
        for before, after in _ranges(self.old, proposed):
            if cuts(after, self.units) - cuts(before, self.units):
                continue
            try:
                change = self.change(before, after)
            except Rejected:
                rejected.update(before)
                continue
            occupied.update(before)
            yield change
        # A long range can fail the panel limit. Try joining whole neighbours
        # near it, without moving a single original page boundary elsewhere.
        for first, last in zip(self.old, self.old[1:]):
            if not rejected.intersection((first, last)) or occupied.intersection((first, last)):
                continue
            a, b = first[0], last[1]
            if b - a > 12 or len({self.layout[i] for i in range(a, b)}) > 4:
                continue
            if not any(s.start < last[0] < s.end and s.titles for s in self.units):
                continue
            try:
                change = self.change([first, last], [(a, b)])
            except Rejected:
                continue
            occupied.update((first, last))
            yield change

    def retained(self, span: Span, context: list[Row]) -> tuple[Decimal, Decimal]:
        from backend.services.reading_review_boundary import quote
        batch = self.original(span)
        margin = self.probe.state.get("review_shortfalls", {}).get(str(span[0]))
        if margin and margin["key"] == batch.key:
            batch = replace(batch, payload={**batch.payload, "_review_output_tokens": margin["output"] + margin["extra"]})
        prior = quote(self.reader, batch)
        after = quote(self.reader, replace(batch, section_guide=context))
        if (after.own.keys() != prior.own.keys() or after.primary.keys() != prior.primary.keys()
                or not after.covers(prior) or after.panels != prior.panels or after.output != prior.output):
            raise ReadingInputTooLarge("Incomplete review with section context")
        return prior.amount, after.amount


def _install(state: Row, changes: list[Change]) -> None:
    pool = state["review_pool"]
    pending = state.get("review_shortfalls", {})
    for change in changes:
        for a, _ in change.before:
            pool.pop(str(a), None)
        first, end = change.before[0][0], change.before[-1][1]
        # Count each original response reservation exactly once, even
        # when its notes now straddle two requests. Never credit slices.
        available = 0
        for i in range(first, end):
            pending.pop(str(i), None)
            if baseline := state["review_baseline"].get(str(i)):
                available += review_output_limit(baseline[0])
        credit = available - sum(s["output"] for s in change.slots.values())
        cohort = [s["key"] for s in change.slots.values()]
        for i, slot in enumerate(change.slots.values()):
            slot["section_credit"] = [cohort, credit if i == 0 else 0]
        pool.update(change.slots)


def _funded(state: Row) -> bool:
    from backend.domains.llm_wiki.review_planning import _savings
    pool = state["review_pool"]
    paid: Row = {v["key"]: {} for v in pool.values()}
    widths = {k: sum(v["widths"]) for k, v in pool.items()}
    spare = _savings({**state, "reviewed_groups": paid, "reviewed_ranges": widths})
    return spare >= sum(int(slot["extra"]) for slot in state.get("review_shortfalls", {}).values())


def _commit(engine: SemanticReader, trial: Comparison, changes: list[Change]) -> None:
    from backend.services.reading_budget import fits_remaining
    state = trial.probe.state
    state["review_shortfalls"] = state.get("review_shortfalls", {}).copy()
    old = sum((change.prior for change in changes), Decimal(0))
    new = sum((change.proposed for change in changes), Decimal(0))
    replaced = {span for change in changes for span in change.before}
    for span in trial.old:
        if span in replaced or not (context := guides(trial.outlines, span)):
            continue
        prior, proposed = trial.retained(span, context)
        old += prior
        new += proposed
    if new > old or windows(state, len(trial.entries)) != trial.old or not fits_remaining(new):
        return
    _install(state, changes)
    final = windows(state, len(trial.entries))
    split = cuts(final, trial.units)
    if (not final or len(final) > len(trial.old) or split - cuts(trial.old, trial.units)
            or not _funded(state)):
        return
    state["review_sections"] = [s for s in trial.outlines if s["start"] in split]
    engine.state["review_section_budget"] = str(old - new)
    engine.state.update({k: state[k] for k in ("review_pool", "review_shortfalls", "review_sections")})


def regroup(engine: SemanticReader, entries: list[Row], targets: list[Target], global_map: str, notes_map: str,
            repairs: set[int], keys: ReviewCheckpointKeys, layout: Layout) -> None:
    from backend.services.reading_review_boundary import eligible
    from backend.services.reading_budget import ReadingBudgetError
    if not eligible(getattr(engine.deps, "reviewer", None)) or not engine.state.get("autonomous_units"):
        return
    units = sections(engine.reader, targets, layout)
    if not units:
        return
    trial = Comparison(engine, entries, targets, global_map, notes_map, repairs, keys, layout, units)
    if not trial.outlines or not _funded(engine.state):
        return
    try:
        changes = list(trial.changes())
        if changes:
            _commit(engine, trial, changes)
    except (*Rejected, ReadingBudgetError):
        return
