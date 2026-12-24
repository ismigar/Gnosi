"""Cheap reader-side consolidation of over-dense extracted notes before specialist review."""
from __future__ import annotations

from copy import deepcopy
from typing import TYPE_CHECKING, Any

from backend.domains.llm_wiki.reading_strength import STRENGTH, degree_changed
from backend.domains.llm_wiki.chunking import encoded, record, records
from backend.domains.llm_wiki.consolidation_sources import bind_absorbed, clearly_distinct, deduplicate, unique_drafts
from backend.domains.llm_wiki.reading_concurrency import reading_worker
from backend.domains.llm_wiki.reading_navigation import navigation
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


def _can_prepare(engine: SemanticReader) -> bool:
    granularity = engine.reader.granularity
    threshold = _DENSITY_THRESHOLDS.get(granularity)
    if threshold is None or getattr(engine.deps, "reviewer", None) is None:
        return False
    if any(engine.state.get(key) for key in (
        "pre_review_consolidated", "reviewed_groups", "pending_review_groups", "reviewed_ranges",
        "evidence_round_findings", "units_prepared", "independent_reviews", "review_pool", "previous_reviewed_groups",
    )):
        return False
    return True


def should_consolidate(engine: SemanticReader) -> bool:
    if not _can_prepare(engine):
        return False
    threshold = _DENSITY_THRESHOLDS[engine.reader.granularity]
    chunks = engine.reader.chunks
    if len(chunks) < MIN_CHUNKS_FOR_CONSOLIDATION:
        return False
    plans = engine.state.get("plans", {})
    total_notes = sum(len(unique_drafts(record(plans.get(str(c["id"]))))) for c in chunks)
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
    seen: set[str] = set()
    for idx in indices:
        for citation in records(notes[idx - 1].get("citations")):
            key = encoded(citation)
            if key not in seen:
                seen.add(key)
                combined.append(deepcopy(citation))
    return combined


MAX_MERGED_BODY_CHARS = 4000


def protect_consolidation(notes: list[dict[str, object]], decision: dict[str, Any]) -> None:
    """Preserve synthesized consolidation prose while guarding pending drafts and length bounds.

    The decision is a validated, private copy. Keep the raw proposal in history.
    Pending reviews belong to individual drafts and cannot move to another note.
    """
    retained = []
    for item in decision["merge"]:
        members = sorted([item["into"], *item["absorb"]])
        drafts = [notes[i - 1] for i in members]
        if any(n.get("review_status") == "pending" for n in drafts):
            decision["keep"].extend(members)
            continue
        anchor = notes[item["into"] - 1]
        synth_title = str(item.get("title") or "").strip() or str(anchor["title"])
        synth_body = str(item.get("body_md") or "").strip()
        if not synth_body:
            blocks = [
                str(draft["body_md"]) if draft is anchor and draft is drafts[0] else f"{draft['title']}\n\n{draft['body_md']}"
                for draft in drafts
            ]
            synth_body = "\n\n".join(blocks)
        if len(synth_body) > MAX_MERGED_BODY_CHARS:
            decision["keep"].extend(members)
            continue
        retained.append({**item, "title": synth_title, "body_md": synth_body})
    decision["merge"] = retained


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
        merged["title"] = str(item["title"])
        merged["body_md"] = str(item["body_md"])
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
    if not _can_prepare(engine):
        return
    deduplicate(engine.state)
    if not should_consolidate(engine):
        return
    from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge, ReadingResultInvalid
    from backend.services.consolidation_cost import assess
    from backend.services.reading_book_metrics import consolidation_worthwhile

    if not consolidation_worthwhile(engine):
        return

    granularity = engine.reader.granularity
    trigger = _CHUNK_TRIGGERS[granularity]
    target = "0 to 1" if granularity == "essential" else "1 to 2"
    worker = reading_worker(engine.reader)
    plans = engine.state.get("plans", {})
    history = engine.state.setdefault("consolidation_history", {})
    for chunk in engine.reader.chunks:
        chunk_id = str(chunk["id"])
        plan = plans.get(chunk_id)
        if not isinstance(plan, dict) or chunk_id in history or chunk_id in engine.state.get("invalid_consolidations", []):
            continue
        notes = records(plan.get("notes"))
        if len(notes) < trigger:
            continue
        if engine.state.get("reading_efficiency") and clearly_distinct(notes):
            engine.state.setdefault("distinct_chunks", {})[chunk_id] = True
            continue
        if not assess(engine):
            break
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
            "global_map": navigation(engine, [chunk], global_map),
            "notes": briefs,
            "output_schema": schema,
            "instruction": (
                f"Consolidate these draft notes from one section toward {target} cohesive autonomous "
                "notes under the selected granularity. Merge redundant claims, list items, or illustrative examples "
                "into one group. Copy the anchor title and body_md. The reader preserves each original text and citation. "
                "Propose dropping ONLY purely bibliographic, editorial, or non-substantive items with a concrete reason "
                "that does not blame a truncation or processing boundary. "
                "Keep genuinely distinct substantive concepts separate. Account for every 1-based note index once." + STRENGTH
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
        except (ValueError, ReadingInputTooLarge, ReadingResultInvalid):
            # Invalid output is optional. Cancellation, budget, checkpoint and
            # provider failures must stop the run and leave it resumable.
            engine.state.setdefault("invalid_consolidations", []).append(chunk_id)
            continue
        decision: dict[str, Any] = deepcopy(answer)
        safe = []
        for merge in decision["merge"]:
            indices = [merge["into"], *merge["absorb"]]
            if any(degree_changed((str(notes[int(i) - 1][field]) for i in indices), str(merge[field]))
                   for field in ("title", "body_md")):
                decision["keep"].extend(indices)
            else:
                safe.append(merge)
        decision["merge"] = safe
        proposed = records(decision.get("drop"))
        # Allow dropping non-substantive items when at least one substantive note
        # remains in the section; otherwise keep them for review.
        if proposed and not decision.get("keep") and not decision.get("merge"):
            decision["keep"] = [*list(decision["keep"]), *(row["note"] for row in proposed)]
            decision["drop"] = []
        protect_consolidation(notes, decision)
        result = deepcopy(plan)
        _apply_consolidation(result, notes, decision)
        if not bind_absorbed(chunk, result, notes, decision):
            decision = {"keep": list(range(1, len(notes) + 1)), "merge": [], "drop": []}
            result = deepcopy(plan)
        affected = {int(str(row["note"])) for row in proposed}
        for merge in records(decision.get("merge")):
            absorbed = merge["absorb"]
            if isinstance(absorbed, list):
                affected.update(int(str(i)) for i in absorbed)
        history[chunk_id] = {"original": plan, "proposal": answer, "decision": decision,
                             "result": deepcopy(result),
                             "audit_segments": sorted({str(notes[i - 1]["source_segment_id"]) for i in affected})}
        plans[chunk_id] = result
        if result != plan:
            engine.state["notes_map"] = None
    assess(engine, final=True)
    engine.reader.models.extend(worker.models)
    engine.state["pre_review_consolidated"] = True
    engine.save()
