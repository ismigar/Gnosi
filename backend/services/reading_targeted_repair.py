"""Prepare a single evidence-bound follow-up to a saved reviewer decision."""
from __future__ import annotations

import json

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from hashlib import sha256
from typing import Any

from backend.domains.llm_wiki.audit_corrections import Correction
from backend.domains.llm_wiki.audit_note_repair import finish_note_repair, prepare_note_repair
from backend.domains.llm_wiki.audit_visual_repair import apply_visual, visual_crop, visual_request
from backend.domains.llm_wiki.chunking import encoded
from backend.domains.llm_wiki.contextual_reading import ContextualReader, fingerprint
from backend.services.agent_execution_models import AgentOperation
from backend.services.llm_wiki_reading_runtime import ReadingRuntime


@dataclass
class TargetedReview:
    operation: AgentOperation
    crop: bytes | None
    validate: Callable[[dict[str, Any]], dict[str, Any]]


def prepare_targeted_review(worker: ContextualReader, reviewer: ReadingRuntime, entry: Correction,
                            decision: dict[str, Any], *, source: dict[str, object] | None = None,
                            anchor: str = '', extra_targets: list[tuple[dict[str, object], str]] | None = None) -> TargetedReview:
    if extra_targets:
        from backend.domains.llm_wiki.audit_visual_excerpts import prepare_excerpts
        if source is None:
            raise ValueError('A group of excerpts needs a primary anchor')
        payload, crop, validate = prepare_excerpts(worker, entry, decision, [(source, anchor), *extra_targets])
    elif source is not None:
        payload = visual_request(entry, decision, source, anchor)
        from pypdfium2 import PdfiumError  # type: ignore[import-untyped]
        try:
            crop = visual_crop(worker, entry, source, anchor)
        except PdfiumError as error:
            raise ValueError('The PDF excerpt could not be rendered') from error
        validate = partial(apply_visual, worker, entry, decision, source, anchor)
    else:
        note = prepare_note_repair(worker, entry, decision)
        if note is None:
            raise ValueError('This decision has no isolated note repair')
        payload = note.payload
        crop = None
        validate = partial(finish_note_repair, worker, entry, note)
    # A locally identical note can belong to a different paid grouped decision.
    # Include its evidence and occurrence in both the parent and cross-run cache keys.
    payload = {**payload, 'correction_binding': fingerprint([entry.case.occurrence, entry.key, decision])}
    schema = payload['output_schema']
    wire = encoded({'phase': 'source-audit', 'resource': worker.title, 'language': worker.language,
                    **{key: value for key, value in payload.items() if key != 'output_schema'}})
    if reviewer.count_tokens(wire, output_schema=schema) > reviewer.input_budget:
        raise ValueError('The directed repair exceeds the review context')
    operation = reviewer._structured_operation(wire, schema, 150, 1, {'reading_review_notes': 1, 'reading_pinned': True})
    if crop is not None:
        operation.data['reading_crop_sha256'] = sha256(crop).hexdigest()
    return TargetedReview(operation, crop, validate)


def execute_targeted_review(reviewer: ReadingRuntime, repair: TargetedReview, *, recover_only: bool) -> dict[str, Any] | None:
    """Reuse the original governed response and validate it against the current PDF before accepting it."""
    import jsonschema
    from backend.domains.llm_wiki.audit_amendments import open_findings
    from backend.domains.llm_wiki.audit_findings import ReportedAuditIssues
    from backend.domains.llm_wiki.chunking import record
    from backend.domains.llm_wiki.reading_batch_recovery import PassageReviewIssue
    from backend.services.agent_execution import _validate_output, recover_reading_operation, run_sync
    from backend.services.reading_visual_message import validate_reading_crop

    validate_reading_crop(repair.operation, repair.crop)
    answer = None
    findings: list[str] = []

    def validate(raw: str) -> str:
        nonlocal answer
        response = json.loads(raw)
        answer = repair.validate(response)
        return raw  # The reusable operation retains its original provider schema.

    def observe(raw: str, amendment: bool) -> None:
        try:
            response = json.loads(_validate_output(raw, {'type': 'object'}))
        except (ValueError, jsonschema.ValidationError):
            return
        findings.extend(open_findings(response).values())
        findings.extend(open_findings(record(response.get('audit'))).values())
        findings.extend(open_findings({'finding_resolutions': response.get('dispositions')}).values())

    if recover_only:
        if recover_reading_operation(repair.operation, reviewer.snapshot, reviewer.provider, reviewer.model, validate) is None:
            return None
    else:
        try:
            run_sync(repair.operation, snapshot=reviewer.snapshot, reading_crop=repair.crop,
                     output_validator=validate, observe_model_output=observe)
        except (ValueError, jsonschema.ValidationError) as error:
            if findings:
                raise ReportedAuditIssues(findings, str(error)) from error
            raise PassageReviewIssue(str(error)) from error
    if answer is None:
        raise PassageReviewIssue('Missing validated targeted review')
    return answer
