"""Selective review of original passages after the reader has checked its drafts."""
from __future__ import annotations

from functools import partial
from collections.abc import Callable
from typing import Any, TYPE_CHECKING, cast

from backend.domains.llm_wiki.audit_reference_context import bound_references
from backend.domains.llm_wiki.audit_findings import (
    ReportedAuditIssues, check_resolutions, finding_coverage, named_findings, resolution_schema, saved_findings, without_resolutions,
)
from backend.domains.llm_wiki.audit_resume_findings import FINDINGS_PER_REVIEW, finding_batches, recover_failed_observation_history
from backend.domains.llm_wiki.audit_checkpoint_provenance import audit_scope, verified_legacy_answer
from backend.domains.llm_wiki.audit_citation_repairs import AuditCitationIssue, CitationCheck, SourceAuditValidator, citation_slots
from backend.domains.llm_wiki.chunking import encoded, record, records
from backend.domains.llm_wiki.contextual_reading import ReadingCheckpointUnavailable, fingerprint
from backend.domains.llm_wiki.pdf_page_context import page_context
from backend.domains.llm_wiki.reading_batch_recovery import PassageReviewIssue, PendingPassagesRemaining
from backend.domains.llm_wiki.reading_concurrency import ReadingOutcome, is_sibling_stop, reading_queue, reading_worker
from backend.domains.llm_wiki.reading_quality import validate_boundary_coverage, validate_reviewed_prose
from backend.domains.llm_wiki.semantic_context import source_view
from backend.domains.llm_wiki.audit_groups import AUDIT_WORKERS, ReviewPassage, fill_grouped_reviews, pending_review, review_passages
from backend.domains.llm_wiki.review_selection import passage_key
from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key
from backend.domains.llm_wiki.semantic_contracts import (
    TEXT, TEXTS, bind_note, bind_note_sources, fields, note_schema, obj, semantic_note, validate_schema,
)

if TYPE_CHECKING:
    from backend.domains.llm_wiki.contextual_reading import ContextualReader
    from backend.domains.llm_wiki.ingestion import ReviewRuntime
    from backend.domains.llm_wiki.semantic_reading import SemanticReader

def audit_schema(size: int, dimensions: list[dict[str, object]], *, bound_sources: bool = False) -> dict[str, Any]:
    replacement = note_schema(dimensions)
    if bound_sources:
        replacement["properties"]["quote_segment_ids"] = TEXTS
    else:
        replacement["properties"].pop("quote_source_keys", None)  # Provenance is bound locally.
    change = obj({"position": {"type": "integer", "minimum": 0, "maximum": size},
                  "reason": TEXT, "replacement": {"anyOf": [replacement, {"type": "null"}]}})
    return obj({"assessment": TEXT, "evidence_quote": TEXT, "unresolved_issues": TEXTS, "changes": {"type": "array", "items": change}})


def bound_changes(answer: dict[str, object], primary: dict[str, object], sources: list[dict[str, object]],
                  dimensions: list[dict[str, object]]) -> list[dict[str, object]]:
    """Retain the exact original resolved in this batch across all later merges."""
    from backend.domains.llm_wiki.semantic_quote_contracts import source_key
    changes = records(answer["changes"])
    for change in changes:
        if change["replacement"] is not None:
            replacement = record(change["replacement"])
            ids = replacement.get("quote_segment_ids")
            note, originals = bind_note_sources(replacement, primary, sources, dimensions,
                                                verified_segment_ids=ids if isinstance(ids, list) else None)
            identifiers = [str(c["segment_id"]) for c in records(note["citations"])]
            change["replacement"] = {**replacement, "quote_segment_ids": identifiers,
                                     "quote_source_keys": [source_key(source_view(s)) for s in originals]}
    return changes


def restore_audit(answer: dict[str, object], primary: dict[str, object],
                  original_sources: list[dict[str, object]], dimensions: list[dict[str, object]],
                  draft_count: int) -> dict[str, object]:
    """Resolve older literal answers in the exact source set available when they were paid for."""
    validate_schema(without_resolutions(answer), audit_schema(draft_count, dimensions, bound_sources=True))
    changes = records(answer["changes"])
    for change in changes:
        replacement = change["replacement"]
        if isinstance(replacement, dict) and "quote_source_keys" not in replacement:
            [restored] = bound_changes({"changes": [change]}, primary, original_sources, dimensions)
            change["replacement"] = restored["replacement"]
    return {**answer, "changes": changes}


