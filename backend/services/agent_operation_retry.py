"""Retry policies for governed operations with a fixed model and deadline."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from time import monotonic

from openai import APIConnectionError, APIStatusError

from backend.services.agent_execution_models import AgentOperation, ExecutionScope


def provider_attempt_limit(request: AgentOperation) -> int:
    if request.operation == "knowledge.process-source.phase" and request.tool_mode == "none":
        if request.options.get("reading_single_attempt") is True:
            return 1
        # A single-call grouped audit has no format repair. A socket failure
        # can still use one independently reserved transmission.
        return max(2, request.max_model_calls)
    return request.max_model_calls


async def retry_provider_failure(
    error: APIConnectionError | APIStatusError, request: AgentOperation, *,
    calls_left: int, deadline: float, scope: ExecutionScope, run_id: str,
    cancel_token: str, reading_socket_retried: bool, require_active: Callable[[], Awaitable[None]],
) -> bool:
    if (getattr(error, "gnosi_reading_socket_timeout", False)
            and request.operation == "knowledge.process-source.phase"
            and request.tool_mode == "none" and not reading_socket_retried
            and calls_left > 0 and monotonic() < deadline):
        # The timed-out call retains its hold. The next invocation must
        # reserve its own maximum cost before contacting the provider.
        await require_active()
        return True
    from backend.services.podcast_provider_retry import wait_for_capacity
    await wait_for_capacity(error, request, calls_left=calls_left, deadline=deadline,
                            scope=scope, run_id=run_id, cancel_token=cancel_token)
    return False
