"""Cheap reader-side consolidation of over-dense extracted notes before specialist review."""
from __future__ import annotations

from copy import deepcopy
from typing import TYPE_CHECKING, Any

from backend.domains.llm_wiki.chunking import record, records
from backend.domains.llm_wiki.reading_concurrency import reading_worker
from backend.domains.llm_wiki.reading_quality import validate_boundary_coverage
from backend.domains.llm_wiki.semantic_contracts import TEXT, obj, validate_schema

if TYPE_CHECKING:
    from backend.domains.llm_wiki.semantic_reading import SemanticReader

_DENSITY_THRESHOLDS: dict[str, float] = {"essential": 1.2, "balanced": 2.2}
_CHUNK_TRIGGERS: dict[str, int] = {"essential": 2, "balanced": 3}
MIN_CHUNKS_FOR_CONSOLIDATION = 4


def _consolidate_schema(count: int) -> dict[str, object]:
    index = {"type": "integer", "minimum": 1, "maximum": count}
    merge_item = obj({
        "into": index,
        "absorb": {"type": "array", "minItems": 1, "items": index},
        "title": TEXT,
        "body_md": TEXT,
    })
    drop_item = obj({"note": index, "reason": TEXT})
    return obj({
        "keep": {"type": "array", "items": index},
        "merge": {"type": "array", "items": merge_item},
        "drop": {"type": "array", "items": drop_item},
    })


def should_consolidate(engine: SemanticReader) -> bool:
    granularity = engine.reader.granularity
    threshold = _DENSITY_THRESHOLDS.get(granularity)
    if threshold is None or getattr(engine.deps, "reviewer", None) is None:
        return False
    if engine.state.get("pre_review_consolidated") or engine.state.get("reviewed_groups"):
        return False
    chunks = engine.reader.chunks
    if len(chunks) < MIN_CHUNKS_FOR_CONSOLIDATION:
        return False
    plans = engine.state.get("plans", {})
    total_notes = sum(len(records(record(plans.get(str(c["id"]))).get("notes"))) for c in chunks)
    return total_notes > threshold * len(chunks)


def _validate_consolidation(answer: dict[str, object], schema: dict[str, object], count: int) -> None:
    validate_schema(answer, schema)
    seen: set[int] = set()

    def claim(idx: int) -> None:
        if idx < 1 or idx > count or idx in seen:
            raise ValueError(f"Invalid or duplicate note index: {idx}")
        seen.add(idx)

    keep = answer.get("keep")
    for raw in keep if isinstance(keep, list) else []:
        claim(int(str(raw)))
    for item in records(answer.get("merge")):
        claim(int(str(item["into"])))
        absorb = item.get("absorb")
        if not isinstance(absorb, list) or not absorb:
            raise ValueError("Each merge requires at least one absorbed note")
        for raw in absorb:
            claim(int(str(raw)))
        if not str(item.get("title") or "").strip() or not str(item.get("body_md") or "").strip():
            raise ValueError("Each merged note requires non-empty title and body_md")
    for item in records(answer.get("drop")):
        claim(int(str(item["note"])))
        reason = str(item.get("reason") or "").strip()
        if not reason:
            raise ValueError("Each dropped note requires a non-empty reason")
        validate_boundary_coverage(reason)
    if seen != set(range(1, count + 1)):
        raise ValueError("Every note index must be accounted for exactly once")


def _union_citations(notes: list[dict[str, object]], indices: list[int]) -> list[dict[str, object]]:
    combined: list[dict[str, object]] = []
    seen: set[tuple[str, str]] = set()
    for idx in indices:
        for citation in records(notes[idx - 1].get("citations")):
            key = (str(citation.get("segment_id") or ""), str(citation.get("quote") or ""))
            if key not in seen:
                seen.add(key)
                combined.append(deepcopy(citation))
    return combined


