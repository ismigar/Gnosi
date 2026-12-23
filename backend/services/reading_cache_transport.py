"""Keep variable reading schemas after the reusable native Responses prefix."""
from __future__ import annotations

import json
from typing import Any


def _without_repeated_contract(item: Any, output: dict[str, Any], *, explicit_cache: bool = True) -> Any:
    """Keep one identical schema on the wire and every other envelope value."""
    if not isinstance(item, dict) or item.get("role") != "user":
        return item
    content = item.get("content")
    if isinstance(content, str):
        raw_text = content
        as_blocks = False
    elif isinstance(content, list) and all(
        isinstance(block, dict) and block.get("type") == "input_text"
        and set(block) <= {"type", "text", "prompt_cache_breakpoint"} for block in content
    ):
        raw_text = "".join(block["text"] for block in content)
        as_blocks = True
    else:
        return item
    try:
        envelope = json.loads(raw_text)
    except (ValueError, KeyError, TypeError):
        return item
    if (not isinstance(envelope, dict) or envelope.get("operation") != "knowledge.process-source.phase"
            or envelope.get("output_schema") != output.get("schema")):
        return item
    reduced = {key: value for key, value in envelope.items() if key != "output_schema"}
    reduced_json = json.dumps(reduced, ensure_ascii=False)
    if not as_blocks or not explicit_cache:
        return {**item, "content": reduced_json}
    from backend.services.reading_performance import _shared_input
    blocks = _shared_input(reduced_json)
    return {**item, "content": [{**block, "type": "input_text"} for block in blocks]} if blocks else item


# Keep variable schemas, note windows, layout hints and evidence rounds after the book context.
REVIEW_PREFIX = ("reading_engine", "phase", "resource", "language", "global_map", "all_notes_map", "properties",
                 "source_document", "available_originals")
_STANDARD_PREFIX_MODELS = frozenset({"gpt-5.6-luna", "gpt-6.2-sol"})
_SINGLE_TURN_PREFIX_PHASES = frozenset({
    "verify", "interpret", "consolidate", "source-repair", "source-assessment",
    "source-disposition", "source-audit", "source-audit-batch",
})


def format_after_prefix(parameters: dict[str, Any]) -> dict[str, Any]:
    """Move, never relax, the exact strict schema using a native format update."""
    text = parameters.get("text")
    output = text.get("format") if isinstance(text, dict) else None
    items = parameters.get("input")
    model = str(parameters.get("model") or "")
    tier = parameters.get("service_tier")
    flex_sol = model == "gpt-6.1-sol" and tier == "flex"
    standard_pair = any(model == name or model.startswith(name + "-") for name in _STANDARD_PREFIX_MODELS) and tier in (None, "default")
    if (not isinstance(text, dict)
            or not (flex_sol or standard_pair)
            or not isinstance(output, dict) or output.get("type") != "json_schema"
            or output.get("strict") is not True or not isinstance(items, list)):
        return parameters
    boundary = 0
    for item in items:
        if not isinstance(item, dict) or item.get("role") not in {"system", "developer"}:
            break
        boundary += 1
    if not boundary:
        return parameters
    # In a single-turn review the varying strict schema can be applied just
    # before generation, after the stable book context and user evidence.
    if standard_pair and len(items) == boundary + 1 and (review := _review_context(items[-1], output)):
        user, key = review
        return {**parameters, "prompt_cache_key": parameters.get("prompt_cache_key", key),
                "text": {**text, "format": {"type": "text"}},
                "input": [*items[:boundary], user, {"type": "configuration_update", "text": {"format": output}}]}
    return {**parameters, "text": {**text, "format": {"type": "text"}},
            "input": [*items[:boundary], {"type": "configuration_update", "text": {"format": output}},
                      *[_without_repeated_contract(item, output, explicit_cache=flex_sol) for item in items[boundary:]]]}


class _Responses:
    def __init__(self, resource: Any) -> None:
        self.resource = resource

    def __getattr__(self, name: str) -> Any:
        attribute = getattr(self.resource, name)
        if name in {"with_raw_response", "with_streaming_response"}:
            return _Responses(attribute)
        if name not in {"create", "parse", "stream"} or not callable(attribute):
            return attribute

        def call(*args: Any, **kwargs: Any) -> Any:
            return attribute(*args, **format_after_prefix(kwargs))
        return call


class _Client:
    def __init__(self, client: Any) -> None:
        self.client = client
        self.responses = _Responses(client.responses)

    def __getattr__(self, name: str) -> Any:
        attribute = getattr(self.client, name)
        return _Client(attribute) if name in {"with_raw_response", "with_streaming_response"} else attribute


def preserve_format_prefix(model: Any) -> Any:
    """Copy only this reading model; never mutate shared SDK clients or settings."""
    base = getattr(model, "bound", model)
    if not callable(getattr(base, "model_copy", None)):
        return model
    updates = {name: _Client(client) for name in ("root_client", "root_async_client")
               if (client := getattr(base, name, None)) is not None and not isinstance(client, _Client)}
    if not updates:
        return model
    copied = base.model_copy(update=updates)
    return copied if model is base else model.model_copy(update={"bound": copied})


def _review_context(item: Any, output: dict[str, Any]) -> tuple[dict[str, Any], str] | None:
    """Keep the original user role, images, operation and all source evidence."""
    import hashlib

    if not isinstance(item, dict) or item.get("role") != "user":
        return None
    content = item.get("content")
    raw = content
    if isinstance(content, list) and content and isinstance(content[0], dict) and content[0].get("type") == "input_text":
        raw = content[0].get("text")
    if not isinstance(raw, str):
        return None
    try:
        envelope = json.loads(raw)
        if not isinstance(envelope, dict) or envelope.get("operation") != "knowledge.process-source.phase":
            return None
        payload = json.loads(envelope["input"])
    except (ValueError, KeyError, TypeError):
        return None
    if not isinstance(payload, dict):
        return None
    phase = payload.get("phase")
    if (phase is None and isinstance(payload.get("source"), list) and payload["source"]
            and isinstance(payload.get("notes"), list) and payload["notes"]
            and isinstance(payload.get("check_units"), list) and payload["check_units"]
            and isinstance(output.get("schema"), dict) and envelope.get("output_schema") == output["schema"]):
        # The strict target enum changes on every panel. Put it after the evidence.
        # Only the exact source controls routing. Never reuse a previous verdict.
        keys = ("source", "notes", "inventory", "original", "original_unchanged", "instruction")
    else:
        if phase not in _SINGLE_TURN_PREFIX_PHASES:
            return None
        if phase == "verify" and not payload.get("global_map"):
            return None
        if phase != "verify" and not (payload.get("resource") or payload.get("global_map")):
            return None
        keys = (*REVIEW_PREFIX, "instruction")
    shared = {key: payload[key] for key in keys if key in payload}
    if envelope.get("output_schema") == output.get("schema"):
        envelope.pop("output_schema", None)
    inner = json.dumps({**shared, **payload}, ensure_ascii=False, separators=(",", ":"))
    envelope["input"] = inner
    wire = json.dumps({"operation": envelope["operation"], "input": inner, **envelope},
                      ensure_ascii=False, separators=(",", ":"))
    if isinstance(content, list):
        wire_content: Any = [{**content[0], "text": wire}, *content[1:]]
    else:
        wire_content = wire
    routing = shared["source"] if phase is None else [shared.get(k) for k in keys[:6]]
    key = hashlib.sha256(json.dumps(routing, ensure_ascii=False).encode()).hexdigest()
    return {**item, "content": wire_content}, key