def synthesis_changes(answer: dict[str, object], sources: list[dict[str, object]],
                      document_numbers: dict[str, int] | None = None) -> list[dict[str, object]]:
    """Expose corrected text and human-readable locations to the final synthesis."""
    from backend.domains.llm_wiki.semantic_quote_contracts import source_key
    locations = {(str(s["id"]), source_key(source_view(s))): {
        "document": s.get("origin_label", ""), "location": s.get("locator", {}),
        **({"document_number": document_numbers[str(s["id"])]} if document_numbers and str(s["id"]) in document_numbers else {})
    } for s in sources}
    changes = records(answer["changes"])
    for change in changes:
        if change["replacement"] is not None:
            replacement = record(change["replacement"])
            keys = replacement.pop("quote_source_keys", [])
            identifiers = replacement.pop("quote_segment_ids", [])
            if isinstance(keys, list) and isinstance(identifiers, list) and len(keys) == len(identifiers):
                change["citation_locations"] = [locations[str(identifier), str(key)] for identifier, key in zip(identifiers, keys)]
            change["replacement"] = replacement
    return changes


def apply_changes(answer: dict[str, object], drafts: list[dict[str, object]], primary: dict[str, object],
                  evidence: list[dict[str, object]], dimensions: list[dict[str, object]]) -> list[dict[str, object]]:
    validate_schema(without_resolutions(answer), audit_schema(len(drafts), dimensions, bound_sources=True))
    if answer["unresolved_issues"]:
        raise ValueError("The independent reviewer must resolve outstanding source issues before acceptance: "
                         + "; ".join(cast(list[str], answer["unresolved_issues"])))
    quote = str(answer["evidence_quote"])
    if not quote.strip() or quote not in str(primary["text"]):
        raise ValueError("The assessment must cite an exact quotation from the primary passage")
    if not str(answer["assessment"]).strip():
        raise ValueError("Explain what the evidence establishes")
    validate_boundary_coverage(answer["assessment"])
    revised: list[dict[str, object] | None] = list(drafts)
    replaced: set[int] = set()
    excluded: list[dict[str, object]] = []
    for change in records(answer["changes"]):
        position = int(str(change["position"]))
        if position and position in replaced:
            raise ValueError("Only one correction per existing note is allowed")
        if not str(change["reason"]).strip():
            raise ValueError("Explain how the evidence justifies each change")
        if change["replacement"] is None:
            validate_boundary_coverage(change["reason"])
            if position == 0:
                raise ValueError("An exclusion must identify an existing note")
            excluded.append(drafts[position - 1])
            revised[position - 1] = None
            replaced.add(position)
            continue
        replacement = record(change["replacement"])
        identifiers = replacement.get("quote_segment_ids")
        note = bind_note(replacement, primary, evidence, dimensions,
                         verified_segment_ids=identifiers if isinstance(identifiers, list) else None)
        if position:
            from backend.domains.llm_wiki.editorial_pending import flag, pending
            if pending(drafts[position - 1]):
                note = flag(note, str(drafts[position - 1]["editorial_issue"]))
            revised[position - 1] = note
            replaced.add(position)
        else:
            revised.append(note)
    accepted = [note for note in revised if note is not None]
    if any(note not in accepted for note in excluded):
        raise PassageReviewIssue("Keep a grounded original note unless an identical copy remains. Supply a grounded correction or leave the proposed exclusion unresolved.")
    return accepted


