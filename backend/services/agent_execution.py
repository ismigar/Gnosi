"""One principal-agent executor for application operations and graph streams."""
from __future__ import annotations

import asyncio
import hashlib
import json
import time
import uuid

import jsonschema
from openai import APIConnectionError, InternalServerError, RateLimitError
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any, cast

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from backend.services import agent_execution_store as store
from backend.services.agent_run_middleware import report_run
from backend.services.agent_execution_models import AgentExecutionSnapshot, AgentOperation, AgentRun, ExecutionOrigin, ExecutionScope
from backend.services.agent_execution_scope import current_origin, current_scope, execution_scope, revalidate_scope, revalidate_scope_async
from backend.services.agent_operation_catalog import skill_id
from backend.services.reading_visual_message import ReadingCrop, reading_message, validate_reading_crop
from backend.services.agent_behavior import operation_input, resource, inventory, frozen_resources
from backend.services.agent_output_repair import OutputRepair, RepairBuilder
from backend.services.agent_operation_retry import provider_attempt_limit, retry_provider_failure
from backend.services.structured_output_diagnostics import ModelOutputError, ModelOutputJSONError

_snapshot: ContextVar[AgentExecutionSnapshot | None] = ContextVar("agent_execution_snapshot", default=None)
_tokens: dict[str, str] = {}
_call_limit: ContextVar[int] = ContextVar("agent_execution_call_limit", default=2)
_operation_timeout: ContextVar[int] = ContextVar("agent_operation_timeout", default=120)
_operation_tool_mode: ContextVar[str] = ContextVar("agent_operation_tool_mode", default="none")
_run: ContextVar[str] = ContextVar("agent_execution_run", default="")


def operation_origin() -> ExecutionOrigin:
    if _run.get():
        return cast(ExecutionOrigin, store.read(current_scope(), _run.get()).origin)
    snapshot = _snapshot.get()
    return snapshot.origin if snapshot is not None else current_origin()


def prepare_snapshot(selected_skill: str, *, active_skill_ids: list[str] | None = None) -> AgentExecutionSnapshot:
    requested_skill = selected_skill
    if selected_skill.startswith("user."):
        from backend.services.agent_skill_catalog import get_skill_catalog
        from backend.services.agent_behavior_bindings import canonical_id
        catalog = get_skill_catalog().list_entries(Path(current_scope().vault_path), profile_skill_ids=[selected_skill])
        entries = {entry.descriptor.id: entry for entry in catalog}
        selected_skill = canonical_id(selected_skill, entries)

    inherited = _snapshot.get()
    if inherited is not None and selected_skill:
        from backend.services.plugin_agent_profiles import owner_for_skill
        owner = owner_for_skill(selected_skill)
        binding = next((value for value in inherited.profile.get("_execution_operation_bindings", {}).values() if value.get("skill_id") == selected_skill), None)
        same_bot = binding.get("agent_id") == inherited.agent_id if binding else owner == inherited.profile.get("managed_by")
        if not owner or same_bot:
            if requested_skill != selected_skill and requested_skill not in inherited.profile.get("skill_ids", []):
                raise PermissionError("agent_skill_override_unassigned")
            return select_snapshot_skill(inherited, selected_skill)
        if selected_skill not in inherited.skill_instructions and selected_skill not in inherited.skill_ids:
            raise PermissionError("agent_execution_scope_or_skill_mismatch")
    snapshot = _prepare_bound_snapshot(selected_skill, requested_skill, active_skill_ids)
    if inherited is not None:
        snapshot = snapshot.model_copy(update={"parent_run_id": _run.get() or inherited.parent_run_id})
    return snapshot


def prepare_reading_reviewer(reader: AgentExecutionSnapshot) -> AgentExecutionSnapshot:
    """The authorized source job owns this fixed second stage and its parent run."""
    from backend.domains.llm_wiki.reading_skill import SKILL_ID
    from backend.services.agent_operation_catalog import skill_id

    if reader.scope != current_scope() or SKILL_ID not in reader.skill_ids:
        raise PermissionError("agent_execution_scope_or_skill_mismatch")
    selected = skill_id("reading-review")
    snapshot = _prepare_bound_snapshot(selected, selected, [selected])
    if snapshot.agent_id == reader.agent_id:
        raise ValueError("reading_reviewer_must_be_independent")
    return snapshot.model_copy(update={"parent_run_id": reader.parent_run_id})


def _prepare_bound_snapshot(selected_skill: str, requested_skill: str,
                            active_skill_ids: list[str] | None) -> AgentExecutionSnapshot:
    from backend.services.agent_skill_catalog import resolve_agent_runtime
    from backend.services.principal_agent_migration import ensure_migrated
    scope = current_scope()
    ai = ensure_migrated()
    from backend.services.plugin_ai_contributions import reconcile_plugin_ai_contributions
    from backend.services.plugin_agent_profiles import select_profile
    from backend.config.app_config import load_params
    if reconcile_plugin_ai_contributions().get("agents_changed"):
        ai = dict(load_params(strict_env=False).ai)
    profile = select_profile(ai, selected_skill)
    runtime = resolve_agent_runtime(profile, vault_path=Path(scope.vault_path), active_skill_ids=active_skill_ids if active_skill_ids is not None else ([selected_skill] if selected_skill else None))
    if selected_skill and selected_skill not in runtime.active_skill_ids:
        raise RuntimeError(f"agent_skill_unavailable:{selected_skill}")
    if requested_skill != selected_skill and not any(entry.descriptor.metadata.get("effective_skill_id") == requested_skill for entry in runtime.skills):
        raise RuntimeError(f"agent_skill_override_unassigned:{requested_skill}")
    return snapshot_from_runtime(scope, profile, runtime)


