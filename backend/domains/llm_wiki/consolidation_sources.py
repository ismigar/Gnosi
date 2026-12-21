"""Preserve source identity before and after draft consolidation."""
from __future__ import annotations

from collections import defaultdict
import re
from typing import Any

from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.reading_identity import canonical_hash


def unique_drafts(plan: dict[str, Any]) -> list[dict[str, object]]:
    """Compare complete records, including ordered citations, offsets and classification."""
    unique: dict[str, dict[str, object]] = {}
    for note in records(plan.get("notes")):
        unique.setdefault(canonical_hash(note), note)
    return list(unique.values())


def deduplicate(state: dict[str, Any]) -> None:
    for key, plan in state["plans"].items():
        notes = unique_drafts(plan)
        if len(notes) < len(records(plan.get("notes"))):
            counts = state.setdefault("duplicate_counts", {})
            counts[key] = counts.get(key, 0) + len(plan["notes"]) - len(notes)
            plan["notes"] = notes
            state["notes_map"] = None


def bind_absorbed(chunk: dict[str, Any], result: dict[str, Any], notes: list[dict[str, object]],
                  decision: dict[str, Any]) -> bool:
    """Reject ambiguous transfers. The auditor can follow one exact primary per absorbed passage."""
    sources = records(chunk.get("segments"))
    targets: dict[str, set[str]] = defaultdict(set)
    for merge in decision["merge"]:
        anchor = str(notes[merge["into"] - 1]["source_segment_id"])
        for index in merge["absorb"]:
            segment = str(notes[index - 1]["source_segment_id"])
            if segment != anchor:
                targets[segment].add(anchor)
    for segment, anchors in targets.items():
        if not chunk.get("origin_id") or len(anchors) != 1 or any(n["source_segment_id"] == segment for n in result["notes"]):
            return False
        anchor = next(iter(anchors))
        primary = [s for s in sources if s["id"] == anchor]
        original = [s for s in sources if s["id"] == segment]
        rows = [r for r in result.get("coverage", []) if r["segment_id"] == segment]
        if len(primary) != 1 or len(original) != 1 or len(rows) != 1:
            return False
        source = original[0]
        matches = [note for note in result["notes"] if note["source_segment_id"] == anchor and any(
            c["segment_id"] == segment and c.get("source_locator", source.get("locator")) == source.get("locator")
            and str(c["quote"]).strip() and str(c["quote"]) in str(source["text"]) for c in note["citations"])]
        if len(matches) != 1:
            return False
        rows[0].update(unit_anchor=[str(chunk["id"]), anchor, primary[0].get("locator")],
                       reason="Consolidated with the anchored note")
    return True


def _short_signals(text: str) -> set[str]:
    tokens = re.findall(r"\w+", text)
    # Ignore isolated function words only. Shared phrases, abbreviations,
    # numbers and even single-letter symbols can identify a common subject.
    articles = {"the", "a", "an", "of", "in", "to", "and", "el", "la", "els", "les", "de", "del",
                "en", "un", "una", "i", "y", "las", "los", "et", "le", "des", "du"}
    signals = {word.casefold() for word in tokens if word not in articles}
    signals.update(" ".join(pair).casefold() for pair in zip(tokens, tokens[1:]))
    return signals


def clearly_distinct(notes: list[dict[str, object]]) -> bool:
    """Bypass only well-grounded single-source drafts with disjoint vocabularies."""
    from backend.domains.llm_wiki.review_risk import high_risk
    from backend.domains.llm_wiki.semantic_context import terms
    seen: set[str] = set()
    sources: set[str] = set()
    for note in notes:
        source = str(note.get("source_segment_id") or "")
        citations = records(note.get("citations"))
        if not source or source in sources or len(citations) != 1 or citations[0].get("segment_id") != source:
            return False
        quote = str(citations[0].get("quote") or "")
        title = terms(str(note.get("title", "")))
        body = terms(str(note.get("body_md", "")))
        words = title | body | terms(quote)
        for text in (note.get("title"), note.get("body_md"), quote):
            words.update(_short_signals(str(text)))
        if (not title or len(body) < 3 or not (body & terms(quote)) or high_risk(quote, note)
                or seen & words or note.get("source_limitations")):
            return False
        seen.update(words)
        sources.add(source)
    return bool(notes)