def audit_payload(primary: dict[str, object], drafts: list[dict[str, object]], support: list[dict[str, object]],
                  coverage: list[object], dimensions: list[dict[str, object]], *, resolve_findings: bool = True) -> dict[str, object]:
    schema = audit_schema(len(drafts), dimensions)
    instruction = ""
    if resolve_findings and (findings := named_findings(coverage)):
        schema["properties"]["finding_resolutions"] = resolution_schema(findings)
        schema["required"].append("finding_resolutions")
        instruction = (" For each finding_id in coverage, give its disposition and a specific reason grounded"
                       " in the supplied original. Apply necessary changes, explain source limitations and"
                       " leave any remaining defect in the notes unresolved. If a prior finding only notes an"
                       " OCR or transcription typo, a missing facsimile, or an incomplete source excerpt while"
                       " the notes accurately reflect and quote the supplied text, mark its status as"
                       " source_limitation and do not repeat it in unresolved_issues."
                       " Include the supporting evidence in your assessment.")
    return {"reading_engine": "semantic", "original": source_view(primary), "support": [source_view(s) for s in support],
            "drafts": drafts, "properties": fields(dimensions), "coverage": coverage,
            "instruction": "Verify these drafts against this original. Return only justified corrections. "
            "Use position 0 for a missing substantive idea or the one-based position to replace a draft. "
            "Return a null replacement only to exclude an unsupported note and explain why. Quote the original literally. "
            "Report any remaining defects in unresolved_issues." + instruction,
            "output_schema": schema}


def fits_review(reviewer: ReviewRuntime, phase: str, title: str, language: str, payload: dict[str, object],
                *, canonical: bool = False) -> bool:
    prompt = encoded({"phase": phase, "resource": title, "language": language, **payload})
    # Exact runtime counting is needed only near the limit. Even a byte tokenizer
    # with repeated schema and JSON escaping fits under this conservative shortcut.
    count = reviewer.count_tokens
    if phase in {"source-audit", "source-audit-batch"} and not canonical:
        count = getattr(reviewer, "count_structured_tokens", count)
    return len(prompt.encode()) * 6 + 4096 <= reviewer.input_budget or count(prompt) <= reviewer.input_budget


def validate_review_capacity(reviewer: ReviewRuntime, chunks: list[dict[str, object]], dimensions: list[dict[str, object]],
                             title: str, language: str) -> None:
    for chunk in chunks:
        for segment in records(chunk.get("segments")):
            primary = {**segment, "origin_label": chunk.get("origin_label", "")}
            # Reserve space for a grounded draft and its literal quotation before extraction.
            draft = {"title": title, "body_md": segment["text"], "quotes": [segment["text"]], "properties": {}}
            if not fits_review(reviewer, "source-audit", title, language, audit_payload(primary, [draft], [], [], dimensions)):
                raise RuntimeError("The reading reviewer needs more context for the original passage, its notes and citations")


def original_audit(worker: ContextualReader, reviewer: ReviewRuntime, primary: dict[str, object],
                   drafts: list[dict[str, object]], evidence: list[dict[str, object]], coverage: list[object],
                   ) -> tuple[str, dict[str, object], list[dict[str, object]]]:
    notes = [semantic_note(n, worker.dimensions) for n in drafts]
    primary_key = segment_source_key(primary)
    support = [s for s in evidence if segment_source_key(s) != primary_key]
    payload = audit_payload(primary, notes, support, coverage, worker.dimensions)
    cited = {c["segment_id"] for n in drafts for c in records(n.get("citations"))}
    # Paid checkpoints use this original selection of supporting passages in their identity.
    if not fits_review(reviewer, "source-audit", worker.title, worker.language, payload, canonical=True):
        support = [s for s in support if s["id"] in cited]
        payload = audit_payload(primary, notes, support, coverage, worker.dimensions)
    key = fingerprint([reviewer.identity, worker.title, worker.language, payload, payload["output_schema"]])
    return key, payload, support


def _validate_audit(worker: ContextualReader, primary: dict[str, object], citation_issues: CitationCheck | None,
                    answer: dict[str, object], subset: list[dict[str, object]],
                    sources: list[dict[str, object]]) -> None:
    checked = apply_changes(answer, subset, primary, sources, worker.dimensions)
    validate_reviewed_prose(checked, sources, worker.language)
    if citation_issues:
        anchor: dict[str, object] = {"citations": [{"segment_id": primary["id"], "quote": answer["evidence_quote"]}]}
        for errors in citation_issues([anchor], worker.origins):
            if errors:
                raise PassageReviewIssue(" ".join(errors))
    if citation_issues and any(citation_issues(checked, worker.origins)):
        raise AuditCitationIssue(lambda: citation_slots(worker, answer, primary, sources, citation_issues))