def snapshot_from_runtime(scope: Any, profile: dict[str, Any], runtime: Any) -> AgentExecutionSnapshot:
    """Freeze the actual graph inputs rather than re-reading settings at stream time."""
    import copy
    profile = copy.deepcopy(profile)
    if "_execution_reviewed_memory" not in profile:
        from backend.config.data_dir import resolve_data_dir
        from backend.services.agent_personal_memory import search_memories
        memory_file = resolve_data_dir(create=False) / "agent_personal_memory.sqlite"
        profile["_execution_reviewed_memory"] = search_memories(
            scope.vault_path, str(profile["id"]), "", user_id=scope.user_id,
            skill_ids=tuple(getattr(runtime, "active_skill_ids", ())), limit=20,
        ) if memory_file.is_file() else []
    if "_execution_detailed_persona" not in profile:
        from backend.domains.agent.workflow import INSTRUCTIONS_DIR
        from backend.domains.agent.workflow_setup import _detailed_persona
        profile["_execution_detailed_persona"] = _detailed_persona(INSTRUCTIONS_DIR, str(profile["id"]))
    instructions = list(getattr(runtime, "instructions", ()))
    skills = list(getattr(runtime, "active_skill_ids", ()))
    entries = [entry for entry in getattr(runtime, "skills", []) if entry.available]
    from backend.services.agent_learning_packages import runtime_instructions
    skill_instructions = {entry.descriptor.id: runtime_instructions(entry.descriptor) for entry in entries}
    companions = {entry.descriptor.id: entry.descriptor.metadata.get("companion_for", []) for entry in entries}
    resources = {item["path"]: resource(item["path"]) for item in inventory() if item["path"].startswith("system/")}
    profile["_execution_data_boundary"] = resources["system/data-boundary.md"]
    payload = {"profile": profile, "instructions": instructions, "skills": skills, "assigned_instructions": skill_instructions, "behavior_resources": resources}
    revision = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
    return AgentExecutionSnapshot(scope=scope, origin=operation_origin(), agent_id=str(profile["id"]), profile=profile,
        skill_ids=skills, instructions=instructions, catalog_revision=str(getattr(runtime, "catalog_revision", "")), revision=revision,
        skill_versions={entry.descriptor.id: entry.descriptor.version for entry in entries},
        skill_instructions=skill_instructions, skill_companions=companions, behavior_resources=resources)


def select_snapshot_skill(snapshot: AgentExecutionSnapshot, selected: str) -> AgentExecutionSnapshot:
    """Nested actions may use assigned skills, frozen when the parent started."""
    if selected in snapshot.skill_ids:
        return snapshot
    if selected not in snapshot.skill_instructions:
        raise PermissionError("agent_execution_scope_or_skill_mismatch")
    skills = [selected, *(identifier for identifier, targets in snapshot.skill_companions.items() if selected in targets)]
    return snapshot.model_copy(update={
        "skill_ids": skills,
        "instructions": [snapshot.skill_instructions[identifier] for identifier in skills],
        "revision": hashlib.sha256((snapshot.revision + json.dumps(skills)).encode()).hexdigest(),
        "parent_run_id": _run.get() or snapshot.parent_run_id,
    })


@contextmanager
def operation_session(snapshot: AgentExecutionSnapshot) -> Iterator[None]:
    token = _snapshot.set(snapshot)
    resource_token = frozen_resources.set(snapshot.behavior_resources)
    parent_token = _run.set(snapshot.parent_run_id) if snapshot.parent_run_id else None
    with execution_scope(snapshot.scope, origin=snapshot.origin):
        try:
            yield
        finally:
            _snapshot.reset(token)
            frozen_resources.reset(resource_token)
            if parent_token is not None:
                _run.reset(parent_token)


def before_model_call() -> None:
    from backend.domains.llm_wiki.reading_concurrency import check_reading_stop
    check_reading_stop()
    run_id = _run.get()
    if not run_id:
        return
    scope = current_scope()
    revalidate_scope(scope)
    active_snapshot = _snapshot.get()
    if active_snapshot is not None and active_snapshot.profile.get("_team_execution"):
        from backend.services.agent_team_runtime import execution_profile
        execution_profile(active_snapshot)
    if store.cancelled(scope, run_id):
        from backend.services.agent_cancellation import AgentTurnCancelled
        raise AgentTurnCancelled("agent_run_cancelled")
    from backend.agent.model_router import budget_status
    status = budget_status()
    if status.get("over_cap") and (status.get("budget") or {}).get("enforce_block"):
        raise RuntimeError("agent_budget_exceeded")
    row = store.read(scope, run_id)
    if row.parent_run_id and store.cancelled(scope, row.parent_run_id):
        from backend.services.agent_cancellation import AgentTurnCancelled
        raise AgentTurnCancelled("agent_run_cancelled")
    store.reserve_model_call(scope, run_id, _call_limit.get())


def reserve_decision_call() -> bool:
    """Account for an optional selector while reserving one call for the answer."""
    run_id = _run.get()
    if not run_id:
        return True
    scope = current_scope()
    revalidate_scope(scope)
    try:
        store.reserve_model_call(scope, run_id, max(0, _call_limit.get() - 1))
    except RuntimeError:
        return False
    return True


