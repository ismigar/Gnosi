"""Model-free dispatch sharing the normal assignment, role and cancellation checks."""
from typing import Any
from uuid import uuid4

from langchain_core.messages import AIMessage, ToolMessage

from backend.domains.agent.format_commands import LANGUAGES
from backend.domains.agent.format_workflow import governed_reply
from backend.domains.agent.policy import AgentState, _turn_is_cancelled
from backend.domains.agent.routine_commands import Routine
from backend.domains.agent.routine_results import answer
from backend.domains.agent.workflow_setup import _add_context_metadata, _runtime_tools_and_metadata
from backend.services.agent_tool_identity import runtime_tool_name


def _reply(cmd: Routine, text: str, called: bool, limited: bool = False) -> dict[str, Any]:
    ok = bool(text)
    if not ok:
        text = ("No he pogut verificar el resultat. Revisa la font i els permisos.",
                "No he podido verificar el resultado. Revisa la fuente y los permisos.",
                "I could not verify the result. Check the source and permissions.",
                "Je n’ai pas pu vérifier le résultat. Vérifiez la source et les autorisations.")[LANGUAGES.index(cmd.language)]
    ok = ok and not limited
    verification = {"status": "passed" if ok else "limited", "checks": {"local_result": ok},
                    "tool_names": [cmd.tool] if called else [], "tool_count": int(called),
                    "evidence_count": int(ok and called), "limitations": [] if ok else ["routine_unverified" if called else "access"]}
    return {"messages": [AIMessage(content=text, additional_kwargs={"gnosi_verification": verification})]}


def _resolve(cmd: Routine, runtime: Any) -> tuple[list[Any], list[dict[str, Any]], bool]:
    tools, metadata, _ = _runtime_tools_and_metadata(runtime)
    expected = "core.gnosi." + cmd.tool.replace("_", "-")
    if cmd.tool == "query_context_table":
        from backend.domains.agent.context_tools import build_context_tools
        context = build_context_tools([cmd.ref])
        _add_context_metadata(context, [cmd.ref], metadata, {}, set())
        tools.extend(context)
        expected = "core.gnosi.context-query-context-table"
    candidates = [t for t in tools if runtime_tool_name(t) == cmd.tool]
    policies = [p for p in metadata if p["name"] == cmd.tool]
    undo = cmd.operation == "undo"
    write = undo or cmd.operation == "tag"
    enabled = bool(cmd.tool and len(candidates) == len(policies) == 1 and policies[0]["id"] == expected
                   and (not undo or policies[0].get("prepares_confirmation") is True)
                   and policies[0]["confirmation"] == ("always" if undo else "explicit_request" if write else "none")
                   and policies[0]["minimum_role"] == ("editor" if write else "viewer"))
    return candidates, policies, enabled


def routine_workflow(cmd: Routine, refs: list[dict[str, Any]], profile: dict[str, Any],
                     runtime: Any) -> tuple[Any, dict[str, Any]]:
    from backend.domains.agent.workflow import _context_ref_metadata

    missing = cmd.tool in {"read_page", "add_tags", "query_context_table"} and not cmd.ref
    candidates, policies, enabled = ([], [], False) if missing else _resolve(cmd, runtime)
    selection = {
        "mode": "routine", "provider": "local", "model": "Gnosi",
        "missing_scope": missing, "reused_procedure": cmd.reused,
        "operation": cmd.operation, "step_target": cmd.ref.get("ref", ""), "language": cmd.language,
        "context_refs": _context_ref_metadata(refs), "supports_tools": enabled,
        "tools": [{k: v for k, v in policies[0].items() if not k.startswith("_")}] if enabled else [],
        "active_skill_ids": list(getattr(runtime, "active_skill_ids", ())),
        "tool_count": int(enabled), "turn_grant_tool_names": [cmd.tool] if enabled and cmd.operation != "undo" else [],
    }

    def start(state: AgentState) -> dict[str, Any]:
        if _turn_is_cancelled(state) or (cmd.tool and not enabled):
            return _reply(cmd, "", False)
        if cmd.operation in {"recover_result", "recovery_missing"}:
            from backend.domains.agent.recovery import result
            text, limited = result(cmd)
            return _reply(cmd, text, False, limited)
        if cmd.operation in {"remember", "forget", "clarify"}:
            from backend.domains.agent.conversation_commands import control
            return _reply(cmd, control(cmd), False, cmd.operation == "clarify")
        if not cmd.tool:
            return _reply(cmd, answer(cmd), False)
        call = {"name": cmd.tool, "id": "call_" + uuid4().hex, "args": cmd.arguments()}
        return {"messages": [AIMessage(content="", tool_calls=[call])]}

    def finish(state: AgentState) -> dict[str, Any]:
        message = state["messages"][-1]
        text = ""
        if cmd.operation == "undo":
            from backend.agent.action_confirmations import confirmation_event
            if isinstance(message, ToolMessage) and confirmation_event(str(message.content)):
                return {}
            return _reply(cmd, "", True)
        if isinstance(message, ToolMessage) and message.name == cmd.tool and message.status != "error":
            try:
                text = answer(cmd, str(message.content))
            except (TypeError, ValueError, KeyError, IndexError, AttributeError, RecursionError):
                pass
        return _reply(cmd, text, True)

    return governed_reply(profile, runtime, selection, candidates, policies, start, finish)
