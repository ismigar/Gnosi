"""Preserve original retrieval and literal PDF choices when coalescing review requests."""
from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from backend.domains.llm_wiki.chunking import encoded, records
from backend.domains.llm_wiki.review_continuity import _catalog_size, _excerpts, complete_edges
from backend.domains.llm_wiki.semantic_context import auxiliary_limit, source_view
from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key

if TYPE_CHECKING:
    from backend.domains.llm_wiki.contextual_reading import ContextualReader
    from backend.domains.llm_wiki.semantic_review_execution import ReviewBatch


def pool(reader: ContextualReader, batch: ReviewBatch, parts: list[ReviewBatch]) -> ReviewBatch | None:
    from backend.domains.llm_wiki.semantic_review_execution import review_page_context
    from backend.services.agent_context_budget import reading_price_counter
    reviewer = getattr(reader.dependencies, "reviewer", None)
    if not reviewer or not batch.pdf_reviewer:
        return None
    count, _ = reading_price_counter(str(getattr(reviewer, "provider", "")), str(getattr(reviewer, "model", "")))
    limit = auxiliary_limit(min(reader.budget, reviewer.input_budget), 10, 8000) * 15 // 16
    parts = [complete_edges(reader, part) for part in parts]
    anchors = [s for target in batch.targets for s in target[4]]
    own = {segment_source_key(s) for s in anchors}
    extras = {segment_source_key(s): s for part in parts for s in part.retrieved if segment_source_key(s) not in own}
    brain = {encoded(n): n for part in parts for n in records(part.payload.get("brain_notes"))}
    payload = {**batch.payload, "retrieved_originals": [source_view(s) for s in extras.values()],
               "brain_notes": list(brain.values())}
    combined = replace(batch, payload=payload, retrieved=list(extras.values()), continuity=False,
                       parts=tuple(len(part.entries) for part in parts))
    context = review_page_context(reader, combined)
    evidence = combined.evidence + context.additions
    sources = {segment_source_key(s) for s in evidence}
    excerpts = _excerpts(reader, combined, evidence)
    total = _catalog_size(anchors, list(extras.values()), count, excerpts)
    if total > _catalog_size(anchors, [], count, excerpts) + limit * len(parts):
        return None
    separate = 0
    for part in parts:
        originals = part.evidence + review_page_context(reader, part).additions
        if not all(segment_source_key(s) in sources for s in originals):
            return None
        before = _excerpts(reader, part, originals)
        for key, spans in before.items():
            for section, choices in spans.items():
                current = excerpts.get(key, {}).get(section)
                if current is None or not set(choices).issubset(current):
                    return None
        separate += _catalog_size([s for t in part.targets for s in t[4]], part.retrieved, count, before)
    return combined if total < separate else None