def before_tool_call(tool_name: str, *, tool_id: str = "", dynamic_context: bool = False) -> None:
    """Recheck live permission and assignments before every governed action."""
    if not _run.get():
        return
    scope = current_scope()
    revalidate_scope(scope)
    if store.cancelled(scope, _run.get()):
        from backend.services.agent_cancellation import AgentTurnCancelled
        raise AgentTurnCancelled("agent_run_cancelled")
    snapshot = _snapshot.get()
    if snapshot is not None:
        from backend.config.app_config import load_params
        from backend.services.agent_skill_catalog import resolve_agent_runtime
        profiles = load_params(strict_env=False).ai.get("agents", [])
        current = next((item for item in profiles if item.get("id") == snapshot.agent_id), None)
        if snapshot.profile.get("_team_execution"):
            from backend.services.agent_team_runtime import execution_profile, _filter_runtime
            current = execution_profile(snapshot)
        if not current or not current.get("enabled", True) or current.get("plugin_suspended"):
            raise PermissionError("agent_execution_profile_revoked")
        runtime = resolve_agent_runtime(current, vault_path=Path(scope.vault_path), active_skill_ids=snapshot.skill_ids)
        if snapshot.profile.get("_team_execution", {}).get("read_only"):
            runtime = _filter_runtime(runtime, read_only=True)
        if not dynamic_context or _operation_tool_mode.get() == "read":
            from backend.services.agent_tool_identity import runtime_tool_name
            assigned_descriptors = [descriptor for descriptor, handler in zip(runtime.tool_descriptors, runtime.tools, strict=True) if
                runtime_tool_name(handler) == tool_name
                and (not tool_id or descriptor.id == tool_id)
            ]
            if not assigned_descriptors:
                raise PermissionError("agent_execution_tool_revoked")
            if _operation_tool_mode.get() == "read":
                from backend.domains.agent.operation_graph import is_read_tool
                if not all(is_read_tool(descriptor) for descriptor in assigned_descriptors):
                    raise PermissionError("agent_operation_tool_effect_changed")


def after_model_call(message: Any) -> None:
    if getattr(message, "additional_kwargs", {}).get("gnosi_usage_recorded"):
        return
    run_id = _run.get()
    if not run_id:
        return
    from backend.agent.model_router import record_llm_usage, usage_from_message
    row = store.read(current_scope(), run_id)
    usage = usage_from_message(message)
    fallback = getattr(message, "additional_kwargs", {}).get("gnosi_provider_fallback", {})
    if fallback:
        row = store.update(current_scope(), run_id, provider=str(fallback.get("to") or row.provider), model=str(fallback.get("model") or row.model))
    if usage:
        record_llm_usage(row.provider, row.model, usage[0], usage[1])
        store.update(current_scope(), run_id,
                     input_tokens=row.input_tokens + usage[0], output_tokens=row.output_tokens + usage[1], usage_available=True)


async def stream_workflow(application: Any, inputs: Any, *, config: Any, stream_mode: str = "updates", origin: str = "", selection: dict[str, Any] | None = None, max_calls: int = 32, snapshot: AgentExecutionSnapshot | None = None) -> AsyncIterator[Any]:
    """Common execution boundary for conversations, automations and text phases."""
    if not origin:
        async for event in application.astream(inputs, config=config, stream_mode=stream_mode):
            yield event
        return
    scope = current_scope()
    await revalidate_scope_async(scope)
    execution_snapshot = snapshot if snapshot is not None else await asyncio.to_thread(
        prepare_snapshot, "", active_skill_ids=inputs.get("active_skill_ids"),
    )
    if execution_snapshot.scope != scope:
        raise PermissionError("agent_execution_scope_changed")
    snapshot = execution_snapshot.model_copy(update={"origin": origin})
    run_id = str(inputs.get("trace_id") or uuid.uuid4().hex)
    selection = selection or {}
    row = AgentRun(run_id=run_id, parent_run_id=snapshot.parent_run_id, agent_id=snapshot.agent_id,
        skill_id=",".join(snapshot.skill_ids), operation="conversation", origin=origin,
        status="running", created_at=time.time(), updated_at=time.time(),
        provider=str(selection.get("provider") or ""), model=str(selection.get("model") or ""),
        execution_revision=snapshot.revision)
    store.create(row, scope, {"mode": "conversation", "max_calls": max_calls}, snapshot.model_dump())
    report_run(run_id)
    token = _run.set(run_id)
    snapshot_token = _snapshot.set(snapshot)
    resource_token = frozen_resources.set(snapshot.behavior_resources)
    limit = _call_limit.set(max_calls)
    if inputs.get("cancel_token"):
        _tokens[run_id] = inputs["cancel_token"]
    result = ""
    try:
        from backend.services.agent_correction_output import checked_correction_workflow
        application = checked_correction_workflow(application, inputs, snapshot, run_id)
        async for event in application.astream(inputs, config=config, stream_mode=stream_mode):
            for update in event.values():
                for message in update.get("messages", []):
                    if getattr(message, "type", "") == "ai" and not getattr(message, "tool_calls", None):
                        result = str(message.content)
            yield event
        status = store.read(scope, run_id).status
        store.update(scope, run_id, status="awaiting_confirmation" if status == "awaiting_confirmation" else "completed",
                     check_cancellation=True, result=result)
    except BaseException as error:
        from backend.services.agent_cancellation import AgentTurnCancelled
        status = "cancelled" if isinstance(error, (AgentTurnCancelled, asyncio.CancelledError)) else "failed"
        store.update(scope, run_id, status=status, error=type(error).__name__ + ": " + str(error)[:512])
        raise
    finally:
        _tokens.pop(run_id, None)
        _call_limit.reset(limit)
        _snapshot.reset(snapshot_token)
        frozen_resources.reset(resource_token)
        _run.reset(token)


