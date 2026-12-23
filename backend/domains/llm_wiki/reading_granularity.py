"""Reading granularity modes, consolidation targets, and reviewer guidance."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal
from backend.domains.llm_wiki.reading_strength import STRENGTH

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
        "Granularity: balanced. Use the provisional global map and any section_maps to identify the question "
        "each section answers under its parent, including introductory prose. Technical batches never define ideas. "
        "A short section might yield 1 to 2 notes or none. Never one note per paragraph by default. "
        "Keep criteria separate if one can be met while another fails. For each independent answer, state the "
        "principle in the title and integrate reasons, examples, their connection and exceptions in the body. "
        "Use exact citations for all supporting passages. Revisit the map when an exception changes the rule."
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


# New interpretation receipts use decisions, not page or passage quotas.
_CLAIM_INSTRUCTIONS: dict[ReadingGranularity, str] = {
    "essential": (
        "Granularity: essential. Keep the central theses, overarching frameworks and key conclusions. "
        "Only keep an example or qualification separately if it changes a central conclusion."
    ),
    "balanced": (
        "Granularity: balanced. Extract the independently useful questions and answers in this source. "
        "Integrate supporting evidence, examples, steps and exceptions with the rule they explain. "
        "Separate criteria if one can hold while another fails."
    ),
    "exhaustive": (
        "Granularity: exhaustive. Retain every independently useful claim and qualification, "
        "including nuanced or conditional results. Keep evidence and repeated explanations with the claim "
        "they support; do not make a separate note simply because another passage states the same answer."
    ),
}


# Versioned selection guidance for fresh runs. Existing paid prompts are unchanged.
EDITORIAL_SELECTION = (
    " First separate what the author teaches from what merely illustrates it. An example's subject"
    " (including a worked exercise or a sample note) is not itself a finding of the source."
    " State the standalone answer the reader could reuse; include the example and its exact evidence"
    " with that answer when useful. Treat introductions and recaps as context or corroboration"
    " unless they add an answer, a new criterion, a counterexample, or an actionable qualification."
    " Test every proposed title: if removing this note and attaching its evidence elsewhere changes"
    " what the reader can explain, distinguish or do, keep the note; otherwise consolidate or omit."
    " Do not force a numerical target. When consolidating, point to the answer that preserves the"
    " substantive detail; a shared topic alone is never sufficient."
)

EDITORIAL_REVIEW = (
    " Assess coverage by independent reusable answers, not by the number of passages or notes."
    " An illustrated fact or recap does not need its own note when the decision it supports is already"
    " explained and cited. Check that the retained note preserves the concrete condition or nuance;"
    " reinstate any recoverable distinct conclusion or qualification that would otherwise be lost."
)


def normalize_granularity(value: object) -> ReadingGranularity:
    """Normalize an incoming granularity value to a valid ReadingGranularity."""
    raw = str(value or "").strip().lower()
    if raw == "essential":
        return "essential"
    if raw == "exhaustive":
        return "exhaustive"
    return "balanced"


def granularity_instruction(granularity: ReadingGranularity, *, claim_memory: bool = False) -> str:
    """Return the extraction prompt guidance for the selected reading granularity."""
    policy = _CLAIM_INSTRUCTIONS if claim_memory else _GRANULARITY_INSTRUCTIONS
    return policy[normalize_granularity(granularity)] + STRENGTH


def granularity_review_instruction(granularity: ReadingGranularity) -> str:
    """Return reviewer/repair guidance aligned with the selected reading granularity."""
    return _GRANULARITY_REVIEW_INSTRUCTIONS[normalize_granularity(granularity)] + STRENGTH


def granularity_estimate_factors(granularity: object) -> GranularityEstimateFactors:
    """Return offline cost-planning multipliers for the selected reading granularity."""
    return _ESTIMATE_FACTORS[normalize_granularity(granularity)]
