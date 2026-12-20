"""Route late observations by their source window, preserving mandatory review."""
from __future__ import annotations

from collections import defaultdict
import math
import re
from typing import Any

from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.contextual_reading import fingerprint
from backend.domains.llm_wiki.review_selection import passage_key
from backend.domains.llm_wiki.semantic_context import retrieval_terms
from backend.domains.llm_wiki.review_risk import _SIGNAL
from backend.domains.llm_wiki.source_structure import section_path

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


class _Index:
    def __init__(self, chunks: list[dict[str, Any]]) -> None:
        self.hits: dict[str, set[str]] = defaultdict(set)
        self.neighbours: dict[str, set[str]] = defaultdict(set)
        self.order: dict[str, int] = {}
        self.chapters: dict[str, tuple[str, str]] = {}
        self.risks: set[str] = set()
        self.specific: set[str] = set()
        previous = None
        for chunk in chunks:
            origin = str(chunk.get("origin_id", ""))
            for source in records(chunk.get("segments")):
                key = passage_key(source)
                self.order.setdefault(key, len(self.order))
                path = section_path(source.get("locator"))
                self.chapters[key] = origin, str(path[0]["key"]) if path else ""
                self.neighbours[key].add(key)
                if previous and previous[0] == origin:
                    self.neighbours[key].add(previous[1])
                    self.neighbours[previous[1]].add(key)
                previous = origin, key
                text = str(source["text"])
                if _SIGNAL.search(text):
                    self.risks.add(key)
                if any(c.isnumeric() for c in text) or _RESTRICTION.search(text):
                    self.specific.add(key)
                for term in retrieval_terms(text):
                    self.hits[term].add(key)

    def related(self, text: str, field: str) -> set[str]:
        matches = [self.hits[word] for word in sorted(retrieval_terms(text)) if word in self.hits]
        candidates: set[str] = set().union(*matches)
        # A warning or contradiction is evidence of a possible defect, never a sampling opportunity.
        if field != "questions" or _SIGNAL.search(text):
            return candidates
        scores: dict[str, float] = defaultdict(float)
        for hits in matches:
            for key in hits:
                scores[key] += 1 / len(hits)
        selected = candidates & self.risks
        for hits in matches:
            selected.update(self._representatives(hits, scores))
        return selected

    def _representatives(self, hits: set[str], scores: dict[str, float]) -> set[str]:
        # Fill a gradually growing sample, spreading ties over chapters and source order.
        ordered = sorted(hits, key=self.order.__getitem__)
        if len(ordered) <= 4:
            return hits
        width = math.ceil(math.sqrt(len(ordered)))
        by_chapter: dict[tuple[str, str], list[str]] = defaultdict(list)
        for key in ordered:
            by_chapter[self.chapters[key]].append(key)
        groups = list(by_chapter.values())
        if len(groups) > width:
            ordered = [max(group, key=scores.__getitem__) for group in groups]
            groups = [ordered]
        result = set()
        for group in groups:
            slots = max(1, round(width * len(group) / len(ordered)))
            for i in range(slots):
                block = group[i * len(group) // slots:(i + 1) * len(group) // slots]
                result.add(max(block, key=scores.__getitem__))
        return result


_DEFINITION = re.compile(
    r"(?:(?:què (?:vol dir|significa)|qué significa|que signifie) (?:[a-zÀ-ÿ]+ ){0,2}[a-zÀ-ÿ]+"
    r"|what does (?:[a-zÀ-ÿ]+ ){0,2}[a-zÀ-ÿ]+ mean)\s*\?", re.I)


_RESTRICTION = re.compile(r"\b(?:only|if|només|si|solo|únicament|seulement|uniquement)\b", re.I)
_GENERIC = re.compile(
    r"(?:què (?:vol dir|significa) (?:això|aquest (?:concepte|terme))(?: en aquest context)?"
    r"|qué (?:significa|quiere decir) (?:esto|este (?:concepto|término))(?: en este contexto)?"
    r"|que (?:signifie|veut dire) (?:cela|ce (?:concept|terme))(?: dans ce contexte)?"
    r"|(?:what does this(?: term| concept)? mean|what is the meaning of this(?: term| concept)?)"
    r"(?: in this context)?)\s*\?", re.I)


def _routine(text: str) -> bool:
    """Only repeated, simple navigation prompts qualify for shared sampling."""
    return _navigation_only(text) or bool(_DEFINITION.fullmatch(text.removeprefix("¿"))
        and not (_SIGNAL.search(text) or _STRUCTURE.search(text) or _GLOBAL.search(text)))


_LOCAL_CONFLICT = re.compile(
    r"(?:in this (?:passage|paragraph|fragment)|en aquest (?:passatge|fragment|paràgraf)|"
    r"en este (?:pasaje|fragmento|párrafo)|dans ce (?:passage|paragraphe))\s*[.!?]?$", re.I)


def route(chunks: list[dict[str, Any]], state: dict[str, Any]) -> tuple[str, list[str]]:
    observations = state["observations"]
    windows = _windows(chunks, state.get("observation_span", 4), observations)
    index = _Index(chunks)
    neighbours = index.neighbours
    selected: set[str] = set()
    repeated: dict[str, dict[str, list[str]]] = defaultdict(dict)
    rebuild = False
    for batch, entry in observations.items():
        anchors = set(entry.get("review_passages", []))
        selected.update(anchors)
        for field in ("questions", "warnings", "contradictions"):
            for issue in entry.get(field, []):
                text = " ".join(str(issue).split())
                if field == "questions" and windows.get(batch) and _GENERIC.fullmatch(text.removeprefix("¿")):
                    repeated[""][batch] = windows[batch]
                    continue
                if field == "questions" and windows.get(batch) and _routine(text):
                    repeated[text][batch] = windows[batch]
                    continue
                related = index.related(text, field)
                navigation = field == "questions" and _navigation_only(text)
                if (field == "contradictions" and not related and not _GLOBAL.search(text)
                        and anchors and anchors <= set(windows.get(batch, [])) and _LOCAL_CONFLICT.search(text)):
                    rebuild = True
                    selected.update(windows[batch])
                    continue
                if (_GLOBAL.search(text) and not navigation) or (field == "contradictions" and not related):
                    return "global", sorted(neighbours)
                rebuild |= bool(_STRUCTURE.search(text) or field == "contradictions")
                local = set(windows.get(batch, []))
                if not local and not related and not anchors:
                    return "global", sorted(neighbours)
                selected.update(local)
                selected.update(related)
    for question, batches in repeated.items():
        if question:
            selected.update(index.related(question, "questions"))
        local_keys = {key for group in batches.values() for key in group}
        if len(batches) <= 4:
            selected.update(local_keys)
        else:
            selected.update(local_keys & index.risks)
            if not question:
                selected.update(local_keys & index.specific)
            selected.update(index._representatives(local_keys, dict.fromkeys(local_keys, 1.0)))
    expanded = {near for key in selected for near in neighbours.get(key, {key})}
    return ("structural" if rebuild else "local"), sorted(expanded)
