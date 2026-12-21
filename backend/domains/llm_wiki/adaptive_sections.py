"""Plan structured reading by workload. Keep the ordinary schedule as a cost ceiling."""
from __future__ import annotations

import os
import re
from collections.abc import Callable
from typing import Any

from backend.domains.llm_wiki.chunking import encoded, records
from backend.domains.llm_wiki.reading_hierarchy import Chunk, route
from backend.domains.llm_wiki.semantic_context import source_view


def _breaks(run: list[Chunk]) -> set[int]:
    breaks = set()
    for i in range(1, len(run)):
        left, right = run[i - 1], run[i]
        if left.get("origin_id") != right.get("origin_id"):
            continue
        last = str(records(left["segments"])[-1]["text"]).rstrip()
        first = str(records(right["segments"])[0]["text"]).lstrip()
        if route(left) == route(right) or (first[:1].islower() and not last.endswith((".", "!", "?"))):
            breaks.add(i)
    return breaks


def _load(chunk: Chunk) -> int:
    # Each primary needs its own schema entry and disposition. Allow more
    # output for multiple claims, dense enumeration and longer passages.
    return sum(120 + min(480, len(str(s["text"])) // 6 + 14 * len(re.findall(
        r"[.!?;:]\s", str(s["text"])))) for s in records(chunk["segments"]))


def _ranges(run: list[Chunk], views: list[Any], count: Callable[[str], int],
            limit: int, start: int, loads: list[int], *, slots: int = 1,
            extra_page: bool = False) -> list[tuple[int, int]]:
    raw: list[Chunk] = []
    pages: set[str] = set()
    work = 0
    ranges = []
    for i in range(start, len(run)):
        c = run[i]
        if c.get("origin_id") != run[start].get("origin_id"):
            break
        work += loads[i]
        raw.extend(source_view({**s, "origin_label": c.get("origin_label")}) for s in records(c["segments"]))
        pages.update(str(p["location"].get("page")) for p in views[i]["passages"] if p["location"].get("page"))
        if i > start and (len(pages) > 12 * slots + int(extra_page) or work > 14336 * slots or len(raw) > 72 * slots):
            break
        size = count(encoded(views[start:i + 1]))
        if size > limit * slots or (i > start and (size > 40000 * slots or count(encoded(raw)) > slots * min(80000, 2 * limit))):
            break
        ranges.append((i + 1, size))
    return ranges


def _short_prose(chunk: Chunk) -> bool:
    """Only combine short, independent prose. Keep difficult sources on their normal path."""
    from backend.domains.llm_wiki.claim_alignment import CONDITION
    from backend.domains.llm_wiki.quantity_checks import _NUMBER
    from backend.domains.llm_wiki.review_risk import _SIGNAL

    segments = records(chunk.get("segments"))
    if chunk.get("kind") not in {"html", "epub", "text", "markdown", "docx"} or len(segments) != 1:
        return False
    source = segments[0]
    locator = source.get("locator") or {}
    text = str(source["text"]).strip()
    if not isinstance(locator, dict) or locator.get("block") not in (None, "p") or locator.get("requires_visual_review"):
        return False
    return (len(route(chunk)) > 1 and len(text) <= 320 and text.endswith((".", "!", "?", "…"))
            and not _SIGNAL.search(text) and not CONDITION.search(text)
            and not re.search(r"[|;:<>=≤≥]", text) and not any(m[2] for m in _NUMBER.finditer(text)))


def _combine_short(run: list[Chunk], views: list[Any], count: Callable[[str], int],
                   limit: int, ordinary: list[list[Any]]) -> list[list[Any]]:
    """Join complete windows without moving any boundary inside a section."""
    loads = [_load(c) for c in run]
    result: list[list[Any]] = []
    pilot = os.getenv("GNOSI_READING_PILOT_12") == "1"
    start = i = 0
    while i < len(ordinary):
        end = start + len(ordinary[i])
        # Pilot a third complete window only for very light prose. Avoid a
        # tiny tail, preserve all raw-input, section and retry boundaries.
        for width in ((3, 2) if pilot else (2,)):
            if i + width > len(ordinary) or (width == 3 and len(ordinary) - i == 4):
                continue
            stop = start + sum(map(len, ordinary[i:i + width]))
            group = run[start:stop]
            if width == 3 and any(re.search(
                    r"\b(?:above|below|preceding|following|previous|anterior|següent|siguiente|précédent|suivant)\b",
                    str(records(c["segments"])[0]["text"]), re.I) for c in group if records(c["segments"])):
                continue
            if (4 * (width - 1) < len(group) <= 4 * width
                    and len({route(c) for c in group}) == len(group)
                    and all(_short_prose(c) for c in group)
                    and sum(loads[start:stop]) <= 640 * width
                    and any(j == len(group) for j, _ in _ranges(group, views[start:stop], count, limit, 0, loads[start:stop]))):
                i += width - 1
                end = stop
                break
        result.append(views[start:end])
        start = end
        i += 1
    return result