def _audit_findings_in_batches(
    worker: ContextualReader, reviewer: ReviewRuntime, primary: dict[str, object],
    drafts: list[dict[str, object]], evidence: list[dict[str, object]], plan: dict[str, object],
    citation_issues: CitationCheck | None, findings: list[str], reference_owner: str,
    references: Any, retained_context: str,
) -> tuple[str, dict[str, object]]:
    # Keep each answer independently resumable with an identity bound to
    # its exact findings. Conflicting proposed edits cannot be combined.
    from backend.domains.llm_wiki.audit_resume_merge import merge_audit_answers
    batches = list(finding_batches(findings))
    answers = []
    for batch in batches:
        _, batch_answer = audit_passage(worker, reviewer, primary, drafts, evidence, plan, {}, citation_issues,
                                  findings=batch, reference_owner=reference_owner, references=references,
                                  retained_context=retained_context)
        answers.append(batch_answer)
    merged = merge_audit_answers(answers, batches)
    checked_sources = [primary, *(s for s in evidence if segment_source_key(s) != segment_source_key(primary))]
    source_context = page_context(worker.pdf_edges, checked_sources, checked_sources)
    _validate_audit(worker, primary, citation_issues, merged, drafts, [*checked_sources, *source_context.additions])
    check_resolutions(merged, named_findings(finding_coverage(findings)))
    return fingerprint(["bounded-audit", reviewer.identity, reference_owner, findings, retained_context, merged]), merged


def _validate_audit_transport(worker: ContextualReader,
                              validate: Callable[[dict[str, object], list[dict[str, object]], list[dict[str, object]]], None],
                              answer: dict[str, object], subset: list[dict[str, object]],
                              sources: list[dict[str, object]]) -> None:
    try:
        validate_schema(without_resolutions(answer), audit_schema(len(subset), worker.dimensions, bound_sources=True))
        validate(answer, subset, sources)
    except AuditCitationIssue:
        raise
    except ValueError as error:
        raise PassageReviewIssue(str(error)) from error


def audit_passage(worker: ContextualReader, reviewer: ReviewRuntime, primary: dict[str, object],
                  drafts: list[dict[str, object]], evidence: list[dict[str, object]],
                  plan: dict[str, object], saved: dict[str, Any],
                  citation_issues: Callable[[list[dict[str, object]], list[dict[str, object]]], list[list[str]]] | None,
                  *, lookup_only: bool = False, findings: list[str] | None = None,
                  reference_owner: str = "", references: Any = None, retained_context: str = "",
                  fresh_source: bool = False,
                  ) -> tuple[str, dict[str, object]]:
    from backend.domains.llm_wiki.audit_groups import passage_coverage
    if findings and len(findings) > FINDINGS_PER_REVIEW and not lookup_only:
        return _audit_findings_in_batches(worker, reviewer, primary, drafts, evidence, plan, citation_issues,
                                         findings, reference_owner, references, retained_context)
    coverage = [] if fresh_source else passage_coverage(plan, primary)
    if retained_context:
        coverage.append(retained_context)
        coverage.append("The bound or candidate note is read-only context. Check whether it actually"
                        " preserves this primary's claim and qualifications; do not assume coverage"
                        " from an old batch slot or replace the contextual note.")
    coverage.extend(finding_coverage(findings or []))
    required = named_findings(coverage)
    key, payload, support = original_audit(worker, reviewer, primary, drafts, evidence, coverage)
    schema = record(payload["output_schema"])
    cited = {c["segment_id"] for n in drafts for c in records(n.get("citations"))}
    original_sources = [primary, *support]
    scope = audit_scope(worker, primary, drafts, evidence)
    state_key = fingerprint([key, scope.identity]) if scope else key
    context = page_context(worker.pdf_edges, original_sources, [primary, *(s for s in support if s["id"] in cited)])
    evidence = [*original_sources, *context.additions]
    def bind_references(request: dict[str, object], sources: list[dict[str, object]]) -> dict[str, object]:
        mapping = bound_references(references, reference_owner, findings or [], sources, getattr(worker, "ambiguous_pdf_segments", frozenset()))
        return {**request, "prior_review_references": mapping} if mapping else request
    payload = bind_references(payload, evidence)
    validate = partial(_validate_audit, worker, primary, citation_issues)
    validate_transport = partial(_validate_audit_transport, worker, validate)

    def validate_complete(answer: dict[str, object]) -> None:
        check_resolutions(answer, required)
        validate_transport(answer, drafts, evidence)

    matches = saved.get("key") == state_key or (scope and saved.get("key") == key and (
        scope.matches_legacy(worker.resume_job_id) or verified_legacy_answer(worker, primary, drafts, original_sources, saved, key)))
    answer = saved.get("answer") if matches else None
    if isinstance(answer, dict):
        try:
            validate_complete(answer)
        except PassageReviewIssue:
            pass  # Reopen only the individual receipt whose evidence no longer passes.
        else:
            return state_key, answer
    request = context.prompt(payload, audit=True)
    fits = fits_review(reviewer, "source-audit", worker.title, worker.language, request)
    if fits and not fits_review(reviewer, "source-audit", worker.title, worker.language, request, canonical=True):
        from backend.domains.llm_wiki.review_draft_batches import AuditRanges, review_coverage
        fits = not AuditRanges(worker, reviewer, primary, key).started(scope)
        if fits and not drafts:
            # Empty groups have no saved range. A coverage operation may have committed before the phase write.
            try:
                covered = review_coverage(worker, reviewer, primary, coverage, [], key, validate_transport, scope, recover_only=True, bind_references=bind_references if references else None)
            except ReadingCheckpointUnavailable:
                pass
            else:
                validate(covered, drafts, evidence)
                return state_key, covered
    try:
        answer = worker.ask("independent-" + key[:24], "source-audit", payload,
                            SourceAuditValidator(validate_complete, worker, evidence),
                            schema, executor=reviewer,
                            page_context=context, checkpoint_scope=scope, checkpoint_only=lookup_only or not fits,
                            recover_governed=lookup_only, restore_legacy=lambda item:
                            restore_audit(item, primary, original_sources, worker.dimensions, len(drafts)))
        answer = {**answer, "changes": bound_changes(answer, primary, evidence, worker.dimensions)}
    except ReadingCheckpointUnavailable:
        if lookup_only:
            raise
        from backend.domains.llm_wiki.review_draft_batches import audit_in_batches
        answer = audit_in_batches(worker, reviewer, primary, drafts, support, coverage, key, validate_transport, scope, bind_references=bind_references if references else None)
        validate_complete(answer)
    return state_key, answer


