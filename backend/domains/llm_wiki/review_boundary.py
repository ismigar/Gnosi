"""Repair a same-page cut around a section change without weakening the review."""
from __future__ import annotations

from copy import copy
from itertools import groupby
from dataclasses import dataclass, replace
from typing import Any, TYPE_CHECKING

from backend.domains.llm_wiki.chunking import encoded, record, records
from backend.domains.llm_wiki.citation_continuity import slice_continuities
from backend.domains.llm_wiki.contextual_reading import ReadingCheckpointUnavailable
from backend.domains.llm_wiki.pdf_page_context import PageContext
from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge
from backend.domains.llm_wiki.review_continuity import complete_edges, _catalog_size
from backend.domains.llm_wiki.review_planning import Layout
from backend.domains.llm_wiki.review_pool import retained_citations
from backend.domains.llm_wiki.review_sizing import review_output_limit, rewrite_cost
from backend.domains.llm_wiki.semantic_context import auxiliary_limit, source_view
from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key
from backend.domains.llm_wiki.semantic_review_evidence import references, ReviewCheckpointKeys, originals
from backend.domains.llm_wiki.semantic_review_execution import (
    ReviewBatch, Target, _build_batch, prepare_batch, restore_review_sources, review_page_context,
)
from backend.domains.llm_wiki.source_structure import section_path

if TYPE_CHECKING:
    from backend.domains.llm_wiki.contextual_reading import ContextualReader
    from backend.domains.llm_wiki.semantic_reading import SemanticReader
    from backend.services.reading_review_boundary import Quote
    from collections.abc import Iterator

Row = dict[str, Any]


@dataclass(frozen=True)
class Boundary:
    start: int
    middle: int
    cut: int
    right: int
    end: int
    origin: str


def _path(source: Row) -> tuple[str, ...]:
    return tuple(encoded(node) for node in section_path(source.get("locator")))


def _cites_child(target: Target, positions: dict[str, int], child_indices: set[int]) -> bool:
    # review_material includes adjacent paragraphs even when the author
    # never referred to them. Require a literal from this physical source.
    for source in target[4]:
        if positions.get(segment_source_key(source), -1) not in child_indices:
            continue
        for citation in records(target[2].get("citations")):
            quote = citation.get("quote")
            if (citation.get("segment_id") == source["id"] and isinstance(quote, str)
                    and quote.strip() and quote in str(source["text"])):
                return True
    return False


def _linked(reader: ContextualReader, targets: list[Target], span: Boundary) -> bool:
    """The opener must actually reference the first child, with no intervening heading."""
    from backend.domains.llm_wiki.pdf_hierarchy import recover_pdf_hierarchy
    sources = originals([c for c in reader.chunks if c.get("origin_id") == span.origin])
    positions = {segment_source_key(s): i for i, s in enumerate(sources)}
    indices = [positions.get(segment_source_key(t[3]), -1) for t in targets[span.start:span.end]]
    if -1 in indices or len(positions) != len(sources) or indices != sorted(indices):
        return False
    # A legacy typographic heading can cover multiple printed subsections.
    # Require agreement with both boundaries. Never change citation locators.
    if any(str(n["key"]).startswith("pdf-typo:") for n in section_path(sources[indices[0]].get("locator"))):
        paths = [_path(sources[i]) for i in indices]
        split = span.cut - span.start
        if len(set(paths[:split])) != 1 or len(set(paths[split:])) != 1:
            return False
        sources = [{**s, "locator": {k: v for k, v in record(s["locator"]).items()
                                     if k not in ("section", "section_path")}} for s in sources]
        recover_pdf_hierarchy(sources, {}, {})
    paths = [_path(sources[i]) for i in indices]
    before, opening, child = paths[0], paths[span.cut - span.start], paths[-1]
    if (not opening or not before or before == opening or child[:-1] != opening
            or paths != [before] * (span.cut - span.start) + [opening] * (span.right - span.cut)
            + [child] * (span.end - span.right)):
        return False
    sequence = [path for path, _ in groupby(sources[indices[0]:indices[-1] + 1], key=_path)]
    if sequence != [before, opening, child] or before[:len(opening)] == opening:
        return False
    # The citation can be beyond the last note in this review but cannot
    # jump across an intervening subsection, even one with the same title.
    start = indices[span.right - span.start - 1] + 1
    end = next((i for i in range(indices[-1] + 1, len(sources)) if _path(sources[i]) != child), len(sources))
    members = {i for i in range(start, end) if _path(sources[i]) == child}
    return all(_cites_child(t, positions, members) for t in targets[span.cut:span.right])