def _reject_json_constant(value: str) -> None:
    raise ModelOutputError(f"Non-finite number in structured output: {value}")


def _validate_output(text: str, schema: dict[str, Any] | None) -> str:
    if not text.strip():
        raise ModelOutputError("agent_empty_result")
    if schema is None:
        return text
    cleaned = text.strip()
    if cleaned.startswith("```"):
        opening, _, body = cleaned.partition("\n")
        if opening.lower() in {"```", "```json"} and body.endswith("```"):
            cleaned = body[:-3].strip()
    try:
        value = json.loads(cleaned, parse_constant=_reject_json_constant)
    except json.JSONDecodeError as error:
        if error.msg != "Extra data":
            raise ModelOutputJSONError(error.msg, error.doc, error.pos) from error
        value, end = json.JSONDecoder(parse_constant=_reject_json_constant).raw_decode(cleaned)
        # Keep the complete document when followed by one root closer or a
        # bare tool-control opener. Never discard another value, prose, a named
        # tool call, or an incomplete nested payload.
        closer = "}" if isinstance(value, dict) else "]" if isinstance(value, list) else ""
        if not closer or cleaned[end:].strip() not in {closer, "<function", "<function="}:
            raise ModelOutputJSONError(error.msg, error.doc, error.pos) from error
    from backend.services.json_contracts import validate_json_value
    validate_json_value(value, schema)
    return json.dumps(value, ensure_ascii=False)


def _operation_context(request: AgentOperation, snapshot: AgentExecutionSnapshot | None) -> tuple[AgentExecutionSnapshot, dict[str, Any], Any]:
    from backend.config.app_config import load_params
    from backend.services.agent_skill_catalog import resolve_agent_runtime
    revalidate_scope(current_scope())
    snapshot = snapshot or prepare_snapshot(request.skill_id)
    snapshot = select_snapshot_skill(snapshot, request.skill_id)
    if snapshot.scope != current_scope() or request.skill_id not in snapshot.skill_ids:
        raise PermissionError("agent_execution_scope_or_skill_mismatch")
    ai = dict(load_params(strict_env=False).ai)
    if snapshot.profile.get("_team_execution"):
        from backend.services.agent_team_runtime import execution_profile
        current: dict[str, Any] | None = execution_profile(snapshot, config=ai)
    else:
        current = next((p for p in ai.get("agents", []) if p.get("id") == snapshot.agent_id), None)
    if not current or not current.get("enabled", True) or current.get("plugin_suspended"):
        raise RuntimeError("agent_execution_profile_unavailable")
    allowed = resolve_agent_runtime(current, vault_path=Path(snapshot.scope.vault_path), active_skill_ids=snapshot.skill_ids)
    if set(snapshot.skill_ids) != set(allowed.active_skill_ids):
        raise PermissionError("agent_execution_skill_revoked")
    runtime = replace(allowed, instructions=tuple(snapshot.instructions), catalog_revision=snapshot.catalog_revision)
    return snapshot, ai, runtime


async def _require_active(scope: ExecutionScope, run_id: str, parent_id: str = "") -> None:
    await revalidate_scope_async(scope)
    _check_cancelled(scope, run_id, parent_id)


def _check_cancelled(scope: ExecutionScope, run_id: str, parent_id: str) -> None:
    if store.cancelled(scope, run_id) or (parent_id and store.cancelled(scope, parent_id)):
        from backend.services.agent_cancellation import AgentTurnCancelled
        raise AgentTurnCancelled("agent_run_cancelled")


def _phase_key(snapshot: AgentExecutionSnapshot, request: AgentOperation) -> str:
    return hashlib.sha256((snapshot.revision + request.model_dump_json()).encode()).hexdigest()


def recover_reading_operation(request: AgentOperation, snapshot: AgentExecutionSnapshot, provider: str, model: str,
                              restore: Callable[[str], str], *, draft_schema: dict[str, Any] | None = None) -> tuple[str, str] | None:
    """Recover a paid reading operation in its former wire format without dispatching it."""
    from backend.services.reading_result_cache import lookup, result_key
    if request.operation != "knowledge.process-source.phase" or request.tool_mode != "none" or not request.options.get("reading_pinned"):
        raise ValueError("Recovery requires a pinned reading phase")
    snapshot, ai, _ = _operation_context(request, snapshot)
    parent = request.parent_run_id or snapshot.parent_run_id or _run.get()
    cached = store.phase_checkpoint(snapshot.scope, parent, _phase_key(snapshot, request))
    if cached is None:
        cached = lookup(request, snapshot, result_key(request, snapshot, ai.get("providers")), provider, model)
    if cached is None or (cached.provider, cached.model) != (provider, model):
        return None
    try:
        value = restore(_validate_output(cached.result, request.output_schema if draft_schema is None else draft_schema))
    except (ValueError, jsonschema.ValidationError):
        return None
    finally:
        revalidate_scope(snapshot.scope)
        _check_cancelled(snapshot.scope, cached.run_id, parent)
    report_run(cached.run_id)
    return value, cached.model


async def _checked_checkpoint(schema: dict[str, Any] | None, snapshot: AgentExecutionSnapshot, parent_id: str, key: str, validate: Callable[[str], Awaitable[str]]) -> AgentRun | None:
    cached = store.phase_checkpoint(snapshot.scope, parent_id, key)
    if cached is not None:
        try:
            _validate_output(cached.result, schema)
            await validate(cached.result)
        finally:
            await _require_active(snapshot.scope, cached.run_id, parent_id)
        report_run(cached.run_id)
    return cached


