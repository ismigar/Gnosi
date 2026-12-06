"""Reading granularity modes, consolidation targets, and reviewer guidance."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

ReadingGranularity = Literal["essential", "balanced", "exhaustive"]

DEFAULT_GRANULARITY: ReadingGranularity = "balanced"
VALID_GRANULARITIES: tuple[ReadingGranularity, ...] = ("essential", "balanced", "exhaustive")


@dataclass(frozen=True)
class GranularityEstimateFactors:
    """Offline planning multipliers aligned with each granularity mode's extraction density."""

    note_ratio: float
    review_flag_factor: float
    review_escalation_rate: float
    review_output_factor: float


_ESTIMATE_FACTORS: dict[ReadingGranularity, GranularityEstimateFactors] = {
    "essential": GranularityEstimateFactors(
        note_ratio=0.18,
        review_flag_factor=0.50,
        review_escalation_rate=0.14,
        review_output_factor=0.75,
    ),
    "balanced": GranularityEstimateFactors(
        note_ratio=0.50,
        review_flag_factor=1.00,
        review_escalation_rate=0.28,
        review_output_factor=1.00,
    ),
    "exhaustive": GranularityEstimateFactors(
        note_ratio=0.85,
        review_flag_factor=1.50,
        review_escalation_rate=0.45,
        review_output_factor=1.35,
    ),
}

_GRANULARITY_INSTRUCTIONS: dict[ReadingGranularity, str] = {
    "essential": (
        "Granularity: essential (HIGH CONSOLIDATION). Extract ONLY the core theses, overarching frameworks, and key "
        "conclusions of each section — target at most 0 to 1 note per section/chunk (~5-15% of body passages). "
        "Most passages (85-95%) MUST return notes: [] with a 2-4 word omission tag (for example, 'Supporting example', "
        "'Consolidated: section thesis', or 'Transition'). NEVER write full sentences in reason for omitted passages. "
        "NEVER create separate notes for individual list items, myths, anecdotes, case studies, "
        "metaphors, exercises, rhetorical questions, or restatements. Keep each note to 1-2 focused exact quotes."
    ),
    "balanced": (
        "Granularity: balanced (CONCEPT-LEVEL CONSOLIDATION). Extract ONE cohesive autonomous note per distinct "
        "concept or framework in the section — target roughly 1 to 2 notes per section/chunk (~15-30% of body "
        "passages), NEVER one note per paragraph. Whenever consecutive paragraphs develop one idea, enumerate "
        "related items (such as a list of myths, steps, symptoms, or rules), or present anecdotes, case studies, "
        "or metaphors illustrating a principle, synthesize them into ONE comprehensive note anchored on the primary "
        "passage introducing the concept (citing 1-3 focused exact quotes, including sibling passages when helpful) "
        "and return notes: [] on all absorbed supporting, list, transitional, or illustrative passages with a 2-4 word "
        "omission tag naming the covering concept (e.g. 'Consolidated: <concept>' or 'Supporting example'); never write "
        "full sentences in reason."
    ),
    "exhaustive": (
        "Granularity: exhaustive (MAXIMUM DETAIL). Extract every distinct substantive claim, nuance, qualification, "
        "and evidence-bearing passage as its own atomic reading note (~65-90% of body passages), omitting only "
        "non-substantive filler, boilerplate, or pure transitions. Keep each note to 1-4 focused exact quotes."
    ),
}

_GRANULARITY_REVIEW_INSTRUCTIONS: dict[ReadingGranularity, str] = {
    "essential": (
        " Respect essential granularity: omitting supporting elaborations, examples, anecdotes, case studies, "
        "individual list items, or restatements that are not standalone core theses (or are absorbed into a section "
        "thesis note) is expected and valid; do not reject such omissions as missing ideas."
    ),
    "balanced": (
        " Respect balanced granularity: omitting supporting elaborations, anecdotes, case studies, individual list "
        "items, or restatements that are consolidated into a sibling concept note in the same section is expected "
        "and valid; do not force paragraph-by-paragraph splitting."
    ),
    "exhaustive": (
        " Respect exhaustive granularity: preserve every distinct substantive claim, nuance, and qualification "
        "supported by the primary passage."
    ),
}


def normalize_granularity(value: object) -> ReadingGranularity:
    """Normalize an incoming granularity value to a valid ReadingGranularity."""
    raw = str(value or "").strip().lower()
    if raw == "essential":
        return "essential"
    if raw == "exhaustive":
        return "exhaustive"
    return "balanced"


def granularity_instruction(granularity: ReadingGranularity) -> str:
    """Return the extraction prompt guidance for the selected reading granularity."""
    return _GRANULARITY_INSTRUCTIONS[normalize_granularity(granularity)]


def granularity_review_instruction(granularity: ReadingGranularity) -> str:
    """Return reviewer/repair guidance aligned with the selected reading granularity."""
    return _GRANULARITY_REVIEW_INSTRUCTIONS[normalize_granularity(granularity)]


def granularity_estimate_factors(granularity: object) -> GranularityEstimateFactors:
    """Return offline cost-planning multipliers for the selected reading granularity."""
    return _ESTIMATE_FACTORS[normalize_granularity(granularity)]
