"""One governed tool call and a verified local reply, without model selection."""
import json
from typing import Any
from uuid import uuid4

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.graph import END, START, StateGraph

from backend.domains.agent.format_commands import FormatCommand, LANGUAGES
from backend.domains.agent.policy import AgentState, GovernedToolNode, _tool_policy_wrapper, _turn_is_cancelled
from backend.domains.agent.workflow_setup import _runtime_tools_and_metadata
from backend.services.agent_tool_identity import runtime_tool_name

_TOOL = "replace_in_page"
_REPLIES = {
    "ambiguous": ("No puc identificar una llista única. Per numerar-les totes, escriu «Numera les llistes».",
                  "No puedo identificar una lista única. Para numerarlas todas, escribe «Numera las listas».",
                  "I can’t identify a unique list. To number them all, say “Number the lists”.",
                  "Je ne peux pas identifier une liste unique. Pour toutes les numéroter, écrivez « Numérote les listes »."),
    "scope": ("Adjunta una sola pàgina per aplicar-hi el format.", "Adjunta una sola página para aplicar el formato.",
              "Attach exactly one page to format.", "Joignez une seule page à mettre en forme."),
    "access": ("Aquest perfil no pot editar la pàgina.", "Este perfil no puede editar la página.",
               "This profile cannot edit the page.", "Ce profil ne peut pas modifier la page."),
    "empty": ("No hi he trobat elements per formatar.", "No he encontrado elementos para formatear.",
              "I found no matching elements to format.", "Aucun élément à mettre en forme."),
    "conflict": ("La pàgina ha canviat. No l’he sobreescrita.", "La página ha cambiado. No la he sobrescrito.",
                 "The page changed. I did not overwrite it.", "La page a changé. Je ne l’ai pas écrasée."),
    "unsafe": ("El canvi podria alterar altres blocs. He deixat la pàgina intacta.",
               "El cambio podría alterar otros bloques. He dejado la página intacta.",
               "The change could affect other blocks. I left the page intact.",
               "La modification pourrait affecter d’autres blocs. La page reste intacte."),
    "verification": ("No he pogut verificar el format desat. Revisa la pàgina abans de repetir-ho.",
                     "No he podido verificar el formato guardado. Revisa la página antes de repetirlo.",
                     "I couldn’t verify the saved format. Check the page before retrying.",
                     "Je n’ai pas pu vérifier le format enregistré. Vérifiez la page avant de réessayer."),
    "updated": ("He aplicat el format i he comprovat la pàgina desada.",
                "He aplicado el formato y he comprobado la página guardada.",
                "I applied the formatting and checked the saved page.",
                "J’ai appliqué la mise en forme et vérifié la page enregistrée."),
    "unchanged": ("He comprovat que la pàgina ja té aquest format.", "He comprobado que la página ya tiene ese formato.",
                  "I verified that the page already has that formatting.", "J’ai vérifié que la page a déjà ce format."),
}


def _outcome(message: Any, command: FormatCommand) -> str:
    if not isinstance(message, ToolMessage) or message.name != _TOOL or message.status == "error":
        return "verification"
    try:
        data = json.loads(str(message.content))
    except ValueError:
        return "verification"
    if not isinstance(data, dict):
        return "verification"
    if data.get("error") in ("scope", "empty", "unsafe", "conflict", "ambiguous"):
        return str(data["error"])
    if (data.get("verified") is True and data.get("id") == command.page_id
            and data.get("operation") == command.operation and data.get("status") in ("updated", "unchanged")):
        return str(data["status"])
    return "verification"


def _reply(command: FormatCommand, outcome: str, called: bool) -> dict[str, Any]:
    ok = outcome in ("updated", "unchanged")
    verification = {
        "status": "passed" if ok else "limited",
        "tool_names": [_TOOL] if called else [], "tool_count": int(called),
        "evidence_count": int(ok), "checks": {"saved_page_matches": ok},
        "limitations": [] if ok else ["format_" + outcome],
    }
    text = _REPLIES[outcome][LANGUAGES.index(command.language)]
    return {"messages": [AIMessage(content=text, additional_kwargs={"gnosi_verification": verification})]}


