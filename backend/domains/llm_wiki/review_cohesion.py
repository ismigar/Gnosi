"""Verify a complete alternative before changing any unpaid PDF review window."""
from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import Any, TYPE_CHECKING

from backend.domains.llm_wiki.chunking import encoded
from backend.domains.llm_wiki.citation_continuity import slice_continuities
from backend.domains.llm_wiki.contextual_reading import fingerprint, ReadingCheckpointUnavailable
from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge
from backend.domains.llm_wiki.review_boundary import _support, _within_limit, restore
from backend.domains.llm_wiki.review_cohesion_plan import Decision, Planner
from backend.domains.llm_wiki.review_section_context import outline
from backend.domains.llm_wiki.review_section_plan import cuts, sections, Span, windows
from backend.domains.llm_wiki.review_sections import Change, Comparison, _funded, _install, Rejected
from backend.domains.llm_wiki.semantic_review_evidence import ReviewCheckpointKeys
from backend.domains.llm_wiki.semantic_review_execution import _build_batch, ReviewBatch, Target, review_page_context

if TYPE_CHECKING:
    from backend.domains.llm_wiki.review_planning import Layout
    from backend.domains.llm_wiki.semantic_reading import SemanticReader
    from backend.services.reading_review_boundary import Quote

Row = dict[str, Any]


def _parts(a: int, b: int, parents: list[ReviewBatch]) -> list[int]:
    """Retain original subwindows' auxiliary allowances only for assigned notes."""
    widths = []
    for group in parents:
        start = group.offset
        for width in group.parts or (len(group.entries),):
            overlap = min(b, start + width) - max(a, start)
            if overlap > 0:
                widths.append(overlap)
            start += width
    if sum(widths) != b - a:
        raise ReadingInputTooLarge("Incomplete review partition")
    return widths


def _context(trial: Comparison, decision: Decision) -> list[Row]:
    start, end = decision.context
    result = []
    for unit in trial.units:
        if unit.start >= end or start >= unit.end:
            continue
        order: list[Any] = []
        for i in range(unit.start, unit.end):
            if decision.start <= i < decision.end:
                order.append(i - decision.start + 1)
            else:
                note = trial.entries[i]["note"]
                if not note.get("title") or not note.get("body_md"):
                    raise ReadingInputTooLarge("Missing adjacent draft")
                order.append({"title": note["title"], "body": note["body_md"]})
        result.append({"path": list(unit.titles), "order": order, "shared_quotes": outline(unit, trial.targets)["links"]})
    return result


def _binding(keys: ReviewCheckpointKeys, layout: Layout, start: int, end: int) -> str:
    return fingerprint([keys.key(start, end - start), keys.sources[start:end], [layout.get(i) for i in range(start, end)]])


def checkpoint_layout(engine: SemanticReader, targets: list[Target], layout: Layout, *, pending_view: bool) -> Layout:
    """Recover anchored page identities for a saved-only view, never for a live review."""
    if not pending_view:
        return layout
    result = layout.copy()
    for slot in engine.state.get("review_pool", {}).values():
        saved = slot.get("redistribution", {})
        if "units" not in saved:
            continue
        start, end, _ = saved["scope"]
        for i in range(start, min(end, len(targets))):
            chunk, _, _, source, _ = targets[i]
            origin = engine.reader.chunks[chunk].get("origin_id")
            locator = source.get("locator")
            page = locator.get("page") if isinstance(locator, dict) else None
            if isinstance(origin, str) and type(page) is int:
                result.setdefault(i, (origin, page))
    return result


def _assignment(state: Row, offset: int) -> tuple[int, Row] | None:
    # A paid child may start at the parent's offset, in its interior, or
    # directly after another child. Never search across a sibling boundary.
    boundaries = state.get("review_boundaries", {})
    start = max((int(k) for k in boundaries if int(k) <= offset), default=offset)
    slot = state.get("review_pool", {}).get(str(start))
    if slot and "units" in slot.get("redistribution", {}) and offset < start + sum(slot["widths"]):
        return start, slot
    return None


def section_window(state: Row, offset: int, maximum: int, ranges: dict[int, int],
                   keys: ReviewCheckpointKeys, layout: Layout) -> int:
    assignment = _assignment(state, offset)
    if not assignment:
        return 0
    first, slot = assignment
    original = sum(slot["widths"])
    size = ranges.get(offset)
    if size and keys.key(offset, size) in state["reviewed_groups"]:
        return size  # Reading a paid answer does not need the PDF.
    saved = slot["redistribution"]
    start, end, digest = saved["scope"]
    # Validate the original assignment, not a possibly reduced retry limit.
    # This check applies at every unpaid offset, even after a leading receipt.
    if (not start <= first < first + original <= end <= len(keys.entries)
            or not saved.get("reservation") or keys.key(first, original) != slot["key"]
            or digest != _binding(keys, layout, start, end)):
        raise ReadingCheckpointUnavailable("Section review context changed")
    stop = min((i for i in ranges if i > offset), default=first + original)
    return min(maximum, size or original, stop - offset, first + original - offset)


