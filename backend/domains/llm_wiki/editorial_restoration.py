"""Local, reversible recovery proposals for individually verified coverage gaps."""
from __future__ import annotations

import re

from .claim_alignment import terms
from .claim_final import check_final_notes
from .editorial_evidence import Evidence, Row
from .note_language import mismatched_fields
from .reading_coherence import coherence_observations
from .reading_quality import prose_issues
from .synthesis_grounding import supported_note


def propose(notes: list[Row], pos: int, text: str, quote: str, tools: Evidence,
            language: str, *, support: str, coverage: str) -> tuple[Row | None, str]:
    """Append only source-backed draft prose, never the judge's reasoning."""
    if support != "supported" or coverage not in {"missing", "partial"}:
        return None, "unverified"
    if (not text.strip() or not text.endswith((".", "!", "?")) or not quote.strip()
            or any(t in text for t in ("\0", "://", "[[", "]]", "<", ">", "\n", "[ids:"))):
        return None, "fragment"
    note = notes[pos]
    if tools.issue(note) or note.get("review_status") == "pending" or note.get("claim_findings"):
        return None, "pending"
    locations = [s for k, s in tools.segments.items() if k not in tools.ambiguous and quote in s["text"]]
    if len(locations) != 1 or locations[0]["text"].count(quote) != 1:
        return None, "ambiguous_source"
    segment = locations[0]
    if segment["id"] not in {c["segment_id"] for c in note["citations"]}:
        return None, "other_passage"
    citation = dict(segment_id=segment["id"], locator=segment["locator"], quote=quote)
    cites = list(note["citations"])
    if citation not in cites:
        cites.append(citation)
    body = note["body_md"]
    if any(text.casefold() in n["body_md"].casefold() for n in notes):
        return None, "duplicate"
    if len(terms(text) - terms(body)) < 2:
        return None, "overlap"
    if re.match(r"^(Aquesta?|Això|Aquest[es]+|Per això|Tanmateix|En canvi|Així)\b", text) and not (
            terms(text) & terms(re.split(r"(?<=[.!?])\s+", body.strip())[-1])):
        return None, "unbound"
    # Preserve the surrounding note and insert a detail after its referent.
    updated = dict(note, body_md=body + " " + text, citations=cites)
    if len(updated["body_md"]) > 1250:
        return None, "length"
    return _validate_proposal(notes, pos, updated, text, citation, segment, tools, language)


def _validate_proposal(notes: list[Row], pos: int, updated: Row, text: str, citation: Row,
                       segment: Row, tools: Evidence, language: str) -> tuple[Row | None, str]:
    note = notes[pos]
    cites = updated["citations"]
    # Isolate the sentence and its own quotation before checking the whole note.
    isolated = dict(note, body_md=text, citations=[citation], source_segment_id=segment["id"])
    if not supported_note(text, [isolated], language):
        # Some claims span adjacent, already cited sentences on this page.
        local = [c for c in cites if c["segment_id"] == segment["id"]]
        if not supported_note(text, [dict(isolated, citations=local)], language):
            return None, "unproven"
    if tools.issue(updated) or mismatched_fields(updated, language):
        return None, "invalid_note"
    issues = list(prose_issues(updated, [segment], language))
    check_final_notes([dict(updated)], issues, language)
    if issues or not supported_note(updated["body_md"], [updated], language):
        return None, "quality"
    trial = list(notes)
    trial[pos] = updated
    if coherence_observations(trial, language) != coherence_observations(notes, language):
        return None, "coherence"
    return updated, "proposed"


def audit_recovery(before: Row, after: Row, text: str, quote: str, tools: Evidence) -> str:
    """Veto an addition independently of the generator and its support score."""
    from .claim_alignment import incompatible
    from .editorial_inventory import structural_match

    if (tools.issue(before) or tools.issue(after) or not text.strip() or not quote.strip()
            or after["body_md"] != before["body_md"] + " " + text
            or any(c not in after["citations"] for c in before["citations"])
            or {k: v for k, v in before.items() if k not in {"citations", "body_md"}} !=
               {k: v for k, v in after.items() if k not in {"citations", "body_md"}}):
        return "changed_context"
    links = [c for c in after["citations"] if c["quote"] == quote]
    if (len(links) != 1 or links[0]["segment_id"] not in {c["segment_id"] for c in before["citations"]}
            or any(c not in before["citations"] and c not in links for c in after["citations"])):
        return "wrong_citation"
    if not structural_match(text, quote) or incompatible(text, [quote]):
        return "source_conflict"
    return ""