def grouped_audit_key(worker: ContextualReader, reviewer: ReviewRuntime, case: ReviewPassage) -> str | None:
    from backend.domains.llm_wiki.review_draft_batches import AuditRanges
    key, _, _ = original_audit(worker, reviewer, case.primary, case.drafts, case.evidence, case.coverage)
    scope = audit_scope(worker, case.primary, case.drafts, case.evidence)
    # A split or already-paid individual operation must finish through its own
    # checkpoints. A read-only probe also covers a crash before the phase write.
    if worker.resume_job_id:
        if AuditRanges(worker, reviewer, case.primary, key).started(scope):
            return None
        try:
            audit_passage(worker, reviewer, case.primary, case.drafts, case.evidence, case.plan, {},
                          worker.dependencies.citation_issues, lookup_only=True)
        except ReadingCheckpointUnavailable:
            pass
        else:
            return None
    return fingerprint([key, scope.identity]) if scope else key


def _finding(worker: ContextualReader, case: ReviewPassage, answer: dict[str, object],
             document_numbers: dict[str, int]) -> dict[str, object]:
    primary, plan = case.primary, case.plan
    evidence = case.evidence
    if answer["changes"]:
        context = page_context(worker.pdf_edges, evidence, [primary, *case.support])
        evidence = [*evidence, *context.additions]
        checked = apply_changes(answer, case.drafts, primary, evidence, worker.dimensions)
        notes = records(plan["notes"])
        position = next((i for i, n in enumerate(notes) if n["source_segment_id"] == primary["id"]), len(notes))
        notes = [n for n in notes if n["source_segment_id"] != primary["id"]]
        notes[position:position] = checked
        plan["notes"] = notes
        coverage = records(plan["coverage"])
        for row in coverage:
            if row["segment_id"] == primary["id"]:
                row["reason"] = answer["assessment"]
        plan["coverage"] = coverage
        plan["evidence_segments"] = list({segment_source_key(s): s for s in [*records(plan.get("evidence_segments")), *evidence]}.values())
    return {"document": primary["origin_label"], "location": primary.get("locator"),
            "assessment": answer["assessment"], "quote": answer["evidence_quote"],
            "corrections": synthesis_changes(answer, evidence, document_numbers)}