def recovery_slot(state: Row, offset: int, size: int, keys: ReviewCheckpointKeys,
                  targets: list[Target]) -> Row | None:
    """Restrict the decision schema, keeping the complete section in view."""
    from backend.domains.llm_wiki.review_section_plan import allowance
    from backend.domains.llm_wiki.review_sizing import rewrite_cost
    from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key
    from backend.domains.llm_wiki.semantic_review_evidence import references
    assignment = _assignment(state, offset)
    if not assignment:
        return None
    first, slot = assignment
    last = first + sum(slot["widths"])
    stop = offset + size
    saved = slot["redistribution"].copy()
    # The old proof was for a different prompt. As for an evidence round,
    # check capacity and reserve this exact follow-up separately at dispatch.
    del saved["reservation"]
    saved["recovery"] = True

    def local(value: Any) -> Any:
        if not isinstance(value, int):
            return value
        i = first + value - 1
        if offset <= i < stop:
            return i - offset + 1
        note = keys.entries[i]["note"]
        if not isinstance(note, dict) or not note.get("title") or not note.get("body_md"):
            raise ReadingCheckpointUnavailable("Missing adjacent draft")
        return {"title": note["title"], "body": note["body_md"]}

    saved["units"] = [{**u, "order": list(map(local, u["order"]))} for u in saved["units"]]
    own = {segment_source_key(s) for t in targets[offset:stop] for s in t[4]}
    other = {segment_source_key(s): s for t in targets[first:last] for s in t[4] if segment_source_key(s) not in own}
    saved["sources"] = [*saved["sources"], *references(list(other.values()))]
    weight = sum(map(rewrite_cost, keys.entries[first:last]))
    cost = sum(map(rewrite_cost, keys.entries[offset:stop]))
    output = max(allowance(size, cost), (slot["output"] * cost + weight - 1) // weight)
    return {"key": keys.key(offset, size), "widths": [], "output": output, "redistribution": saved}


def _prior(trial: Comparison, span: Span) -> tuple[ReviewBatch, Quote]:
    from backend.services.reading_review_boundary import quote
    batch = trial.original(span)
    pending = trial.probe.state.get("review_shortfalls", {}).get(str(span[0]))
    if pending and pending["key"] == batch.key:
        batch = replace(batch, payload={**batch.payload, "_review_output_tokens": pending["output"] + pending["extra"]})
    return batch, quote(trial.reader, batch)


def _combine(trial: Comparison, d: Decision, old: list[tuple[ReviewBatch, Quote]]) -> tuple[Row, Decimal]:
    from backend.services.reading_review_boundary import combined_visual, quote
    a, b = d.span
    start, end = d.context
    reader = trial.reader
    items = trial.entries[a:b]
    # The specialist, not the extracting model, receives these notes. Count
    # the complete request again with images, schema and originals in quote().
    reviewer = reader.dependencies.reviewer
    if not reviewer or reader.dependencies.count_tokens(encoded(items)) > min(reader.budget, reviewer.input_budget // 3):
        raise ReadingInputTooLarge("Insufficient section input capacity")
    batch = _build_batch(trial.probe, items, trial.targets, a, trial.global_map, trial.notes_map,
                         trial.keys, True, True)
    parents = [g for g, _ in old]
    prices = [q for _, q in old]
    visual = combined_visual(prices, trial.layout[a][0], whole=True)
    support = _support(reader, batch, parents)
    opening = any(g.redistribution and g.redistribution.get("opening") for g in parents)
    support.update(visual=visual, opening=opening, section=True, units=_context(trial, d),
                   scope=[start, end, _binding(trial.keys, trial.layout, start, end)])
    slot = {"key": batch.key, "widths": _parts(a, b, parents), "output": d.output, "redistribution": support}
    try:
        combined = restore(reader, batch, slot)
    except RuntimeError as error:
        if not str(error).startswith("reading_quality_unresolved: saved review evidence changed"):
            raise
        raise ReadingInputTooLarge("Missing original evidence") from error
    _verify(reader, combined, parents)
    price = quote(reader, combined)
    _check_quote(trial, d, price, prices)
    support["reservation"] = price.reservation
    return slot, price.amount


def _verify(reader: Any, batch: ReviewBatch, parents: list[ReviewBatch]) -> None:
    slices = slice_continuities(batch.evidence)
    bindings = set(review_page_context(reader, batch).bindings)
    if (not _within_limit(reader, batch) or any(
            not slice_continuities(p.evidence) <= slices
            or not set(review_page_context(reader, p).bindings) <= bindings for p in parents)):
        raise ReadingInputTooLarge("Incomplete section evidence")


def _check_quote(trial: Comparison, d: Decision, price: Quote, prices: list[Quote]) -> None:
    assigned = set(range(d.start, d.end))
    if (price.output != d.output or not price.reservation or set(price.own) != assigned
            or set(price.primary) != assigned or not all(price.covers(q) for q in prices)):
        raise ReadingInputTooLarge("Incomplete section review")
    for pos in d.span:
        if 0 < pos < len(trial.entries) and trial.layout[pos - 1] == trial.layout[pos]:
            if not any(trial.layout[pos][1] in pages for pages in price.panels):
                raise ReadingInputTooLarge("Missing shared page")


def _install_plan(engine: SemanticReader, trial: Comparison, plan: list[Decision],
                  prior: dict[Span, tuple[ReviewBatch, Quote]], slots: dict[Span, Row], amount: Decimal) -> bool:
    from backend.services.reading_budget import fits_remaining
    total = sum((q.amount for _, q in prior.values()), Decimal(0))
    if amount > total or not fits_remaining(amount):
        return False
    state = {**engine.state, "review_pool": engine.state["review_pool"].copy(),
             "review_shortfalls": engine.state.get("review_shortfalls", {}).copy()}
    # A single cohort credits each original reservation once, even when a
    # boundary page was supplied twice. Preserve an untouched opening window.
    first = plan[0].start
    before = [w for w in trial.old if w[0] >= first]
    changed = {str(d.start): slots[d.span] for d in plan}
    _install(state, [Change(before, [d.span for d in plan], changed, total, amount)])
    actual = windows(state, len(trial.entries))
    expected = [w for w in trial.old if w[0] < first] + [d.span for d in plan]
    if actual != expected or not _funded(state):
        return False
    engine.state.update({k: state[k] for k in ("review_pool", "review_shortfalls")})
    # Scoped objections can turn a single assignment into several children.
    # No child may take notes from a sibling with its own paid checkpoint.
    engine.state["review_boundaries"] = {str(a): b - a for a, b in actual}
    return True


def _select(engine: SemanticReader, trial: Comparison, planner: Planner) -> bool:
    from backend.services.reading_section_capacity import capacities
    from backend.services.llm_wiki_reading_runtime import ReadingRuntime
    reviewer = trial.reader.dependencies.reviewer
    if not isinstance(reviewer, ReadingRuntime):
        return False
    limits = capacities(reviewer)
    prior: dict[Span, tuple[ReviewBatch, Quote]] = {}
    previous = cuts(trial.old, trial.units)
    for limit in limits:
        plan = planner.propose(limit, set(), split=limit is limits[-1])
        if not plan:
            continue
        spans = [d.span for d in plan]
        split = cuts(spans, trial.units)
        if ((len(split), sum(split.values())) >= (len(previous), sum(previous.values())) or split - previous
                or len(spans) + int(bool(plan[0].start)) > len(trial.old)):
            continue
        if not prior:
            prior = {w: _prior(trial, w) for w in trial.old}
        amount = sum((q.amount for (a, _), (_, q) in prior.items() if a < plan[0].start), Decimal(0))
        slots = {}
        try:
            for d in plan:
                sources = [value for (a, b), value in prior.items() if a < d.context[1] and d.context[0] < b]
                slots[d.span], cost = _combine(trial, d, sources)
                amount += cost
            if _install_plan(engine, trial, plan, prior, slots, amount):
                return True
        except Rejected:
            continue
    return False


def consolidate(engine: SemanticReader, entries: list[Row], targets: list[Target], global_map: str,
                notes_map: str, repairs: set[int], keys: ReviewCheckpointKeys, layout: Layout) -> bool:
    """Compare with the already optimized small plan. No paid fallback or partial installation."""
    from backend.services.reading_budget import ReadingBudgetError
    from backend.services.reading_review_boundary import eligible
    if (not engine.state.get("autonomous_units") or not eligible(getattr(engine.deps, "reviewer", None))
            or engine.state.get("reviewed_groups") or engine.state.get("pending_review_groups")
            or engine.state.get("reviewed_ranges") or engine.state.get("review_boundaries")):
        return False
    units = sections(engine.reader, targets, layout)
    trial = Comparison(engine, entries, targets, global_map, notes_map, repairs, keys, layout, units)
    if not units or not trial.old or not _funded(engine.state):
        return False
    planner = Planner(engine.state, entries, units, trial.old, layout, trial.outlines)
    try:
        return _select(engine, trial, planner)
    except (*Rejected, ReadingBudgetError):
        return False
