"""Revalidate unchanged, clean independent text decisions after fresh joint review."""
from __future__ import annotations

from collections import Counter
from typing import Any

from backend.domains.llm_wiki.audit_groups import ReviewPassage
from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.domains.llm_wiki.semantic_context import source_view

Row = dict[str, Any]


def _signature(worker: Any, reviewer: Any, case: ReviewPassage) -> tuple[str, str] | None:
    from backend.domains.llm_wiki.independent_review import original_audit
    if (case.chunk.get("kind") == "pdf" or not case.drafts or case.source_recheck or case.retained_context
            or any(n.get("review_status") == "pending" or n.get("source_limitations") for n in case.drafts)):
        return None
    evidence = {s["id"]: source_view(s) for s in case.evidence}
    if len(evidence) != len(case.evidence) or len({canonical_hash(s) for s in evidence.values()}) != len(evidence):
        return None
    citations = []
    for draft in case.drafts:
        sources = [c["segment_id"] for c in records(draft.get("citations"))]
        if not sources or any(key not in evidence for key in sources):
            return None
        citations.append([evidence[key] for key in sources])
    key, _, _ = original_audit(worker, reviewer, case.primary, case.drafts, case.evidence, case.coverage)
    return key, canonical_hash(["audit-v1", key, list(evidence.values()), citations])


def _eligible(state: Row, worker: Any, reviewer: Any, cases: list[ReviewPassage]) -> list[tuple[ReviewPassage, str, str]]:
    candidates = []
    for case in cases:
        if case.occurrence in state.get("pending_audits", {}) or case.occurrence in state.get("source_rechecks", {}):
            continue
        signature = _signature(worker, reviewer, case)
        if signature:
            candidates.append((case, *signature))
    counts = Counter(signature for _, _, signature in candidates)
    return [c for c in candidates if counts[c[2]] == 1]


def restore(state: Row, worker: Any, reviewer: Any, cases: list[ReviewPassage]) -> None:
    offers = state.get("prior_audit_offers")
    if not offers:
        return
    results = state["independent_reviews"]
    for case, key, signature in _eligible(state, worker, reviewer, cases):
        if case.receipt in results:
            continue
        offer = offers.get(str(case.chunk["id"]), {}).get(signature, {})
        answer = offer.get("answer")
        if (isinstance(answer, dict) and answer.get("changes") == [] and answer.get("unresolved_issues") == []
                and offer.get("binding") == canonical_hash([signature, answer])):
            # The normal audit_passage replay validator still runs on this candidate.
            results[case.receipt] = {"key": key, "answer": answer, "reused": True}


def seal(state: Row, worker: Any, reviewer: Any, cases: list[ReviewPassage]) -> None:
    if not state.get("reading_efficiency"):
        return
    offers: Row = {}
    for case, key, signature in _eligible(state, worker, reviewer, cases):
        receipt = state["independent_reviews"].get(case.receipt, {})
        answer = receipt.get("answer") or {}
        if (key == receipt.get("key") and not receipt.get("audit_findings") and answer.get("changes") == []
                and answer.get("unresolved_issues") == [] and not answer.get("finding_resolutions")):
            offers.setdefault(str(case.chunk["id"]), {})[signature] = {
                "answer": answer, "binding": canonical_hash([signature, answer])}
    state["audit_offers"] = offers