def _stage_findings(engine: SemanticReader, worker: ContextualReader, case: ReviewPassage,
                    initial: list[str], reported: list[str]) -> None:
    pending = engine.state["pending_audits"]
    existing = saved_findings(pending.get(case.occurrence, {})) or initial
    combined = list(dict.fromkeys([*existing, *reported]))
    if combined != existing:
        pending[case.occurrence] = {**pending.get(case.occurrence, {}), **pending_review(worker, case, " ".join(reported)), "audit_findings": combined}
        engine.state["completed"] = False
        engine.save()


class AuditTask:
    def __init__(self, engine: SemanticReader, reviewer: ReviewRuntime, index: int, case: ReviewPassage) -> None:
        self.engine, self.reviewer, self.index, self.case = engine, reviewer, index, case
        reader = engine.reader
        results = engine.state["independent_reviews"]
        pending = engine.state["pending_audits"]
        self.saved = results.get(case.receipt, results.get(passage_key(case.primary), {}))
        prior = pending.get(case.occurrence, {})
        self.outstanding = saved_findings(prior or self.saved)
        self.references = prior.get("review_references")
        self.recheck_key = ""
        self.manual = False
        if case.source_recheck:
            from backend.domains.llm_wiki.audit_fresh_context import record_recheck
            if case.occurrence not in engine.state.get("source_rechecks", {}):
                record_recheck(engine.state, case.occurrence, prior)
                engine.save()
            self.recheck_key = fingerprint(["source-recheck-1", reviewer.identity, reader.language, reader.dimensions,
                case.occurrence, case.primary, case.drafts, case.evidence, case.retained_context])
            self.manual = prior.get("manual_review_key") == self.recheck_key
            self.outstanding = []
            self.references = None
        self.retained_context = case.retained_context if self.outstanding or case.source_recheck else ""
        if not case.source_recheck and prior.get("resume_audit_recovered"):
            self.retained_context = ("Earlier numbered passage labels are local to the old request and cannot"
                                     " identify a note here. Check the original and the current drafts directly."
                                     " Do not infer prior coverage if no anchored note is supplied. "
                                     + self.retained_context)
        self.worker = reading_worker(reader, owners=tuple(prior.get("review_jobs", [])))
        if prior and not self.manual and reader.job_id and reader.job_id not in self.worker.checkpoint_owners:
            prior["review_jobs"] = self.worker.checkpoint_jobs
            engine.save()

    def audit(self, report: Callable[[list[str]], None]) -> tuple[str, dict[str, object]]:
        if self.manual:
            raise PassageReviewIssue("This passage still needs manual verification.")
        self.worker.on_audit_findings = report
        case = self.case
        return audit_passage(self.worker, self.reviewer, case.primary, case.drafts, case.evidence, case.plan,
                             self.saved, self.engine.deps.citation_issues, findings=self.outstanding,
                             reference_owner=case.occurrence, references=self.references,
                             retained_context=self.retained_context, fresh_source=case.source_recheck)

    def stage(self, reported: list[str]) -> None:
        if not self.case.source_recheck:
            _stage_findings(self.engine, self.worker, self.case, self.outstanding, reported)


def _record_audit_issue(task: AuditTask, error: PassageReviewIssue, pending: dict[str, Any]) -> None:
    case, engine = task.case, task.engine
    if task.recheck_key:
        if not task.manual:
            issues = error.issues if isinstance(error, ReportedAuditIssues) else [str(error)]
            pending[case.occurrence] = {**pending_review(task.worker, case, " ".join(issues)),
                                        "audit_findings": issues, "manual_review_key": task.recheck_key}
            engine.state["completed"] = False
            engine.save()
        return
    task.stage(error.issues if isinstance(error, ReportedAuditIssues) else [str(error)])
    if case.occurrence not in pending:
        pending[case.occurrence] = {**pending_review(task.worker, case, str(error)),
                                    "audit_findings": task.outstanding}
        engine.state["completed"] = False
        engine.save()


