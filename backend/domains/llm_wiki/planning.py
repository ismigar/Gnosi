"""Typed planning and grounding rules for LLM Wiki ingestion."""

from __future__ import annotations

import hashlib
import json
import logging
import re
from collections.abc import Callable

from backend.utils.open_values import integer_value

from backend.domains.llm_wiki.reading_skill import INSTRUCTIONS
from backend.domains.llm_wiki.source_structure import document_key, section_path

LocatorLabel = Callable[[dict[str, object]], str]
NormalizeText = Callable[[object], str]
ValidateDimensions = Callable[
    [object, dict[str, dict[str, object]]],
    dict[str, object],
]


def build_chunk_prompt(
    chunk: dict[str, object],
    source_title: str,
    brain_index: list[dict[str, object]],
    language: str,
    ai_dimensions: list[dict[str, object]],
    *,
    locator_label: LocatorLabel,
) -> str:
    """Build the frozen JSON-only prompt for one ordered source chunk."""
    from backend.services.agent_behavior import task_input
    return task_input("knowledge.process-source.legacy-chunk", chunk=chunk,
                      resource=source_title, brain_index=brain_index,
                      language=language, dimensions=ai_dimensions)


def parse_plan(text: str, *, logger: logging.Logger) -> dict[str, object]:
    """Parse and normalize the model's JSON write plan."""
    if not text:
        return {"summary": "", "notes": []}
    cleaned = re.sub(
        r"^```(?:json)?|```$",
        "",
        text.strip(),
        flags=re.MULTILINE,
    ).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    candidate = cleaned[start : end + 1] if start != -1 and end > start else cleaned
    try:
        loaded: object = json.loads(candidate)
    except Exception:
        logger.warning("llm_wiki could not parse the model plan as JSON")
        return {"summary": "", "notes": []}
    if not isinstance(loaded, dict):
        return {"summary": "", "notes": []}
    data: dict[str, object] = dict(loaded)
    notes = data.get("notes")
    data["notes"] = (
        [dict(note) for note in notes if isinstance(note, dict) and note.get("title")]
        if isinstance(notes, list)
        else []
    )
    return data


def validate_and_reduce_plans(
    plans: list[tuple[dict[str, object], dict[str, object]]],
    origins: list[dict[str, object]],
    ai_dimensions: list[dict[str, object]],
    *,
    normalized_text: NormalizeText,
    validate_dimensions: ValidateDimensions,
) -> tuple[list[dict[str, object]], list[str]]:
    """Validate evidence, classify dimensions, and assign stable managed keys."""
    segments = {
        str(segment.get("id")): {
            **segment,
            "origin_id": origin["origin_id"],
            "origin_order": integer_value(origin.get("input_order") or 0),
            "origin_label": origin.get("label") or origin.get("kind"),
            "snapshot_id": origin.get("snapshot_id"),
            "source_url": origin.get("source_url"),
            "document_key": document_key(origin),
            "portable": origin.get("kind") in ("text", "body", "html", "epub", "docx", "markdown"),
        }
        for origin in origins
        for segment in _mapping_list(origin.get("segments"))
    }
    from backend.domains.llm_wiki.reading_note_identity import anchor_index, page_key
    anchors = anchor_index(segments)
    allowed_by_field = {str(item["field_id"]): item for item in ai_dimensions}
    reduced: list[dict[str, object]] = []
    warnings: list[str] = []
    seen_evidence: set[str] = set()

    for chunk, plan in plans:
        primary_ids = {str(item.get("id")) for item in _mapping_list(chunk.get("segments"))}
        chunk_segment_ids = primary_ids | {str(item.get("id")) for item in _mapping_list(chunk.get("evidence_segments"))}
        for note in _mapping_list(plan.get("notes")):
            citations = _validated_citations(
                note,
                segments,
                chunk_segment_ids,
                normalized_text,
            )
            if not citations:
                warnings.append(f"Ungrounded model note skipped: {note.get('title')}")
                continue
            first_segment_id = str(note.get("source_segment_id") or citations[0]["segment_id"])
            if first_segment_id not in primary_ids:
                warnings.append(f"Non-primary model note skipped: {note.get('title')}")
                continue
            if first_segment_id not in segments:
                first_segment_id = str(citations[0]["segment_id"])
            first_segment = segments[first_segment_id]
            version = _idea_key(note, first_segment, citations, segments)
            managed_key, ambiguous = page_key(note, first_segment_id, citations, version, first_segment["origin_id"], anchors)
            if managed_key in seen_evidence:
                continue
            seen_evidence.add(managed_key)
            reduced.append(
                {
                    **note,
                    "managed_key": managed_key,
                    **({"_physical_key": version, "_passage_anchor": anchors[0][first_segment_id],
                        "_legacy_evidence": [first_segment["text"], {k: v for k, v in note.items()
                                                                   if k not in ("source_segment_id", "citations")}]}
                       if version != managed_key else {}),
                    **({"_ambiguous_anchor": True} if ambiguous else {}),
                    "citations": citations,
                    "dimensions": validate_dimensions(
                        note.get("dimensions"),
                        allowed_by_field,
                    ),
                    "origin_id": first_segment["origin_id"],
                    "origin_order": first_segment["origin_order"],
                    "origin_label": first_segment["origin_label"],
                    "source_segment_id": first_segment_id,
                    "segment_order": integer_value(first_segment.get("order") or 0),
                    "source_section_path": section_path(first_segment.get("locator")),
                    "source_document_key": first_segment["document_key"],
                    "source_document_label": first_segment["origin_label"],
                }
            )

    reduced.sort(key=_reduced_note_order)
    for position, note in enumerate(reduced, start=1):
        note["position"] = position
    return reduced, warnings