def adaptive_batches(run: list[Chunk], views: list[Any], count: Callable[[str], int],
                     limit: int, ordinary: list[list[Any]],
                     visual: dict[str, dict[int, tuple[str, ...]]] | None) -> list[list[Any]]:
    """Prefer whole sections, then fewer calls and balanced requests."""
    if len(run) <= 4:
        return ordinary
    interior = _breaks(run)
    from itertools import accumulate
    boundaries = set(accumulate(map(len, ordinary)))
    if not boundaries.intersection(interior):
        return ordinary if visual else _combine_short(run, views, count, limit, ordinary)
    if not any(len(route(c)) >= 3 for c in run):
        return ordinary
    loads = [_load(c) for c in run]
    if visual:
        from backend.domains.llm_wiki.visual_schedule import visual_schedule
        return visual_schedule(run, views, count, limit, ordinary, visual, interior, loads)
    size = len(run)
    best = [(0, 0, 0)] * (size + 1)
    ends = [size] * size
    for i in reversed(range(size)):
        options = []
        for j, weight in _ranges(run, views, count, limit, i, loads):
            cuts, calls, volume = best[j]
            options.append(((cuts + int(j in interior), calls + 1, volume + weight**2), j))
        best[i], ends[i] = min(options)
    if best[0][1] > len(ordinary):
        return ordinary
    result = []
    start = 0
    while start < size:
        result.append(views[start:ends[start]])
        start = ends[start]
    return result


def _panels(run: list[Chunk], groups: list[list[Any]],
            visual: dict[str, dict[int, tuple[str, ...]]]) -> set[tuple[int, int]]:
    """Every primary must retain its originally visible pages in its own request."""
    from backend.domains.llm_wiki.pdf_visual_pages import _MAX_PAGES_PER_PANEL
    shown = set()
    offset = 0
    for group in groups:
        included: dict[int, None] = {}
        for i, view in enumerate(group, offset):
            pages = visual.get(str(run[i]["origin_id"]), {})
            for passage in view["passages"]:
                page = passage["location"].get("page")
                if page in pages and (page in included or len(included) < _MAX_PAGES_PER_PANEL):
                    included[page] = None
                    shown.add((i, page))
        offset += len(group)
    return shown


