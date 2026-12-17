"""Workflow update translation for the public agent event stream."""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any, AsyncIterator, Dict

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from backend.agent.action_confirmations import confirmation_event
from backend.domains.agent.routine_checks import action_result, checked_content, monitor
from backend.agent.model_router import usage_from_message
from backend.platform.notifications import notify_agent_approval_async
from backend.domains.agent.routes.chat_stream_state import AgentStreamState
from backend.domains.agent.routes.checkpoints import _acquire_turn_lock, _public_gauntlet_metadata
from backend.domains.agent.routes.shared import _message_text, _tool_stream_event
from backend.services.agent_cancellation import is_cancelled
from backend.services.agent_chat_timing import track_chat


def _deadline_event(
    state: AgentStreamState,
    *,
    turn_timeout_seconds: int,
) -> list[str]:
    elapsed_seconds = time.monotonic() - state.request_started_at
    soft_seconds = int((state.turn_plan.get("deadline") or {}).get("soft_seconds") or 0)
    if not soft_seconds or elapsed_seconds < soft_seconds or state.deadline_warned:
        return []
    state.deadline_warned = True
    return [
        json.dumps(
            {
                "type": "deadline",
                "trace_id": state.trace_id,
                "stage": "synthesis_reserve",
                "elapsed_ms": int(elapsed_seconds * 1000),
                "remaining_ms": max(
                    0,
                    int((turn_timeout_seconds - elapsed_seconds) * 1000),
                ),
            }
        )
        + "\n"
    ]


def _update_phase(
    state: AgentStreamState,
    *,
    node_name: str,
    started: float,
    ended: float,
    update_usages: list[Any],
) -> str:
    elapsed = max(0.0, (ended - started) * 1000)
    waits = state.chat_timing.waits(started, ended) if state.chat_timing else {"model": 0.0, "tools": 0.0}
    if node_name in {"brain_tools", "coder_tools"}:
        waits["tools"] = max(0.0, elapsed - waits["model"])
    elif not any(waits.values()) and any(update_usages):
        # Retain timing for external graph nodes that report provider usage
        # without passing through Gnosi's instrumented model boundary.
        waits["model"] = elapsed
    for phase, duration in waits.items():
        state.phase_ms[phase] += duration
    state.phase_ms["routing"] += max(0.0, elapsed - sum(waits.values()))
    if waits["model"]:
        return "model"
    return "tools" if waits["tools"] else "routing"


def _assistant_metadata(
    message: Any,
    *,
    state: AgentStreamState,
    untrusted_context_flags: list[str],
) -> tuple[Dict[str, Any], Dict[str, Any]]:
    metadata = getattr(message, "additional_kwargs", {})
    if not isinstance(metadata, dict):
        metadata = {}
    timings = state.metrics_payload() if state.team_usage is not None else {"response_ms": state.response_ms}
    if state.chat_timing is None or state.chat_timing.direct_reply_ms is None:
        metadata["gnosi_timings"] = timings
    if untrusted_context_flags:
        evidence_security = dict(metadata.get("gnosi_evidence_security") or {})
        categories = list(evidence_security.get("categories") or [])
        categories.append(
            {
                "category": "attachment_instruction_override",
                "count": min(len(untrusted_context_flags), 8),
            }
        )
        severity = evidence_security.get("severity")
        evidence_security.update(
            {
                "schema_version": 1,
                "status": "tainted",
                "severity": severity if severity in {"high", "medium"} else "medium",
                "categories": categories[:8],
                "authorization_changed": False,
            }
        )
        metadata["gnosi_evidence_security"] = evidence_security
    try:
        message.additional_kwargs = metadata
    except Exception:  # noqa: BLE001
        pass
    persisted = dict(getattr(message, "additional_kwargs", {}) or {})
    if isinstance(persisted.get("gnosi_plan"), dict):
        state.quality_plan.update(persisted["gnosi_plan"])
    if isinstance(persisted.get("gnosi_verification"), dict):
        state.quality_verification = dict(persisted["gnosi_verification"])
    monitor(state, _message_text(message.content), persisted)
    return persisted, timings