def run_individual_audits(engine: SemanticReader, reviewer: ReviewRuntime,
                          cases: list[ReviewPassage], blocked: set[str]) -> dict[int, tuple[dict[str, object], list[str]]]:
    from backend.services.reading_budget import ReadingBudgetError

    reader = engine.reader
    results = engine.state["independent_reviews"]
    pending = engine.state.setdefault("pending_audits", {})

    def pending_cost(error: Exception) -> bool:
        return isinstance(error, ReadingBudgetError) and str(error) == "reading_budget_pending_cost"

    accepted: dict[int, tuple[dict[str, object], list[str]]] = {}
    unresolved: set[int] = set()
    outstanding = [index for index, case in enumerate(cases) if case.occurrence not in blocked]
    def merge(outcome: ReadingOutcome[AuditTask, tuple[str, dict[str, object]]]) -> tuple[Exception, bool] | None:
        task, error = outcome.item, outcome.error
        case = task.case
        if isinstance(error, PassageReviewIssue):
            _record_audit_issue(task, error, pending)
            unresolved.add(task.index)
        elif error is not None:
            if not is_sibling_stop(error):
                findings_changed = saved_findings(pending.get(case.occurrence, {})) not in ([], task.outstanding)
                return error, findings_changed
        else:
            key, answer = outcome.future.result()
            was_pending = pending.pop(case.occurrence, None)
            if key != task.saved.get("key") or answer != task.saved.get("answer") or case.receipt not in results:
                results[case.receipt] = {"key": key, "answer": answer,
                                         **({"audit_findings": task.outstanding} if task.outstanding else {})}
                engine.state["step"] += 1
                reader.models.extend(task.worker.models)
                engine.save()
            elif was_pending:
                engine.save()
            accepted[task.index] = (answer, task.outstanding)

        return None

    while outstanding:
        previous_step = engine.state["step"]
        failures = []
        for outcome in reading_queue(
            (AuditTask(engine, reviewer, index, cases[index]) for index in outstanding), AuditTask.audit, workers=AUDIT_WORKERS,
            pause_on_error=lambda error: not isinstance(error, PassageReviewIssue),
            stop_on_error=lambda _item, error: not (isinstance(error, PassageReviewIssue) or pending_cost(error)),
            on_findings=AuditTask.stage,
        ):
            failure = merge(outcome)
            if failure is not None:
                failures.append(failure)
            reader.phase("reviewing", 73 + round(2 * (len(accepted) + len(unresolved)) / max(1, len(cases))))
        # Revalidating an existing receipt releases no reservation. Retry a
        # pending-cost pause only when a sibling added fresh verified work.
        for error, findings_changed in failures:
            if not pending_cost(error) or engine.state["step"] == previous_step or findings_changed:
                raise error
        outstanding = [index for index in outstanding if index not in accepted and index not in unresolved]

    return accepted


def _review_selected(engine: SemanticReader, worker: ContextualReader, reviewer: ReviewRuntime,
                     reviewed: list[tuple[dict[str, object], dict[str, object]]],
                     held: set[str]) -> tuple[list[ReviewPassage], dict[int, tuple[dict[str, object], list[str]]]]:
    from backend.domains.llm_wiki.audit_corrections import correct_pending
    from backend.domains.llm_wiki.review_risk import classify, sampling
    from backend.domains.llm_wiki.review_selection import mandatory_passages, sample_interval

    state, chunks = engine.state, engine.reader.chunks
    controls: set[str] = set()
    if state.get("risk_sampling") == 1:
        # Keep extraction risks, and include new risks introduced by joint editing.
        risks, _ = classify(chunks, {str(c["id"]): plan for c, plan in reviewed})
        if state.get("precise_review"):
            from backend.domains.llm_wiki.quantity_checks import flag_quantities
            risks.update(flag_quantities(chunks, {str(c["id"]): plan for c, plan in reviewed}))
        state["review_risks"] = sorted(risks)
        mode = getattr(engine.reader, "granularity", "balanced")
        _, controls, extra = sampling(chunks, state, mandatory_passages(chunks, state, mode), sample_interval(mode))
        if not extra or state.get("risk_expanded"):
            controls.clear()

    def wave(batch: list[ReviewPassage]) -> dict[str, tuple[dict[str, object], list[str]]]:
        from backend.domains.llm_wiki.transferable_audits import restore
        restore(state, worker, reviewer, batch)
        fill_grouped_reviews(engine, worker, reviewer, batch)
        blocked = correct_pending(engine, worker, reviewer, [case for case in batch if not case.source_recheck])
        results = run_individual_audits(engine, reviewer, batch, blocked)
        return {batch[i].occurrence: result for i, result in results.items()}

    cases = [case for case in review_passages(engine, reviewed) if case.occurrence not in held]
    accepted = wave(cases)
    from backend.domains.llm_wiki.adaptive_audits import expand
    while expand(state, reviewed, cases, accepted, controls, chunks):
        engine.save()
        done = {c.occurrence for c in cases}
        cases = [c for c in review_passages(engine, reviewed) if c.occurrence not in held]
        new = [c for c in cases if c.occurrence not in done]
        if not new:
            break
        accepted.update(wave(new))
    return cases, {i: accepted[c.occurrence] for i, c in enumerate(cases) if c.occurrence in accepted}


