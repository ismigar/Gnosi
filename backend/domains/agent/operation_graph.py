"""Structured operations with optional governed read tools."""
from __future__ import annotations

from backend.agent.tools import bind_model_tools
from backend.agent.provider_resilience import ProviderFallbackModel

from typing import Any

from langchain_core.messages import SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph

from backend.domains.agent.policy import AgentState, _invoke_agent_model
from backend.domains.agent.team_help import HELP_TOOL, TeamHelp, requested_help, can_request_help


def is_read_tool(descriptor: Any) -> bool:
    effects = {str(getattr(effect, "value", effect)) for effect in descriptor.effects}
    return bool(effects) and effects.issubset({"read", "external_read", "personal_data"})


def _output_instruction(active_model: Any, provider: str, instructions: str) -> str:
    from backend.agent.json_tool_model import JsonToolModel

    # OpenAI JSON mode requires an explicit instruction even with a schema.
    transport = active_model.model if isinstance(active_model, JsonToolModel) else active_model
    output = getattr(transport, "kwargs", {}).get("response_format")
    if (provider == "openai" and isinstance(output, dict)
            and output.get("type") == "json_object" and "json" not in instructions.lower()):
        return instructions + "\nReturn a valid JSON object."
    return instructions


def _bind_models(model: Any, provider: str, tools: list[Any], team_help: TeamHelp | None,
                 output_schema: dict[str, Any] | None) -> tuple[Any, Any]:
    def bind(client: Any, route: str, include_help: bool) -> Any:
        if isinstance(client, ProviderFallbackModel):
            return client.map_candidates(lambda p, _name, item: bind(item, p, include_help))
        # Responses requires strict schemas for accompanying function tools.
        strict = route in {"openrouter", "openai"} and output_schema is not None
        help_tool = {**HELP_TOOL, "function": {**HELP_TOOL["function"], "strict": True}} if strict else HELP_TOOL
        selected = [*tools, help_tool] if include_help else tools
        return bind_model_tools(client, selected, **({"strict": True} if strict else {})) if selected else client

    read_model = bind(model, provider, False)
    selected_model = bind(model, provider, True) if team_help else read_model
    return read_model, selected_model


def _operation_route(state: AgentState, team_help: TeamHelp | None, tools: list[Any],
                     policies: dict[str, Any]) -> str:
    if team_help and requested_help(state):
        return "team_help"
    calls = getattr(state["messages"][-1], "tool_calls", None) or []
    if calls:
        if not tools or any(call.get("name") not in policies for call in calls):
            raise PermissionError("agent_operation_tool_unassigned")
        return "operation_tools"
    return END


def operation_workflow(model: Any, instructions: str, context_window: int, *, team_help: TeamHelp | None = None,
                       output_schema: dict[str, Any] | None = None, provider: str = "",
                       runtime: Any = None, max_output_tokens: int | None = None,
                       default_reasoning_effort: str | None = None,
                       reading_performance: bool = False) -> StateGraph[Any, None, Any, Any]:
    from backend.services.agent_tool_identity import runtime_tool_name
    from backend.domains.agent.policy import GovernedToolNode, _tool_policy_wrapper
    pairs = [(descriptor, tool) for descriptor, tool in zip(runtime.tool_descriptors, runtime.tools, strict=True)
             if is_read_tool(descriptor)] if runtime is not None else []
    tools = [tool for _, tool in pairs]
    names = [runtime_tool_name(tool) for tool in tools]
    if any(not name for name in names) or len(set(names)) != len(names):
        raise ValueError("agent_operation_tool_identity_invalid")
    policies = {runtime_tool_name(tool): {
        "id": descriptor.id, "minimum_role": descriptor.minimum_role,
        "confirmation": str(getattr(descriptor.confirmation, "value", descriptor.confirmation)),
        "effects": [str(getattr(effect, "value", effect)) for effect in descriptor.effects],
        "timeout_seconds": descriptor.metadata.get("timeout_seconds", 120), "_descriptor": descriptor,
    } for descriptor, tool in pairs}

    read_model, selected_model = _bind_models(model, provider, tools, team_help, output_schema)

    def execute(state: AgentState) -> dict[str, Any]:
        messages = [SystemMessage(content=instructions), *state["messages"]]
        active_model = selected_model if can_request_help(state) else read_model
        from backend.domains.agent.structured_output import constrain_output, constrain_default_reasoning
        from backend.agent.json_tool_model import JsonToolModel
        # Native tool selection must remain a function-call turn. JSON-only
        # answer formatting makes some providers describe a call as text
        # instead of executing it. The final operation contract is validated
        # and repaired by execute_operation; the JSON fallback has its own
        # outer transport contract.
        def prepare_transport(client: Any, route: str) -> Any:
            if isinstance(client, JsonToolModel) and isinstance(client.model, ProviderFallbackModel):
                # Apply the JSON tool protocol once to the whole tool turn.
                inner = client.model.map_candidates(
                    lambda p, _name, item: prepare_transport(JsonToolModel(item, client.schemas), p).model
                )
                return JsonToolModel(inner, client.schemas)
            if isinstance(client, ProviderFallbackModel):
                return client.map_candidates(lambda p, _name, item: prepare_transport(item, p))
            if not tools or isinstance(client, JsonToolModel):
                client = constrain_output(client, route, output_schema)
                messages[0] = SystemMessage(content=_output_instruction(client, route, str(messages[0].content)))
            if max_output_tokens is not None:
                client = client.bind(max_tokens=max_output_tokens)
            return constrain_default_reasoning(client, route, default_reasoning_effort)

        active_model = prepare_transport(active_model, provider)
        from backend.services.reading_performance import prepare
        active_model, messages = prepare(active_model, messages, enabled=reading_performance)
        from backend.services.agent_context_budget import OperationContextExceeded, messages_budget
        from backend.services.agent_execution_trace import record
        budget = messages_budget(messages, str(getattr(model, "model_name", "") or getattr(model, "model", "")), context_window)
        record("context.budget", budget)
        if not budget["fits"]:
            raise OperationContextExceeded()
        return {"messages": [_invoke_agent_model(active_model, messages, state)]}

    graph: StateGraph[Any, None, Any, Any] = StateGraph(AgentState)
    graph.add_node("agent_operation", execute)
    graph.add_edge(START, "agent_operation")
    if tools:
        tool_node = GovernedToolNode(tools, wrap_tool_call=_tool_policy_wrapper(policies), handle_tool_errors=False)
        async def execute_tools(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
            result = await tool_node.ainvoke(state, config)
            if any(getattr(message, "status", "") == "error" for message in result["messages"]):
                raise RuntimeError("agent_operation_tool_failed")
            return dict(result)
        graph.add_node("operation_tools", execute_tools)
        graph.add_edge("operation_tools", "agent_operation")
    if team_help:
        graph.add_node("team_help", team_help.execute)
        graph.add_edge("team_help", END)

    def route(state: AgentState) -> str:
        return _operation_route(state, team_help, tools, policies)

    graph.add_conditional_edges("agent_operation", route)
    return graph