def _assistant_event(
    message: Any,
    content: str,
    *,
    node_name: str,
    state: AgentStreamState,
    untrusted_context_flags: list[str],
) -> str:
    metadata, timings = _assistant_metadata(
        message,
        state=state,
        untrusted_context_flags=untrusted_context_flags,
    )
    return (
        json.dumps(
            {
                "type": "message",
                "trace_id": state.trace_id,
                "role": "ai",
                "content": checked_content(state, content),
                "node": node_name,
                "plan": metadata.get("gnosi_plan"),
                "privacy": metadata.get("gnosi_privacy"),
                "verification": metadata.get("gnosi_verification"),
                "citations": metadata.get("gnosi_citations"),
                "memory_provenance": metadata.get("memory_provenance"),
                "freshness": metadata.get("gnosi_freshness"),
                "job": metadata.get("gnosi_job"),
                "explanation": metadata.get("gnosi_explanation"),
                "quality": metadata.get("gnosi_quality"),
                "gauntlet": _public_gauntlet_metadata(metadata.get("gnosi_gauntlet")),
                "conflicts": metadata.get("gnosi_conflicts"),
                "evidence_security": metadata.get("gnosi_evidence_security"),
                "provider_fallback": metadata.get("gnosi_provider_fallback"),
                "timings": timings,
            }
        )
        + "\n"
    )


def _message_events(
    message: Any,
    turn_usage: Any,
    *,
    node_name: str,
    state: AgentStreamState,
    tool_metadata_by_name: Dict[str, Dict[str, Any]],
    untrusted_context_flags: list[str],
) -> list[str]:  # noqa: C901 - mirrors three provider message variants
    if state.diagnostics.stopped:
        from backend.services.agent_reliability import UnverifiedWrite
        raise UnverifiedWrite("agent_save_unverified")
    events: list[str] = []
    team_usage = getattr(message, "additional_kwargs", {}).get("gnosi_team_usage")
    if node_name == "team" and isinstance(team_usage, dict):
        state.apply_team_usage(team_usage)
    if turn_usage:
        state.total_in_tok += int(turn_usage[0])
        state.total_out_tok += int(turn_usage[1])
        state.model_calls += 1

    tool_calls = getattr(message, "tool_calls", None) or []
    if tool_calls:
        for tool_call in tool_calls:
            state.tool_calls_count += 1
            tool_name = str(tool_call.get("name") or "").strip()
            if tool_name:
                state.active_tool_names.add(tool_name)
                state.used_tool_names.add(tool_name)
            events.append(
                _tool_stream_event(
                    "tool_start",
                    tool_name,
                    node_name,
                    tool_metadata_by_name.get(tool_name),
                    trace_id=state.trace_id,
                )
            )
        return events

    content = _message_text(getattr(message, "content", ""))
    native_confirmation = getattr(message, 'additional_kwargs', {}).get('gnosi_action_confirmation')
    if node_name == 'team' and message.type == 'ai' and isinstance(native_confirmation, dict):
        pending = confirmation_event(json.dumps(native_confirmation, ensure_ascii=False))
        if pending:
            state.mark_response()
            state.answer_count += 1
            gauntlet = _public_gauntlet_metadata(getattr(message, 'additional_kwargs', {}).get('gnosi_gauntlet'))
            if gauntlet is not None:
                pending['gauntlet'] = gauntlet
            return [json.dumps(pending, ensure_ascii=False) + '\n']
    if message.type == "tool":
        state.active_tool_names.discard(str(message.name or "").strip())
        if getattr(message, "status", "") == "error":
            state.diagnostics.flags.add("tool")
        pending_confirmation = confirmation_event(content)
        metadata = dict(tool_metadata_by_name.get(message.name) or {})
        state.remember_result(message, bool(pending_confirmation))
        if not pending_confirmation and action_result(message, metadata):
            state.action_observed = True
        metadata["awaiting_confirmation"] = bool(pending_confirmation)
        events.append(
            _tool_stream_event(
                "tool_end",
                message.name,
                node_name,
                metadata,
                trace_id=state.trace_id,
            )
        )
        if pending_confirmation:
            state.answer_count += 1
            events.append(json.dumps(pending_confirmation, ensure_ascii=False) + "\n")
            notify_agent_approval_async(state.trace_id, message.name, pending_confirmation)
    elif message.type == "ai" and content:
        state.mark_response()
        state.answer_count += 1
        events.append(
            _assistant_event(
                message,
                content,
                node_name=node_name,
                state=state,
                untrusted_context_flags=untrusted_context_flags,
            )
        )
    return events


