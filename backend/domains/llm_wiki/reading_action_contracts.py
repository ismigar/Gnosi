"""Typed action payloads; source identity, coverage and citations are checked locally."""

from copy import deepcopy
from typing import Any


def _object(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}


TEXT = {"type": "string", "minLength": 1}
OFFSET = {"type": "integer", "minimum": 0}
CITATION = _object({"segment_id": TEXT, "quote": TEXT}, ["segment_id", "quote"])
NOTE = {
    "type": "object", "required": ["title", "body_md", "source_segment_id", "citations"],
    "properties": {"title": TEXT, "body_md": TEXT, "source_segment_id": TEXT,
                   "citations": {"type": "array", "minItems": 1, "items": CITATION}},
}
PLAN: dict[str, Any] = {
    "type": "object", "required": ["notes", "coverage"],
    "anyOf": [{"required": ["memory"]}, {"required": ["memory_updates"]}],
    "properties": {
        "memory": {**TEXT, "description": "Updated global reading memory: retain the book's argument, qualifications, contradictions and links to earlier chunk ids, incorporating this plan."},
        "memory_updates": {
            "type": "array", "minItems": 1, "maxItems": 16,
            "description": "Prefer targeted changes to the supplied global memory. old must match exactly once; empty old appends new. Unchanged memory is retained locally. Include new arguments, qualifications and cross-chunk links.",
            "items": _object({"old": {"type": "string"}, "new": {"type": "string"}}, ["old", "new"]),
        },
        "notes": {"type": "array", "items": NOTE},
        "coverage": {"type": "array", "items": _object({"segment_id": TEXT, "reason": TEXT}, ["segment_id", "reason"])},
        "warnings": {"type": "array", "items": {"type": "string"}},
        "reviewed": {"type": "boolean"},
    },
}
BATCH_PLAN = deepcopy(PLAN)
BATCH_PLAN.pop("anyOf")
BATCH_PLAN["additionalProperties"] = False
BATCH_PLAN["properties"].pop("memory")
BATCH_PLAN["properties"].pop("memory_updates")
BATCH = _object({
    "plans": {"type": "array", "minItems": 1, "maxItems": 4,
              "items": _object({"chunk_id": TEXT, "plan": BATCH_PLAN}, ["chunk_id", "plan"])},
    "memory": PLAN["properties"]["memory"],
    "memory_updates": PLAN["properties"]["memory_updates"],
}, ["plans"])
BATCH["anyOf"] = [{"required": ["memory"]}, {"required": ["memory_updates"]}]
ARGUMENT_SCHEMAS = {
    "index": _object({"offset": OFFSET, "limit": {"type": "integer", "minimum": 1, "maximum": 100}}, []),
    "read": _object({"chunk_id": TEXT}, ["chunk_id"]),
    "search": _object({"query": {**TEXT, "pattern": r"\S"}, "offset": OFFSET}, ["query"]),
    "remember": _object({"text": TEXT}, ["text"]),
    "save_plan": _object({"chunk_id": TEXT, "plan": PLAN}, ["chunk_id", "plan"]),
    "save_batch": BATCH,
    "recall": _object({"chunk_id": TEXT}, ["chunk_id"]),
    "finish": _object({"summary": {"type": "string"}}, ["summary"]),
}
ACTION_SCHEMA = _object({
    "action": {"type": "string", "enum": list(ARGUMENT_SCHEMAS)},
    "arguments": {"anyOf": list(ARGUMENT_SCHEMAS.values())},
}, ["action", "arguments"])


def configured_field(spec: dict[str, object]) -> dict[str, object]:
    """Rebuild a field from a saved reviewer catalog without treating wire codes as labels."""
    if "allowed_labels" in spec or spec.get("value_schema") or "choices" not in spec:
        return spec
    choices = spec["choices"]
    if not isinstance(choices, dict) or not choices or any(
        not isinstance(value, str) or not value.strip() for pair in choices.items() for value in pair
    ) or len(set(choices.values())) != len(choices):
        raise ValueError("Invalid classification choice catalog")
    return {**spec, "allowed_labels": list(choices.values())}


def dimension_schema(dimensions: list[dict[str, object]]) -> dict[str, Any]:
    """Expose every configured AI field and its existing labels to the provider."""
    properties: dict[str, Any] = {}
    for spec in dimensions:
        labels = configured_field(spec).get("allowed_labels")
        item_schema = ({"type": "string", "enum": labels} if isinstance(labels, list) and labels
                       else spec.get("value_schema"))
        if not item_schema:
            continue
        value: dict[str, Any] = {"type": "array", "items": item_schema}
        if not spec.get("multiple"):
            value["maxItems"] = 1
        properties[str(spec["field_id"])] = value
    return _object(properties, list(properties))


def action_schemas(
    dimensions: list[dict[str, object]],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Keep static actions compatible while making configured classification explicit."""
    arguments = deepcopy(ARGUMENT_SCHEMAS)
    if dimensions:
        plans = [arguments["save_plan"]["properties"]["plan"],
                 arguments["save_batch"]["properties"]["plans"]["items"]["properties"]["plan"]]
        for plan in plans:
            note = plan["properties"]["notes"]["items"]
            note["properties"]["dimensions"] = dimension_schema(dimensions)
            note["required"].append("dimensions")
            if any(spec.get("role") == "idea_type" for spec in dimensions):
                note["properties"]["classification_reason"] = TEXT
                note["required"].append("classification_reason")
    action = deepcopy(ACTION_SCHEMA)
    action["properties"]["arguments"]["anyOf"] = list(arguments.values())
    return action, arguments


def validate_note_dimensions(
    answer: dict[str, object], dimensions: list[dict[str, object]],
) -> None:
    """Reject omitted or invented classification before any note can be persisted."""
    if not dimensions or "requests" in answer:
        return
    import jsonschema
    notes = answer.get("notes")
    schema = dimension_schema(dimensions)
    for index, note in enumerate(notes if isinstance(notes, list) else []):
        if not isinstance(note, dict):
            continue  # The reading contract reports malformed notes.
        try:
            jsonschema.validate(note.get("dimensions"), schema, format_checker=jsonschema.FormatChecker())
            if any(spec.get("role") == "idea_type" for spec in dimensions):
                explanation = note.get("classification_reason")
                if not isinstance(explanation, str) or not explanation.strip():
                    raise ValueError(f"notes[{index}].classification_reason: explain the classification or abstention")
        except jsonschema.ValidationError as error:
            raise ValueError(
                f"notes[{index}].dimensions: {error.message}. Return every configured field "
                "using its declared type and allowed labels; use [] when evidence is insufficient."
            ) from error
