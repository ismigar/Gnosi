"""Orchestration for the public NDJSON agent event stream."""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any, AsyncIterator, Dict

from backend.agent.action_confirmations import bind_confirmation_context
from backend.agent.semantic_interpreter import clarification_message
from backend.domains.agent.routes.chat_stream_errors import (
    finalize_agent_stream,
    stream_error_events,
)
from backend.domains.agent.routes.chat_stream_state import AgentStreamState
from backend.domains.agent.routes.chat_stream_updates import iter_workflow_events
from backend.domains.agent.routes.contracts import ChatRequest
from backend.domains.agent.routes.shared import _prepare_index_title_replacements
from backend.services.agent_cancellation import is_cancelled
from backend.services.agent_reliability import current, preflight, preflight_reply
from backend.services.workspace_service import WorkspaceContext


def _turn_plan_event(state: AgentStreamState) -> str:
    return (
        json.dumps(
            {
                "type": "turn_plan",
                "trace_id": state.trace_id,
                "plan": {
                    key: state.turn_plan.get(key)
                    for key in (
                        "schema_version",
                        "planner_version",
                        "plan_id",
                        "mode",
                        "domains",
                        "route",
                        "execution",
                        "output_strategy",
                        "required_tool",
                        "allowed_tool_count",
                        "budgets",
                        "deadline",
                        "interpretation",
                        "capability_broker",
                        "memory",
                        "optimization",
                    )
                },
                "privacy": state.turn_plan.get("privacy") or {},
                "job": state.turn_plan.get("job") or {},
            }
        )
        + "\n"
    )


def _selection_events(
    state: AgentStreamState,
    *,
    chat_req: ChatRequest,
    untrusted_context_flags: list[str],
) -> list[str]:
    selection = state.llm_selection
    if not selection:
        return []
    selected = {
        "type": "llm_selected",
        "trace_id": state.trace_id,
        "mode": selection.get("mode") or chat_req.llm_mode,
        "provider": selection.get("provider"),
        "model": selection.get("model"),
        "strategy": selection.get("model_strategy"),
        "fallbacks": list(selection.get("fallbacks") or []),
        "provider_health": list(selection.get("provider_health") or [])[:16],
        "connector_health": list(selection.get("connector_health") or [])[:32],
    }
    runtime = {
        "type": "agent_runtime",
        "trace_id": state.trace_id,
        "assigned_skill_ids": list(selection.get("assigned_skill_ids") or []),
        "active_skill_ids": list(selection.get("active_skill_ids") or []),
        "missing_skill_ids": list(selection.get("missing_skill_ids") or []),
        "unavailable_tool_ids": list(selection.get("unavailable_tool_ids") or []),
        "capacity_omitted_tool_ids": list(selection.get("capacity_omitted_tool_ids") or []),
        "catalog_revision": selection.get("catalog_revision") or "",
        "supports_tools": bool(selection.get("supports_tools", False)),
        "tool_count": int(selection.get("tool_count", 0) or 0),
        "healthy_tools": sum(
            1
            for item in (selection.get("tools") or [])
            if (item.get("health") or {}).get("status") == "healthy"
        ),
        "untrusted_context_flags": min(len(untrusted_context_flags), 8),
    }
    return [json.dumps(selected) + "\n", json.dumps(runtime) + "\n"]


async def _opening_events(
    state: AgentStreamState,
    *,
    chat_req: ChatRequest,
    untrusted_context_flags: list[str],
) -> tuple[list[str], bool]:
    events = [_turn_plan_event(state)]
    initial_phase = state.phase_event("routing")
    if initial_phase:
        events.append(initial_phase)
    warning = preflight_reply(state)
    if warning:
        state.mark_response()
        state.answer_count += 1
        events.append(json.dumps({"type": "message", "trace_id": state.trace_id, "role": "ai",
                                  "content": warning, "node": "preflight", "verification": state.quality_verification}) + "\n")
        return events, True
    interpretation = state.turn_plan.get("interpretation") or {}
    coordinated = state.llm_selection.get("mode") == "team"
    should_clarify = not coordinated and bool(
        interpretation.get("clarification_required")
        or (
            interpretation.get("abstain")
            and state.turn_plan.get("mode") in {"lookup", "inventory", "analysis", "action"}
        )
    )
    if should_clarify:
        state.mark_response()
        state.answer_count += 1
        content = clarification_message(
            interpretation,
            state.turn_plan.get("language", "ca"),
        )
        events.extend(
            [
                json.dumps(
                    {
                        "type": "clarification",
                        "trace_id": state.trace_id,
                        "reason": (interpretation.get("ambiguities") or ["ambiguous_request"])[0],
                    },
                    ensure_ascii=False,
                )
                + "\n",
                json.dumps(
                    {
                        "type": "message",
                        "trace_id": state.trace_id,
                        "role": "ai",
                        "content": content,
                        "node": "semantic_interpreter",
                        "timings": {"response_ms": state.response_ms},
                    },
                    ensure_ascii=False,
                )
                + "\n",
            ]
        )
        return events, True

    deterministic_confirmation = None if coordinated else await asyncio.to_thread(
        _prepare_index_title_replacements,
        chat_req.message,
    )
    if deterministic_confirmation:
        state.mark_response()
        state.answer_count += 1
        events.append(json.dumps(deterministic_confirmation, ensure_ascii=False) + "\n")
        return events, True

    events.extend(
        _selection_events(
            state,
            chat_req=chat_req,
            untrusted_context_flags=untrusted_context_flags,
        )
    )
    return events, False