async def _operation_response(application: Any, inputs: dict[str, Any], request: AgentOperation,
                              previous_text: str, repair_error: str = "", initial: bool = True) -> str:
    from backend.services import agent_team_store as team_artifacts
    if repair_error and team_artifacts.list_artifacts(current_scope(), "plan", _run.get()):
        from backend.services.agent_team_runtime import repair_output
        return await repair_output(_run.get(), current_scope(), previous_text, repair_error, request)
    text = ""
    tool_history = []
    async for event in stream_workflow(application, inputs, config={"recursion_limit": 2 * request.max_model_calls + 2}):
        for update in event.values():
            for message in update.get("messages", []):
                if getattr(message, "type", "") == "tool" or getattr(message, "tool_calls", None):
                    tool_history.append(message)
                if getattr(message, "type", "") == "ai" and not getattr(message, "tool_calls", None):
                    # Responses API models return typed content blocks. Their
                    # Python representation is not the model's JSON answer.
                    text = str(message.text)
                    if request.operation == "knowledge.process-source.phase":
                        from backend.services.reading_truncated_cache import check_completion
                        await asyncio.to_thread(check_completion, request, text, getattr(message, "response_metadata", {}) or {},
                                                _snapshot.get(), _run.get(), initial=initial)
    # Keep source evidence for a format repair. Dropping these messages makes
    # the repair repeat the original read and spend its last call on a tool.
    inputs["messages"].extend(tool_history)
    return text


async def _operation_application(request: AgentOperation, snapshot: AgentExecutionSnapshot, ai: Any, runtime: Any, *, validation_retry: bool = False) -> tuple[Any, Any]:
    from backend.agent.factory import create_agent_workflow
    from backend.services.reading_performance import eligible
    review_size = request.options.get("reading_review_notes")
    review_count = review_size if isinstance(review_size, int) and not isinstance(review_size, bool) else 0
    small_review = 0 < review_count <= 10
    review_output = 4096 if small_review and review_count <= 4 else 8192 if small_review else 16384
    if request.operation == "knowledge.process-source.phase" and review_count == 1:
        # A single note cannot split further. Evidence and resolution proofs
        # can exceed the small first-pass allowance even for one note.
        try:
            envelope = json.loads(request.input)
        except ValueError:
            envelope = None
        if isinstance(envelope, dict) and envelope.get("phase") == "verify":
            review_output = 8192
    classifying_notes = request.operation == "knowledge" and request.data.get("task") == "knowledge.classify"
    workflow, selection = await create_agent_workflow(
        [], None, agent_id=snapshot.agent_id, user_message=operation_input(request),
        timeout=request.timeout_seconds, active_skill_ids=snapshot.skill_ids,
        vault_path=Path(snapshot.scope.vault_path), prepared_ai_cfg=ai,
        prepared_agent_data=snapshot.profile, runtime_capabilities=runtime,
        memory_user_id=snapshot.scope.user_id, operation_mode=True,
        operation_read_tools=request.tool_mode == "read",
        # The durable reader owns the book loop. Each phase asks its frozen
        # model for one bounded result; a team handoff cannot run that loop
        # from a conversation or switch its source-processing executor.
        operation_team_help=request.operation not in {"knowledge.process-source.phase", "writing.correct.repair", "team.view_edit", "team.greeting", "podcast.coverage.briefs", "podcast.coverage.narration", "podcast.coverage.segment", "podcast.coverage.plan", "podcast.coverage.digest", "podcast.coverage.concise", "podcast.coverage.write", "podcast.coverage.audit"} and not classifying_notes,
        # Reading returns one bounded action, never the whole book. Avoid a
        # provider-default reservation of 65,536 output tokens for each step.
        operation_max_output_tokens=((8192 if request.options.get("reading_prose") else review_output)
                                     if request.operation == "knowledge.process-source.phase"
                                     else 1536 if request.operation == 'team.view_edit'
                                     else 4096 if classifying_notes
                                     else (32768 if request.operation == "podcast.coverage.narration" else 16384)
                                     if request.operation in {"podcast.analyze.action", "podcast.coverage.briefs", "podcast.coverage.narration", "podcast.coverage.segment", "podcast.coverage.plan", "podcast.coverage.digest", "podcast.coverage.concise", "podcast.coverage.write", "podcast.coverage.audit"}
                                     and not any(snapshot.profile.get(key) for key in ("max_tokens", "max_output_tokens")) else None),
        # Routing needs a validated assignment, not a solution to the task.
        # A rejected plan gets the existing repair call at the model's normal
        # effort. Explicit profile choices and specialist effort stay intact.
        operation_default_reasoning_effort=(None if snapshot.profile.get("reasoning_effort") else
            "off_if_optional" if request.operation in {"podcast.coverage.briefs", "podcast.coverage.plan", "podcast.coverage.write", "podcast.coverage.digest", "podcast.coverage.audit"} else
            "low" if request.operation in {"knowledge.process-source.phase", "team.view_edit"} else
            "one_step_lower" if (request.operation == "team.greeting" or
                                 request.operation == "team.plan" and request.options.get("economical_planning"))
            and not validation_retry else None),
        output_schema=request.output_schema,
        operation_reading_performance=(request.operation == "knowledge.process-source.phase"
            and request.options.get("reading_performance", True) is True
            and eligible(str(snapshot.profile.get("provider", "")), str(snapshot.profile.get("model", "")),
                         ((ai.get("providers") or {}).get("openai") or {}).get("base_url"))),
    )
    if workflow is None:
        raise RuntimeError("principal_agent_model_unavailable")
    if request.operation == "knowledge.process-source.phase" and request.options.get("reading_pinned"):
        if (selection.get("provider") != snapshot.profile.get("provider") or
                selection.get("model") != snapshot.profile.get("model") or selection.get("fallbacks")):
            raise RuntimeError("reading_profile_route_changed")
    return workflow.compile(), selection


