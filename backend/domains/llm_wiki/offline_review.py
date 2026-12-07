"""Offline safety gates for draft notes an operator explicitly chooses to publish."""
from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING

from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.reading_action_contracts import dimension_schema, validate_note_dimensions
from backend.domains.llm_wiki.reading_contracts import validate_notes
from backend.domains.llm_wiki.reading_quality import prose_issues

if TYPE_CHECKING:
    from backend.domains.llm_wiki.contextual_reading import ContextualReader


def keep_bound_pending_notes(
    plans: Sequence[tuple[dict[str, object], dict[str, object]]],
    reader: ContextualReader,
) -> None:
    """Keep only pending notes with mechanically verified primary evidence."""
    citation_issues: Callable[..., list[list[str]]] | None = getattr(reader.dependencies, "citation_issues", None)
    all_pending = [n for _, plan in plans for n in records(plan.get("notes")) if n.get("review_status") == "pending"]
    if not all_pending:
        return
    if citation_issues is None:
        raise RuntimeError("The offline citation verifier is unavailable")
    # Check every citation individually without changing a source or writing a PDF
    # highlight. Non-PDF excerpts still pass the literal check below.
    candidates = [c for note in all_pending for c in records(note.get("citations"))]
    geometry = citation_issues([{"citations": [c]} for c in candidates], reader.origins)
    results = iter(geometry)
    for chunk, plan in plans:
        primary = records(chunk.get("segments"))
        evidence = records(plan.get("evidence_segments"))
        kept = []
        omitted = 0
        for index, note in enumerate(records(plan.get("notes")), start=1):
            if note.get("review_status") != "pending":
                kept.append(note)
                continue
            citations = records(note.get("citations"))
            eligible = [citation for citation in citations if not next(results)]
            bound = [citation for citation in eligible
                     if isinstance(citation.get("quote"), str) and str(citation["quote"]).strip() and any(
                         citation.get("segment_id") == source.get("id")
                         and str(citation["quote"]) in str(source.get("text", ""))
                         and (citation.get("source_locator") is None
                              or citation["source_locator"] == source.get("locator"))
                         for source in evidence)]
            cleaned = {**note, "citations": bound}
            # No fallback may manufacture a citation or move an idea to a
            # different primary. A valid original excerpt can however remain
            # accessible when the full draft is unsafe to expose.
            primary_id = cleaned.get("source_segment_id")
            if not any(citation.get("segment_id") == primary_id == source.get("id")
                       and str(citation["quote"]) in str(source.get("text", ""))
                       for citation in bound for source in primary):
                omitted += 1
                continue
            try:
                validate_notes({**plan, "notes": [cleaned]}, primary, evidence)
                if prose_issues(cleaned, evidence, reader.language, allow_processing_boundary_caveat=True):
                    raise ValueError("The pending note contains unsafe or malformed prose")
                validate_note_dimensions({"notes": [cleaned]}, reader.dimensions)
            except ValueError:
                cleaned = {"title": f"Source excerpt ({chunk.get('id')}, {index})",
                           "body_md": "Draft text withheld; see the verified source excerpt.",
                           "source_segment_id": primary_id, "citations": bound, "review_status": "pending",
                           "review_reason": note.get("review_reason"), "review_stage": note.get("review_stage"),
                           "review_placeholder": True,
                           "dimensions": {key: [] for key in dimension_schema(reader.dimensions)["required"]},
                           "classification_reason": "Classification withheld pending review."}
                validate_notes({**plan, "notes": [cleaned]}, primary, evidence)
                validate_note_dimensions({"notes": [cleaned]}, reader.dimensions)
            if len(bound) < len(citations):
                cleaned["review_citations_removed"] = len(citations) - len(bound)
            kept.append(cleaned)
        plan["notes"] = kept
        if omitted:
            plan["offline_omitted_notes"] = int(str(plan.get("offline_omitted_notes") or 0)) + omitted
    if next(results, None) is not None:
        raise RuntimeError("The offline citation verifier returned mismatched results")
