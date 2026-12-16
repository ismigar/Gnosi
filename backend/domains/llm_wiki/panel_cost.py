"""Price pending interpretation layouts against the same snapshot before dispatch."""
from __future__ import annotations

from collections.abc import Callable
from copy import copy
from typing import Any

from backend.domains.llm_wiki.chunking import encoded
from backend.domains.llm_wiki.panel_planning import alternatives, panel_request
from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge
from backend.domains.llm_wiki.reading_hierarchy import Chunk
from backend.domains.llm_wiki.semantic_quote_selection import quote_selection


def _price(wire: str, schema: dict[str, Any], panels: int, measure: Callable[[str], int]) -> int:
    from backend.services.agent_context_budget import _IMAGE_TOKEN_ALLOWANCE
    return measure(wire) + measure(encoded(schema)) + panels * (_IMAGE_TOKEN_ALLOWANCE + 128)


def check_capacity(size: int, budget: int, pages: int, price: int) -> None:
    from backend.services.agent_context_budget import _IMAGE_TOKEN_ALLOWANCE
    from backend.services.openai_usage_pricing import LONG_INPUT
    if size + pages * _IMAGE_TOKEN_ALLOWANCE + 4096 > budget:
        raise ReadingInputTooLarge("Insufficient room for the complete section")
    if price * 2 + 4096 >= LONG_INPUT:
        raise ReadingInputTooLarge("Cannot guarantee the ordinary rate")


def check_dispatch(runtime: Any, envelope: Any, wire: str, schema: dict[str, Any], size: int) -> None:
    """The live memory and verified spans can grow after the initial planning snapshot."""
    if not isinstance(envelope, dict) or not envelope.get("compact_reading_units"):
        return
    from backend.services.agent_context_budget import reading_price_counter
    from backend.domains.llm_wiki.pdf_visual_pages import _MAX_PAGES_PER_PANEL
    pages = len(envelope.get("visual_pages", {}).get("pages", []))
    panels = (pages + _MAX_PAGES_PER_PANEL - 1) // _MAX_PAGES_PER_PANEL
    measure, _ = reading_price_counter(runtime.provider, runtime.model)
    capacity = max(size, runtime.count_tokens(encoded(envelope)))
    check_capacity(capacity, runtime.input_budget, pages, _price(wire, schema, panels, measure))


def _check_visual_input(engine: Any, request: dict[str, Any], pages: int) -> None:
    """Panel attachment precedes geometry, which can later remove entire note schemas."""
    from backend.services.agent_context_budget import _IMAGE_TOKEN_ALLOWANCE

    runtime = engine.deps.generate_structured.__self__
    # Match the order at attachment. Reserve room for the actual panel digests.
    wire = encoded({"phase": "interpret", "resource": engine.reader.title, "language": engine.reader.language,
                    "reading_engine": "semantic", **request})
    size = runtime.count_structured_tokens(wire) + _IMAGE_TOKEN_ALLOWANCE * pages + 256
    if size + 1024 > min(runtime.input_budget, engine.reader.budget):
        raise ReadingInputTooLarge("Optional support exceeds the visual attachment capacity")


def prepared_price(engine: Any, prepared: dict[str, Any], visual: dict[int, tuple[str, ...]],
                   pages: list[int], measure: Callable[[str], int], *, planned: bool, reserve: int | None = None) -> int:
    """Compare the same interpretation envelope with or without extra local support."""
    from backend.domains.llm_wiki.pdf_review_excerpts import quote_bindings
    from backend.services.llm_wiki_reading_runtime import compact_structured_input
    from backend.domains.llm_wiki.pdf_visual_pages import _MAX_PAGES_PER_PANEL

    reader = engine.reader
    request = {**prepared["payload"], "phase": "interpret", "reading_engine": "semantic",
               "resource": reader.title, "language": reader.language, "output_schema": prepared["schema"]}
    panels = (len(pages) + _MAX_PAGES_PER_PANEL - 1) // _MAX_PAGES_PER_PANEL
    if panels:
        digest = "f1b3d5a7" * 8
        request = panel_request(request, pages, visual, digest, [digest] * panels)
        # Recheck both the original and the proposed request when funding
        # support. Layout probes run before that step and have no reserve.
        if reserve is not None:
            _check_visual_input(engine, request, len(pages))
    evidence = prepared["evidence"]
    bindings = quote_bindings(evidence)
    if len({visible for visible, _ in bindings}) < len(set(bindings)):
        request["pdf_quote_sources"] = bindings
    request = reader._review_request(request, "interpret", None, evidence, bindings, False, prepared.get("pdf_citations"))
    selection = quote_selection(request)
    if selection is None:
        raise ReadingInputTooLarge("Cannot forecast quote selection")
    wire = compact_structured_input(selection.input)
    # No credit for caching, omitted responses or shorter notes.
    price = _price(wire, selection.schema, panels, measure)
    if planned:
        count = engine.deps.count_tokens
        capacity = max(count(encoded(request)), count(wire, output_schema=selection.schema))
        check_capacity(capacity + (reserve or 0), reader.budget, len(pages), price)
    return price