def complete_context(chunks: list[Chunk], selected: list[Chunk], evidence: list[Chunk],
                     count: Callable[[str], int], budget: int) -> list[Chunk]:
    """Only add whole, contiguous section remainders. Never replace existing evidence."""
    ids = {c["id"] for c in selected}
    existing = {encoded(source_view(s)) for s in evidence}
    output: list[Chunk] = []
    for key in dict.fromkeys(route(c) for c in selected if len(route(c)) >= 3):
        others = [c for c in chunks if route(c) == key and c["id"] not in ids]
        additions = [{**s, "origin_label": c.get("origin_label")} for c in others for s in records(c["segments"])]
        additions = [s for s in additions if encoded(source_view(s)) not in existing]
        # Bound repeated context independently of model window, even on huge sections.
        if additions and len(additions) <= 72 and count(encoded([source_view(s) for s in output + additions])) <= min(80000, budget * 2 // 5):
            output.extend(additions)
    return output


def expand_interpretation(engine: Any, selected: list[Chunk], payload: dict[str, Any],
                          evidence: list[Chunk], schema: dict[str, Any]) -> tuple[dict[str, Any], list[Chunk]]:
    """Check both forms before adding context. Never enlarge a reduced retry."""
    from backend.domains.llm_wiki.reading_batch_recovery import batch_limit
    from backend.domains.llm_wiki.semantic_quote_selection import quote_selection
    from backend.services.llm_wiki_reading_runtime import compact_structured_input

    if (batch_limit(engine.deps.batch_size, engine.state) != 4
            or selected[0]["id"] not in getattr(engine, "_context_batches", set())):
        return payload, evidence
    budget = engine.reader.budget
    count = engine.deps.count_tokens
    additions = complete_context(engine.reader.chunks, selected, evidence, count, budget)
    if not additions:
        return payload, evidence
    expanded = {**payload, "retrieved_originals": [*payload["retrieved_originals"], *map(source_view, additions)],
                "instruction": payload["instruction"] + " Reconstruct the section in source order. Extract only primary"
                " passages. Cite context for examples, exceptions and qualifications where needed."}
    request = {**expanded, "phase": "interpret", "reading_engine": "semantic", "output_schema": schema}
    reserve = 12288  # four visual pages plus request envelope
    if count(encoded(request)) + reserve > budget:
        return payload, evidence
    selection = quote_selection(request)
    if selection is None:
        return payload, evidence
    runtime = getattr(count, "__self__", None)
    if runtime is not None and hasattr(runtime, "count_structured_tokens"):
        size = runtime.count_structured_tokens(encoded(request))
    else:
        size = count(compact_structured_input(selection.input)) + count(encoded(selection.schema))
    if size + reserve > budget:
        return payload, evidence
    return expanded, [*evidence, *additions]


def _catalog(sources: list[Chunk]) -> dict[str, Any]:
    from backend.domains.llm_wiki.semantic_repairs import quote_choices
    from backend.domains.llm_wiki.semantic_quote_contracts import share_review_sections

    catalog, _, _ = quote_choices([source_view(s) for s in sources])
    for entry in catalog:
        entry.pop("document", None)
    payload = {"instruction": "", "source_quotes": catalog}
    share_review_sections(payload)
    return payload


def funded_context(chunks: list[Chunk], remaining: list[Chunk], groups: list[list[Any]],
                   count: Callable[[str], int], budget: int) -> set[object]:
    """Fund whole sections only from projected savings on this pending schedule.

    Compare the same primary source catalogs with and without compaction.
    Never credit future cache hits, fewer calls, shorter answers or saved work.
    """
    from backend.domains.llm_wiki.reading_references_compact import compact_section_quotes
    from backend.services.agent_context_budget import reading_price_counter

    runtime = getattr(count, "__self__", None)
    measure, _ = reading_price_counter(getattr(runtime, "provider", ""), getattr(runtime, "model", ""))
    offset = savings = 0
    from collections import Counter
    occurrences = Counter(route(c) for c in chunks)
    candidates = []
    for group in groups:
        batch = remaining[offset:offset + len(group)]
        offset += len(group)
        if not any(len(route(c)) >= 3 for c in batch):
            continue
        primary = [{**s, "origin_label": c.get("origin_label")} for c in batch for s in records(c["segments"])]
        base = _catalog(primary)
        original = measure(encoded(base))
        compact_section_quotes(base)
        compact = measure(encoded(base))
        savings += original - compact
        local = Counter(route(c) for c in batch)
        split = {key for key, n in local.items() if len(key) >= 3 and n < occurrences[key]}
        if not split:
            continue
        from backend.domains.llm_wiki.semantic_context import reading_context
        context = reading_context(chunks, batch, {}, count, budget)
        evidence = records(context["evidence"])
        additions = complete_context(chunks, batch, evidence, count, budget)
        if additions:
            current = _catalog(evidence)
            compact_section_quotes(current)
            compact = measure(encoded(current))
            expanded = _catalog(evidence + additions)
            compact_section_quotes(expanded)
            extra = measure(encoded(expanded)) - compact + 64 + 6 * len(additions)
            candidates.append((max(0, extra), batch[0]["id"], split))
    return _allocate(candidates, savings)


def _allocate(candidates: list[tuple[int, object, set[tuple[str, ...]]]], savings: int) -> set[object]:
    """Fund both sides of each section together. A long section cannot veto unrelated ones."""
    bundles: list[tuple[int, set[object], set[tuple[str, ...]]]] = []
    for cost, key, paths in candidates:
        members = {key}
        connected = set(paths)
        separate = []
        for amount, batch_ids, sections in bundles:
            if sections.isdisjoint(connected):
                separate.append((amount, batch_ids, sections))
            else:
                cost += amount
                members.update(batch_ids)
                connected.update(sections)
        bundles = [*separate, (cost, members, connected)]
    funded = set()
    for cost, members, _ in sorted(bundles, key=lambda group: group[0]):
        if cost <= savings:
            funded.update(members)
            savings -= cost
    return funded
