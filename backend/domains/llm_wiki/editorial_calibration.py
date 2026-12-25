"""Conservative triage, never a publication decision or a replacement for source checks."""
from __future__ import annotations

from dataclasses import dataclass
import re
import unicodedata

from .claim_alignment import incompatible
from .editorial_evidence import Evidence, Row
from .editorial_inventory import structural_match
from .reading_identity import canonical_hash


@dataclass(frozen=True)
class Retention:
    """An individual, source-bound comparison imported from a trusted review archive."""
    key: str
    retained: bool
    prompt: str


def binding(tools: Evidence, draft: Row, note: Row, idea: Row, language: str) -> str:
    return canonical_hash(["retention-1", tools.digest, language, canonical_hash(draft),
                           canonical_hash(note), idea["id"], idea["text"]])


def _surface(text: str) -> str:
    # Preserve case, accents, numbers, units, punctuation and logical operators.
    return " ".join(unicodedata.normalize("NFC", text).split())


def calibrate(tools: Evidence, drafts: list[Row], notes: list[Row], ideas: list[Row],
              language: str, receipts: tuple[Retention, ...]) -> None:
    votes: dict[str, set[Retention]] = {}
    for vote in receipts:
        votes.setdefault(vote.key, set()).add(vote)
    sentences = [{_surface(s) for s in re.split(r"(?<=[.!?])\s+|\n+", note["body_md"])} for note in notes]
    for idea in ideas:
        if idea["status"] != "unverified" or len(idea["candidates"]) != 1:
            continue
        i = idea["candidates"][0]
        note = notes[i]
        draft = drafts[idea["draft"]]
        text = idea["text"]
        if (note.get("review_status") == "pending" or note.get("claim_findings")
                or tools.issue(draft) or tools.issue(note)):
            continue
        key = binding(tools, draft, note, idea, language)
        evidence = votes.get(key, set())
        if not structural_match(text, note["body_md"]):
            idea["conflict"] = True
            continue
        if evidence:
            if len(evidence) != 1:
                idea["conflict"] = True
                continue
            vote = next(iter(evidence))
            if vote.retained is not True or not re.fullmatch("[0-9a-f]{64}", vote.prompt):
                idea["conflict"] = True
                continue
            if incompatible(text, [note["body_md"]]) or incompatible(note["body_md"], [text]):
                idea["conflict"] = True
                continue
            idea.update(status="prior_review", receipt=vote.prompt, comparison=key)
        elif _surface(text) in sentences[i] and _surface(text):
            idea["status"] = "formatting"
