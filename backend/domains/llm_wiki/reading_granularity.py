"""Reading granularity modes and prompt guidance for LLM Wiki ingestion."""

from __future__ import annotations

from typing import Literal

ReadingGranularity = Literal["essential", "balanced", "exhaustive"]

DEFAULT_GRANULARITY: ReadingGranularity = "balanced"
VALID_GRANULARITIES: tuple[ReadingGranularity, ...] = ("essential", "balanced", "exhaustive")

_GRANULARITY_INSTRUCTIONS: dict[ReadingGranularity, str] = {
    "essential": (
        "Granularity: essential. Extract ONLY the core theses, conceptual frameworks, and key conclusions of this section. "
        "Consolidate multi-paragraph arguments into a single autonomous note anchored on the passage that states the main idea, "
        "and omit illustrative anecdotes, repetitive restatements, transitions, and minor details with a concise omission reason "
        "(for example, explaining that the paragraph illustrates or develops an idea already captured in a sibling note)."
    ),
    "balanced": (
        "Granularity: balanced. Extract one autonomous note per distinct substantive idea or concept in this section, "
        "rather than one note per paragraph. When consecutive paragraphs develop, qualify, or illustrate the same idea, "
        "consolidate them into one cohesive note anchored on the primary passage that introduces the core claim "
        "(you may cite supporting sibling passages from the same section) and omit the absorbed supporting, transitional, "
        "or illustrative paragraphs with a concise omission reason stating which idea covers them."
    ),
    "exhaustive": (
        "Granularity: exhaustive. Preserve maximum conceptual detail: extract every distinct substantive claim, nuance, "
        "qualification, and evidence-bearing passage as its own atomic reading note, omitting only non-substantive filler "
        "or pure transitions."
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
    """Return the prompt guidance corresponding to the selected reading granularity."""
    return _GRANULARITY_INSTRUCTIONS[normalize_granularity(granularity)]
