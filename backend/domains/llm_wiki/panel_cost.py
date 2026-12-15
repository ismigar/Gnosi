"""Price pending interpretation layouts against the same snapshot before dispatch."""
from __future__ import annotations

from copy import copy
from typing import Any

from backend.domains.llm_wiki.chunking import encoded
from backend.domains.llm_wiki.panel_planning import alternatives, panel_request
from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge
from backend.domains.llm_wiki.reading_hierarchy import Chunk
from backend.domains.llm_wiki.semantic_quote_selection import quote_selection


def _estimate(engine: Any, run: list[Chunk], groups: list[list[Any]], measure: Any,
              planned: dict[object, list[int]] | None, cache: dict[tuple[object, int, bool], int]) -> int:
    from backend.services.agent_context_budget import _IMAGE_TOKEN_ALLOWANCE
    from backend.services.llm_wiki_reading_runtime import compact_structured_input
    from backend.domains.llm_wiki.pdf_visual_pages import _MAX_PAGES_PER_PANEL
    from backend.services.openai_usage_pricing import LONG_INPUT

    reader = engine.reader
    visual = reader.pdf_visual_pages[str(run[0]["origin_id"])]
    trial = copy(engine)
    trial._planned_pages = planned or {}
    from backend.domains.llm_wiki.pdf_review_excerpts import quote_bindings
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
        request = {**prepared["payload"], "phase": "interpret", "reading_engine": "semantic",
                   "resource": reader.title, "language": reader.language, "output_schema": prepared["schema"]}
        pages = (planned[batch[0]["id"]] if planned is not None else list(dict.fromkeys(
            s["location"]["page"] for v in group for s in v["passages"]
            if s["location"].get("page") in visual))[:_MAX_PAGES_PER_PANEL])
        panels = (len(pages) + _MAX_PAGES_PER_PANEL - 1) // _MAX_PAGES_PER_PANEL
        if panels:
            digest = "f1b3d5a7" * 8
            request = panel_request(request, pages, visual, digest, [digest] * panels)
        evidence = prepared["evidence"]
        bindings = quote_bindings(evidence)
        if len({visible for visible, _ in bindings}) < len(set(bindings)):
            request["pdf_quote_sources"] = bindings
        request = reader._review_request(request, "interpret", None, evidence, bindings, False, None)
        selection = quote_selection(request)
        if selection is None:
            raise ReadingInputTooLarge("Cannot forecast quote selection")
        wire = compact_structured_input(selection.input)
        count = engine.deps.count_tokens
        if planned is not None:
            capacity = max(count(encoded(request)), count(wire, output_schema=selection.schema))
            if capacity + len(pages) * _IMAGE_TOKEN_ALLOWANCE + 4096 > reader.budget:
                raise ReadingInputTooLarge("Insufficient room for the complete section")
        # No credit for caching, omitted responses or shorter notes. Same model,
        # same primary passages and no more calls. Include schema and image framing.
        text = measure(wire) + measure(encoded(selection.schema))
        price = text + panels * (_IMAGE_TOKEN_ALLOWANCE + 128)
        if planned is not None and price * 2 + 4096 >= LONG_INPUT:
            raise ReadingInputTooLarge("Cannot guarantee the ordinary rate")
        cache[key] = price
        total += price
    return total


def choose_layout(engine: Any, run: list[Chunk], groups: list[list[Any]]) -> list[list[Any]]:
    """Use only the current continuous PDF range. Gaps and explicit smaller retries stay untouched."""
    from backend.agent.model_catalog import catalog_model_metadata_index
    from backend.services.agent_context_budget import reading_price_counter

    engine._planned_pages = {}
    reader = engine.reader
    runtime = getattr(getattr(engine.deps, "generate_structured", None), "__self__", None)
    if (not reader.pdf_visual_pages or not run or runtime is None or not hasattr(runtime, "count_structured_tokens")
            or "global_map" not in engine.state or len(groups) < 2):
        return groups
    origin = str(run[0]["origin_id"])
    if (not reader.pdf_visual_pages.get(origin) or not reader.pdf_origin_file(origin)
            or any(c.get("kind") != "pdf" or c["origin_id"] != origin for c in run)):
        return groups
    index = next(i for i, c in enumerate(reader.chunks) if c["id"] == run[0]["id"])
    if reader.chunks[index:index + len(run)] != run:
        return groups
    metadata = catalog_model_metadata_index().get(f"{runtime.provider}:{runtime.model}", {})
    if "vision" not in metadata.get("tags", []):
        return groups
    measure, _ = reading_price_counter(runtime.provider, runtime.model)
    cache: dict[tuple[object, int, bool], int] = {}
    views = [item for group in groups for item in group]

    def price(start: int, end: int, pages: list[int]) -> int:
        return _estimate(engine, run[start:end], [views[start:end]], measure, {run[start]["id"]: pages}, cache)

    choices = alternatives(run, groups, reader.pdf_visual_pages, engine.deps.count_tokens, reader.budget, price)
    if not choices:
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
    return best