def _node_events(
    node_name: str,
    state_update: Dict[str, Any],
    *,
    state: AgentStreamState,
    previous_update_at: float,
    turn_timeout_seconds: int,
    tool_metadata_by_name: Dict[str, Dict[str, Any]],
    untrusted_context_flags: list[str],
) -> tuple[list[str], float]:
    events = _deadline_event(state, turn_timeout_seconds=turn_timeout_seconds)
    update_at = time.monotonic()
    update_messages = state_update.get("messages", [])
    update_usages = [usage_from_message(message) for message in update_messages]
    phase = _update_phase(
        state,
        node_name=node_name,
        started=previous_update_at,
        ended=update_at,
        update_usages=update_usages,
    )
    if "retry" in state.diagnostics.flags and not state.answer_count:
        phase = "recovering"
    phase_event = state.phase_event(phase)
    if phase_event:
        events.append(phase_event)
    events.append(
        json.dumps(
            {
                "type": "progress",
                "trace_id": state.trace_id,
                "node": node_name,
                "phase": phase,
                "elapsed_ms": max(
                    0,
                    int((update_at - state.request_started_at) * 1000),
                ),
                "model_calls": state.model_calls,
                "tool_calls": state.tool_calls_count,
            }
        )
        + "\n"
    )
    for message, turn_usage in zip(update_messages, update_usages):
        events.extend(
            _message_events(
                message,
                turn_usage,
                node_name=node_name,
                state=state,
                tool_metadata_by_name=tool_metadata_by_name,
                untrusted_context_flags=untrusted_context_flags,
            )
        )
    return events, update_at


async def iter_workflow_events(
    *,
    state: AgentStreamState,
    turn_timeout_seconds: int,
    untrusted_context_flags: list[str],
    turn_lock: asyncio.Lock,
    db_path: Path,
    workflow: Any,
    inputs: Dict[str, Any],
    config: Dict[str, Any],
) -> AsyncIterator[str]:
    tool_metadata_by_name = {
        item.get("name"): item
        for item in (state.llm_selection or {}).get("tools", [])
        if item.get("name")
    }
    async with _acquire_turn_lock(turn_lock):
        if is_cancelled(inputs.get("cancel_token", "")):
            return
        async with (
            asyncio.timeout(turn_timeout_seconds) as execution_deadline,
            AsyncSqliteSaver.from_conn_string(str(db_path)) as saver,
        ):
            agent_app = workflow.compile(checkpointer=saver)
            previous_update_at = time.monotonic()
            with track_chat(state.trace_id, state.request_started_at, state.workflow_ready_at, previous_update_at,
                            state.setup_breakdown_ms) as timing:
                state.chat_timing = timing
                from backend.services.agent_execution import stream_workflow
                if state.llm_selection.get("mode") == "team":
                    inputs = {**inputs, "chat_request_started_at": state.request_started_at}
                async for event in stream_workflow(
                    agent_app, inputs, origin="chat", selection=state.llm_selection, snapshot=getattr(workflow, "_execution_snapshot", None),
                    config=config,
                    stream_mode="updates",
                ):
                    for node_name, state_update in event.items():
                        if node_name == "team_reply":
                            # All model work, actions and required reviews have finished.
                            # Optional accounting must not time out an accepted answer.
                            execution_deadline.reschedule(None)
                            state.team_reply_streamed = True
                            node_name = "team"
                            if state_update["messages"]:
                                timings = state_update["messages"][0].additional_kwargs.get("gnosi_timings", {})
                                state.response_ms = timings.get("response_ms")
                        elif node_name == "team" and state.team_reply_streamed:
                            # The approved messages have already reached the client. The
                            # final graph update retains them in history with their usage.
                            for message in state_update["messages"]:
                                state.apply_team_usage(message.additional_kwargs["gnosi_team_usage"])
                            continue
                        events, previous_update_at = _node_events(
                            node_name,
                            state_update,
                            state=state,
                            previous_update_at=previous_update_at,
                            turn_timeout_seconds=turn_timeout_seconds,
                            tool_metadata_by_name=tool_metadata_by_name,
                            untrusted_context_flags=untrusted_context_flags,
                        )
                        for public_event in events:
                            yield public_event