async def _operation_output(text: str, request: AgentOperation, validator: Callable[[str], str] | None, repair: OutputRepair | None = None) -> str:
    def check() -> str:
        restored = _validate_output(repair.restore(text), request.output_schema) if repair is not None else text
        return validator(restored) if validator is not None else restored

    # Reading validators may need to wait for a coordinated original PDF.
    # Keep the event loop free and propagate the authenticated vault and budget.
    if request.operation == "knowledge.process-source.phase" and (validator is not None or repair is not None):
        return await asyncio.to_thread(check)
    return check()


async def _build_output_repair(request: AgentOperation, builder: RepairBuilder | None, text: str,
                               error: Exception, require_active: Callable[[], Awaitable[None]]) -> OutputRepair | None:
    if builder is None:
        return None
    if request.operation != "knowledge.process-source.phase":
        return builder(text, error)
    try:
        return await asyncio.to_thread(builder, text, error)
    finally:
        await require_active()


async def execute_operation(request: AgentOperation, *, snapshot: AgentExecutionSnapshot | None = None, output_validator: Callable[[str], str] | None = None, output_repair: RepairBuilder | None = None, private_result: bool = False, draft_schema: dict[str, Any] | None = None, observe_model_output: Callable[[str, bool], None] | None = None, reading_crop: ReadingCrop | None = None) -> AgentRun:
    from backend.domains.agent.team_help import OptionalTeamHelpDeclined
    from backend.services.agent_cancellation import AgentTurnCancelled, create_cancel_token, release, cancel

    validate_reading_crop(request, reading_crop)
    context = await asyncio.to_thread(_operation_context, request, snapshot)
    snapshot, ai, runtime = context
    parent_id = request.parent_run_id or snapshot.parent_run_id or _run.get()
    # A paired reader may stage a known misplaced citation for its reviewer.
    # The provider still generates against the original per-passage schema.
    initial_schema = request.output_schema if draft_schema is None else draft_schema
    checkpoint_key = _phase_key(snapshot, request)
    cached = None if private_result else await _checked_checkpoint(initial_schema, snapshot, parent_id, checkpoint_key,
        lambda text: _operation_output(text, request, output_validator))
    if cached is not None:
        return cached
    run_id = uuid.uuid4().hex
    require_active = partial(_require_active, snapshot.scope, run_id, parent_id)
    row = AgentRun(run_id=run_id, parent_run_id=parent_id,
                   agent_id=snapshot.agent_id, skill_id=request.skill_id, operation=request.operation,
                   origin=request.origin, status="running", created_at=time.time(), updated_at=time.time(),
                   execution_revision=snapshot.revision)
    from backend.services.reading_result_cache import result_key, reuse as reading_cached_result
    reading_cache_key = "" if private_result else result_key(request, snapshot, ai.get("providers"))
    team_enabled = (request.operation != "knowledge.process-source.phase"
                    and bool(snapshot.profile.get("team", {}).get("enabled")))
    # Internal quality phases run from in-memory frozen inputs. Never write
    # their criticism or context to durable storage, even before a worker crash.
    saved_request = ({"operation": request.operation, "max_model_calls": request.max_model_calls,
                      "resume_requires_parent": True} if private_result else
                     {**request.model_dump(), "checkpoint_key": checkpoint_key,
                      **({"reading_result_cache_key": reading_cache_key} if reading_cache_key else {}),
                      **({"max_calls": 8} if team_enabled else {})})
    store.create(row, snapshot.scope, saved_request, {} if private_result else snapshot.model_dump())
    report_run(run_id)
    run_token = _run.set(run_id)
    snapshot_token = _snapshot.set(snapshot)
    resource_token = frozen_resources.set(snapshot.behavior_resources)
    attempt_limit = provider_attempt_limit(request)
    call_limit_token = _call_limit.set(8 if team_enabled else attempt_limit)
    timeout_token = _operation_timeout.set(request.timeout_seconds)
    tool_mode_token = _operation_tool_mode.set(request.tool_mode)
    cancel_token = create_cancel_token()
    _tokens[run_id] = cancel_token
    try:
        application, selection = await _operation_application(request, snapshot, ai, runtime)
        store.update(snapshot.scope, run_id, provider=str(selection.get("provider") or ""), model=str(selection.get("model") or ""))
        reused = await reading_cached_result(request, snapshot, reading_cache_key,
            str(selection.get("provider") or ""), str(selection.get("model") or ""), row,
            lambda text: _operation_output(_validate_output(text, initial_schema), request, output_validator),
            require_active)
        if reused is not None:
            return reused
        from backend.services.reading_truncated_cache import check_previous
        await asyncio.to_thread(check_previous, request, snapshot, reading_cache_key, selection, run_id)
        messages: list[BaseMessage] = [reading_message(request, str(selection.get("provider") or ""), reading_crop)]
        deadline = time.monotonic() + request.timeout_seconds
        text = ""
        partial_repair: OutputRepair | None = None
        response_schema = initial_schema
        retried_reading_socket = False
        for attempt in range(attempt_limit):
            previous_text = text if attempt else ""
            text = ""
            inputs = {"messages": messages, "cancel_token": cancel_token, "trace_id": run_id,
                      "active_skill_ids": snapshot.skill_ids, "current_user_role": snapshot.scope.role,
                      "turn_authorized_tool_names": [], "team_help_allowed": attempt == 0}
            try:
                async with asyncio.timeout(max(0.0, deadline - time.monotonic())):
                    text = await _operation_response(application, inputs, request, previous_text,
                                                     str(messages[-1].content) if attempt and partial_repair is None else "", attempt == 0)
            except (RateLimitError, InternalServerError, APIConnectionError) as error:
                retried_reading_socket = await retry_provider_failure(
                    error, request, calls_left=attempt_limit - attempt - 1,
                    deadline=deadline, scope=snapshot.scope, run_id=run_id, cancel_token=cancel_token,
                    reading_socket_retried=retried_reading_socket, require_active=require_active)
                continue
            except OptionalTeamHelpDeclined as handoff:
                if attempt + 1 >= request.max_model_calls:
                    raise
                messages = [*messages, *handoff.messages]
                continue
            # A reviewer may return a new objection alongside an invalid answer.
            # Reading persists those observations before a schema, amendment or
            # retry budget can reject the response. Other operations omit the hook.
            if observe_model_output is not None:
                await require_active()
                await asyncio.to_thread(observe_model_output, text, partial_repair is not None)
            try:
                try:
                    text = _validate_output(text, response_schema)
                    text = await _operation_output(text, request, output_validator, partial_repair)
                finally:
                    await require_active()
                completed = store.update(snapshot.scope, run_id, status="completed", check_cancellation=True,
                                         result="" if private_result else text)
                # Independent review text can contain private source evidence and
                # criticism. Return it only to the in-process coordinator; the
                # run record and its public API keep it ephemeral.
                return completed.model_copy(update={"result": text}) if private_result else completed
            except (ValueError, jsonschema.ValidationError) as validation_error:
                from backend.services.structured_output_diagnostics import repair_diagnostic, reading_error
                diagnostic = repair_diagnostic(reading_error(validation_error, text, request.output_schema)
                    if request.operation == "knowledge.process-source.phase" and partial_repair is None else validation_error)
                if attempt + 1 >= request.max_model_calls:
                    raise
                if partial_repair is not None:
                    # Retry the same immutable patch within the original call
                    # allowance and deadline; never regenerate valid notes.
                    messages = [*messages, AIMessage(content=text), HumanMessage(content=
                        "Correct only the permitted patches using the supplied original passages. "
                        "Return the same patch contract, not a rewritten reading action.\n" +
                        json.dumps({"validation_error": diagnostic}, ensure_ascii=False))]
                    continue
                partial_repair = await _build_output_repair(request, output_repair, text, validation_error, require_active)
                if partial_repair is not None:
                    response_schema = partial_repair.output_schema
                    repair_request = request.model_copy(update={"input": partial_repair.input, "output_schema": partial_repair.output_schema})
                    async with asyncio.timeout(max(0.0, deadline - time.monotonic())):
                        application, _ = await _operation_application(repair_request, snapshot, ai, runtime)
                    messages = [HumanMessage(content=operation_input(repair_request))]
                    continue
                repair = snapshot.behavior_resources.get("system/repair.md", resource("system/repair.md"))
                messages = [*messages, AIMessage(content=text), HumanMessage(content=repair + "\n" + json.dumps({"validation_error": diagnostic}, ensure_ascii=False))]
                planning_fallback = (request.operation in {"team.plan", "team.replan"}
                    and selection.get("provider") == "openrouter" and not snapshot.profile.get("reasoning_effort"))
                if request.tool_mode == "read" or planning_fallback:
                    repair_request = request.model_copy(update={"tool_mode": "none"})
                    async with asyncio.timeout(max(0.0, deadline - time.monotonic())):
                        application, _ = await _operation_application(repair_request, snapshot, ai, runtime, validation_retry=True)
        raise RuntimeError("agent_invalid_result")
    except BaseException as error:
        cancel(cancel_token)
        status = "cancelled" if isinstance(error, (AgentTurnCancelled, asyncio.CancelledError)) else "failed"
        error_text = "agent_internal_operation_failed" if private_result else type(error).__name__ + ": " + str(error)[:512]
        store.update(snapshot.scope, run_id, status=status, error=error_text)
        raise
    finally:
        try:
            if row.parent_run_id:
                store.aggregate(snapshot.scope, row.parent_run_id)
        finally:
            _tokens.pop(run_id, None)
            release(cancel_token)
            _call_limit.reset(call_limit_token)
            _operation_timeout.reset(timeout_token)
            _operation_tool_mode.reset(tool_mode_token)
            _snapshot.reset(snapshot_token)
            frozen_resources.reset(resource_token)
            _run.reset(run_token)


