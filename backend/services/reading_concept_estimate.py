"""Offline cost and call-count estimate for the 3-phase concept-centered reading engine."""
from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

from backend.domains.llm_wiki.concept_reading import build_chapter_windows
from backend.domains.llm_wiki.reading_granularity import normalize_granularity

_IDEAS_PER_WINDOW: dict[str, int] = {
    "essential": 2,
    "balanced": 6,
    "exhaustive": 12,
}
_CONSOLIDATION_RATIO: dict[str, float] = {
    "essential": 0.55,
    "balanced": 0.60,
    "exhaustive": 0.75,
}
_DRAFT_BATCH_SIZE = 6
_REVIEW_BATCH_SIZE = 6


def concept_phase_estimate(
    runtime: Any,
    origins: list[dict[str, object]],
    *,
    reviewer: Any | None = None,
    price_count: Callable[[str], int] | None = None,
    granularity: str = "balanced",
) -> dict[str, Any]:
    """Forecast calls and token bounds for Phase 1 (chapters), Phase 2 (global), and Phase 3 (draft+review)."""
    mode = normalize_granularity(granularity)
    windows, spans_by_id = build_chapter_windows(origins, input_budget=runtime.input_budget)
    measure = price_count or runtime.count_tokens
    source_tokens = sum(measure(span.text) for span in spans_by_id.values())
    window_count = max(1, len(windows))

    # Phase 1: 1 call per chapter/major-section window with compact [S_id | p. X] framing.
    phase1_calls = window_count
    phase1_framing = 900
    phase1_input = source_tokens + phase1_calls * (phase1_framing + 250)
    expected_candidates = max(1, window_count * _IDEAS_PER_WINDOW[mode])
    phase1_output_assumed = expected_candidates * 260 + phase1_calls * 220
    phase1_output_bound = phase1_calls * 8_192

    # Phase 2: 1 global editorial architecture call over all candidate ideas.
    phase2_calls = 1
    phase2_input = 1_400 + expected_candidates * 240 + window_count * 120
    expected_final_notes = max(1, math.ceil(expected_candidates * _CONSOLIDATION_RATIO[mode]))
    phase2_output_assumed = 400 + expected_final_notes * 140
    phase2_output_bound = 8_192

    # Phase 3a: Autonomous drafting in batches of 6 note plans with referenced passages.
    draft_batches = max(1, math.ceil(expected_final_notes / _DRAFT_BATCH_SIZE))
    cited_fraction = 0.45 if mode == "essential" else (0.70 if mode == "balanced" else 0.90)
    phase3a_input = int(source_tokens * cited_fraction) + draft_batches * 1_600 + expected_final_notes * 180
    phase3a_output_assumed = expected_final_notes * 720
    phase3a_output_bound = draft_batches * 8_192

    # Phase 3b: Optional high-level semantic fidelity review (1 pass per 6 notes).
    visual_page_tokens = 0
    if reviewer is not None and any(str(o.get("kind") or "").lower() == "pdf" for o in origins):
        pdf_pages = len({
            (span.origin_id, span.locator.get("page"))
            for span in spans_by_id.values()
            if isinstance(span.locator.get("page"), int)
        })
        visual_page_tokens = min(12, max(1, pdf_pages // 15)) * 1_200
    review_batches = max(1, math.ceil(expected_final_notes / _REVIEW_BATCH_SIZE)) if reviewer is not None else 0
    phase3b_input = (
        int(source_tokens * cited_fraction) + phase3a_output_assumed + review_batches * 1_200 + visual_page_tokens
        if reviewer is not None
        else 0
    )
    phase3b_output_assumed = expected_final_notes * 180 if reviewer is not None else 0
    phase3b_output_bound = review_batches * 4_096

    reader_calls = phase1_calls
    editor_calls = phase2_calls + draft_batches + review_batches
    reader_input = phase1_input
    reader_output_assumed = phase1_output_assumed
    reader_output_bound = phase1_output_bound

    editor_input = phase2_input + phase3a_input + phase3b_input
    editor_output_assumed = phase2_output_assumed + phase3a_output_assumed + phase3b_output_assumed
    editor_output_bound = phase2_output_bound + phase3a_output_bound + phase3b_output_bound

    if reviewer is None:
        return {
            "reading_engine": "semantic",
            "reading_strategy": "concept",
            "planned_calls": reader_calls + editor_calls,
            "input_token_bound": reader_input + editor_input,
            "output_tokens_assumed": reader_output_assumed + editor_output_assumed,
            "output_token_bound": reader_output_bound + editor_output_bound,
            "evidence_input_token_bound": int((reader_input + editor_input) * 0.15),
            "evidence_output_token_bound": int((reader_output_assumed + editor_output_assumed) * 0.25),
            "phase_calls": {
                "overview": 0,
                "interpretation": phase1_calls,
                "review": phase2_calls + draft_batches,
            },
            "expected_notes": expected_final_notes,
            "window_count": window_count,
        }

    return {
        "reading_engine": "semantic",
        "reading_strategy": "concept",
        "planned_calls": reader_calls,
        "input_token_bound": reader_input,
        "output_tokens_assumed": reader_output_assumed,
        "output_token_bound": reader_output_bound,
        "evidence_input_token_bound": int(reader_input * 0.15),
        "evidence_output_token_bound": int(reader_output_assumed * 0.25),
        "editor_calls": editor_calls,
        "editor_input": editor_input,
        "editor_output_assumed": editor_output_assumed,
        "editor_output_bound": editor_output_bound,
        "phase_calls": {
            "overview": 0,
            "interpretation": phase1_calls,
            "review": draft_batches,
            "independent_review": phase2_calls + review_batches,
        },
        "expected_notes": expected_final_notes,
        "window_count": window_count,
    }
