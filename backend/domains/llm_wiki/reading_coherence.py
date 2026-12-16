"""Conservative cross-note observations, never automatic merges or link edits."""
from __future__ import annotations

from collections import defaultdict
import re
from typing import Any

from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.semantic_context import terms

_LABELS = {
    "ca": ("Possible repetició", "Possible contradicció", "Possible fragmentació excessiva",
           "Idea poc desenvolupada", "Possible relació sense enllaç"),
    "es": ("Posible repetición", "Posible contradicción", "Posible fragmentación excesiva",
           "Idea poco desarrollada", "Posible relación sin enlace"),
    "fr": ("Répétition possible", "Contradiction possible", "Fragmentation excessive possible",
           "Idée peu développée", "Relation possible sans lien"),
    "en": ("Possible repetition", "Possible contradiction", "Possible over-fragmentation",
           "Possibly underdeveloped idea", "Potential missing link"),
}
_NEGATION = re.compile(r"\b(no|not|never|mai|pas|jamais|nunca|sense|without|sin|sans)\b", re.I)


def _plain(text: object) -> str:
    return " ".join(re.findall(r"\w+", str(text or "").casefold()))


def coherence_observations(notes: list[dict[str, Any]], language: str) -> list[str]:
    """Index exact claims, opposing polarity, short sibling notes and named concepts."""
    labels = _LABELS.get(language.casefold()[:2], _LABELS["en"])
    found: dict[int, str] = {}
    claims: dict[str, int] = {}
    siblings: dict[str, list[int]] = defaultdict(list)
    titles = [_plain(n.get("title")) for n in notes]
    bodies = [_plain(n.get("body_md")) for n in notes]
    named: dict[str, list[int]] = defaultdict(list)
    for i, title in enumerate(titles):
        if 3 <= len(title.split()) <= 10 and len(terms(title)) >= 3:
            named[title].append(i)

    def signal(kind: int, indices: list[int]) -> None:
        names = " · ".join(f"#{j + 1} {str(notes[j].get('title', ''))[:70]}" for j in indices[:3])
        found.setdefault(kind, f"{labels[kind]} — {names}")

    for i, body in enumerate(bodies):
        if len(terms(body)) >= 8:
            claim = " ".join(_NEGATION.sub("", body).split())
            prior = claims.setdefault(claim, i)
            if prior != i:
                if body == bodies[prior]:
                    signal(0, [prior, i])
                elif bool(_NEGATION.search(body)) != bool(_NEGATION.search(bodies[prior])):
                    signal(1, [prior, i])
        source = str(notes[i].get("source_segment_id") or "")
        if source:
            siblings[source].append(i)
        if len(body.split()) < 12 and any(len(str(c.get("quote", "")).split()) >= 60
                                          for c in records(notes[i].get("citations"))):
            signal(3, [i])
        if 4 not in found:
            target = _missing_link(i, notes, body, named)
            if target is not None:
                signal(4, [i, target])
    for indices in siblings.values():
        if len(indices) >= 4 and all(len(bodies[j].split()) <= 18 for j in indices):
            signal(2, indices)
    return [found[k] for k in sorted(found)]


def _missing_link(index: int, notes: list[dict[str, Any]], body: str, named: dict[str, list[int]]) -> int | None:
    if not named:
        return None
    words = body.split()
    links = {_plain(v) for v in re.findall(r"\[\[([^\]|]+)", str(notes[index].get("body_md", "")))}
    for start in range(len(words)):
        for end in range(start + 3, min(len(words), start + 10) + 1):
            title = " ".join(words[start:end])
            matches = named.get(title, [])
            if len(matches) == 1 and index != matches[0] and title not in links:
                return matches[0]
    return None