def run_sync(request: AgentOperation, *, snapshot: AgentExecutionSnapshot | None = None, output_validator: Callable[[str], str] | None = None, output_repair: RepairBuilder | None = None, draft_schema: dict[str, Any] | None = None, observe_model_output: Callable[[str, bool], None] | None = None, reading_crop: ReadingCrop | None = None) -> AgentRun:
    # Sync services run in worker threads. Reject accidental event-loop blocking.
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(execute_operation(request, snapshot=snapshot, output_validator=output_validator,
                                           output_repair=output_repair, draft_schema=draft_schema,
                                           observe_model_output=observe_model_output, reading_crop=reading_crop))
    raise RuntimeError("Use execute_operation from asynchronous handlers")


def generate_result_for(operation: str, prompt: str, user_message: str = "", *, timeout: int = 120, agent_id: str = "", output_schema: dict[str, Any] | None = None, output_validator: Callable[[str], str] | None = None) -> AgentRun:
    if agent_id and prepare_snapshot(skill_id(operation)).agent_id != agent_id:
        raise ValueError("Models are managed by the principal agent")
    try:
        envelope = json.loads(prompt)
    except (TypeError, ValueError):
        envelope = None
    structured = isinstance(envelope, dict) and isinstance(envelope.get("task"), str) and isinstance(envelope.get("data"), dict)
    result = run_sync(AgentOperation(skill_id=skill_id(operation), operation=operation, origin=operation_origin(),
                                   input="" if structured else prompt,
                                   data={**envelope, "request_context": user_message} if structured else {"request_context": user_message},
                                   timeout_seconds=timeout, output_schema=output_schema), output_validator=output_validator)
    return result


