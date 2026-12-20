"""Offline phase estimates for the deterministic reader, including joint review."""
from __future__ import annotations

from backend.domains.llm_wiki.reading_quality import REVIEW_QUALITY_VERSION
from backend.domains.llm_wiki.semantic_review_evidence import MAX_EVIDENCE_ROUNDS

import math
from collections.abc import Callable
from dataclasses import dataclass
from backend.services.reading_cost_observations import Observation
from typing import Any

from backend.domains.llm_wiki.chunking import encoded
from backend.domains.llm_wiki.reading_granularity import granularity_estimate_factors
from backend.domains.llm_wiki.semantic_context import chunk_view, extraction_groups, overview_groups
from backend.domains.llm_wiki.semantic_contracts import interpretation_schema
from backend.domains.llm_wiki.semantic_map_reduction import map_limit, reduction_groups


def _unfinished_reviews(saved: dict[str, Any], count: int, planned: int) -> int:
    """Forecast outstanding ranges without treating a paid group as one note."""
    from backend.domains.llm_wiki.semantic_review_execution import localize_legacy_limit, review_capacity

    current = saved.get("review_quality_version") == REVIEW_QUALITY_VERSION
    groups = saved.get("reviewed_groups", {}) if current else {}
    ranges = saved.get("reviewed_ranges", {}) if current else {}
    if len(ranges) != len(groups):
        return max(0, planned - len(groups))
    state = {**saved, "review_range_limits": dict(saved.get("review_range_limits", {}))}
    localize_legacy_limit(state, count)
    covered = {i for start, size in ranges.items() for i in range(int(start), min(count, int(start) + size))}
    # Use the book's observed multi-note batch size for untouched ranges.
    sizes = [size for size in ranges.values() if size > 1]
    typical = max(1, sum(sizes) // len(sizes)) if sizes else max(1, count // max(1, planned))
    calls = position = 0
    while position < count:
        if position in covered:
            position += 1
            continue
        size = min(typical, review_capacity(state, position, count))
        calls += 1
        position += 1
        for _ in range(size - 1):
            if position in covered:
                break
            position += 1
    return calls


def phase_estimate(runtime: Any, chunks: list[dict[str, object]], remaining: list[dict[str, object]],
                   dimensions: list[dict[str, object]], saved: dict[str, Any], batch_size: int,
                   *, visual: dict[str, dict[int, tuple[str, ...]]] | None = None,
                   price_count: Callable[[str], int] | None = None,
                   route_review: Callable[[int], tuple[int, int]] | None = None,
                   granularity: str = "balanced") -> dict[str, Any]:
    factors = granularity_estimate_factors(granularity)
    budget = runtime.input_budget
    # Before extraction the full route remains possible. Only completed outlines skip this reserve.
    outlined = saved.get("overview_route") == "reference" and saved.get("global_map") and not remaining
    overview_count = 0 if outlined else len(overview_groups(chunks, runtime.count_tokens, budget))
    overview = max(0, overview_count - len(saved.get("overview_complete", {})))
    # Summary reduction levels depend on the actual generated maps. Count their
    # maximum requested size here; no paid call is made by the estimate.
    map_size = map_limit(budget)
    fan_in = max(2, budget // (3 * (map_size + 512)))
    synthesis = 0
    count = overview_count
    if saved.get("maps") and not overview:
        maps = saved["maps"]
        # Existing full source maps are preserved, but only their bounded
        # syntheses recur in interpretation/review. Price the first contraction
        # from the actual saved window sizes, not the original window count.
        count = len(reduction_groups(maps, runtime.count_tokens, budget // 3))
        synthesis = count if len(maps) > 1 or runtime.count_tokens(maps[0]) > map_size else 0
    while count > 1:
        count = math.ceil(count / fan_in)
        synthesis += count
    if saved.get("global_map") and runtime.count_tokens(saved["global_map"]) <= map_size:
        synthesis = 0
    extract = len(extraction_groups(chunks, remaining, runtime.count_tokens, budget, batch_size, visual))
    measure = price_count or runtime.count_tokens
    source_views = [encoded(chunk_view(c)) for c in chunks]
    source = sum(measure(view) for view in source_views)
    pending = sum(measure(encoded(chunk_view(c))) for c in remaining)
    expected_notes = int(source * factors.note_ratio)
    # Keep the existing conservative call plan independent of pricing units.
    planning_source = sum(len(view.encode()) for view in source_views)
    planning_notes = int(planning_source * factors.note_ratio)
    known_notes = [note for plan in saved.get("plans", {}).values() for note in plan.get("notes", [])]
    if known_notes:
        expected_notes = max(expected_notes, measure(encoded(known_notes)))
        planning_notes = max(planning_notes, len(encoded(known_notes).encode()))
    note_maps = math.ceil(planning_notes / max(1, budget // 3)) + 1 if not saved.get("notes_map") else 0
    planned_reviews = math.ceil((2 * planning_source + planning_notes) / max(1, budget // 3))
    if known_notes and saved.get("review_size_limit"):
        planned_reviews = max(planned_reviews, math.ceil(len(known_notes) / max(1, saved["review_size_limit"])))
    valid_reviews = len(saved.get("reviewed_groups", {})) if saved.get("review_quality_version") == REVIEW_QUALITY_VERSION else 0
    review = max(0, planned_reviews - valid_reviews)
    if known_notes and not remaining and (saved.get("review_size_limit") or saved.get("review_range_limits")):
        review = _unfinished_reviews(saved, len(known_notes), planned_reviews)
    review, specialist = route_review(review) if route_review else (review, 0)
    review_source = math.ceil(2 * source * review / max(1, review + specialist))
    calls = overview + synthesis + extract + note_maps + review
    schema = interpretation_schema(1, dimensions)
    # Full source maps stay in checkpoints. Only the two contracted navigation
    # maps recur in interpretation/review; originals remain separately priced.
    frame = 2 * measure(runtime.instructions) + 3 * measure(encoded(schema)) + 2 * map_size + 2048
    repeated = calls * frame
    inputs = 2 * pending + (source if overview else 0) + review_source + expected_notes * bool(note_maps) + repeated + 4000 * review
    return {"planned_calls": calls, "memory_restore_calls": 0, "input_token_bound": inputs,
            "_review_frame": frame + 4000,
            "evidence_round_calls": MAX_EVIDENCE_ROUNDS * review,
            "evidence_input_token_bound": MAX_EVIDENCE_ROUNDS * review * budget,
            "evidence_output_token_bound": MAX_EVIDENCE_ROUNDS * review * 16384,
            "output_tokens_assumed": int(pending * factors.note_ratio) + map_size * (overview + synthesis + note_maps) + 512 * (extract + review),
            "output_token_bound": 8192 * (overview + synthesis + note_maps) + 16384 * (extract + review),
            "reading_engine": "semantic", "phase_calls": {"overview": overview + synthesis, "interpretation": extract,
                                                            "joint_map": note_maps, "review": review}}


def independent_work(chunks: list[dict[str, object]], saved: dict[str, Any], revision: str,
                     *, granularity: str | None = None) -> tuple[set[str], set[str], int]:
    """Price the same chosen occurrences and outstanding findings as the reader."""
    from collections import Counter
    from backend.domains.llm_wiki.chunking import records
    from backend.domains.llm_wiki.review_selection import passage_key, passage_occurrence, selected_passages
    from backend.domains.llm_wiki.front_matter import omitted_cover_ids
    selected = selected_passages(chunks, saved, granularity)
    counts = Counter(passage_key(s) for c in chunks for s in records(c["segments"]))
    receipts = saved.get("independent_reviews", {}) if saved.get("independent_revision") == revision else {}
    pending = saved.get("pending_audits", {})
    # The independent pass excludes these exact occurrences while joint
    # confirmation is blocked. Other occurrences may share the same segment.
    held = {occurrence for key, group in saved.get("pending_review_groups", {}).items()
            if group.get("manual_review_key") == key for occurrence in group.get("passages", {})}
    remaining: set[str] = set()
    outstanding: set[str] = set()
    targeted = 0
    for chunk in chunks:
        cover = omitted_cover_ids(chunk, saved.get("plans", {}).get(str(chunk["id"]), {}))
        for source in records(chunk["segments"]):
            if str(source["id"]) in cover:
                continue
            key = passage_key(source)
            occurrence = passage_occurrence(chunk, source)
            if occurrence in held:
                continue
            receipt = occurrence if counts[key] > 1 else key
            if (key in selected and receipt not in receipts) or occurrence in pending:
                remaining.add(key)
                outstanding.add(occurrence)
                targeted += int(occurrence in pending)
    return remaining, outstanding, targeted


@dataclass(frozen=True)
class AuditPlan:
    calls: int
    inputs: int
    outputs: int
    correction_inputs: int
    correction_outputs: int
    samples: int
    observed_usd: float
    observed_inputs: int
    observed_outputs: int
    original_inputs: int
    contingency_inputs: int
    contingency_outputs: int


def independent_estimate(reviewer: Any, count: Callable[[str], int], passages: int, targeted: int,
                         extra: int, synthesis: int, typical: int,
                         *, granularity: str = "balanced", history: tuple[Observation, ...] = ()) -> AuditPlan:
    """Count shared framing once per group, but price the evidence for every selected primary."""
    from backend.domains.llm_wiki.audit_corrections import MAX_CORRECTION_BATCH_SIZE
    factors = granularity_estimate_factors(granularity)
    framing = count(reviewer.instructions) + 4096
    material = 6 * typical
    capacity = max(1, (reviewer.input_budget - framing) // max(material, 1))
    size = max(1, min(getattr(reviewer, "audit_batch_size", 1), capacity))
    grouped = max(0, passages - targeted)
    batches = math.ceil(grouped / size)
    # Fresh grouped audits may uncover findings that need a correction.
    escalation = math.ceil(grouped * factors.review_escalation_rate) if size > 1 else 0
    repairs = targeted + escalation
    corrections = math.ceil(repairs / min(MAX_CORRECTION_BATCH_SIZE, size))
    calls = batches + corrections + extra + synthesis
    inputs = calls * framing + (passages + extra + escalation) * material
    # The last synthesis also reads the assessments and their source quotations.
    inputs += synthesis * (material + 128 * passages)
    base_outputs = (128 if size > 1 else 768) * grouped + 768 * (repairs + extra + synthesis)
    outputs = int(round(base_outputs * factors.review_output_factor))
    correction_inputs = corrections * framing + repairs * material
    correction_outputs = min(outputs, round(768 * repairs * factors.review_output_factor))
    # Calibrate only full groups of the same size. Partial groups, corrections,
    # split passages and synthesis retain their own independent allowances.
    kind = "audit" if getattr(reviewer, "audit_batch_size", 1) > 1 else "single"
    comparable = [r for r in history if r.phase == kind and r.size == size]
    full = grouped // size
    n = len(comparable) if full and len(comparable) >= 5 else 0
    weight = min(.75, n / (n + 5))
    scale = full * weight / max(n, 1)
    measured_in = math.ceil(sum(r.inputs for r in comparable) * scale)
    measured_out = math.ceil(sum(r.outputs for r in comparable) * scale)
    spent = sum(r.cost for r in comparable) * scale
    original = inputs
    inputs += measured_in - int(full * (framing + size * material) * weight)
    outputs += measured_out - int(full * size * (128 if size > 1 else 768) * factors.review_output_factor * weight)
    # Pending repairs are known work. Only additional groups and material are speculative.
    known_groups = math.ceil(targeted / min(MAX_CORRECTION_BATCH_SIZE, size))
    contingency_inputs = (corrections - known_groups) * framing + escalation * material
    contingency_outputs = round(768 * escalation * factors.review_output_factor)
    return AuditPlan(calls, inputs, outputs, correction_inputs, correction_outputs, n, spent, measured_in, measured_out, original,
                     contingency_inputs, contingency_outputs)
