"""Use a previously paid, rejected response only as input to a fresh source assessment."""
from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from dataclasses import replace
from typing import TYPE_CHECKING, Any

import jsonschema

from backend.domains.llm_wiki.audit_findings import issue_texts
from backend.domains.llm_wiki.chunking import encoded
from backend.services.agent_execution_models import AgentOperation

if TYPE_CHECKING:
    from backend.domains.llm_wiki.semantic_quote_selection import QuoteSelection
    from backend.services.llm_wiki_reading_runtime import ReadingRuntime


def replay_inputs(runtime: ReadingRuntime, prompt: str) -> Iterator[str]:
    """Offer the original and the bounded wire forms that this source request could have produced."""
    from backend.domains.llm_wiki.contextual_reading import ContextualReader
    from backend.domains.llm_wiki.passage_repair_notes import original_proposal_history, shortened_repair_draft, single_quote_proposal
    from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge

    yield prompt
    supplied = json.loads(prompt)
    original = original_proposal_history(supplied)
    seen = {encoded(supplied)}
    for candidate in (original, single_quote_proposal(original)):
        if candidate is None:
            continue
        literal = encoded(candidate)
        if literal not in seen:
            seen.add(literal)
            yield literal
        if "prior_review_issue" in candidate and runtime.count_structured_tokens(literal) > runtime.input_budget:
            candidate = {k: v for k, v in candidate.items() if k != "prior_review_issue"}
            literal = encoded(candidate)
            if literal not in seen:
                seen.add(literal)
                yield literal
        if runtime.count_tokens(literal) > runtime.input_budget:
            former = encoded(shortened_repair_draft(candidate))
            if former not in seen:
                seen.add(former)
                yield former
        try:
            current = ContextualReader._sized_request(candidate, "source-repair", runtime.count_tokens, runtime.count_structured_tokens,
                                                      runtime.input_budget, None, False)
        except ReadingInputTooLarge:
            continue
        if current not in seen:
            seen.add(current)
            yield current


def _material(wire: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in wire.items() if k not in {"prior_findings", "prior_review_issue", "instruction"}}


def _findings(wire: dict[str, Any]) -> set[str]:
    return {row["finding"] for row in wire.get("prior_findings", {}).values()}


def restore_proposal(old: AgentOperation, current: dict[str, Any], selection: QuoteSelection,
                     response: dict[str, Any], validate: Callable[[dict[str, object]], None]) -> str | None:
    wire = json.loads(old.input)
    if _material(wire) != _material(current) or not wire.get("prior_findings"):
        return None
    # A proposal on which a subsequent assessment found a new defect needs actual revision.
    if _findings(wire) | set(issue_texts(response.get("unresolved_issues"))) != _findings(current):
        return None
    try:
        if not old.output_schema:
            return None
        previous = replace(selection, schema=old.output_schema)
        candidate = json.loads(previous.restore(encoded(response)))
        literal = encoded({**candidate, "independent_assessment": True, "resolution_proofs": None})
        validate(json.loads(literal))
    except (ValueError, KeyError, TypeError, jsonschema.ValidationError):
        return None
    return literal


def _recorded_answer(value: dict[str, Any]) -> dict[str, Any] | None:
    from langchain_core.messages import AIMessage
    from backend.services.agent_execution import _validate_output

    try:
        message = AIMessage.model_validate(value)
        if message.tool_calls:
            return None
        if message.text:
            loaded = json.loads(_validate_output(str(message.text), {"type": "object"}))
            return loaded if isinstance(loaded, dict) else None
    except (ValueError, TypeError, jsonschema.ValidationError):
        return None
    parsed = message.additional_kwargs.get("parsed")
    return parsed if isinstance(parsed, dict) else None


def recover_proposal(runtime: ReadingRuntime, operation: AgentOperation, selection: QuoteSelection,
                     jobs: tuple[str, ...], validate: Callable[[dict[str, object]], None]) -> str | None:
    from backend.services import agent_execution_store as store, agent_execution_trace as trace
    from backend.services.agent_execution import _check_cancelled, _operation_context
    from backend.services.agent_execution_scope import revalidate_scope
    from backend.services.reading_result_cache import result_key

    if not jobs or not runtime.reuse_results or not operation.options.get("reading_pinned"):
        return None
    current = json.loads(operation.input)
    where = ",".join("?" for _ in jobs)
    snapshot, ai, _ = _operation_context(operation, runtime.snapshot)
    scope = snapshot.scope
    with store.connect() as db:
        rows = db.execute(f"""SELECT run_id, request, json_extract(payload,'$.parent_run_id')
            FROM agent_runs WHERE json_valid(payload) AND CAST(json_extract(payload,'$.parent_run_id') AS TEXT) IN ({where})
            AND user_id=? AND workspace_id=? AND vault_path=? AND cancelled=0 AND json_extract(payload,'$.status')='failed'
            AND json_extract(payload,'$.provider')=? AND json_extract(payload,'$.model')=?
            AND (json_extract(payload,'$.error') LIKE 'ReportedAuditIssues:%'
                 OR json_extract(payload,'$.error') LIKE 'UnresolvedPriorFindings:%')
            AND COALESCE(json_extract(payload,'$.trace_state'),'') NOT IN ('expired','deleted')
            ORDER BY rowid DESC""", (*jobs, scope.user_id, scope.workspace_id, scope.vault_path,
                                      runtime.provider, runtime.model)).fetchall()
    for run_id, raw, owner in rows:
        saved = json.loads(raw)
        if not saved.get("reading_result_cache_key") or not saved.get("options", {}).get("reading_result_cache", True):
            continue
        if _material(json.loads(saved["input"])) != _material(current) or store.cancelled(scope, owner):
            continue
        old = operation.model_copy(update={"input": saved["input"], "output_schema": saved["output_schema"]})
        if result_key(old, snapshot, ai.get("providers")) != saved["reading_result_cache_key"]:
            continue
        replies = [event for event in trace.events(scope, run_id)["events"] if event["kind"] == "model.response"]
        if len(replies) != 1 or replies[0].get("redactions"):
            continue
        value = replies[0].get("value") or {}
        parsed = _recorded_answer(value)
        if parsed is None:
            continue
        candidate = restore_proposal(old, current, selection, parsed, validate)
        if candidate is not None:
            revalidate_scope(scope)
            _check_cancelled(scope, run_id, owner)
            _check_cancelled(scope, run_id, snapshot.parent_run_id)
            return candidate
    return None
