"""Reconcile a generated idea type only as part of a fully reviewed rewrite."""
from __future__ import annotations

from typing import Any

from backend.domains.llm_wiki.chunking import encoded, record
from backend.domains.llm_wiki.editorial_similarity import prose_vectors
from backend.domains.llm_wiki.reading_action_contracts import configured_field
from backend.domains.llm_wiki.semantic_context import terms
from backend.domains.llm_wiki.semantic_contracts import TEXT, obj

Note = dict[str, Any]
PROOF = obj({"idea_type": TEXT, "why": TEXT, "shared_citation": {"type": "integer"}})
GUIDANCE = (
    " Different idea_type labels are generated. Abstain unless one claim. For these pairs only use"
    " same_claim and reason={idea_type,why,shared_citation}. Choose one label, explain why the shared"
    " evidence supports it and makes the distinction redundant, cite a shared number."
)


def _spec(dimensions: list[dict[str, object]]) -> dict[str, object]:
    # Only AI dimensions reach this stage. Fixed and source-mapped fields
    # are resolved separately and never acquire a proposal from their name.
    specs = [d for d in dimensions if d.get("role") == "idea_type"]
    if len(specs) != 1:
        return {}
    spec = specs[0]
    if (spec.get("type") != "select" or spec.get("multiple") is not False or spec.get("value_schema")
            or not spec.get("field_id") or spec.get("mode", "ai") != "ai" or spec.get("locked")):
        return {}
    return configured_field(spec)


def _labels(pair: list[Note], spec: dict[str, object]) -> list[str]:
    allowed = spec.get("allowed_labels")
    if not isinstance(allowed, list):
        return []
    labels = []
    for note in pair:
        value = record(note.get("dimensions")).get(str(spec["field_id"]))
        if (not isinstance(value, list) or len(value) != 1 or not isinstance(value[0], str)
                or value[0] not in allowed or not value[0].strip()):
            return []
        labels.append(value[0])
    return labels if len(set(labels)) == 2 else []


def nominate(items: list[tuple[object, Note]], dimensions: list[dict[str, object]]) -> list[Note]:
    """Reserve at most one comparison, within the existing final synthesis."""
    from backend.domains.llm_wiki.cross_fragment_units import _evidence
    spec = _spec(dimensions)
    if not spec:
        return []
    key = str(spec["field_id"])
    multi = {d["field_id"] for d in dimensions if d.get("multiple") and not d.get("value_schema")}
    vectors, _ = prose_vectors(items)
    best: tuple[int, float] = (0, 0)
    selected: list[Note] = []
    for i in range(1, len(items)):
        origin, first = items[i - 1]
        other, second = items[i]
        if (origin != other or not first.get("_section_key") or first["_section_key"] != second.get("_section_key")
                or first["_section"] != second["_section"]):
            continue
        pair = [first, second]
        labels = _labels(pair, spec)
        if not labels or any(first["dimensions"].get(k) != second["dimensions"].get(k)
                             for k in (first["dimensions"].keys() | second["dimensions"].keys()) - {key}
                             if k not in multi):
            continue
        left, right = ({encoded(c) for c in _evidence(note)} for note in pair)
        overlap = len(left & right)
        if overlap < 3 or not (left <= right or right <= left):
            continue
        score = sum(w * vectors[i - 1].get(k, 0) for k, w in vectors[i].items())
        if score < .35 or (overlap, score) <= best:
            continue
        proposal = [{**note, "_idea_field": key, "_idea_type": label} for note, label in zip(pair, labels, strict=True)]
        for n in proposal:
            del n["_section_key"]
        if sum(len(encoded(n).encode()) for n in proposal) <= 14000:
            selected, best = proposal, (overlap, score)
    return selected


def resolve(pair: list[Note], edit: Note) -> Note | None:
    """Invalid or missing proof is a local abstention, never a new model call."""
    from backend.domains.llm_wiki.cross_fragment_units import _evidence
    proof = edit.get("reason")
    if "_idea_field" not in pair[0]:
        return edit if isinstance(proof, str) else None
    if not isinstance(proof, dict) or edit.get("action") != "same_claim" or len(edit.get("questions", [])) != 1:
        return None
    labels = [n["_idea_type"] for n in pair]
    why = str(proof.get("why", "")).strip()
    citation = proof.get("shared_citation")
    left, right = map(_evidence, pair)
    if (proof.get("idea_type") not in labels or type(citation) is not int or not 1 <= citation <= len(left + right)
            or (left + right)[citation - 1] not in left or (left + right)[citation - 1] not in right
            or len(why.split()) < 4 or not terms(why) & terms(" ".join(n["body_md"] for n in pair))):
        return None
    return {**edit, "reason": why, "_classification": [pair[0]["_idea_field"], labels, proof["idea_type"]]}


def reconcile(pair: list[Note], edit: Note, dimensions: list[dict[str, object]]) -> list[Note]:
    """Recheck the original labels at publication. Note signatures intentionally omit metadata."""
    spec = _spec(dimensions)
    if not spec or edit.get("action") != "same_claim":
        return []
    key = str(spec["field_id"])
    # Reduction maps labels to the canonical scalar values of the configured field.
    field, labels, choice = edit["_classification"]
    allowed = spec.get("allowed_labels")
    by_label = record(spec.get("by_label"))
    values = [by_label.get(label.casefold()) for label in labels]
    if (field != key or choice not in labels or None in values or values[0] == values[1]
            or not isinstance(allowed, list) or not all(label in allowed for label in labels)
            or [note["dimensions"].get(key) for note in pair] != values):
        return []
    return [{**note, "dimensions": {**note["dimensions"], key: by_label[choice.casefold()]},
             "classification_reason": edit["reason"]} for note in pair]
