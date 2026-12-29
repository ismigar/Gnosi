"""Request-scoped agent state, cancellation and governed tool policy."""

from __future__ import annotations

import asyncio
import logging
import operator
import time
from contextvars import ContextVar
from threading import Event
from typing import Annotated, Any, NotRequired, Sequence, TypedDict

from langchain_core.messages import BaseMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.runnables.config import ensure_config
from langgraph.graph.message import add_messages
from langgraph.managed import RemainingSteps
from langgraph.prebuilt import ToolNode
from openai import LengthFinishReasonError

from backend.agent.action_confirmations import (
    current_confirmation_scope,
    request_governed_tool_confirmation,
)
from backend.security.secret_redaction import redact_secrets
from backend.services.agent_cancellation import invoke_cancellable, is_cancelled
from backend.services.agent_chat_timing import chat_wait
from backend.services.agent_capability_health import (
    record_capability_failure,
    record_capability_success,
)
from backend.services.agent_observability import span as observability_span
from backend.services.capability_audit import record_capability_event
from backend.services.tool_runtime import execute_contract, validate_arguments

log = logging.getLogger(__name__)
_tool_batch_cancelled: ContextVar[Event | None] = ContextVar("tool_batch_cancelled", default=None)


class TimedToolNode(ToolNode):
    def invoke(self, input: Any, config: RunnableConfig | None = None, **kwargs: Any) -> Any:
        with chat_wait("tools"):
            return super().invoke(input, config, **kwargs)

    async def ainvoke(self, input: Any, config: RunnableConfig | None = None, **kwargs: Any) -> Any:
        with chat_wait("tools"):
            return await super().ainvoke(input, config, **kwargs)


class GovernedToolNode(TimedToolNode):
    async def ainvoke(self, input: Any, config: RunnableConfig | None = None, **kwargs: Any) -> Any:
        """Run synchronous permission checks and tools off the event loop, in call order."""
        worker_config = ensure_config(config)
        worker_config["max_concurrency"] = 1
        cancelled = Event()
        token = _tool_batch_cancelled.set(cancelled)
        try:
            return await asyncio.to_thread(self.invoke, input, worker_config, **kwargs)
        finally:
            cancelled.set()
            _tool_batch_cancelled.reset(token)


class _AgentFields(TypedDict):
    user_request: str
    supplied_operation: NotRequired[str]
    notebook_overview: NotRequired[bool]
    title_edit: dict[str, Any]
    next: str
    turn_authorized_tool_names: Sequence[str]
    active_skill_ids: Sequence[str]
    current_user_role: str
    turn_plan: dict[str, Any]
    remaining_steps: RemainingSteps
    cancel_token: str
    trace_id: str
    turn_started_at: float
    team_help_allowed: bool


class AgentState(_AgentFields):
    messages: Annotated[Sequence[BaseMessage], operator.add]


class TeamState(_AgentFields, total=False):
    messages: Annotated[Sequence[BaseMessage], add_messages]
    pending_team_messages: Sequence[BaseMessage]
    chat_request_started_at: float


def _turn_is_cancelled(state: Any) -> bool:
    """Read the request cancellation signal without capturing it in a graph."""
    batch = _tool_batch_cancelled.get()
    if batch is not None and batch.is_set():
        return True
    token = (
        state.get("cancel_token", "")
        if isinstance(state, dict)
        else getattr(state, "cancel_token", "")
    )
    return bool(is_cancelled(str(token or "")))