def generate_for(operation: str, prompt: str, user_message: str = "", *, timeout: int = 120, agent_id: str = "", output_schema: dict[str, Any] | None = None, output_validator: Callable[[str], str] | None = None) -> tuple[str, str]:
    result = generate_result_for(operation, prompt, user_message, timeout=timeout, agent_id=agent_id, output_schema=output_schema, output_validator=output_validator)
    return result.result, result.model


def cancel_run(run_id: str) -> AgentRun:
    """Authorize against the durable owner before signaling the live model."""
    row = store.cancel(current_scope(), run_id)
    if row.operation == "reader.analysis":
        from backend.domains.reader.service import cancel_analysis
        cancel_analysis(Path(current_scope().vault_path), run_id)
    from backend.services.agent_cancellation import cancel
    for active_id, token in list(_tokens.items()):
        try:
            active = store.read(current_scope(), active_id)
        except LookupError:
            continue
        ancestor = active.parent_run_id
        seen: set[str] = set()
        while ancestor and ancestor != run_id and ancestor not in seen:
            seen.add(ancestor)
            ancestor = store.read(current_scope(), ancestor).parent_run_id
        if active_id == run_id or ancestor == run_id:
            store.cancel(current_scope(), active_id)
            cancel(token)
    return row


async def resume_run(run_id: str) -> AgentRun:
    """Retry only a tool-free operation; retain the frozen procedure and lineage."""
    scope = current_scope()
    await revalidate_scope_async(scope)
    request_data, snapshot_data, episode = store.resume_activity_data(scope, run_id)
    from backend.services import agent_team_store as team_artifacts
    if team_artifacts.list_artifacts(scope, "help", run_id) or team_artifacts.list_artifacts(scope, "plan", run_id):
        from backend.services.agent_team_resume import resume_team
        return await resume_team(run_id, request_data, AgentExecutionSnapshot.model_validate(snapshot_data))
    if request_data.get("mode") == "job":
        try:
            operation = request_data.get("operation")
            if operation == "reader.analysis":
                from backend.domains.reader.service import resume_analysis
                await asyncio.to_thread(resume_analysis, Path(scope.vault_path), run_id)
            elif operation == "notebook.analysis":
                from backend.services import durable_job_queue
                from backend.domains.notebooks.analysis import launch_analysis
                durable_job_queue.requeue(run_id)
                launch_analysis(Path(scope.vault_path), run_id)
            elif operation == "podcast":
                from backend.services.audio_summarizer import resume_podcast
                resumed_snapshot = AgentExecutionSnapshot.model_validate(snapshot_data).model_copy(update={"parent_run_id": run_id})
                resume_podcast(resumed_snapshot, episode=episode)
            else:
                raise ValueError("use_job_resume")
        except BaseException as error:
            store.update(scope, run_id, status="failed", error=str(error))
            raise
        return store.read(scope, run_id)
    request = AgentOperation.model_validate({key: value for key, value in request_data.items()
        if key not in {"max_calls", "checkpoint_key", "reading_result_cache_key"}})
    snapshot = AgentExecutionSnapshot.model_validate(snapshot_data)
    if snapshot.scope != scope:
        raise PermissionError("agent_execution_scope_changed")
    if request.resume_requires_parent:
        store.update(scope, run_id, status="failed", error="resume_parent_job")
        raise ValueError("resume_parent_job")
    request.parent_run_id = run_id
    try:
        result = await execute_operation(request, snapshot=snapshot)
    except BaseException:
        store.update(scope, run_id, status="failed", error="agent_resume_failed")
        raise
    store.update(scope, run_id, status="resumed")
    return result


def create_job_run(snapshot: AgentExecutionSnapshot, job_id: str, operation: str, *, max_calls: int | None = None) -> AgentExecutionSnapshot:
    """Create the parent activity for a durable, deterministic feature job."""
    store.create(AgentRun(run_id=job_id, agent_id=snapshot.agent_id,
        skill_id=",".join(snapshot.skill_ids), operation=operation, origin=snapshot.origin,
        status="queued", created_at=time.time(), updated_at=time.time(),
        execution_revision=snapshot.revision), snapshot.scope,
        {"mode": "job", "operation": operation, "job_id": job_id, "max_calls": max_calls}, snapshot.model_dump())
    report_run(job_id)
    return snapshot.model_copy(update={"parent_run_id": job_id})
