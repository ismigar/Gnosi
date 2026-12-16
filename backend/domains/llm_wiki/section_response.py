"""Lossless provider aliases for the repeated fields in a large interpretation."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
import json
from typing import TYPE_CHECKING, Any

from backend.domains.llm_wiki.chunking import encoded

if TYPE_CHECKING:
    from backend.domains.llm_wiki.semantic_quote_selection import QuoteSelection

_PASSAGE = {"needs_specialist": "flag"}
_NOTE = {"classification_reason": "why", "primary_quote_ids": "own", "context_quote_ids": "also",
         "body_md": "body"}


def _rename(schema: dict[str, Any], names: dict[str, str]) -> None:
    schema["properties"] = {names.get(k, k): v for k, v in schema["properties"].items()}
    schema["required"] = [names.get(k, k) for k in schema["required"]]


def compact_selection(selection: QuoteSelection) -> QuoteSelection:
    """Keep the original contract for validation, partial repairs and literal restoration."""
    payload = json.loads(selection.input)
    compact = payload.pop("compact_response", False)
    if payload.get("phase") != "interpret" or not (payload.pop("whole_section", False) or compact):
        return selection
    schema = deepcopy(selection.schema)
    defs = schema["$defs"]
    defs["props"] = defs.pop("reading_note_properties")
    for slot in schema["properties"]["passages"]["properties"].values():
        _rename(slot, _PASSAGE)
        note = slot["properties"]["notes"]["items"]
        if "properties" not in note:  # no admissible anchor in this primary
            continue
        _rename(note, _NOTE)
        fields = note["properties"]
        fields["properties"] = {"$ref": "#/$defs/props"}
        # All slots in this request reference the same context catalog. Primary
        # enums remain per passage, including empty and single-choice slots.
        if defs.setdefault("ctx", fields["also"]) == fields["also"]:
            fields["also"] = {"$ref": "#/$defs/ctx"}
    payload["output_schema"] = schema
    names = {**_PASSAGE, **_NOTE}
    if not any("flag" in slot["properties"] for slot in schema["properties"]["passages"]["properties"].values()):
        del names["needs_specialist"]
    # Instructions are Gnosi-owned. Never replace keys inside source prose, quoted text or user properties.
    instruction = payload["instruction"]
    if compact:
        instruction = instruction.replace("other previously cited excerpts", "additional exact excerpts")
    for field, alias in names.items():
        instruction = instruction.replace(field, alias)
    payload["instruction"] = instruction + " For the response use " + ", ".join(
        f"{alias} for {field}" for field, alias in names.items()) + ". Preserve full explanations."
    return replace(selection, schema=schema, input=encoded(payload), original=selection)


def _translate(data: dict[str, Any], names: dict[str, str], unpack: bool) -> None:
    for old, new in names.items():
        source, target = (new, old) if unpack else (old, new)
        if target in data:
            raise ValueError("Unexpected or conflicting interpretation field")
        if source in data:
            data[target] = data.pop(source)


def translate(text: str, *, unpack: bool, draft: bool = False) -> str:
    """Translate only contracted fields, never property names or text inside user content."""
    answer = json.loads(text)
    slots = answer.get("passages") if isinstance(answer, dict) else None
    if isinstance(slots, dict):
        for slot in slots.values():
            if not isinstance(slot, dict):
                continue
            try:
                _translate(slot, _PASSAGE, unpack)
                notes = slot.get("notes")
                if isinstance(notes, list):
                    for note in notes:
                        if isinstance(note, dict):
                            _translate(note, _NOTE, unpack)
            except ValueError:
                if not draft:
                    raise
                # Let the canonical per-passage validator reject just this slot.
                slot["invalid_transport"] = True
    return encoded(answer)