def validate_ai_dimensions(
    raw: object,
    allowed_by_field: dict[str, dict[str, object]],
) -> dict[str, object]:
    """Map model labels to the configured canonical field values."""
    if not isinstance(raw, dict):
        return {}
    output: dict[str, object] = {}
    for raw_field_id, values in raw.items():
        field_id = str(raw_field_id)
        spec = allowed_by_field.get(field_id)
        if not spec:
            continue
        candidates = values if isinstance(values, list) else [values]
        if spec.get("value_schema"):
            from backend.domains.llm_wiki.field_assignments import canonical_scalar
            output[field_id] = canonical_scalar(str(spec.get("type") or ""), candidates[0] if candidates else None)
            continue
        labels = spec.get("by_label")
        by_label = labels if isinstance(labels, dict) else {}
        mapped = [
            by_label[str(value).strip().casefold()]
            for value in candidates
            if str(value).strip().casefold() in by_label
        ]
        output[field_id] = (mapped if bool(spec.get("multiple")) else mapped[0]) if mapped else None
    return output


def _idea_key(note: dict[str, object], primary: dict[str, object],
              citations: list[dict[str, object]], segments: dict[str, dict[str, object]]) -> str:
    """Bind the idea to its physical evidence, independent of model order and file hash."""
    anchors = []
    for citation in citations:
        segment = segments[str(citation["segment_id"])]
        anchors.append([segment["document_key"], segment.get("order"), citation["locator"], citation["quote"]])
    fields = {k: v for k, v in note.items() if k not in ("source_segment_id", "citations")}
    payload = [primary["document_key"], primary.get("order"), primary.get("text"), fields, anchors]
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:24]


def _validated_citations(
    note: dict[str, object],
    segments: dict[str, dict[str, object]],
    chunk_segment_ids: set[str],
    normalized_text: NormalizeText,
) -> list[dict[str, object]]:
    citations: list[dict[str, object]] = []
    for citation in _mapping_list(note.get("citations")):
        segment_id = str(citation.get("segment_id") or note.get("source_segment_id") or "")
        segment = segments.get(segment_id)
        quote = " ".join(str(citation.get("quote") or "").split()).strip()
        if not segment or segment_id not in chunk_segment_ids or not quote:
            continue
        original = str(segment.get("text") or "")
        locator = segment.get("locator") or {}
        located = citation.get("source_locator")
        if located is not None:
            if not isinstance(located, dict) or not isinstance(locator, dict):
                continue
            start, end = located.get("char_start"), located.get("char_end")
            base = locator.get("char_start", 0)
            common = {k: v for k, v in locator.items() if k not in ("char_start", "char_end")}
            if (type(base) is not int or type(start) is not int or type(end) is not int
                    or not base <= start < end <= base + len(original)
                    or {k: v for k, v in located.items() if k not in ("char_start", "char_end")} != common):
                continue
            original, locator = original[start - base:end - base], located
        if quote not in " ".join(original.split()):
            continue
        citations.append(
            {
                "segment_id": segment_id,
                "quote": quote,
                "locator": locator,
                "origin_id": segment["origin_id"],
                "origin_label": segment["origin_label"],
                "snapshot_id": segment["snapshot_id"],
                "source_url": segment["source_url"],
            }
        )
    return citations


def _reduced_note_order(note: dict[str, object]) -> tuple[int, int, str]:
    return (
        integer_value(note.get("origin_order") or 0),
        integer_value(note.get("segment_order") or 0),
        str(note.get("managed_key") or ""),
    )


def _mapping(value: object) -> dict[str, object]:
    return dict(value) if isinstance(value, dict) else {}


def _mapping_list(value: object) -> list[dict[str, object]]:
    return (
        [dict(item) for item in value if isinstance(item, dict)] if isinstance(value, list) else []
    )


__all__ = [
    "build_chunk_prompt",
    "parse_plan",
    "validate_ai_dimensions",
    "validate_and_reduce_plans",
]
