"""Preserve original retrieval and literal PDF choices when coalescing review requests."""
from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, Any

from backend.domains.llm_wiki.chunking import encoded, records
from backend.domains.llm_wiki.review_continuity import _catalog_size, _excerpts, complete_edges
from backend.domains.llm_wiki.semantic_context import auxiliary_limit, source_view
from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key

if TYPE_CHECKING:
    from backend.domains.llm_wiki.contextual_reading import ContextualReader
    from backend.domains.llm_wiki.semantic_review_execution import ReviewBatch


def _confirm_indexed(reader: ContextualReader, group: ReviewBatch, parts: list[ReviewBatch], output: int) -> bool:
    """Compare the complete first-pass envelopes while the original batches are still available."""
    from backend.domains.llm_wiki.citation_continuity import slice_continuities
    from backend.domains.llm_wiki.contextual_reading import ReadingCheckpointUnavailable
    from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge
    from backend.domains.llm_wiki.semantic_review_execution import review_page_context
    from backend.services.reading_budget import fits_remaining
    from backend.services.reading_review_boundary import eligible, quote

    if not eligible(reader.dependencies.reviewer):
        return False
    links = set(review_page_context(reader, group).bindings)
    slices = slice_continuities(group.evidence)
    for part in parts:
        if (not links.issuperset(review_page_context(reader, part).bindings)
                or not slice_continuities(part.evidence) <= slices):
            return False
    try:
        separate = [quote(reader, part) for part in parts]
        merged = quote(reader, replace(group, payload={**group.payload, "_review_output_tokens": output}))
    except (ValueError, ReadingInputTooLarge, ReadingCheckpointUnavailable, OSError):
        return False
    return (merged.output <= sum(q.output for q in separate)
            and merged.text_bound <= sum(q.text_bound for q in separate)
            and len(merged.panels) <= sum(len(q.panels) for q in separate)
            and all(merged.covers(q) and q.panels.items() <= merged.panels.items() for q in separate)
            and merged.amount <= sum(q.amount for q in separate) and fits_remaining(merged.amount))


def pool(reader: ContextualReader, batch: ReviewBatch, parts: list[ReviewBatch], *,
         indexed_output: int | None = None) -> ReviewBatch | None:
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
    if total >= separate:
        return None
    if indexed_output is not None and not _confirm_indexed(reader, combined, parts, indexed_output):
        return None
    return combined


def review_payload(reader: ContextualReader, batch: ReviewBatch, *,
                   originals: list[dict[str, object]] | None = None) -> tuple[Any, dict[str, Any]]:
    """Construct the same visual and source envelope for costing and dispatch."""
    from backend.domains.llm_wiki.citation_continuity import slice_continuities
    from backend.services.reading_correction_facsimile import attach_review_panels
    payload: dict[str, Any] = {"reading_engine": "semantic", **batch.payload, "output_schema": batch.schema}
    if batch.compact_navigation and not (batch.request_history or batch.parts or batch.redistribution):
        from backend.domains.llm_wiki.reading_navigation import focus_review
        focus_review(reader, payload, batch.targets)
    if batch.section_guide:
        from backend.domains.llm_wiki.review_section_context import include
        payload = include(payload, batch.section_guide)
    originals = batch.evidence if originals is None else originals
    if links := slice_continuities(originals):
        positions = {segment_source_key(original): i for i, original in enumerate(originals, 1)}
        payload["source_continuity_pairs"] = [[positions[a], positions[b]] for a, b in sorted(links)]
    reviewer = getattr(reader.dependencies, "reviewer", None) if batch.pdf_reviewer else None
    if reviewer is None:
        if batch.redistribution and "units" in batch.redistribution:
            from backend.domains.llm_wiki.contextual_reading import ReadingCheckpointUnavailable
            raise ReadingCheckpointUnavailable("Section reviewer unavailable")
        return None, payload
    if batch.redistribution:
        from backend.services.reading_review_boundary import attach
        saved = batch.redistribution
        if "reservation" in saved and (batch.request_history or any(
                k in payload for k in ("provisional_review", "prior_findings", "disputed_claims"))):
            # Scoped and joint evidence rounds, including a resumed dispute,
            # have their own prompt, capacity check and atomic reservation.
            saved = {k: v for k, v in saved.items() if k != "reservation"}
        return attach(reviewer, reader, saved, payload)
    runtime, attached = attach_review_panels(reviewer, reader, [t[3] for t in batch.targets], payload, batch.parts)
    if (batch.simple_scan_candidate and not batch.parts and not batch.request_history and not batch.has_margin
            and attached.get("corroborated_scan") and not attached.get("visual_pages")
            and not any(attached.get(k) for k in ("prior_findings", "provisional_review", "evidence_lookup",
                                                   "separate_pdf_assessment", "disputed_claims"))):
        return None, attached
    return runtime, attached


def retained_citations(batch: ReviewBatch) -> list[tuple[str, str]]:
    from backend.domains.llm_wiki.pdf_review_excerpts import partial_citations
    retained = partial_citations([t[2] for t in batch.targets], batch.evidence)
    if batch.redistribution:
        retained.extend((sid, quote) for sid, quote in batch.redistribution["retained"])
        return list(dict.fromkeys(retained))
    return retained
