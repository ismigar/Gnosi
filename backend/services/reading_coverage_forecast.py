"""Rebind already reviewed quotations for pricing only. Never write a review receipt."""
from __future__ import annotations

from typing import Any
from jsonschema import ValidationError

from backend.domains.llm_wiki.contextual_reading import ContextualReader
from backend.domains.llm_wiki.reading_quality import REVIEW_QUALITY_VERSION
from backend.domains.llm_wiki.reading_units import unit_audits
from backend.domains.llm_wiki.semantic_contracts import bind_review, review_schema
from backend.domains.llm_wiki.semantic_review import review_material
from backend.domains.llm_wiki.semantic_review_evidence import ReviewCheckpointKeys
from backend.domains.llm_wiki.semantic_review_execution import ReviewBatch, restore_review_sources, stale_review, validate_answer


def projected_state(reader: ContextualReader, state: dict[str, Any], revision: str) -> dict[str, Any]:
    """Project only complete, unambiguous groups on copied drafts, never pending proposals."""
    if (not state.get("units_prepared") or state.get("review_quality_version") != REVIEW_QUALITY_VERSION
            or not state.get("reviewed_groups") or state.get("independent_revision")
            or any(str(c["id"]) not in state["plans"] for c in reader.chunks)):
        return state
    reviewed, entries, targets = review_material(reader, state["plans"], precise=bool(state.get("precise_review")))
    keys = ReviewCheckpointKeys(entries, [t[4] for t in targets], state.get("positioned_review_notes", {}))
    accepted: set[tuple[int, int]] = set()
    end = 0
    for start, size in sorted((int(k), v) for k, v in state.get("reviewed_ranges", {}).items()):
        if start < end or size <= 0 or start + size > len(entries):
            return state
        end = start + size
        key = keys.key(start, size)
        answer = state["reviewed_groups"].get(key)
        if (not answer or key in state.get("pending_review_groups", {}) or answer.get("unresolved_issues")
                or answer.get("evidence_requests") or answer.get("warnings")
                or stale_review(state, key, True, revision)):
            continue
        try:
            extra = restore_review_sources(reader, state["review_sources"][key]) if key in state.get("review_sources", {}) else []
            schema = review_schema(size, reader.dimensions, require_resolution=True, allow_requests=True)
            batch = ReviewBatch(start, entries[start:end], targets[start:end], extra,
                                {"autonomous_units": state.get("autonomous_units")}, schema, key, True)
            validate_answer(answer, batch, reader)
            replacements = bind_review(answer, batch.evidence_targets, reader.dimensions, shared_evidence=batch.evidence)
        except (ValueError, KeyError, TypeError, RuntimeError, ValidationError):
            continue
        if any("_review_omission" in n for n in replacements):
            continue
        for (ci, ni, *_), note in zip(batch.targets, replacements, strict=True):
            reviewed[ci][1]["notes"][ni] = note
            accepted.add((ci, ni))
    for ci, ni, draft, *_ in targets:
        if (ci, ni) not in accepted:
            draft["review_status"] = "pending"
    plans = {str(c["id"]): plan for c, plan in reviewed}
    if state.get("risk_sampling") == 1:
        from backend.domains.llm_wiki.review_risk import classify
        from backend.domains.llm_wiki.quantity_checks import flag_quantities
        numbers = flag_quantities(reader.chunks, plans) if state.get("precise_review") else set()
        state = {**state, "review_risks": sorted(classify(reader.chunks, plans)[0] | numbers)}
    return {**state, "unit_audits": unit_audits(plans, reader.chunks, reviewed=True)}