def _apply_consolidation(plan: dict[str, Any], notes: list[dict[str, object]], decision: dict[str, object]) -> None:
    positioned: list[tuple[int, dict[str, object]]] = []
    keep = decision.get("keep")
    for raw in keep if isinstance(keep, list) else []:
        idx = int(str(raw))
        positioned.append((idx, deepcopy(notes[idx - 1])))
    for item in records(decision.get("merge")):
        into = int(str(item["into"]))
        absorb = [int(str(raw)) for raw in (item["absorb"] if isinstance(item["absorb"], list) else [])]
        merged = deepcopy(notes[into - 1])
        merged["title"] = str(item["title"]).strip()
        merged["body_md"] = str(item["body_md"]).strip()
        merged["citations"] = _union_citations(notes, [into, *absorb])
        positioned.append((min(into, *absorb), merged))
    retained_segments = {str(note.get("source_segment_id") or "") for _, note in positioned}
    drop_reasons = {
        str(notes[int(str(item["note"])) - 1].get("source_segment_id") or ""): str(item["reason"]).strip()
        for item in records(decision.get("drop"))
    }
    if drop_reasons:
        updated_coverage: list[dict[str, object]] = []
        for row in records(plan.get("coverage")):
            seg_id = str(row.get("segment_id") or "")
            if seg_id in drop_reasons and seg_id not in retained_segments:
                updated_coverage.append({**row, "reason": f"Omitted before review: {drop_reasons[seg_id]}"})
            else:
                updated_coverage.append(row)
        plan["coverage"] = updated_coverage
    positioned.sort(key=lambda pair: pair[0])
    plan["notes"] = [note for _, note in positioned]


def consolidate_overdense_plans(engine: SemanticReader, global_map: str) -> None:
    if not should_consolidate(engine):
        return
    from backend.services.reading_budget import ReadingBudgetError

    granularity = engine.reader.granularity
    trigger = _CHUNK_TRIGGERS[granularity]
    target = "0 to 1" if granularity == "essential" else "1 to 2"
    worker = reading_worker(engine.reader)
    plans = engine.state.get("plans", {})
    changed = False
    for chunk in engine.reader.chunks:
        chunk_id = str(chunk["id"])
        plan = plans.get(chunk_id)
        if not isinstance(plan, dict):
            continue
        notes = records(plan.get("notes"))
        if len(notes) < trigger:
            continue
        schema = _consolidate_schema(len(notes))
        briefs = [
            {
                "note": idx,
                "title": note.get("title"),
                "body_md": note.get("body_md"),
                "quotes": [c.get("quote") for c in records(note.get("citations"))],
            }
            for idx, note in enumerate(notes, 1)
        ]
        payload: dict[str, object] = {
            "reading_engine": "semantic",
            "granularity": granularity,
            "global_map": global_map,
            "notes": briefs,
            "output_schema": schema,
            "instruction": (
                f"Consolidate these draft notes from one section toward {target} cohesive autonomous "
                "notes under the selected granularity. Merge redundant claims, list items, or illustrative examples "
                "into one comprehensive note (all original citations from merged notes are preserved automatically). "
                "Drop ONLY purely bibliographic, editorial, or non-substantive items with a concrete reason "
                "that does not blame a truncation or processing boundary. "
                "Keep genuinely distinct substantive concepts separate. Account for every 1-based note index once."
            ),
        }
        def _validate(raw: dict[str, object], s: dict[str, object] = schema, n: int = len(notes)) -> None:
            _validate_consolidation(raw, s, n)

        try:
            answer = worker.ask(
                f"pre-review-consolidate-{chunk_id}",
                "consolidate",
                payload,
                _validate,
                schema,
            )
            _apply_consolidation(plan, notes, answer)
            changed = True
        except ReadingBudgetError:
            raise
        except (ValueError, KeyError, TypeError, RuntimeError):
            continue
    engine.reader.models.extend(worker.models)
    engine.state["pre_review_consolidated"] = True
    if changed:
        engine.state["notes_map"] = None
    engine.save()
