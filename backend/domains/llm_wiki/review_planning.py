"""Plan whole, adjacent first-pass PDF reviews. Never regroup a paid or disputed range."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, TYPE_CHECKING

from backend.domains.llm_wiki.chunking import encoded, records
from backend.domains.llm_wiki.contextual_reading import fingerprint
from backend.domains.llm_wiki.review_sizing import review_output_limit, rewrite_cost
from backend.domains.llm_wiki.source_structure import section_path
from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge, _has_answer_tokens

if TYPE_CHECKING:
    from backend.domains.llm_wiki.contextual_reading import ContextualReader
    from collections.abc import Iterator
    from backend.domains.llm_wiki.semantic_review_execution import ReviewBatch, Target
    from backend.domains.llm_wiki.semantic_reading import SemanticReader
    from backend.domains.llm_wiki.semantic_review_evidence import ReviewCheckpointKeys

Layout = dict[int, tuple[str, int]]
Row = dict[str, Any]


@dataclass(frozen=True)
class Window:
    offset: int
    width: int
    section: str
    pages: tuple[int, ...]
    cost: int
    from_index: bool = False


Boundaries = dict[tuple[object, object], tuple[int, bool]]


def _printed_boundaries(reader: ContextualReader) -> Boundaries:
    """Older typographic paths can span several printed subsections. Preserve both boundaries."""
    from collections import Counter
    from backend.domains.llm_wiki.pdf_numbering import numbered_outline, possible_heading
    by_origin: dict[object, list[Row]] = {}
    for chunk in reader.chunks:
        if chunk.get("kind") == "pdf":
            by_origin.setdefault(chunk.get("origin_id"), []).extend(records(chunk.get("segments")))
    boundaries = {}
    for origin, sources in by_origin.items():
        if not any(str(node["key"]).startswith("pdf-typo:") for s in sources for node in section_path(s.get("locator"))):
            continue
        texts = [str(s["text"]) for s in sources]
        contents, headings, indexed, roman = numbered_outline(texts, texts)
        occurrences = Counter(s["id"] for s in sources)
        unlabelled = True
        matched = False
        start = -1
        for i, source in enumerate(sources):
            if i in headings:
                start = i
                matched = i in indexed
            if matched and (i in contents or possible_heading(texts[i], headings.get(i), roman_chapters=roman)):
                matched = False
            # Older snapshots can lack a section until the first detected
            # typographic heading. Never override one or fill gaps after it.
            loc = source.get("locator")
            if not isinstance(loc, dict) or any(loc.get(k) for k in ("chapter", "section", "section_path")):
                unlabelled = False
            proven = unlabelled and matched and occurrences[source["id"]] == 1
            boundaries[origin, source["id"]] = start, proven
    return boundaries


def _section(reader: ContextualReader, targets: list[Target], start: int, layout: Layout,
             boundaries: Boundaries) -> str:
    paths = set()
    for pos, target in enumerate(targets, start):
        chunk = reader.chunks[target[0]]
        loc = target[3].get("locator")
        path = section_path(loc)
        printed, verified = boundaries.get((chunk.get("origin_id"), target[3].get("id")), (None, False))
        if (not (path or verified) or chunk.get("kind") != "pdf" or not chunk.get("origin_id")
                or not isinstance(loc, dict) or layout.get(pos) != (chunk["origin_id"], loc.get("page"))):
            return ""
        paths.add(fingerprint([chunk["origin_id"], path, printed]))
    return paths.pop() if len(paths) == 1 else ""


def _baseline(reader: ContextualReader, state: Row, entries: list[Row], targets: list[Target],
              repairs: set[int], keys: ReviewCheckpointKeys, layout: Layout) -> list[Window]:
    from backend.domains.llm_wiki.semantic_review_execution import review_window
    windows = []
    boundaries = _printed_boundaries(reader)
    start = 0
    while start < len(entries):
        batch, routed = review_window(reader, state, entries, start, repairs, keys, layout)
        end = start + len(batch)
        section = _section(reader, targets[start:end], start, layout, boundaries) if routed else ""
        pages = tuple(dict.fromkeys(layout[j][1] for j in range(start, end) if j in layout))
        inferred = bool(section) and not section_path(targets[start][3].get("locator"))
        windows.append(Window(start, len(batch), section, pages, sum(map(rewrite_cost, batch)), inferred))
        start = end
    return windows


def _options(reader: ContextualReader, windows: list[Window], entries: list[Row], i: int) -> list[tuple[int, int]]:
    first = windows[i]
    reserve = review_output_limit(first.width)
    options = [(i + 1, reserve)]
    if not first.section:
        return options
    panels = {first.pages}
    pages = set(first.pages)
    cost = 960 + first.cost
    for j in range(i + 1, len(windows)):
        following = windows[j]
        stop = following.offset + following.width
        panels.add(following.pages)
        pages.update(following.pages)
        # Reuse the exact original panels. The visual transport supports up
        # to three, without shrinking a page or changing its colour depth.
        if (following.section != first.section or stop - first.offset > 12
                or len(pages) > 4 or len(panels) > 3):
            break
        reserve += review_output_limit(following.width)
        cost += following.cost
        required = (115 * cost + 99) // 100
        if required > 16384:
            break
        if reader.dependencies.count_tokens(encoded(entries[first.offset:stop])) > reader.budget // 3:
            break
        required = max(required, review_output_limit(stop - first.offset))
        if required <= reserve:
            options.append((j + 1, min(reserve, 8192 if required <= 8192 else 16384)))
    return options


def _choose(reader: ContextualReader, windows: list[Window], entries: list[Row]) -> dict[int, tuple[int, int]]:
    # Minimize same-page cuts, then requests, then output reservations. Every
    # edge consumes one or more complete baseline windows in original order.
    best = {len(windows): (0, 0, 0)}
    choices = {}
    for i in reversed(range(len(windows))):
        def score(item: tuple[int, int]) -> tuple[int, int, int]:
            j, cap = item
            start = windows[i].offset
            cut = start > 0 and bool(windows[i].pages and windows[i - 1].pages
                                     and windows[i].pages[0] == windows[i - 1].pages[-1])
            cuts, calls, output = best[j]
            return cuts + int(cut), calls + 1, output + cap
        chosen = min(_options(reader, windows, entries, i), key=score)
        choices[i] = chosen
        best[i] = score(chosen)
    return choices


def _record_margin(shortfalls: dict[str, Row], window: Window, keys: ReviewCheckpointKeys) -> None:
    cap = review_output_limit(window.width)
    if window.pages and cap < window.cost + 960 <= 16384:
        shortfalls[str(window.offset)] = {
            "widths": [window.width], "key": keys.key(window.offset, window.width),
            "output": cap, "extra": window.cost + 960 - cap,
        }


def install_plan(reader: ContextualReader, state: Row, entries: list[Row], targets: list[Target],
                 repairs: set[int], keys: ReviewCheckpointKeys, layout: Layout, *,
                 include_unmerged: bool = False) -> bool:
    if (not state.get("review_planning") or "review_pool" in state or not layout
            or not state.get("hierarchical_reading") or not state.get("review_continuity")
            or any(state.get(field) for field in ("reviewed_groups", "pending_review_groups", "review_range_limits",
                                                 "review_size_limit", "evidence_round_findings"))):
        return False
    windows = _baseline(reader, state, entries, targets, repairs, keys, layout)
    choices = _choose(reader, windows, entries)
    plan: dict[str, Row] = {}
    shortfalls: dict[str, Row] = {}
    i = 0
    while i < len(windows):
        first = windows[i]
        j, cap = choices[i]
        widths = [w.width for w in windows[i:j]]
        slot: Row = {"widths": widths, "key": keys.key(first.offset, sum(widths)), "output": cap}
        if len(widths) > 1:
            plan[str(first.offset)] = slot
            if first.from_index:
                slot["check_indexed_group"] = True
        if len(widths) == 1 or first.from_index:
            # Until an inferred merge passes the complete price and evidence
            # checks, retain each original's eligibility for response margin.
            for window in windows[i:j]:
                _record_margin(shortfalls, window, keys)
        i = j
    state["review_pool"] = plan
    if plan or include_unmerged:
        # A later accepted/rejected group can truncate the look-ahead that
        # originally produced a page cut. Keep that earlier width addressable.
        state["review_baseline"] = {str(w.offset): [w.width, keys.key(w.offset, w.width)] for w in windows if w.pages}
    if shortfalls and plan:
        state["review_shortfalls"] = shortfalls
    return bool(plan) or include_unmerged


def _savings(state: Row) -> int:
    accepted = {slot["key"]: slot for start, slot in state["review_pool"].items()
                if slot["key"] in state["reviewed_groups"]
                and state.get("reviewed_ranges", {}).get(start) == sum(slot["widths"])}
    spare = 0
    for slot in accepted.values():
        if "section_credit" in slot:
            cohort, credit = slot["section_credit"]
            if credit < 0 or all(key in accepted for key in cohort):
                spare += credit
        elif "joint" in slot:
            other, borrowed = slot["joint"]
            spare += slot["credit"] + (borrowed if other in accepted else 0)
        else:
            spare += sum(map(review_output_limit, slot["widths"])) - slot["output"]
    return spare


def funded_batches(state: Row, waiting: list[ReviewBatch]) -> Iterator[ReviewBatch]:
    """Only accepted groups can fund page-trim deficits. Bind allocations before dispatch."""
    spare = _savings(state)
    pending = state.pop("review_shortfalls")
    for item in sorted(waiting, key=lambda b: pending[str(b.offset)]["extra"]):
        slot = pending[str(item.offset)]
        extra = slot.pop("extra")
        if spare >= extra:
            spare -= extra
            slot["output"] += extra
            state["review_pool"][str(item.offset)] = slot
    for batch in waiting:
        allocation = state["review_pool"].get(str(batch.offset))
        if allocation:
            batch = replace(batch, payload={**batch.payload, "_review_output_tokens": allocation["output"]})
        yield batch


def _recheck_margins(state: Row) -> None:
    """A restart can invalidate both a saving and the pending margin it financed."""
    pool = state.get("review_pool", {})
    for start, slot in list(pool.items()):
        if len(slot["widths"]) != 1 or "section_credit" in slot or slot["key"] in state["reviewed_groups"]:
            continue
        baseline = review_output_limit(slot["widths"][0])
        state.setdefault("review_shortfalls", {})[start] = {
            **slot, "output": baseline, "extra": slot["output"] - baseline,
        }
        del pool[start]


def _bind_indexed(engine: SemanticReader, batches: Iterator[ReviewBatch]) -> Iterator[ReviewBatch]:
    """Persist the selected key before either the pooled or original request can be paid."""
    provisional = {start for start, slot in engine.state.get("review_pool", {}).items()
                   if slot.get("check_indexed_group")}
    for batch in batches:
        # Preparing a batch lazily resolves its price and evidence checks.
        # Only the dispatching coordinator saves, never a planning probe.
        if str(batch.offset) in provisional:
            engine.save()
        yield batch


def dispatch(engine: SemanticReader, batches: Iterator[ReviewBatch], deferred: set[str],
             keys: ReviewCheckpointKeys, previous: dict[int, Row] | None = None) -> bool:
    from backend.domains.llm_wiki.semantic_review_execution import run_review_queue
    _recheck_margins(engine.state)
    batches = _bind_indexed(engine, batches)
    pending = engine.state.get("review_shortfalls", {})
    if not pending and not previous:
        return run_review_queue(engine, batches, deferred, keys)
    waiting = []
    following = []
    held: set[int] = set()

    def initial() -> Iterator[ReviewBatch]:
        for batch in batches:
            slot = pending.get(str(batch.offset))
            if batch.offset in held:
                following.append(batch)
            elif previous and batch.offset in previous and batch.redistribution:
                held.add(batch.offset + len(batch.entries))
                yield replace(batch, rollback=previous[batch.offset])
            elif slot and slot["key"] == batch.key and batch.key not in engine.state["reviewed_groups"]:
                waiting.append(batch)
            else:
                yield batch

    if not run_review_queue(engine, initial(), deferred, keys):
        return False
    if following and not run_review_queue(engine, iter(following), deferred, keys):
        return False
    if not pending:
        return True
    # The entire first wave has drained, including capacity and budget
    # rejections. Requests may run out of order, results are read in order.
    remaining = list(funded_batches(engine.state, waiting))
    return not remaining or run_review_queue(engine, iter(remaining), deferred, keys)


def window_size(state: Row, offset: int, maximum: int, keys: ReviewCheckpointKeys) -> int:
    slot = state.get("review_pool", {}).get(str(offset))
    if slot:
        width, key = sum(slot["widths"]), slot["key"]
    else:
        width, key = state.get("review_baseline", {}).get(str(offset), [0, ""])
    return int(width) if 0 < width <= maximum and keys.key(offset, width) == key else 0


def planned(state: Row, start: int, keys: ReviewCheckpointKeys, size: int) -> Row | None:
    slot = state.get("review_pool", {}).get(str(start))
    if (isinstance(slot, dict) and sum(slot["widths"]) == size and slot["key"] == keys.key(start, size)):
        return slot
    return None


def restore_parts(state: Row, start: int, widths: tuple[int, ...]) -> None:
    """Return only the rejected interval to its original boundaries."""
    state["review_pool"].pop(str(start), None)
    boundaries = state.setdefault("review_boundaries", {})
    for width in widths:
        boundaries[str(start)] = width
        start += width


def _pinned(batch: ReviewBatch, preflight: bool) -> bool:
    saved = batch.redistribution
    if not saved or (preflight and saved.get("recovery")):
        return False
    return preflight or bool(saved.get("section"))


def recover_wave(engine: SemanticReader, failures: list[tuple[ReviewBatch, Exception]], completed: int) -> bool:
    from backend.services.reading_budget import ReadingBudgetError
    fatal = []
    limits = []
    declined = []
    revert = []
    for batch, error in sorted(failures, key=lambda item: item[0].offset):
        reservation_rejected = isinstance(error, ReadingBudgetError) and str(error) in {
            "reading_budget_pending_cost", "reading_budget_exhausted"}
        preflight = reservation_rejected or isinstance(error, ReadingInputTooLarge)
        if preflight and batch.rollback:
            revert.append(batch)
        elif reservation_rejected and str(error) == "reading_budget_pending_cost" and completed:
            # An overlapping request may have held the remaining allowance.
            # Retry after it settles, with its result cached. No paid blind retry:
            # the SDK must reserve again; a wave without new progress splits.
            continue
        elif _pinned(batch, preflight):
            # A sibling may already be paid. Never reinterpret section
            # intersections as the original requests after a partial answer.
            fatal.append(error)
        elif preflight and batch.has_margin:
            declined.append(batch.offset)
        elif len(batch.entries) > 1 and (_has_answer_tokens(error) or preflight):
            # A pre-transmission reservation can reject a large group while a
            # complete smaller group fits. Keep every note and its full maps;
            # halve only unsaved work, ending at one note if the cap still blocks.
            limits.append((batch, max(1, len(batch.entries) // 2), reservation_rejected))
        else:
            fatal.append(error)
    if not fatal:
        # A sibling split must not change the key of a possibly paid review.
        # Classify the complete drained wave before mutating shared grouping.
        for batch in revert:
            assert batch.rollback
            pool = engine.state["review_pool"]
            pool.pop(str(batch.offset + len(batch.entries)))
            pool.update(batch.rollback)
        for offset in declined:
            engine.state["review_pool"].pop(str(offset), None)
        for failed, limit, reservation in limits:
            if failed.parts:
                restore_parts(engine.state, failed.offset, failed.parts)
                continue
            if reservation and not failed.pdf_reviewer:
                engine.state["review_size_limit"] = min(limit, engine.state.get("review_size_limit", limit))
                continue
            local = engine.state.setdefault("review_range_limits", {})
            for position in range(failed.offset, failed.offset + len(failed.entries)):
                local[str(position)] = min(limit, local.get(str(position), limit))
    engine.save()
    if fatal:
        raise fatal[0]
    return not failures
