"""Recover closed, independently verifiable replacements from a cut-off joint review."""
from __future__ import annotations

import json
from dataclasses import replace
from typing import Any, TYPE_CHECKING

from backend.domains.llm_wiki.reading_batch_recovery import IncompleteReadingBatch, PassageReviewIssue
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


class MalformedReview(PassageReviewIssue):
    """Ephemeral complete responses with a scoped transport error, never a receipt."""

    def __init__(self, reason: str, selection: QuoteSelection, candidates: tuple[str, ...]) -> None:
        super().__init__(reason)
        self.selection = selection
        self.candidates = candidates


def recover_malformed_review(error: MalformedReview, batch: ReviewBatch,
                             reader: ContextualReader) -> PartialJointReview | None:
    """Independently verify siblings, without reusing ambiguous or coupled slots."""
    from backend.domains.llm_wiki.semantic_review_execution import validate_answer

    selection = error.selection
    if (selection.phase != "verify" or batch.payload.get("prior_findings")
            or batch.payload.get("disputed_claims") or batch.payload.get("separate_pdf_assessment")
            or batch.request_history or len(batch.targets) < 2):
        return None
    wire_schema = selection.schema["properties"]["changes"]
    names = wire_schema["required"]
    if names != [f"note_{i + 1}" for i in range(len(batch.targets))]:
        return None
    shape = review_schema(1, reader.dimensions, require_resolution=True, allow_requests=True,
                          standalone=bool(batch.payload.get("standalone_review")))
    best: PartialJointReview | None = None
    for raw in error.candidates:
        clean = raw.strip()
        if clean.startswith(("\x60\x60\x60json\n", "\x60\x60\x60\n")) and clean.endswith("\x60\x60\x60"):
            clean = clean.partition("\n")[2][:-3].strip()
        try:
            candidate = _plain(_DECODER.decode(clean))
            slots = candidate["changes"]
            if not isinstance(slots, dict) or set(slots) != set(names):
                continue
            if any(candidate.get(key) for key in ("warnings", "unresolved_issues", "source_limitations",
                                                  "evidence_requests", "resolution_proofs")):
                continue
            if any(str(value.get("omit_reason", "")).lstrip().upper().startswith("JOIN")
                   for value in slots.values() if isinstance(value, dict)):
                continue  # Coverage and its replacement are an indivisible decision.
            common = {key: value for key, value in candidate.items() if key != "changes"}
            empty = dict.fromkeys(names)
            # Validate the actual batch envelope, not a reconstruction that
            # might omit a global uncertainty or unresolved evidence request.
            canonical = json.loads(selection.restore(json.dumps({**common, "changes": empty})))
            canonical.pop("same_claims", None)  # Optional proposals, never a decision.
        except (ValueError, KeyError, TypeError, RecursionError):
            continue
        pairs = batch.payload.get("unit_candidates")
        paired = {n for pair in pairs for n in pair} if isinstance(pairs, list) else set()
        accepted: dict[int, Accepted] = {}
        pending: dict[int, str] = {}
        for i, target in enumerate(batch.targets):
            name, value = names[i], slots[names[i]]
            if i + 1 in paired or (isinstance(value, dict) and "omit_reason" in value):
                pending[i] = "Review this decision against its own source before accepting it."
                continue
            try:
                decoded = json.loads(selection.restore(json.dumps({**common, "changes": {**empty, name: value}})))
                changes = decoded["changes"]
                if changes and (len(changes) != 1 or changes[0]["note"] != i + 1):
                    raise ValueError("The replacement does not belong to this review slot")
                projected = {**canonical, "changes": [{**change, "note": 1} for change in changes]}
                extra = [src for src in batch.evidence if src not in target[4]]
                individual = replace(batch, offset=batch.offset + i, entries=[batch.entries[i]], targets=[target],
                                     retrieved=extra, schema=shape)
                validate_answer(projected, individual, reader)
            except (ValueError, KeyError, TypeError, IndexError):
                pending[i] = "This review slot has an invalid replacement or citation; review its original again."
            else:
                accepted[i] = projected, extra
        if accepted and pending and (best is None or len(accepted) > len(best.accepted)):
            best = PartialJointReview(str(error), accepted, pending)
    return best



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
