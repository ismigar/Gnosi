"""Complete only the response stage. No graph, provider, connector or tool execution."""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from langchain_core.messages import AIMessage, ToolMessage

from backend.domains.agent.format_commands import LANGUAGES
from backend.domains.agent.recovery import result
from backend.domains.agent.routes.chat_stream_state import AgentStreamState
from backend.domains.agent.routine_commands import Routine
from backend.services.agent_cancellation import is_cancelled
from backend.services.agent_reliability import transient_read

log = logging.getLogger(__name__)


def saved_progress(state: AgentStreamState, language: str) -> str:
    """Expose confirmed counts on a failure, never an old answer or a success claim."""
    turn = state.diagnostics.turn
    if not turn or turn.trace != state.trace_id or is_cancelled(turn.cancel) or state.llm_selection.get("recovery_excluded"):
        return ""
    try:
        lang = language if language in LANGUAGES else "en"
        return result(Routine("recover_result", lang, turn.trace), progress_only=True)[0]
    except Exception:
        log.warning("Could not recover local progress for %s", state.trace_id)
        return ""


async def finish_interrupted(state: AgentStreamState, workflow: Any, failure: Exception,
                             cancel: str, flags: list[str]) -> list[str] | None:
    """A temporary checkpoint error after a tool need not invalidate its verified output."""
    from backend.domains.agent.routes.chat_stream_updates import _assistant_event
    if (not transient_read(failure) or is_cancelled(cancel) or state.diagnostics.stopped or flags
            or state.active_tool_names or state.diagnostics.flags.intersection({"tool", "permission", "save", "scope"})
            or state.llm_selection.get("recovery_excluded")):
        return None
    local = state.llm_selection.get("mode") in {"routine", "page_format"}
    if state.answer_count:
        if ((local or state.team_reply_streamed) and state.answer_count == 1
                and state.quality_verification.get("status") == "passed"):
            # The accepted answer has already gone to the stream. Never emit a duplicate.
            log.warning("Checkpoint interrupted after verified answer for %s", state.trace_id)
            state.diagnostics.flags.add("recovered")
            return []
        return None
    message = state.local_result
    render = getattr(workflow, "_render_local_result", None)
    if (not local or state.model_calls or state.tool_calls_count != 1 or not callable(render)
            or not isinstance(message, ToolMessage) or message.status != "success"
            or message.name != state.turn_plan.get("required_tool") or state.llm_selection.get("operation") == "undo"):
        return None
    try:
        reply = await asyncio.to_thread(render, {"messages": [message]})
        answer = reply["messages"][-1]
        if (not isinstance(answer, AIMessage) or answer.tool_calls or not isinstance(answer.content, str)
                or not answer.content.strip() or is_cancelled(cancel)
                or answer.additional_kwargs["gnosi_verification"]["status"] != "passed"):
            return None
        event = _assistant_event(answer, answer.content, node_name="verify_local", state=state,
                                 untrusted_context_flags=flags)
    except Exception:
        log.warning("Could not verify interrupted response for %s", state.trace_id)
        return None
    state.mark_response()
    state.answer_count += 1
    state.diagnostics.flags.add("recovered")
    return [event]