def _candidates(state: Row, layout: Layout) -> Iterator[Boundary]:
    pool = state["review_pool"]
    for key, left in list(pool.items()):
        start = int(key)
        middle = start + sum(left["widths"])
        width, _ = state["review_baseline"].get(str(middle), [0, ""])
        right = middle + width
        if (width < 2 or str(middle) in pool or str(middle) in state.get("review_shortfalls", {})
                or str(right) not in pool or layout.get(middle - 1) != layout.get(middle)):
            continue
        end = right + sum(pool[str(right)]["widths"])
        origin = layout[start][0]
        if any(layout.get(i, ("", 0))[0] != origin for i in range(start, end)):
            continue
        for cut in range(middle + 1, right):
            if (layout[cut] != layout[cut - 1] and max(cut - start, end - cut) <= 12
                    and max(len({layout[i] for i in part}) for part in (range(start, cut), range(cut, end))) <= 4):
                yield Boundary(start, middle, cut, right, end, origin)


def preserve_links(batch: ReviewBatch, context: PageContext) -> PageContext:
    """An anchor that moved to the other request is still visible as support."""
    assert batch.redistribution
    needed = {(a, b) for a, b in batch.redistribution["links"]} - set(context.bindings)
    if not needed:
        return context
    positions = {segment_source_key(s): i for i, s in enumerate(batch.evidence + context.additions, 1)}
    added = [(positions[a], positions[b]) for a, b in sorted(needed)]
    return replace(context, pairs=[*context.pairs, *added], bindings=(*context.bindings, *sorted(needed)))


def restore(reader: ContextualReader, batch: ReviewBatch, slot: Row) -> ReviewBatch:
    saved = slot["redistribution"]
    retrieved = restore_review_sources(reader, saved["sources"])
    payload = {**batch.payload, "retrieved_originals": [source_view(s) for s in retrieved],
               "brain_notes": saved["brain"], "_review_output_tokens": slot["output"], "_review_redistribution": True}
    return replace(batch, payload=payload, retrieved=retrieved, continuity=False,
                   parts=tuple(slot["widths"]), redistribution=saved)


def _support(reader: ContextualReader, batch: ReviewBatch, parents: list[ReviewBatch]) -> Row:
    own = {segment_source_key(s) for s in batch.evidence}
    contexts = [review_page_context(reader, p) for p in parents]
    extra = {segment_source_key(s): s for p, ctx in zip(parents, contexts, strict=True)
             for s in p.evidence + ctx.additions if segment_source_key(s) not in own}
    brain = {encoded(n): n for p in parents for n in records(p.payload.get("brain_notes"))}
    return {"sources": references(list(extra.values())), "brain": list(brain.values()),
            "retained": sorted({r for p in parents for r in retained_citations(p)}),
            "links": sorted({pair for ctx in contexts for pair in ctx.bindings})}


def _within_limit(reader: ContextualReader, batch: ReviewBatch) -> bool:
    from backend.services.agent_context_budget import reading_price_counter
    reviewer = reader.dependencies.reviewer
    from backend.services.llm_wiki_reading_runtime import ReadingRuntime
    assert isinstance(reviewer, ReadingRuntime)
    count, _ = reading_price_counter(reviewer.provider, reviewer.model)
    limit = auxiliary_limit(min(reader.budget, reviewer.input_budget), 10, 8000) * 15 // 16
    anchors = [s for t in batch.targets for s in t[4]]
    finder = getattr(reader.dependencies, "pdf_quote_excerpts", None)
    excerpts = finder(batch.evidence, reader.origins, retained_citations(batch)) if finder else {}
    total = _catalog_size(anchors, batch.retrieved, count, excerpts)
    return total <= _catalog_size(anchors, [], count, excerpts) + limit * len(batch.parts)


