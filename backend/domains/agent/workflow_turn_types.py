"""Typed request state for the Brain workflow nodes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from backend.domains.agent.policy import AgentState


@dataclass(frozen=True)
class ContextRoute:
    """Required context read selected deterministically for one turn."""

    required_tool: str = ""
    reader: bool = False
    reader_message: str = ""
    inventory_arguments: dict[str, Any] | None = None
    has_notebook: bool = False
    has_vault: bool = False


@dataclass
class BrainTurn:
    """Mutable request-scoped preparation for one Brain model invocation."""

    state: AgentState
    messages: Any
    latest_user: str
    request_mode: str
    authorized_names: set[str]
    context_route: ContextRoute
    turn_plan: dict[str, Any]
    tools: list[Any]
    bound_tool_names: set[str]
    selected_llm: Any
    system_prompt: str = ""


@dataclass(frozen=True)
class BrainProgress:
    """Observed tool/model progress and planner budget state."""

    latest_context_tool: str
    personal_resources_requested: bool
    personal_resources_result: str
    personal_resources_message: Any
    inventory_message: Any
    reader_job_message: Any
    repeated_tool_name: str
    tool_budget_reached: bool
    read_budget_reached: bool
    model_budget_reached: bool
    soft_deadline_reached: bool
    remaining_steps: int
