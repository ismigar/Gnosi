"""Recover a failed response only for the exact governed correction operation."""
from __future__ import annotations

import json
from typing import Any

from backend.domains.llm_wiki.reading_batch_recovery import IncompleteReadingBatch
from backend.domains.llm_wiki.semantic_map_windows import ensure_complete, MapOutputLimit
from backend.services.agent_execution_models import AgentExecutionSnapshot, AgentOperation


def correction_binding(request: AgentOperation) -> str:
    if (request.operation != 'knowledge.process-source.phase' or request.tool_mode != 'none'
            or request.max_model_calls != 1 or not request.options.get('reading_review_notes')):
        return ''
    try:
        data = json.loads(request.input)
    except ValueError:
        return ''
    if not isinstance(data, dict) or data.get('phase') != 'source-audit-batch':
        return ''
    binding = data.get('source_binding')
    return binding if isinstance(binding, str) and binding else ''


def recover_prefix(request: AgentOperation, snapshot: AgentExecutionSnapshot, key: str,
                   provider: str, model: str) -> IncompleteReadingBatch | None:
    from backend.services import agent_execution_store as store, agent_execution_trace as trace

    binding = correction_binding(request)
    if not binding or not key or not request.options.get('reading_result_cache', True):
        return None
    scope = snapshot.scope
    with store.connect() as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='agent_trace_events'").fetchone() is None:
            return None
        row = db.execute("""SELECT r.run_id, r.request, json_extract(r.payload,'$.parent_run_id')
            FROM agent_runs r WHERE r.user_id=? AND r.workspace_id=? AND r.vault_path=? AND r.cancelled=0
            AND CASE WHEN json_valid(r.request) THEN json_extract(r.request,'$.reading_result_cache_key') END=?
            AND json_extract(r.payload,'$.error')='IncompleteReadingBatch: reading_batch_response_incomplete'
            AND json_extract(r.payload,'$.status')='failed' AND json_extract(r.payload,'$.provider')=?
            AND json_extract(r.payload,'$.model')=?
            AND EXISTS (SELECT 1 FROM agent_trace_events t WHERE t.run_id=r.run_id AND t.kind='model.response')
            ORDER BY r.rowid DESC LIMIT 1""",(scope.user_id, scope.workspace_id, scope.vault_path, key, provider, model)).fetchone()
    if row is None or (row[2] and store.cancelled(scope, row[2])):
        return None
    saved = json.loads(row[1])
    if saved.get('input') != request.input or saved.get('output_schema') != request.output_schema:
        return None
    events = trace.events(scope, row[0])['events']
    replies = [event for event in events if event['kind'] == 'model.response']
    if len(replies) != 1 or replies[0].get('redactions'):
        return None
    response = replies[0]['value']
    blocks = response.get('content')
    text = blocks if isinstance(blocks, str) else ''.join(
        str(b.get('text', '')) for b in (blocks or []) if isinstance(b, dict) and b.get('type') == 'text')
    try:
        ensure_complete(text, response.get('response_metadata') or {})
    except MapOutputLimit:
        return IncompleteReadingBatch(text, binding)
    return None

def _active(request: AgentOperation, snapshot: AgentExecutionSnapshot, run_id: str) -> None:
    from backend.services.agent_execution import _check_cancelled, revalidate_scope
    revalidate_scope(snapshot.scope)
    _check_cancelled(snapshot.scope, run_id, request.parent_run_id or snapshot.parent_run_id)


def _request_phase(request: AgentOperation) -> str | None:
    try:
        data = json.loads(request.input)
    except ValueError:
        return None
    phase = data.get("phase") if isinstance(data, dict) else None
    return phase if isinstance(phase, str) else None


def _check_json_stop(request: AgentOperation, text: str, snapshot: AgentExecutionSnapshot | None,
                     run_id: str, initial: bool) -> None:
    # A visual review or single-call interpretation may have a single call, so
    # its parser failure never reaches the format repair callback. Check before
    # spending any retries.
    if not text.lstrip().startswith("{"):
        return
    try:
        json.loads(text)
    except json.JSONDecodeError as error:
        from backend.domains.llm_wiki.review_prefix import InterruptedReview, cut_json
        if not cut_json(error):
            return
        phase = _request_phase(request)
        if phase == "verify" and snapshot is not None:
            _active(request, snapshot, run_id)
            raise InterruptedReview(text if initial else "", confirmed_limit=False) from error
        if phase == "interpret" and len(text.encode()) >= 4096:
            if snapshot is not None:
                _active(request, snapshot, run_id)
            raise IncompleteReadingBatch() from error


def check_completion(request: AgentOperation, text: str, metadata: dict[str, Any],
                     snapshot: AgentExecutionSnapshot | None, run_id: str, *, initial: bool = True) -> None:
    if request.options.get("reading_prose"):
        ensure_complete(text, metadata)
    elif request.options.get("reading_review_notes"):
        try:
            ensure_complete(text, metadata)
        except MapOutputLimit as error:
            binding = correction_binding(request)
            if binding and snapshot is not None:
                _active(request, snapshot, run_id)
                raise IncompleteReadingBatch(text, binding) from error
            phase = _request_phase(request)
            if phase == "verify" and snapshot is not None:
                from backend.domains.llm_wiki.review_prefix import InterruptedReview
                _active(request, snapshot, run_id)
                raise InterruptedReview(text if initial else "") from error
            raise IncompleteReadingBatch(text if phase == "source-assessment" else "") from error
        if snapshot is not None:
            _check_json_stop(request, text, snapshot, run_id, initial)
    elif request.operation == "knowledge.process-source.phase" and _request_phase(request) == "interpret":
        try:
            ensure_complete(text, metadata)
        except MapOutputLimit as error:
            if error.has_answer:
                if snapshot is not None:
                    _active(request, snapshot, run_id)
                raise IncompleteReadingBatch() from error
            return
        _check_json_stop(request, text, snapshot, run_id, initial)


def check_previous(request: AgentOperation, snapshot: AgentExecutionSnapshot, key: str,
                   selection: dict[str, Any], run_id: str) -> None:
    error = recover_prefix(request, snapshot, key, str(selection.get('provider') or ''), str(selection.get('model') or ''))
    if error is not None:
        _active(request, snapshot, run_id)
        raise error