def format_selection(command: FormatCommand, refs: list[dict[str, Any]], candidates: list[Any],
                     policies: list[dict[str, Any]], skills: list[str]) -> dict[str, Any]:
    from backend.domains.agent.workflow import _context_ref_metadata

    enabled = bool(command.page_id and len(candidates) == len(policies) == 1
                   and policies[0]["id"] == "core.gnosi.replace-in-page"
                   and policies[0]["confirmation"] == "explicit_request"
                   and policies[0]["minimum_role"] in ("editor", "admin", "owner"))
    return {
        "mode": "page_format", "provider": "local", "model": "Markdown",
        "missing_scope": not command.page_id, "reused_procedure": command.reused,
        "operation": command.operation, "step_target": command.page_id, "language": command.language,
        "context_refs": _context_ref_metadata(refs), "supports_tools": enabled,
        "tools": [{k: v for k, v in policies[0].items() if not k.startswith("_")}] if enabled else [],
        "active_skill_ids": skills,
        "tool_count": int(enabled), "turn_grant_tool_names": [_TOOL] if enabled else [],
    }


def format_workflow(command: FormatCommand, refs: list[dict[str, Any]], profile: dict[str, Any],
                    runtime: Any) -> tuple[Any, dict[str, Any]]:

    tools, metadata, _ = _runtime_tools_and_metadata(runtime)
    candidates = [tool for tool in tools if runtime_tool_name(tool) == _TOOL]
    policies = [item for item in metadata if item["name"] == _TOOL]
    selection = format_selection(command, refs, candidates, policies, list(getattr(runtime, "active_skill_ids", ())))
    enabled = selection["supports_tools"]

    def start(state: AgentState) -> dict[str, Any]:
        if not command.page_id:
            return _reply(command, "scope", False)
        if not enabled or _turn_is_cancelled(state):
            return _reply(command, "access", False)
        call = {"name": _TOOL, "id": "call_" + uuid4().hex,
                "args": {"page_id_or_title": command.page_id, "format_operation": command.operation}}
        return {"messages": [AIMessage(content="", tool_calls=[call])]}

    def finish(state: AgentState) -> dict[str, Any]:
        return _reply(command, _outcome(state["messages"][-1], command), True)

    return governed_reply(profile, runtime, selection, candidates, policies, start, finish)


def governed_reply(profile: dict[str, Any], runtime: Any, selection: dict[str, Any], candidates: list[Any],
                   policies: list[dict[str, Any]], start: Any, finish: Any) -> tuple[Any, dict[str, Any]]:
    from backend.services.agent_execution import snapshot_from_runtime
    from backend.services.agent_execution_scope import _scope
    graph = StateGraph(AgentState)
    enabled = selection["supports_tools"]
    def record(node: Any) -> Any:
        def run(state: AgentState) -> dict[str, Any]:
            output: dict[str, Any] = node(state)
            try:
                from backend.domains.agent.restart import save_verified
                save_verified(output)
            except Exception:
                # Recovery storage is optional and cannot invalidate a verified result.
                pass
            return output
        return run

    graph.add_node("brain", record(start))
    graph.add_edge(START, "brain")
    if enabled:
        graph.add_node("brain_tools", GovernedToolNode(candidates, wrap_tool_call=_tool_policy_wrapper({policies[0]["name"]: policies[0]})))
        graph.add_node("verify_local", record(finish))
        # Pure rendering of an already governed tool result, also usable on checkpoint failure.
        setattr(graph, "_render_local_result", finish)
        graph.add_conditional_edges("brain", lambda state: "brain_tools" if state["messages"][-1].tool_calls else END)
        graph.add_edge("brain_tools", "verify_local")
        graph.add_edge("verify_local", END)
    else:
        graph.add_edge("brain", END)
    scope = _scope.get()
    if scope is not None:
        setattr(graph, "_execution_snapshot", snapshot_from_runtime(scope, profile, runtime))
    return graph, selection
