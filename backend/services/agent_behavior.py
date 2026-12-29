"""Readable, versioned behavior resources and data-only operation requests.

This module is deliberately independent of configuration, providers and storage.
Previewing a resource never initializes an agent or invokes a model.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any
from contextvars import ContextVar

READING_PREFIX = ("reading_engine", "phase", "instruction", "properties", "global_map", "all_notes_map",
                  "output_schema", "resource", "language", "dimensions", "source_document")

ROOT = Path(__file__).resolve().parents[1] / "agent" / "behavior"
frozen_resources: ContextVar[dict[str, str] | None] = ContextVar("agent_behavior_resources", default=None)


def resource(name: str) -> str:
    frozen = frozen_resources.get()
    if frozen is not None and name in frozen:
        return frozen[name]
    path = (ROOT / name).resolve()
    if not path.is_relative_to(ROOT.resolve()) or not path.is_file():
        raise ValueError(f"agent_behavior_resource_unavailable:{name}")
    return path.read_text(encoding="utf-8").removesuffix("\n")


def skill_instructions(identifier: str) -> str:
    return resource(f"skills/{identifier}/SKILL.md")


def task_input(task: str, **data: Any) -> str:
    """Serialize an operation identifier and data, without adding methodology."""
    return json.dumps({"task": task, "data": data}, ensure_ascii=False, allow_nan=False)


def operation_input(request: Any, *, provider: str = "") -> str:
    """A stable, inspectable data envelope, including legacy caller input."""
    options = request.options
    operation_text = request.input
    if request.operation == "knowledge.process-source.phase":
        # The tier/cache selector governs transport, not the reading task.
        options = {key: value for key, value in options.items()
                   if key not in {"reading_performance", "reading_review_notes", "reading_review_output", "reading_review_redistribution",
                                  "reading_result_cache", "reading_pinned", "reading_full_review", "reading_section_assessment"}}
        reading = None
        if isinstance(operation_text, str) and operation_text.startswith("{"):
            try:
                reading = json.loads(operation_text)
            except (TypeError, ValueError):
                reading = None
        if isinstance(reading, dict) and set(reading).intersection(READING_PREFIX):
            ordered = {key: reading[key] for key in READING_PREFIX if key in reading}
            operation_text = json.dumps({**ordered, **reading}, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    payload = {"operation": request.operation, "input": operation_text,
                       "data": request.data, "options": options,
                       "language": request.language, "sources": request.context_refs,
                       "output_schema": request.output_schema}
    if (request.operation == "knowledge.process-source.phase"
            and request.output_schema and "$defs" not in request.output_schema):
        # Quote-selection schemas carry passage-specific evidence in $defs.
        # Keep those contracts after the shared JSON prefix.
        payload = {"operation": request.operation, "output_schema": request.output_schema, **payload}
    if provider == "openrouter" and request.operation in {"team.plan", "team.replan", "team.view_edit"} and request.output_schema:
        from backend.domains.agent.structured_output import _has_dynamic_object
        if not _has_dynamic_object(request.output_schema):
            try:
                planning = json.loads(request.input)
            except (TypeError, ValueError):
                planning = None
            if isinstance(planning, dict):
                return json.dumps({**planning, "phase": request.operation}, ensure_ascii=False, allow_nan=False)
            payload.pop("output_schema")
    return json.dumps(payload, ensure_ascii=False, allow_nan=False)


def out_of_scope_block(profile: dict[str, Any], *, preserve_instructions: bool = False) -> str:
    text = str(profile.get("out_of_scope") or "").strip()
    if not text:
        return ""
    if not preserve_instructions:
        text = text[:4_000]
    return f"Out of scope (refuse or defer requests outside these boundaries):\n{text}"


def snapshot_instruction_text(snapshot: Any) -> str:
    profile = snapshot.profile
    return "\n\n".join([
        str(profile.get("persona") or ""), out_of_scope_block(profile, preserve_instructions=True),
        str(profile.get("context") or ""), str(profile.get("_execution_detailed_persona") or ""),
        *(str(item.get("text") or "") for item in profile.get("_execution_reviewed_memory", [])),
        *snapshot.instructions, snapshot.behavior_resources.get("system/data-boundary.md", ""),
    ])


def profile_defaults(owner: str, profile_id: str = "") -> str:
    identifier = owner.removeprefix("builtin:") if owner.startswith("builtin:") else "principal"
    if profile_id == "builtin.llm-wiki.reviewer" and owner == "builtin:llm-wiki":
        identifier = "llm-wiki-reviewer"
    if profile_id == "builtin.ai-platform.editor" and owner == "builtin:ai-platform":
        identifier = "ai-platform-editor"
    path = ROOT / "agents" / f"{identifier}.md"
    return path.read_text(encoding="utf-8").strip() if path.is_file() else ""


def revision(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def inventory() -> list[dict[str, str]]:
    return [{"path": p.relative_to(ROOT).as_posix(), "revision": revision(p.read_text(encoding="utf-8"))}
            for p in sorted(ROOT.rglob("*")) if p.is_file()]
