"""Limit incremental draft reuse to changes independent of the cited claim."""
from __future__ import annotations

import re
from typing import Any

from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.domains.llm_wiki.review_risk import _SIGNAL
from backend.domains.llm_wiki.technical_terms import retrieval_terms

Row = dict[str, Any]
_REVISION = re.compile(
    r"\b(?:concl\w*|correct\w*|correg\w*|errat\w*|revis\w*|withdraw\w*|wrong|false|fals\w*|"
    r"faux|invalid\w*|supersed\w*|instead|however|però|pero|mais|only|només|si|if)\b", re.I)


def _position(segment: Row) -> str:
    return canonical_hash({k: v for k, v in segment.items() if k not in ("id", "text")})


def added_context(saved: Row, segments: list[Row]) -> set[str] | None:
    """Compare the whole document, including a conclusion absent from retrieval.

    Uncertain provenance, deletions and changed assertions require fresh
    interpretation. Allow spacing edits or independent sentence additions.
    """
    prior: dict[str, str] = {}
    for plan in saved["plans"].values():
        primary = {row["segment_id"] for row in plan["coverage"]}
        for source in records(plan["evidence_segments"]):
            if source["id"] in primary and "origin_label" in source:
                key = _position(source)
                if prior.setdefault(key, str(source["text"])) != source["text"]:
                    return None
    if len(prior) != len(segments):
        return None
    added: set[str] = set()
    for current in segments:
        old = " ".join(prior.pop(_position(current), "").split())
        new = " ".join(current["text"].split())
        if old == new and old:
            continue
        if not old.endswith((".", "!", "?")) or not new.startswith(old + " "):
            return None
        tail = new[len(old):].strip()
        if (_SIGNAL.search(tail) or _REVISION.search(tail) or re.search(r"\d", tail)
                or not tail.endswith((".", "!", "?"))):
            return None
        terms = retrieval_terms(tail)
        if not terms:
            return None
        added.update(terms)
    return added


def self_contained(note: Row, added: set[str] | None) -> bool:
    """The draft is only a candidate for new joint and independent review."""
    if added is None or note.get("source_limitations") or note.get("review_status") == "pending":
        return False
    quote = " ".join(c["quote"] for c in note["citations"])
    prose = note["title"] + " " + note["body_md"]
    def signals(text: str) -> set[str]:
        return {m[0].casefold().removesuffix("s") for m in _SIGNAL.finditer(text)}


    if re.search(r"\d", prose) or signals(prose) - signals(quote):
        return False
    support = retrieval_terms(quote)
    if added & support:
        return False
    words = retrieval_terms(prose)
    # Permit the narrow noun/verb inflection in "claim" vs "claims".
    return len(words & support) >= 2 and all(w in support or w + "s" in support for w in words)
