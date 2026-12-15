"""Finance optional cross-section evidence from lossless transport savings."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from backend.domains.llm_wiki.chunking import _OversizeLocator, record, records
from backend.domains.llm_wiki.panel_cost import prepared_price
from backend.domains.llm_wiki.pdf_topics import Support, TopicIndex, visual_outline
from backend.domains.llm_wiki.pdf_visual_pages import _MAX_PAGES_PER_PANEL
from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge
from backend.domains.llm_wiki.reading_hierarchy import Chunk, route
from backend.domains.llm_wiki.section_links import append_support


def _index(engine: Any, origin: str) -> TopicIndex | None:
    chunks = [c for c in engine.reader.chunks if c["origin_id"] == origin]
    if len({route(c) for c in chunks}) < 2:
        return None
    source = engine.reader.pdf_origin_file(origin)
    if not source:
        return None
    segments = [s for c in chunks for s in records(c["segments"])]
    visual = visual_outline(Path(source[0]), source[1], segments)
    if not visual:
        return None
    try:
        return TopicIndex(chunks, visual, engine.deps.count_tokens, engine.reader.budget)
    except _OversizeLocator:
        # An unusually deep secondary outline must not block a valid primary reading.
        return None


def _with_support(prepared: dict[str, Any], links: list[Support]) -> dict[str, Any]:
    original = prepared["payload"]
    # Response aliases alone must never allocate a double output allowance.
    payload = {**original, "compact_response": True, "compact_reading_units": True,
               "retrieved_originals": list(original["retrieved_originals"])}
    result = {**prepared, "payload": payload, "evidence": list(prepared["evidence"])}
    if links:
        spans = append_support(links, payload, result["evidence"])
        if spans:
            result["pdf_citations"] = list(dict.fromkeys([*prepared.get("pdf_citations", []), *spans]))
    return result


def _pages(selected: list[Chunk], visual: dict[int, tuple[str, ...]]) -> list[int]:
    pages = [p for c in selected for s in records(c["segments"])
             if type(p := record(s.get("locator")).get("page")) is int and p in visual]
    return list(dict.fromkeys(pages))[:_MAX_PAGES_PER_PANEL]


def _fund(prepared: dict[str, Any], links: list[Support],
          price: Callable[[dict[str, Any], int], int], balance: int) -> tuple[dict[str, Any], int]:
    """Only back off newly suggested links. The original delivery is always a fallback."""
    try:
        baseline = price(prepared, 0)
    except ReadingInputTooLarge:
        return prepared, balance
    for length in range(len(links), -1, -1):
        candidate = _with_support(prepared, links[:length])
        try:
            cost = price(candidate, 1024 if length else 0)
        except ReadingInputTooLarge:
            continue
        if cost <= baseline + balance and (length or cost < baseline):
            return candidate, baseline + balance - cost
    return prepared, balance


class TopicBudget:
    """Used serially when freezing new requests, never for planning probes or paid retries."""

    def __init__(self) -> None:
        self.origin = ""
        self.index: TopicIndex | None = None
        self.balance = 0

    def enrich(self, engine: Any, selected: list[Chunk], prepared: dict[str, Any]) -> dict[str, Any]:
        from backend.services.agent_context_budget import reading_price_counter

        runtime = getattr(getattr(engine.deps, "generate_structured", None), "__self__", None)
        if runtime is None or not hasattr(runtime, "count_structured_tokens") or selected[0].get("kind") != "pdf":
            return prepared
        origin = str(selected[0]["origin_id"])
        if any(c.get("origin_id") != origin for c in selected):
            return prepared
        if origin != self.origin:
            self.origin = origin
            self.balance = 0
            self.index = _index(engine, origin)
        if self.index is None:
            return prepared
        visual = engine.reader.pdf_visual_pages.get(origin, {})
        pages = prepared["panel_pages"] if "panel_pages" in prepared else _pages(selected, visual)
        measure, _ = reading_price_counter(runtime.provider, runtime.model)

        def price(request: dict[str, Any], reserve: int) -> int:
            return prepared_price(engine, request, visual, pages, measure, planned=True, reserve=reserve)

        links = self.index.supports(selected, prepared["evidence"])
        result, self.balance = _fund(prepared, links, price, self.balance)
        return result