async def stream_agent_events(
    *,
    request_started_at: float,
    workflow_ready_at: float,
    llm_selection: Dict[str, Any],
    turn_plan: Dict[str, Any],
    trace_id: str,
    vault_scope: str,
    workspace_context: WorkspaceContext,
    agent_id: str,
    session_id: str,
    turn_timeout_seconds: int,
    chat_req: ChatRequest,
    untrusted_context_flags: list[str],
    turn_lock: asyncio.Lock,
    db_path: Path,
    workflow: Any,
    inputs: Dict[str, Any],
    config: Dict[str, Any],
    cancel_token: str,
    turn_claimed: bool,
    chat_principal: str,
    preferred_language: str = "",
    setup_breakdown_ms: dict[str, int] | None = None,
    assistant_profile: dict[str, str] | None = None,
) -> AsyncIterator[str]:
    state = AgentStreamState(
        request_text=chat_req.message,
        request_started_at=request_started_at,
        workflow_ready_at=workflow_ready_at,
        setup_breakdown_ms=setup_breakdown_ms,
        llm_selection=llm_selection,
        turn_plan=turn_plan,
        trace_id=trace_id,
    )
    state.diagnostics = preflight(state, chat_req, workspace_context.role, agent_id)
    confirmation_token = bind_confirmation_context(
        vault_scope=vault_scope,
        workspace_id=workspace_context.workspace_id,
        user_id=workspace_context.user_id,
        role=workspace_context.role,
        agent_id=agent_id,
        profile_id=chat_req.profile_id or agent_id,
        session_id=session_id,
        **{f"conversation_profile_{key}": value for key, value in (assistant_profile or {}).items()},
    )
    token = current.set(state.diagnostics)
    try:
        terminal = is_cancelled(cancel_token)
        if not terminal:
            from backend.services.agent_steps import begin
            await asyncio.to_thread(begin, state, chat_req, vault_scope, workspace_context, agent_id, session_id, cancel_token)
            opening_events, terminal = await _opening_events(
                state,
                chat_req=chat_req,
                untrusted_context_flags=untrusted_context_flags,
            )
            for event in opening_events:
                yield event
        if not terminal and not is_cancelled(cancel_token):
            try:
                async for event in iter_workflow_events(
                    state=state,
                    turn_timeout_seconds=turn_timeout_seconds,
                    untrusted_context_flags=untrusted_context_flags,
                    turn_lock=turn_lock,
                    db_path=db_path,
                    workflow=workflow,
                    inputs=inputs,
                    config=config,
                ):
                    yield event
            except Exception as failure:
                from backend.domains.agent.automatic_recovery import finish_interrupted
                recovered = await finish_interrupted(state, workflow, failure, cancel_token, untrusted_context_flags)
                if recovered is None:
                    raise
                for event in recovered:
                    yield event
            state.usage_recorded = True  # Recorded at the shared model boundary.
        metrics = await asyncio.to_thread(state.metrics_payload)
        if "recovered" in state.diagnostics.flags and state.quality_verification.get("status") in {"checked", "passed"}:
            metrics["recovered"] = True
        yield json.dumps(metrics) + "\n"
        state.metrics_emitted = True
        yield (
            json.dumps(
                {
                    "type": "done",
                    "trace_id": trace_id,
                    "has_response": state.answer_count > 0,
                    "message_count": state.answer_count,
                }
            )
            + "\n"
        )
        elapsed_seconds = time.perf_counter() - request_started_at
        if state.answer_count > 0 and elapsed_seconds >= 15.0:
            try:
                from backend.platform.notification_i18n import notification_text
                from backend.platform.notifications import notify

                await asyncio.to_thread(
                    notify,
                    notification_text("agent.finished.title", language=preferred_language),
                    str(chat_req.message or "").strip()[:160],
                    level="SUCCESS",
                    category="agent",
                    deliver_os=True,
                    only_when_unfocused=True,
                    action_target={
                        "view": "agent",
                        "session_id": session_id,
                        "agent_id": agent_id,
                    },
                    dedup_key=f"agent-done:{trace_id}",
                )
            except Exception:  # noqa: BLE001 - notification failure never breaks streaming
                pass
    except Exception as error:
        async for event in stream_error_events(
            error,
            preferred_language=preferred_language,
            state=state,
            vault_scope=vault_scope,
            workspace_context=workspace_context,
            agent_id=agent_id,
            session_id=session_id,
            turn_timeout_seconds=turn_timeout_seconds,
            chat_req=chat_req,
        ):
            yield event
    finally:
        current.reset(token)
        await finalize_agent_stream(
            state=state,
            confirmation_token=confirmation_token,
            vault_scope=vault_scope,
            workspace_context=workspace_context,
            agent_id=agent_id,
            session_id=session_id,
            chat_req=chat_req,
            cancel_token=cancel_token,
            turn_claimed=turn_claimed,
            chat_principal=chat_principal,
        )
