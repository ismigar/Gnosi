"""Continue one explicit evidence question without repeating independent, validated decisions."""
from __future__ import annotations

from dataclasses import replace
from typing import Any, TYPE_CHECKING

from backend.domains.llm_wiki import semantic_review_evidence as lookup
from backend.domains.llm_wiki.audit_findings import issue_texts
from backend.domains.llm_wiki.chunking import encoded, record, records
from backend.domains.llm_wiki.contextual_reading import fingerprint
from backend.domains.llm_wiki.reading_batch_recovery import PassageReviewIssue
from backend.domains.llm_wiki.semantic_context import source_view
from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key
from backend.domains.llm_wiki.semantic_review_findings import _NOTE, PartialJointReview, ReportedJointIssues, isolate_findings, notes_with_findings

if TYPE_CHECKING:
    from backend.domains.llm_wiki.contextual_reading import ContextualReader
    from backend.domains.llm_wiki.semantic_review_execution import ReviewBatch


def authorize_scope(schema: dict[str, Any], payload: dict[str, object]) -> None:
    """Optional for legacy adapters. Only an explicit positive decision permits splitting."""
    request = schema["properties"]["evidence_requests"]["items"]
    if request["properties"]["note"]["maximum"] > 1:
        request["properties"]["others_final"] = {"type": "boolean"}
    payload["instruction"] = str(payload["instruction"]).replace(
        lookup.PROVISIONAL,
        "With evidence_requests nothing is published. In a multi-note batch, only when all requests concern one note,"
        " set others_final=true if you have fully verified every other note and no answer could affect"
        " those decisions. Otherwise set it false. Pending decisions remain provisional.")


def unscoped(answer: dict[str, object]) -> dict[str, object]:
    """The authorization is metadata, never a search term or part of a citation."""
    if "same_claims" in answer:
        answer = {k: v for k, v in answer.items() if k != "same_claims"}
    if not answer.get("evidence_requests"):
        return answer
    return {**answer, "evidence_requests": [{k: v for k, v in r.items() if k != "others_final"}
                                             for r in records(answer["evidence_requests"])]}


def _linked(batch: ReviewBatch, answer: dict[str, object], number: int, reader: ContextualReader) -> bool:
    """Compare draft and corrected evidence. A direct citation binds both decisions."""
    from backend.domains.llm_wiki.semantic_contracts import bind_review

    notes = bind_review(unscoped(answer), batch.evidence_targets, reader.dimensions, shared_evidence=batch.evidence)
    anchors = [target[3]["id"] for target in batch.targets]
    citations = [{c["segment_id"] for variant in (draft[2], note) for c in records(variant.get("citations"))}
                 for draft, note in zip(batch.targets, notes, strict=True)]
    i = number - 1
    return any(anchors[j] == anchors[i] or anchors[j] in citations[i] or anchors[i] in citations[j]
               for j in range(len(notes)) if j != i)


def isolate_request(answer: dict[str, object], batch: ReviewBatch, reader: ContextualReader) -> PartialJointReview | None:
    from backend.domains.llm_wiki.semantic_review_execution import validate_answer

    requests = records(answer.get("evidence_requests"))
    if (len(batch.targets) < 2 or not requests or batch.payload.get("prior_findings")
            or any(r.get("others_final") is not True for r in requests)
            or len({r["note"] for r in requests}) != 1):
        return None
    number = int(str(requests[0]["note"]))
    issues = notes_with_findings(answer, len(batch.targets))
    if issues is None or set(issues) - {number}:
        return None
    pairs = batch.payload.get("unit_candidates")
    if isinstance(pairs, list) and any(number in pair for pair in pairs):
        return None
    if _linked(batch, answer, number, reader):
        return None
    # A proposed exclusion could depend on a sibling. Keep the entire joint
    # decision together, including any legacy JOIN and its coverage.
    if any("omit_reason" in change for change in records(answer["changes"])):
        return None
    marker = f"note_{number}: pending original evidence"
    check = {**answer, "warnings": [], "unresolved_issues": [marker], "evidence_requests": []}
    partial = isolate_findings(check, batch, reader, validate_answer, PassageReviewIssue(marker))
    if not partial or set(partial.pending) != {number - 1}:
        return None
    pending = dict(answer)
    for name in ("changes", "source_limitations", "evidence_requests"):
        if name in pending:
            pending[name] = [{**item, "note": 1} for item in records(answer[name]) if item["note"] == number]
    pending = unscoped(pending)
    for field in ("warnings", "unresolved_issues"):
        pending[field] = [_NOTE.sub("note_1", text) for text in issue_texts(pending.get(field))]
    # Retain exact original findings for the existing proof validator, bound
    # to the isolated position. Never use a reason for retrieval as a finding.
    partial.objections = {number - 1: issues.get(number, [])}
    partial.followup = _checkpoint(batch, pending)
    return partial


