"""Move a disputed PDF note only after an assessment of its new primary citation."""
from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, Any

from backend.domains.llm_wiki.chunking import encoded, record, records
from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.domains.llm_wiki.semantic_contracts import bind_quotations
from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key

if TYPE_CHECKING:
    from backend.domains.llm_wiki.contextual_reading import ContextualReader
    from backend.domains.llm_wiki.semantic_review_execution import ReviewBatch
    from backend.domains.llm_wiki.semantic_reading import SemanticReader


def proposed_anchor(reader: ContextualReader, batch: ReviewBatch, answer: dict[str, object]) -> ReviewBatch:
    """Only an isolated dispute can nominate a new anchor. Never guess between slices."""
    changes = records(answer.get("changes"))
    if len(batch.targets) != 1 or len(changes) != 1 or answer.get("evidence_requests"):
        return batch
    replacement = record(changes[0].get("replacement"))
    if not replacement.get("quotes"):
        return batch
    ci, ni, original, primary, sources = batch.targets[0]
    citations, evidence = bind_quotations(replacement, primary, batch.evidence)
    if any(c["segment_id"] == primary["id"] for c in citations):
        return batch
    candidate = evidence[0]
    origin = reader.chunks[ci].get("origin_id")
    matches = [(chunk, segment) for chunk in reader.chunks for segment in records(chunk.get("segments"))
               if segment["id"] == candidate["id"]]
    if not origin or len(matches) != 1:
        raise ValueError("A new primary requires a unique passage in the same document")
    chunk, segment = matches[0]
    actual = {**segment, "origin_label": chunk.get("origin_label", "")}
    if (chunk.get("origin_id") != origin or chunk.get("kind") != "pdf"
            or segment_source_key(actual) != segment_source_key(candidate)):
        raise ValueError("The new primary must match the same original document and location")
    return replace(batch, targets=[(ci, ni, original, candidate, sources)])


def anchor_receipt(batch: ReviewBatch, answer: dict[str, object], reviewer: str, proof: dict[str, object]) -> str:
    return canonical_hash([batch.key, segment_source_key(batch.targets[0][3]), answer, reviewer,
                           proof.get("assessment"), proof.get("decisions")])


def verified_batch(engine: SemanticReader, batch: ReviewBatch, answer: dict[str, object]) -> ReviewBatch:
    receipt = engine.state.get("resolved_review_findings", {}).get(batch.key, {})
    proof = record(receipt.get("proofs"))
    if "reanchor" not in proof:
        return batch
    updated = proposed_anchor(engine.reader, batch, answer)
    reviewer = getattr(engine.deps.reviewer, "identity", None)
    if (updated is batch or not reviewer or not proof.get("assessment") or not proof.get("decisions")
            or proof["reanchor"] != anchor_receipt(updated, answer, reviewer, proof)):
        raise ValueError("The new primary needs its original independent assessment")
    return updated


def relocate(reviewed: list[tuple[dict[str, object], dict[str, Any]]]) -> None:
    """Do not shift any paid review indices until the last batch has been applied."""
    moved = []
    for _, plan in reviewed:
        for note in plan["notes"]:
            if previous := note.pop("_reanchored_from", None):
                moved.append((plan, note, previous))
    for plan, note, previous in moved:
        destination = next(p for c, p in reviewed
                           if any(s["id"] == note["source_segment_id"] for s in records(c["segments"])))
        if destination is not plan:
            plan["notes"].remove(note)
            destination["notes"].append(note)
            support = [*records(destination.get("evidence_segments")), *records(plan.get("evidence_segments"))]
            destination["evidence_segments"] = list({encoded(s): s for s in support}.values())
        for row in plan["coverage"]:
            if row["segment_id"] == previous and not any(n["source_segment_id"] == previous for n in plan["notes"]):
                row["reason"] = "Independent review moved this note to its verified primary passage."
        for row in destination["coverage"]:
            if row["segment_id"] == note["source_segment_id"]:
                row["reason"] = "Verified primary passage for a reanchored note."