def _propose(reader: ContextualReader, span: Boundary, batch: ReviewBatch,
             parents: list[ReviewBatch], prior: list[Quote]) -> tuple[Row, Quote]:
    from backend.services.reading_review_boundary import quote, visual
    opening = batch.offset == span.cut
    side = -1 if opening else 0
    widths = list(parents[side].parts)
    if opening:
        widths.insert(0, span.right - span.cut)
    else:
        widths.append(span.cut - span.middle)
    requirement = (115 * (960 + sum(map(rewrite_cost, batch.entries))) + 99) // 100
    cap = max(prior[side].output, review_output_limit(len(batch.entries)), ((requirement + 2047) // 2048) * 2048)
    if cap > 18432 or reader.dependencies.count_tokens(encoded(batch.entries)) > reader.budget // 3:
        raise ReadingInputTooLarge("Review would exceed safe window")
    saved = _support(reader, batch, parents)
    saved.update(visual=visual(prior[0], prior[1], span.origin), opening=opening)
    slot = {"key": batch.key, "widths": widths, "output": cap, "redistribution": saved,
            "credit": sum(map(review_output_limit, parents[side].parts)) - cap}
    try:
        combined = restore(reader, batch, slot)
    except RuntimeError as error:
        if not str(error).startswith("reading_quality_unresolved: saved review evidence changed"):
            raise
        raise ReadingInputTooLarge("Cannot reproduce the combined sources") from error
    links = slice_continuities(combined.evidence)
    if any(not slice_continuities(p.evidence) <= links for p in parents):
        raise ReadingInputTooLarge("Missing previously available citation links")
    if not _within_limit(reader, combined):
        raise ReadingInputTooLarge("Combined auxiliary evidence exceeds allowance")
    result = quote(reader, combined)
    if not all(result.covers(old) for old in prior):
        raise ReadingInputTooLarge("Missing previously available quotations")
    return slot, result


def _compare(engine: SemanticReader, span: Boundary, entries: list[Row], targets: list[Target],
             global_map: str, notes_map: str, repairs: set[int], keys: ReviewCheckpointKeys, layout: Layout) -> None:
    from backend.services.reading_review_boundary import quote
    from backend.services.reading_budget import fits_remaining
    reader = engine.reader
    pool = engine.state["review_pool"]
    probe = copy(engine)
    probe.state = {**engine.state, "review_pool": pool.copy(), "review_boundaries": {}}
    offsets = [span.start, span.middle, span.right]
    parents = [complete_edges(reader, prepare_batch(probe, entries, targets, i, global_map, notes_map, repairs,
                                                     keys, layout)) for i in offsets]
    if (not parents[0].parts or not parents[2].parts
            or [b.offset + len(b.entries) for b in parents] != [span.middle, span.right, span.end]):
        return
    old = [quote(reader, p) for p in parents]

    def build(start: int, end: int) -> ReviewBatch:
        return _build_batch(engine, entries[start:end], targets, start, global_map, notes_map, keys, True, True)

    left, first = _propose(reader, span, build(span.start, span.cut), parents[:2], old[:2])
    right, second = _propose(reader, span, build(span.cut, span.end), parents[1:], old[1:])
    amount = first.amount + second.amount
    if (first.output + second.output > sum(q.output for q in old)
            or first.text_bound + second.text_bound > sum(q.text_bound for q in old)
            or len(first.panels) + len(second.panels) > sum(len(q.panels) for q in old)
            or amount > sum(q.amount for q in old) or not fits_remaining(amount)):
        return
    # The eliminated request covers the extra allowance only when both
    # sides are accepted. Preserve the previous funding of other windows.
    left["joint"] = [right["key"], first.output - old[0].output]
    right["joint"] = [left["key"], second.output - old[2].output]
    del pool[str(span.right)]
    pool.update({str(span.start): left, str(span.cut): right})


def redistribute(engine: SemanticReader, entries: list[Row], targets: list[Target], global_map: str, notes_map: str,
                 repairs: set[int], keys: ReviewCheckpointKeys, layout: Layout) -> dict[int, Row]:
    """Run only once, before any first-pass job can be submitted or paid."""
    from backend.services.reading_review_boundary import eligible
    if not eligible(getattr(engine.deps, "reviewer", None)):
        return {}
    previous: dict[int, Row] = {}
    pool = engine.state["review_pool"]
    last = 0
    for span in list(_candidates(engine.state, layout)):
        if span.start < last or not _linked(engine.reader, targets, span):
            continue
        backup = {str(i): pool[str(i)] for i in (span.start, span.right)}
        try:
            _compare(engine, span, entries, targets, global_map, notes_map, repairs, keys, layout)
        except (ValueError, ReadingInputTooLarge, ReadingCheckpointUnavailable, OSError):
            continue
        if str(span.cut) in pool:
            previous[span.start] = backup
            last = span.end
    return previous


def plan_reviews(engine: SemanticReader, entries: list[Row], targets: list[Target], global_map: str, notes_map: str,
                 repairs: set[int], keys: ReviewCheckpointKeys, layout: Layout) -> dict[int, Row]:
    from backend.domains.llm_wiki.review_planning import install_plan
    if not install_plan(engine.reader, engine.state, entries, targets, repairs, keys, layout, include_unmerged=True):
        return {}
    from backend.domains.llm_wiki.review_sections import regroup
    previous = redistribute(engine, entries, targets, global_map, notes_map, repairs, keys, layout)
    regroup(engine, entries, targets, global_map, notes_map, repairs, keys, layout)
    from backend.domains.llm_wiki.review_cohesion import consolidate
    if consolidate(engine, entries, targets, global_map, notes_map, repairs, keys, layout):
        # The old two-window rollback cannot be applied to a different cohort.
        engine.save()
        return {}
    if not engine.state["review_pool"]:
        # A fresh baseline is also useful when no same-section neighbours
        # could merge. Discard it on decline, preserving original scheduling.
        engine.state.pop("review_baseline", None)
    return previous