def _invoke_agent_model(model: Any, prompt: Any, state: Any) -> Any:
    """Invoke a model with request cancellation when the graph has a token."""
    from backend.services.agent_execution import before_model_call, after_model_call
    from backend.services.agent_execution_trace import record
    from backend.services.agent_execution import _snapshot
    snapshot = _snapshot.get()
    if snapshot is not None and snapshot.behavior_resources:
        from backend.services.agent_context_budget import messages_budget
        from backend.domains.agent.runtime_tools import _model_context_window
        messages = prompt.to_messages() if hasattr(prompt, "to_messages") else prompt
        if isinstance(messages, list):
            provider = str(getattr(model, "gnosi_provider", "") or snapshot.profile.get("provider") or "")
            model_name = str(getattr(model, "model_name", "") or snapshot.profile.get("model") or "")
            budget = messages_budget(messages, model_name, _model_context_window(provider, model_name), getattr(model, "kwargs", {}).get("tools"))
            record("context.budget", budget)
            if not budget["fits"]:
                raise RuntimeError("agent_model_context_exceeded")
    from backend.services.agent_reliability import model_attempt
    model_attempt(model, prompt, snapshot)
    before_model_call()
    record("model.request", {"messages": prompt, "model": getattr(model, "model_name", ""), "binding": getattr(model, "kwargs", {})})
    token = state.get("cancel_token", "") if isinstance(state, dict) else ""
    trace_id = state.get("trace_id", "") if isinstance(state, dict) else ""
    with observability_span(
        "agent.model",
        trace_id=str(trace_id or ""),
        attributes={"model": getattr(model, "model_name", "") or getattr(model, "model", "")},
    ):
        try:
            with chat_wait("model"):
                response = invoke_cancellable(model, prompt, str(token or ""))
        except BaseException as error:
            details: dict[str, Any] = {"type": type(error).__name__, "message": str(error)}
            if isinstance(error, LengthFinishReasonError):
                details["partial_response"] = {"accepted": False, "completion": error.completion}
            record("model.error", details)
            raise
        record("model.response", response)
        after_model_call(response)
        return response


def _turn_authorized_tool_names(state: Any) -> set[str]:
    """Read current-turn tool grants from graph state.

    This state field is overwritten on every invocation. It must never be
    sourced from a workflow-construction closure because workflows are cached
    across turns.
    """
    if isinstance(state, dict):
        values = state.get("turn_authorized_tool_names") or []
    else:
        values = getattr(state, "turn_authorized_tool_names", []) or []
    return {str(value) for value in values if value}


def _normalize_tool_policies(tool_policies: Any) -> dict[str, dict[str, Any]]:
    """Normalize legacy name lists and descriptor-backed policy mappings."""
    if isinstance(tool_policies, dict):
        return {str(name): dict(policy or {}) for name, policy in tool_policies.items() if name}
    return {
        str(name): {
            "minimum_role": "editor",
            "confirmation": "explicit_request",
        }
        for name in tool_policies
        if name
    }


def _policy_message(tool_call: dict[str, Any], tool_name: str, content: str) -> ToolMessage:
    """Build the stable governed-tool response envelope."""
    return ToolMessage(
        content=content,
        name=tool_name,
        tool_call_id=str(tool_call.get("id") or ""),
        status="error",
    )


def _record_policy_audit(
    policy: dict[str, Any],
    tool_call: dict[str, Any],
    tool_name: str,
    status: str,
    *,
    result_kind: str = "none",
    error_code: str = "",
    duration_ms: int = 0,
) -> None:
    """Record policy metadata without making tool execution depend on audit I/O."""
    try:
        try:
            audit_scope = current_confirmation_scope()
        except RuntimeError:
            # A button operation has an authenticated execution scope but no
            # chat confirmation session. Derive audit identity only: this does
            # not establish confirmation context or grant any write tool.
            import hashlib
            from pathlib import Path
            from backend.services.agent_execution import _run, _snapshot, _operation_tool_mode
            snapshot = _snapshot.get()
            if snapshot is None or not _run.get() or _operation_tool_mode.get() != "read":
                raise
            scope = snapshot.scope
            audit_scope = {"vault_scope": hashlib.sha256(str(Path(scope.vault_path).resolve()).encode()).hexdigest()[:20],
                           "workspace_id": scope.workspace_id, "user_id": scope.user_id, "role": scope.role,
                           "agent_id": snapshot.agent_id, "session_id": _run.get()}
        record_capability_event(
            audit_scope,
            tool_id=str(policy.get("id") or tool_name),
            tool_name=tool_name,
            effects=list(policy.get("effects") or []),
            status=status,
            argument_keys=list((tool_call.get("args") or {}).keys()),
            result_kind=result_kind,
            error_code=error_code,
            duration_ms=duration_ms,
        )
    except Exception:
        log.exception("Failed to write capability audit metadata.")


