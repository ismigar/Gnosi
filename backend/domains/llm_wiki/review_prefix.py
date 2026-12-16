"""Recover closed, independently verifiable replacements from a cut-off joint review."""
from __future__ import annotations

import json
from dataclasses import replace
from typing import Any, TYPE_CHECKING

from backend.domains.llm_wiki.reading_batch_recovery import IncompleteReadingBatch
from backend.domains.llm_wiki.semantic_contracts import review_schema
from backend.domains.llm_wiki.semantic_review_findings import Accepted, PartialJointReview
from backend.domains.llm_wiki.truncated_corrections import _DECODER, _plain

if TYPE_CHECKING:
    from backend.domains.llm_wiki.semantic_quote_selection import QuoteSelection
    from backend.domains.llm_wiki.semantic_review_execution import ReviewBatch
    from backend.domains.llm_wiki.contextual_reading import ContextualReader


class InterruptedReview(IncompleteReadingBatch):
    selection: QuoteSelection | None = None
    recovered: PartialJointReview | None = None

    def __init__(self, text: str, *, confirmed_limit: bool = True) -> None:
        super().__init__(text)
        self.confirmed_limit = confirmed_limit


def cut_json(error: json.JSONDecodeError) -> bool:
    tail = error.doc[error.pos:]
    if error.msg.startswith("Unterminated string"):
        return True
    if not tail.strip():
        return True
    if error.msg == "Expecting value":
        return any(literal.startswith(tail) for literal in ("null", "true", "false", "-"))
    if error.msg.startswith(r"Invalid \u"):
        return len(tail) <= 5 and all(c in "0123456789abcdefABCDEF" for c in tail[1:])
    return False


def _member(raw: str, expected: str) -> str:
    name, end = _DECODER.raw_decode(raw)
    tail = raw[end:].lstrip()
    if name != expected or not tail.startswith(":"):
        raise ValueError("Unexpected review field")
    return tail[1:].lstrip()


def _closed_slots(raw: str, selection: QuoteSelection) -> tuple[dict[str, Any], dict[str, Any]]:
    fields = list(selection.schema["properties"])
    if "same_claims" in fields:
        # A partial response cannot nominate pairs. Validate and drop the optional
        # field before projecting an independently complete, unpaired note.
        fields.remove("same_claims")
    if fields != ["assessment", "warnings", "unresolved_issues", "source_limitations", "evidence_requests", "changes"]:
        raise ValueError("Review needs a complete decision")
    text = raw.strip()
    if not text.startswith("{"):
        raise ValueError("Invalid review")
    text = text[1:].lstrip()
    common = {}
    for key in fields[:-1]:
        text = _member(text, key)
        value, end = _DECODER.raw_decode(text)
        common[key] = _plain(value)
        text = text[end:].lstrip()
        if not text.startswith(",") or (key != "assessment" and common[key] != []):
            raise ValueError("Unresolved evidence or findings")
        text = text[1:].lstrip()
    if "same_claims" in selection.schema["properties"] and text.startswith('"same_claims"'):
        from backend.domains.llm_wiki.semantic_contracts import validate_schema
        text = _member(text, "same_claims")
        value, end = _DECODER.raw_decode(text)
        validate_schema({"pairs": value}, {"properties": {"pairs": selection.schema["properties"]["same_claims"]}})
        text = text[end:].lstrip()
        if not text.startswith(","):
            raise ValueError("Incomplete review")
        text = text[1:].lstrip()
    text = _member(text, "changes")
    if not text.startswith("{"):
        raise ValueError("Invalid changes")
    text = text[1:].lstrip()
    slots: dict[str, Any] = {}
    for name in selection.schema["properties"]["changes"]["required"]:
        if json.dumps(name).startswith(text) or text.rstrip() == json.dumps(name):
            return common, slots
        text = _member(text, name)
        try:
            value, end = _DECODER.raw_decode(text)
        except json.JSONDecodeError as error:
            if cut_json(error):
                return common, slots
            raise
        text = text[end:].lstrip()
        if text and not text.startswith(","):
            raise ValueError("Ambiguous end of review")
        slots[name] = _plain(value)
        if not text:
            return common, slots
        text = text[1:].lstrip()
    raise ValueError("Never accept an entire length-limited response")


def recover_review(error: InterruptedReview, batch: ReviewBatch, reader: ContextualReader) -> None:
    from backend.domains.llm_wiki.semantic_review_execution import validate_answer
    selection = error.selection
    if not selection or selection.phase != "verify" or batch.payload.get("prior_findings") or len(batch.entries) < 2:
        return
    try:
        common, slots = _closed_slots(error.text, selection)
    except (ValueError, KeyError, TypeError, RecursionError):
        return
    schema = review_schema(1, reader.dimensions, require_resolution=True, allow_requests=True,
                           standalone=bool(batch.payload.get("standalone_review")))
    accepted: dict[int, Accepted] = {}
    # A closed replacement may depend on the missing half of a consolidation.
    pairs = batch.payload.get("unit_candidates")
    paired = {n for pair in pairs for n in pair} if isinstance(pairs, list) else set()
    for i, target in enumerate(batch.targets):
        if i + 1 in paired:
            continue
        name = f"note_{i + 1}"
        value = slots.get(name)
        if not isinstance(value, dict) or "omit_reason" in value:
            continue
        try:
            # Empty siblings are placeholders for transport ID decoding only.
            # Only the explicit replacement is projected into the single-note check.
            changes = dict.fromkeys(selection.schema["properties"]["changes"]["required"])
            changes[name] = value
            decoded = json.loads(selection.restore(json.dumps({**common, "changes": changes})))
            change, = decoded["changes"]
            if change["note"] != i + 1:
                continue
            projected = {**common, "changes": [{**change, "note": 1}]}
            extra = [s for s in batch.evidence if s not in target[4]]
            individual = replace(batch, offset=batch.offset + i, entries=[batch.entries[i]],
                                 targets=[target], retrieved=extra, schema=schema)
            validate_answer(projected, individual, reader)
        except (ValueError, TypeError, KeyError, IndexError):
            continue
        accepted[i] = projected, extra
    if accepted:
        error.recovered = PartialJointReview(str(error), accepted, {})
