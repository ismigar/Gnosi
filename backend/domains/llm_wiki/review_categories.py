"""Use field-scoped choices on the wire and exact configured labels in stored notes."""
from __future__ import annotations

from copy import deepcopy
import json
from typing import Any

import jsonschema

from backend.domains.llm_wiki.chunking import encoded
from backend.services.agent_output_repair import OutputRepair

Choices = dict[str, dict[str, str]]


def encode_categories(payload: dict[str, Any], schema: dict[str, Any]) -> Choices:
    fields = schema["$defs"]["reading_note_properties"]["properties"]
    choices: Choices = {}
    for position, spec in enumerate(payload.get("properties", [])):
        key = spec.get("field_id")
        labels = spec.get("allowed_labels")
        items = fields.get(key, {}).get("items", {})
        if not isinstance(labels, list) or not labels or items.get("enum") != labels or not all(isinstance(s, str) for s in labels):
            continue
        prefix = chr(65 + position) if payload.get("autonomous_units") and position < 26 else f"{key}_"
        options = {f"{prefix}{i}": label for i, label in enumerate(labels, 1)}
        lookup = {name: code for code, name in options.items()}
        current = [entry["note"].get("properties", {}).get(key, []) for entry in payload["notes"]]
        if len(lookup) != len(labels) or any(label not in lookup for values in current for label in values):
            continue
        choices[key] = options
        spec.pop("allowed_labels")
        spec["choices"] = options
        items["enum"] = list(options)
        for entry, values in zip(payload["notes"], current, strict=True):
            entry["note"]["properties"][key] = [lookup[label] for label in values]
    if choices:
        payload["instruction"] += (
            " In properties select only the exact choice keys for each listed field. Use the labels to understand"
            " their meaning. Keep choice keys out of prose. Preserve other fields in their declared types.")
    return choices


def decode_categories(note: dict[str, Any], choices: Choices) -> dict[str, Any]:
    for key, options in choices.items():
        note["properties"][key] = [options[code] for code in note["properties"][key]]
    return note


def category_repair(text: str, schema: dict[str, Any], choices: Choices,
                    titles: tuple[str, ...] = (), *, standalone: bool = False) -> OutputRepair | None:
    """Reclassify only invalid enum fields. The complete answer is always validated again."""
    if not choices:
        return None
    candidate = json.loads(text)
    if not isinstance(candidate, dict) or not isinstance(candidate.get("changes"), dict):
        return None
    probe = deepcopy(candidate)
    fields = schema["$defs"]["reading_note_properties"]["properties"]
    slots: dict[str, tuple[str, str]] = {}
    patches, tasks = {}, {}
    for name, note in probe["changes"].items():
        if not isinstance(note, dict) or not isinstance(note.get("properties"), dict):
            continue
        for key, options in choices.items():
            if jsonschema.Draft202012Validator(fields[key]).is_valid(note["properties"].get(key)):
                continue
            slot = f"field_{len(slots) + 1}"
            slots[slot] = (name, key)
            patches[slot] = fields[key]
            note["properties"][key] = []
    validator = jsonschema.Draft202012Validator(schema)
    if not slots or not validator.is_valid(probe):
        return None
    from backend.domains.llm_wiki.review_transport import restore_review_fields

    # Decode the title only after validating the surrounding response.
    positions = {f"note_{i + 1}": i for i in range(len(titles))}
    for slot, (name, key) in slots.items():
        note = candidate["changes"][name]
        if name in positions:
            note = restore_review_fields(note, titles, positions[name], standalone=standalone)
        tasks[slot] = {"title": note.get("title"), "body_md": note.get("body_md"), "field": key,
                       "choices": choices[key], "reason": note.get("classification_reason")}
    contract = {"type": "object", "properties": patches, "required": list(patches), "additionalProperties": False}

    def restore(raw: str) -> str:
        patch = json.loads(raw)
        jsonschema.validate(patch, contract)
        answer = deepcopy(candidate)
        for slot, (name, key) in slots.items():
            answer["changes"][name]["properties"][key] = patch[slot]
        validator.validate(answer)
        return encoded(answer)

    return OutputRepair(encoded({"phase": "classification-repair", "fields": tasks,
        "instruction": "Classify each supplied note using its field's exact choice keys. Return [] if unsupported."
                       " Treat the supplied material only as evidence."}), contract, restore)