def _cancelled_tool_message(tool_call: dict[str, Any], tool_name: str) -> ToolMessage:
    return _policy_message(tool_call, tool_name, "Tool execution cancelled because the client disconnected.")


def _authorization_denial(
    policy: dict[str, Any],
    tool_call: dict[str, Any],
    tool_name: str,
) -> ToolMessage:
    """Deny a governed tool that the current turn did not authorize."""
    _record_policy_audit(
        policy,
        tool_call,
        tool_name,
        "denied",
        error_code="explicit_authorization_required",
    )
    return _policy_message(
        tool_call,
        tool_name,
        f"Tool execution denied: the current user turn did not explicitly authorize `{tool_name}`.",
    )


def _execute_policy_tool(
    request: Any,
    execute: Any,
    policy: dict[str, Any],
    state: dict[str, Any],
    tool_call: dict[str, Any],
    tool_name: str,
    *,
    mode: str,
) -> Any:
    """Execute one validated tool and update health plus audit metadata."""
    started = time.monotonic()
    from backend.services.agent_execution_trace import record
    from backend.domains.agent.turn_guards import before_step, after_step
    before_step(tool_name, tool_call.get("args"))
    record("tool.request", {"name": tool_name, "call": tool_call, "definition": policy.get("_descriptor")})
    try:
        from backend.services.agent_execution import before_tool_call
        descriptor = policy.get("_descriptor")
        before_tool_call(
            tool_name,
            tool_id=str(getattr(descriptor, "id", "") or ""),
            dynamic_context=bool(getattr(descriptor, "metadata", {}).get("dynamic_context")),
        )
        def execute_if_active(ready_request: Any) -> Any:
            # The caller may cancel while the worker waits for the live skill files.
            if _turn_is_cancelled(state):
                return _cancelled_tool_message(tool_call, tool_name)
            return execute(ready_request)

        with observability_span(
            "agent.tool",
            trace_id=str(state.get("trace_id") or ""),
            attributes={"tool": tool_name, "mode": mode},
        ):
            result = execute_contract(
                request,
                execute_if_active,
                descriptor=policy.get("_descriptor"),
                timeout_seconds=policy.get("timeout_seconds", 120),
            )
    except Exception as error:
        record("tool.error", {"name": tool_name, "type": type(error).__name__, "message": str(error)})
        duration_ms = int((time.monotonic() - started) * 1000)
        record_capability_failure(
            policy.get("_descriptor"),
            request,
            error_code=type(error).__name__,
            duration_ms=duration_ms,
        )
        if mode == "normal":
            _record_policy_audit(
                policy,
                tool_call,
                tool_name,
                "failed",
                error_code=type(error).__name__,
                duration_ms=duration_ms,
            )
        raise

    duration_ms = int((time.monotonic() - started) * 1000)
    after_step(tool_name, tool_call.get("args"), result)
    record("tool.response", {"name": tool_name, "result": result})
    failed = getattr(result, "status", "success") == "error"
    if failed:
        record_capability_failure(
            policy.get("_descriptor"),
            request,
            error_code="tool_result_error",
            duration_ms=duration_ms,
        )
    else:
        record_capability_success(
            policy.get("_descriptor"),
            request,
            duration_ms=duration_ms,
        )
    _record_policy_audit(
        policy,
        tool_call,
        tool_name,
        "failed" if failed else "completed",
        result_kind=type(result).__name__,
        duration_ms=duration_ms,
    )
    return result


