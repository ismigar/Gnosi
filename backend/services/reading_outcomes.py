"""Offline denominators. A published note is not proof of a correct idea."""
from __future__ import annotations

import json
from typing import Any

from backend.services.consolidation_cost import DOWNSTREAM

Row = dict[str, Any]


def operation(request: str, run: str) -> object:
    """Compare operations across processes without merging unrelated unknown requests."""
    try:
        envelope = json.loads(request)
    except (TypeError, ValueError):
        return run
    if not isinstance(envelope, dict):
        return run
    if cache_key := envelope.get("reading_result_cache_key"):
        return ["cached", cache_key]
    if not envelope.get("input"):
        return run
    return {key: value for key, value in envelope.items() if not key.startswith("_worker_")
            and key not in {"parent_run_id", "origin", "timeout_seconds", "resume_requires_parent"}}


def unchanged(result: object, phase: str) -> bool | None:
    if phase not in {"verify", "source-audit", "source-audit-batch", "consolidate"} or not isinstance(result, str):
        return None
    try:
        answer = json.loads(result)
    except ValueError:
        return None
    if not isinstance(answer, dict):
        return None
    if phase == "consolidate":
        return answer.get("merge") == [] and answer.get("drop") == []
    if phase == "source-audit-batch":
        cases = list(answer.values())
        if not isinstance(cases, list) or not cases or not all(isinstance(c, dict) for c in cases):
            return None
        return all(c.get("changes", []) == [] and c.get("unresolved_issues") == [] for c in cases)
    if not isinstance(answer.get("changes"), list):
        return None
    return not any(answer.get(k) for k in ("changes", "warnings", "unresolved_issues", "evidence_requests"))


def outcomes(state: Row, usage: list[Row]) -> Row:
    receipts = state.get("independent_reviews", {})
    reused = {key for key, receipt in receipts.items() if receipt.get("reused")}
    edits = [change for key, receipt in receipts.items() if key not in reused
             for change in receipt.get("answer", {}).get("changes", [])]
    additions = sum(change.get("position") == 0 and bool(change.get("replacement")) for change in edits)
    settled = bool(usage) and not any(g["unsettled"] or g["phase"] == "unknown" for g in usage)
    audit = sum(g["settled_usd"] for g in usage if g["phase"] in DOWNSTREAM)
    total = sum(g["settled_usd"] for g in usage)
    notes = state.get("final_note_count") if state.get("completed") else None
    return dict(audit_strata=state.get("audit_strata", []), final_notes=notes, reused_audits=len(reused), audit_changes=len(edits), audit_additions=additions,
                usd_per_final_note=total / notes if settled and notes else None,
                audit_usd_per_change=audit / len(edits) if settled and audit and edits else None,
                audit_usd_per_addition=audit / additions if settled and audit and additions else None,
                skipped_consolidations=len(state.get("distinct_chunks", [])),
                pilot_net_usd=state.get("consolidation_economics", {}).get("pilot_net_usd"))
