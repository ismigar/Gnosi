"""Revalidate a separate, explicitly edited PDF trial. Never resume or publish a job."""
from __future__ import annotations

from collections import Counter
import hashlib
from pathlib import Path
from typing import Any

from backend.domains.llm_wiki import resource_thesis, synthesis_grounding as grounding
from backend.domains.llm_wiki.claim_final import check_final_notes
from backend.domains.llm_wiki.reading_coherence import coherence_observations
from backend.domains.llm_wiki.reading_contracts import validate_notes
from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.domains.llm_wiki.reading_quality import prose_issues
from backend.services.llm_wiki_pdf_annotations import _reading_citation_geometry

Row = dict[str, Any]


def _revision(edit: Row, originals: list[Row], pages: dict[int, Row]) -> Row:
    citations = []
    for item in edit["citations"]:
        if type(item["page"]) is not int or item["page"] not in pages:
            raise ValueError("Outside sample")
        segment = pages[item["page"]]
        quote = item["quote"]
        if not quote.strip() or segment["text"].count(quote) != 1:
            raise ValueError("Missing or ambiguous quotation")
        citations.append(dict(segment_id=segment["id"], locator=dict(segment["locator"]), quote=quote))
    bound = {c["segment_id"] for c in citations}
    if not edit["replaces"] or not edit["reason"].strip() or not citations:
        raise ValueError("Missing editorial decision or evidence")
    for pos in edit["replaces"]:
        original = originals[pos-1]
        if original.get("review_status") == "pending":
            disputed = original.get("claim_findings") or ("title", "body_md")
            for field in disputed:
                if edit[field].strip() == original[field].strip():
                    raise ValueError(f"Unchanged pending field {field} in note {pos}")
        if not bound.intersection(c["segment_id"] for c in original["citations"]):
            raise ValueError("Revision lost its source passage")
    return dict(title=edit["title"].strip(), body_md=edit["body_md"].strip(),
                source_segment_id=citations[0]["segment_id"], citations=citations)


def _summary_issues(answer: Row, notes: list[Row], findings: list[Row]) -> list[str]:
    summary = answer["summary"]
    if not resource_thesis.extract(summary):
        return ["incomplete thesis"]
    cited = {(c["locator"]["page"], c["quote"]) for n in notes for c in n["citations"]}
    if any((f["page"], f["quote"]) not in cited for f in findings):
        raise ValueError("Unverified synthesis evidence")
    selected = grounding.links(answer, len(findings))
    if len(selected) != len(grounding._pieces(summary)[1]):
        return ["unlinked synthesis sentence"]
    conflicts = grounding.disputes(answer, findings, [({}, {"notes": notes})])
    issues = [f"disputed sentence {number}" for number, _, _ in conflicts]
    if not grounding.supported_saved(summary, notes):
        issues.append("unsupported saved synthesis")
    return issues


def revalidate(plan: Row, edition: Row, origin: Row, pdf: Path, digest: str, language: str) -> Row:
    """Check all revisions together, including merges. Keep the original flags intact."""
    if origin["kind"] != "pdf" or edition["pdf_sha256"] != digest or hashlib.sha256(pdf.read_bytes()).hexdigest() != digest:
        raise ValueError("Source PDF changed")
    if edition["plan_hash"] != canonical_hash(plan) or edition["origin_hash"] != canonical_hash(origin):
        raise ValueError("Stale edition")
    segments = origin["segments"]
    pages = {s["locator"]["page"]: s for s in segments}
    if len(pages) != len(segments) or len({s["id"] for s in segments}) != len(segments):
        raise ValueError("Expected one segment per trial page")
    positions = [pos for edit in edition["edits"] for pos in edit["replaces"]]
    if not positions or any(type(i) is not int for i in positions) or (
            sorted(positions) != list(range(1, len(plan["notes"])+1))):
        raise ValueError("Account for every original note exactly once")
    notes = [_revision(edit, plan["notes"], pages) for edit in edition["edits"]]
    validate_notes(dict(notes=notes, coverage=edition["coverage"]), segments, segments)
    source = dict(origin, _annotation_pdf_path=str(pdf), _annotation_pdf_sha256=digest,
                  _annotation_source_uri="Library/Book.pdf")
    groups, resolved, _ = _reading_citation_geometry(notes, [source])
    if len(groups) != len(notes) or any(len(group) != len(note["citations"]) or not set(group) <= resolved
                                        for group, note in zip(groups, notes)):
        raise ValueError("Unverified PDF geometry")
    issues = coherence_observations(notes, language)
    check_final_notes(notes, issues, language, origins=[source])
    for field in ("title", "body_md"):
        if any(n > 1 for n in Counter(note[field].casefold() for note in notes).values()):
            issues.append("duplicate " + field)
    for i, note in enumerate(notes, 1):
        issues.extend(prose_issues(note, segments, language))
        if not grounding.supported_note(note["body_md"], [note], language):
            issues.append(f"unsupported note {i}")
    issues.extend(_summary_issues(edition["answer"], notes, edition["findings"]))
    return dict(notes=notes, issues=issues, edition_hash=canonical_hash(edition),
                pending_originals=[i for i, n in enumerate(plan["notes"], 1) if n.get("review_status") == "pending"],
                automatic_approval=False)
