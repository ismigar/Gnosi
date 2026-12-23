"""Refuse lossy rewrites before the two original managed notes are discarded."""
from typing import Any

from .chunking import records
from .claim_final import check_final_notes
from .note_language import mismatched_fields
from .reading_coherence import coherence_observations
from .reading_quality import prose_issues
from .running_head import cited_segment
from .semantic_context import terms
from .synthesis_grounding import supported_note


Row = dict[str, Any]


def _anchors(note: Row) -> set[tuple[object, str]]:
    return {(c.get("segment_id"), " ".join(str(c.get("quote", "")).split()))
            for c in records(note.get("citations"))}


def rollback_required(pair: list[Row], merged: Row, notes: list[Row],
                      origins: list[Row], language: str) -> bool:
    """Retain the original pair only for an independently evidenced missing idea."""
    left, right = pair
    keys = [n.get("managed_key") for n in pair]
    if not all(keys) or len(set(keys)) != 2 or any(
        sum(n.get("managed_key") == key for n in notes) != 1 for key in keys
    ):
        return False
    if left["title"].casefold() == right["title"].casefold() or _anchors(left) & _anchors(right):
        return False
    if any(n.get("review_status") == "pending" or n.get("source_limitations") for n in pair):
        return False
    remaining = [n for n in notes if n is not left and n is not right] + [merged]
    for original in pair:
        if not (bound := cited_segment(original, origins)):
            return False
        origin, segment = bound
        if not origin.get("origin_id") or origin["origin_id"] != original.get("origin_id"):
            return False
        if (not original["body_md"].strip() or mismatched_fields(original, language)
                or prose_issues(original, [segment], language)
                or not supported_note(original["body_md"], [dict(original, body_md="")], language)):
            return False
    warnings: list[str] = []
    check_final_notes([dict(n) for n in pair], warnings, language, origins=origins)
    if warnings or coherence_observations(notes, language):
        return False
    for original in pair:
        words = terms(original["body_md"])
        if len(words) < 4:
            continue
        # A citation can survive while the entire claim disappears. Conversely
        # retained verbatim prose must remain linked to its own evidence.
        if (original["body_md"] in merged["body_md"]
                and not _anchors(original) & _anchors(merged)):
            return True
        if all(len(words - terms(n["body_md"])) >= 3 and
               len(words & terms(n["body_md"])) * 2 < len(words) for n in remaining):
            return True
    return False
