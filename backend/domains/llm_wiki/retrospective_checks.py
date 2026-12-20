"""Route late observations by their source window, preserving mandatory review."""
from __future__ import annotations

from collections import defaultdict
import re
from typing import Any

from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.contextual_reading import fingerprint
from backend.domains.llm_wiki.review_selection import passage_key
from backend.domains.llm_wiki.semantic_context import retrieval_terms

_GLOBAL = re.compile(r"\b(entire (?:book|work|document)|whole (?:book|document)|all chapters|"
                     r"tot el (?:llibre|document)|tota l.obra|todo el libro|tout le livre)\b", re.I)
_NAVIGATION = re.compile(
    r"^(?:where (?:is|can i find)|on (?:és|trobo|puc trobar)|dónde (?:está|encuentro)|où (?:est|trouver)) "
    r"(?:(?:the|el|la|le) |l['’])?(?:index|índex|índice|table of contents|sumari|sommaire) "
    r"(?:for|of|de|per a|para|pour) (?:the )?$", re.I)
_STRUCTURE = re.compile(r"\b(structur\w*|estructur\w*|chapter order|missing chapter|ordre dels capítols)\b", re.I)


def _navigation_only(text: str) -> bool:
    # Exempt only a complete index lookup, never a compound question or an invalidation.
    text = " ".join(text.split()).removeprefix("¿").strip()
    match = _GLOBAL.search(text)
    return bool(match and text[match.end():].strip() in ("", "?", ".")
                and _NAVIGATION.fullmatch(text[:match.start()]))


def _windows(chunks: list[dict[str, Any]], span: int, observations: dict[str, Any]) -> dict[str, list[str]]:
    result = {}
    for start in range(len(chunks)):
        ids: list[object] = []
        keys: list[str] = []
        for chunk in chunks[start:start + span]:
            ids.append(chunk["id"])
            keys.extend(passage_key(s) for s in records(chunk.get("segments")))
            key = "semantic-extract-" + fingerprint(ids)[:20]
            if key in observations:
                result[key] = keys.copy()
    return result


def route(chunks: list[dict[str, Any]], state: dict[str, Any]) -> tuple[str, list[str]]:
    observations = state["observations"]
    windows = _windows(chunks, state.get("observation_span", 4), observations)
    index: dict[str, set[str]] = defaultdict(set)
    neighbours: dict[str, set[str]] = defaultdict(set)
    previous = None
    for chunk in chunks:
        for source in records(chunk.get("segments")):
            key = passage_key(source)
            neighbours[key].add(key)
            if previous and previous[0] == chunk.get("origin_id"):
                neighbours[key].add(previous[1])
                neighbours[previous[1]].add(key)
            previous = chunk.get("origin_id"), key
            for term in retrieval_terms(str(source["text"])):
                index[term].add(key)
    selected: set[str] = set()
    rebuild = False
    for batch, entry in observations.items():
        anchors = set(entry.get("review_passages", []))
        selected.update(anchors)
        for field in ("questions", "warnings", "contradictions"):
            for issue in entry.get(field, []):
                text = " ".join(str(issue).split())
                scores = {word: index[word] for word in retrieval_terms(text) if word in index}
                specific = [hits for hits in scores.values() if len(hits) <= max(3, len(neighbours) // 5)]
                related = set().union(*specific)
                navigation = field == "questions" and _navigation_only(text)
                if (_GLOBAL.search(text) and not navigation) or (field == "contradictions" and not related):
                    return "global", sorted(neighbours)
                rebuild |= bool(_STRUCTURE.search(text) or field == "contradictions")
                local = set(windows.get(batch, []))
                if not local and not related and not anchors:
                    return "global", sorted(neighbours)
                selected.update(local)
                selected.update(related)
    expanded = {near for key in selected for near in neighbours.get(key, {key})}
    return ("structural" if rebuild else "local"), sorted(expanded)