def _checkpoint(batch: ReviewBatch, answer: dict[str, object]) -> dict[str, Any]:
    return {"answer": answer, "sources": lookup.references(batch.evidence),
            "seen": [*batch.request_history, fingerprint(answer["evidence_requests"])]}


def reported_issues(answer: dict[str, object]) -> list[str]:
    return [text for field in ("warnings", "unresolved_issues") for text in issue_texts(answer.get(field))]


def next_request(batch: ReviewBatch, answer: dict[str, object]) -> PartialJointReview:
    """Checkpoint round two before looking up another source, even if the worker is interrupted."""
    reasons = [str(binding["finding"]) for binding in records(list(record(batch.payload.get("prior_findings")).values()))]
    reasons.extend(reported_issues(answer))
    partial = PartialJointReview("Pending original evidence", {}, {0: "Pending original evidence"})
    partial.objections = {0: list(dict.fromkeys(reasons))}
    partial.followup = _checkpoint(batch, answer)
    return partial


def rejected_followup(answer: dict[str, object], issue: PassageReviewIssue | None = None) -> ReportedJointIssues:
    """Preserve each objection even if another field invalidated the isolated reply."""
    requests = records(unscoped(answer).get("evidence_requests"))
    findings = reported_issues(answer)
    for r in requests:
        # A malformed query cannot authorize retrieval, but its reason can
        # describe a separate defect. Only one note is in scope here.
        findings.append(f"note_1: {r.get('reason', '')} ({r.get('document', '')} {r.get('pages', [])} {r.get('query', '')})")
    if issue is not None:
        findings.append(str(issue))
        diagnostic = str(issue)
    else:
        diagnostic = "reading_quality_unresolved: evidence requests did not converge: " + encoded(requests)
    return ReportedJointIssues(list(dict.fromkeys(findings)), diagnostic)


def resume_request(reader: ContextualReader, batch: ReviewBatch, pending: dict[str, Any]) -> ReviewBatch:
    from backend.domains.llm_wiki.semantic_review_execution import restore_review_sources
    followup = pending.get(batch.key, {}).get("evidence_followup")
    if not followup:
        return batch
    if len(batch.targets) != 1:
        raise ValueError("A scoped evidence request must retain its note identity")
    provisional = followup["answer"]
    requests = records(provisional["evidence_requests"])
    previous = restore_review_sources(reader, followup["sources"])
    found, reports = lookup.retrieve(lookup.originals(reader.chunks), requests, previous,
                                     reader.dependencies.count_tokens, reader.budget // 4)
    own = {segment_source_key(s) for s in batch.targets[0][4]}
    retrieved = list({segment_source_key(s): s for s in [*previous, *found] if segment_source_key(s) not in own}.values())
    history = tuple(followup["seen"])
    remaining = 0 if followup.get("closed") else lookup.MAX_EVIDENCE_ROUNDS - len(history)
    payload = {**batch.payload, "provisional_review": provisional, "evidence_lookup": reports,
               "retrieved_originals": [source_view(s) for s in retrieved],
               "evidence_rounds_remaining": remaining}
    # Retrieval changes the evidence, never the independent assessment
    # required for a disputed PDF note. A lookup alone is not a dispute.
    return replace(batch, retrieved=retrieved, payload=payload, request_history=history)