def review_reading(engine: SemanticReader, reviewed: list[tuple[dict[str, object], dict[str, object]]],
                   global_map: str, notes_map: str) -> str:
    runtime = engine.deps.reviewer
    assert runtime is not None
    reviewer: ReviewRuntime = runtime
    reader = engine.reader
    worker = reading_worker(reader)
    document_numbers = {str(s["id"]): number for number, origin in enumerate(reader.origins, start=1)
                        for s in records(origin.get("segments"))}
    if engine.state.get("independent_revision") != reviewer.identity:
        engine.state.update(independent_revision=reviewer.identity, independent_reviews={}, independent_synthesis=None, completed=False)
        engine.save()
    engine.state.setdefault("pending_audits", {})
    if worker.resume_job_id and recover_failed_observation_history(engine.state):
        engine.save()
    groups = engine.state.get("pending_review_groups", {})
    held = {occurrence for group in groups.values() for occurrence in group["passages"]}
    reader.phase("reviewing", 73)
    cases, accepted = _review_selected(engine, worker, reviewer, reviewed, held)
    from backend.domains.llm_wiki.transferable_audits import seal
    seal(engine.state, worker, reviewer, cases)
    count = engine.pending_count()
    if count:
        from backend.domains.llm_wiki.review_selection import passage_occurrence
        pending = engine.state["pending_audits"]
        if (len(held.union(pending)) != count or any(not p.get("manual_review_key") for p in pending.values())
                or any(group.get("manual_review_key") != key for key, group in groups.items())):
            raise PendingPassagesRemaining(count)
        # Exclude manual audits from this projection, never from the saved plan.
        for chunk, plan in reviewed:
            blocked_ids = {s["id"] for s in records(chunk.get("segments")) if passage_occurrence(chunk, s) in pending}
            plan["notes"] = [note for note in records(plan["notes"]) if note["source_segment_id"] not in blocked_ids]
    findings = []
    for index, case in enumerate(cases):
        if count and case.occurrence in pending:
            continue
        answer, outstanding_findings = accepted[index]
        summary = _finding(worker, case, answer, document_numbers)
        if outstanding_findings:
            dispositions = record(answer["finding_resolutions"])
            summary["review_findings"] = [{"finding": issue, **record(dispositions[f"issue_{i}"])}
                                          for i, issue in enumerate(outstanding_findings, 1)]
        findings.append(summary)
    from backend.domains.llm_wiki.review_synthesis import synthesize
    from backend.domains.llm_wiki.review_section_context import reviewed_sections
    if count:
        # The two original book maps still contain unverified drafts.
        for _, plan in reviewed:
            plan["notes"] = [note for note in records(plan["notes"]) if note.get("review_status") != "pending"]
        if any(plan["notes"] for _, plan in reviewed):
            synthesize(engine, worker, reviewer, "", "", findings, reviewed=reviewed, pending_count=count)
        raise PendingPassagesRemaining(count, manual=True)
    checks = reviewed_sections(engine.state.get("review_sections", []), reviewed, [case.primary for case in cases])
    return synthesize(engine, worker, reviewer, global_map, notes_map, findings, reviewed=reviewed, sections=checks)