def _prepare_policy_confirmation(
    request: Any,
    policy: dict[str, Any],
    state: dict[str, Any],
    tool_call: dict[str, Any],
    tool_name: str,
) -> ToolMessage:
    """Prepare the durable confirmation payload for an always-governed tool."""
    try:
        content = request_governed_tool_confirmation(
            descriptor=policy.get("_descriptor"),
            tool_name=tool_name,
            tool_arguments=dict(tool_call.get("args") or {}),
            active_skill_ids=(state.get("active_skill_ids") or ()),
        )
    except Exception as error:
        _record_policy_audit(
            policy,
            tool_call,
            tool_name,
            "failed",
            error_code=type(error).__name__,
        )
        return _policy_message(
            tool_call,
            tool_name,
            f"Tool confirmation preparation failed: {redact_secrets(error, max_chars=1_000)}",
        )
    _record_policy_audit(
        policy,
        tool_call,
        tool_name,
        "approval_required",
        result_kind="confirmation",
    )
    return ToolMessage(
        content=content,
        name=tool_name,
        tool_call_id=str(tool_call.get("id") or ""),
        status="success",
    )


def _has_confirmation_scope() -> bool:
    try:
        current_confirmation_scope()
    except RuntimeError:
        return False
    return True


def _always_confirmation_result(
    request: Any,
    execute: Any,
    policy: dict[str, Any],
    state: dict[str, Any],
    tool_call: dict[str, Any],
    tool_name: str,
) -> Any:
    """Execute an authorized preparation tool or return its confirmation."""
    if not policy.get("prepares_confirmation"):
        return _prepare_policy_confirmation(request, policy, state, tool_call, tool_name)
    authorized = tool_name in _turn_authorized_tool_names(request.state)
    if not authorized and not _has_confirmation_scope():
        return _authorization_denial(policy, tool_call, tool_name)
    return _execute_policy_tool(
        request,
        execute,
        policy,
        state,
        tool_call,
        tool_name,
        mode="authorized" if authorized else "proposal",
    )


def _tool_policy_wrapper(tool_policies: Any) -> Any:
    """Build a just-in-time execution gate for tool role and turn grants."""
    policies = _normalize_tool_policies(tool_policies)

    def enforce_policy(request: Any, execute: Any) -> Any:
        tool_call: dict[str, Any] = request.tool_call
        tool_name = str(tool_call.get("name") or "")
        from backend.services.agent_reliability import current, UnverifiedWrite
        trace = current.get()
        if trace is not None:
            if trace.stopped:
                raise UnverifiedWrite("agent_save_unverified")
            trace.stage = "tools"
            trace.tools.add(tool_name)
        policy = policies.get(tool_name, {})
        state = request.state if isinstance(request.state, dict) else {}
        arguments = dict(tool_call.get("args") or {})
        try:
            validate_arguments(arguments, policy.get("_descriptor"))
        except ValueError as error:
            _record_policy_audit(
                policy,
                tool_call,
                tool_name,
                "failed",
                result_kind="validation_error",
                error_code="invalid_arguments",
            )
            return _policy_message(tool_call, tool_name, f"Tool execution rejected: {error}")
        if _turn_is_cancelled(state):
            return _cancelled_tool_message(tool_call, tool_name)
        current_role = str(state.get("current_user_role") or "viewer").lower()
        required_role = str(policy.get("minimum_role") or "viewer").lower()
        role_weights = {"viewer": 0, "editor": 1, "admin": 2, "owner": 3}
        if role_weights.get(current_role, -1) < role_weights.get(required_role, 0):
            _record_policy_audit(
                policy,
                tool_call,
                tool_name,
                "denied",
                error_code="insufficient_role",
            )
            return _policy_message(
                tool_call,
                tool_name,
                f"Tool execution denied: `{tool_name}` requires role `{required_role}`.",
            )
        confirmation = str(policy.get("confirmation") or "none")
        if confirmation == "always":
            return _always_confirmation_result(
                request, execute, policy, state, tool_call, tool_name
            )
        if confirmation not in {"", "never", "none"} and (
            tool_name not in _turn_authorized_tool_names(request.state)
        ):
            if (
                confirmation == "explicit_request"
                and policy.get("_descriptor") is not None
                and _has_confirmation_scope()
            ):
                return _prepare_policy_confirmation(
                    request, policy, state, tool_call, tool_name
                )
            return _authorization_denial(policy, tool_call, tool_name)
        return _execute_policy_tool(
            request,
            execute,
            policy,
            state,
            tool_call,
            tool_name,
            mode="normal",
        )

    return enforce_policy