def _estimate(engine: Any, run: list[Chunk], groups: list[list[Any]], measure: Any,
              planned: dict[object, list[int]] | None, cache: dict[tuple[object, int, bool], int]) -> int:
    from backend.domains.llm_wiki.pdf_visual_pages import _MAX_PAGES_PER_PANEL
    reader = engine.reader
    visual = reader.pdf_visual_pages.get(str(run[0]["origin_id"]), {})
    trial = copy(engine)
    trial._planned_pages = planned or {}
    start = total = 0
    for group in groups:
        key = (run[start]["id"], len(group), planned is not None)
        if key in cache:
            total += cache[key]
            start += len(group)
            continue
        batch = run[start:start + len(group)]
        start += len(group)
        _, prepared = trial.prepare_interpretation(batch, engine.state["global_map"])
        pages = (planned[batch[0]["id"]] if planned is not None else list(dict.fromkeys(
            s["location"]["page"] for v in group for s in v["passages"]
            if s["location"].get("page") in visual))[:_MAX_PAGES_PER_PANEL])
        price = prepared_price(engine, prepared, visual, pages, measure, planned=planned is not None)
        cache[key] = price
        total += price
    return total


def choose_layout(engine: Any, run: list[Chunk], groups: list[list[Any]]) -> list[list[Any]]:
    """Use only the current continuous PDF range. Gaps and explicit smaller retries stay untouched."""
    from backend.agent.model_catalog import catalog_model_metadata_index
    from backend.services.agent_context_budget import reading_price_counter

    engine._planned_pages = {}
    engine._large_sections = set()
    engine._section_links = {}
    reader = engine.reader
    runtime = getattr(getattr(engine.deps, "generate_structured", None), "__self__", None)
    if (not run or runtime is None or not hasattr(runtime, "count_structured_tokens")
            or "global_map" not in engine.state or len(groups) < 2):
        return groups
    origin = str(run[0]["origin_id"])
    from backend.domains.llm_wiki.reading_hierarchy import route
    if (any(c.get("kind") != "pdf" or c["origin_id"] != origin for c in run)
            or not any(len(route(c)) >= 2 for c in run)):
        return groups
    index = next(i for i, c in enumerate(reader.chunks) if c["id"] == run[0]["id"])
    if reader.chunks[index:index + len(run)] != run:
        return groups
    metadata = catalog_model_metadata_index().get(f"{runtime.provider}:{runtime.model}", {})
    if reader.pdf_visual_pages.get(origin) and (
            "vision" not in metadata.get("tags", []) or not reader.pdf_origin_file(origin)):
        return groups
    measure, _ = reading_price_counter(runtime.provider, runtime.model)
    cache: dict[tuple[object, int, bool], int] = {}
    views = [item for group in groups for item in group]

    def price(start: int, end: int, pages: list[int]) -> int:
        return _estimate(engine, run[start:end], [views[start:end]], measure, {run[start]["id"]: pages}, cache)

    choices = alternatives(run, groups, reader.pdf_visual_pages, engine.deps.count_tokens, reader.budget, price)
    from backend.domains.llm_wiki.whole_sections import improve_layout, split_count
    if not split_count(run, groups):
        return groups
    try:
        ceiling = _estimate(engine, run, groups, measure, None, cache)
    except ReadingInputTooLarge:
        return groups
    best = groups
    for layout, pages in choices:
        try:
            estimate = _estimate(engine, run, layout, measure, pages, cache)
        except ReadingInputTooLarge:
            continue
        if estimate < ceiling:
            best, engine._planned_pages, ceiling = layout, pages, estimate
    return improve_layout(engine, run, groups, best, ceiling, measure, metadata)
