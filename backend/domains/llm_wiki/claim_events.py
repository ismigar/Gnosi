"""Directed events in short aligned clauses. Unknown constructions stay with the reviewer."""
from __future__ import annotations

import re

# Treat an event substitution as a discrepancy even when both participants
# remain in the same order. Paraphrases within a family share a label.
_EVENTS = (
    r"prohibit(?:s|ed)?|forbids?|forbade|bans?|banned|prohib(?:eix|ió|ir|e)|interdit",
    r"permit(?:s|ted)?|allows?|allowed|authori[sz](?:es|ed)|permet|permitió|permite|autorise",
    r"reject(?:s|ed)?|dismiss(?:es|ed)|rebutja|rechaza|rejette",
    r"welcome(?:s|d)?|endorse(?:s|d)?|accept(?:s|ed)?|aprova|accepta|acepta|accepte",
    r"closed|shut|tancad[ae]s?|cerrad[ao]s?|fermé(?:e?s?)",
    r"open(?:s|ed)?|obert[ae]?s?|abiert[ao]s?|ouvert(?:e?s?)",
    r"recalls?|recalled|remembers?|remembered|recorda|recuerda|se souvient",
    r"founded|founds|establish(?:ed|es)|created|fundar|fundó|fondé",
    r"houses|stores|holds|keeps|preserves|conserva|conserve|abrite",
    r"sold|sells|vendre|vendió|vendid[oa]|vendue?",
)
_EVENT = re.compile(r"\b(?:" + "|".join(f"({v})" for v in _EVENTS) + r")\b", re.I)
_PATH = re.compile(r"\b(?:from|de|des de|desde|du) (\w+) (?:to|a|à|al|au) (\w+)\b", re.I)
_TRANSFER = re.compile(r"\b(?:(lent|lends?|prestar|prestó|prestad[oa]|prêtée?)|(sent|sends?|mail(?:ed|s)?|post(?:ed|s)?|enviar|envió|enviad[ao]|envoyée?)|"
                       r"(transfer(?:s|red)?|traspasar|transféré|transferir)|(gave|gives?|donar|dio|donad[oa]|donnée?)|(sold|sells?|vendre|vendió|vendid[oa]|vendue?))\b", re.I)
_NAME = re.compile(r"\b[A-ZÀ-Þ][a-zà-ÿ]+\b")
_BY = re.compile(r"\b(?:by|per|pel|por|par)\s+(?:(?:la|en|el)\s+)?([A-ZÀ-Þ]\w+)")
_TO = re.compile(r"\b(?:to|a|al|à)\s+(?:(?:la|en|el)\s+)?([A-ZÀ-Þ]\w+)")


def _transfers(text: str) -> set[tuple[str, int | None, str]]:
    result = set()
    for verb in _TRANSFER.finditer(text):
        left = _NAME.findall(text[:verb.start()])
        right = text[verb.end():]
        agent, target = _BY.search(right), _TO.search(right)
        passive = re.search(r"\b(?:was|were|is|are|been|being|be)\b(?:\s+(?:\w+ly|not|never|just|also|often|already|again|then|still|once|ever|always|last|first|now))*\s*$", text[:verb.start()], re.I)
        route = _PATH.search(right) if passive else None
        if route and not agent and route[1][:1].isupper() and route[2][:1].isupper():
            result.add((route[1], verb.lastindex, route[2]))
        elif agent and target:
            result.add((agent[1], verb.lastindex, target[1]))
        elif agent and left and re.search(r"\b(?:was|is|has been)\s*$", text[:verb.start()], re.I):
            result.add((agent[1], verb.lastindex, left[-1]))
        elif left and target:
            result.add((left[-1], verb.lastindex, target[1]))
        elif left and (recipient := _NAME.match(right.lstrip())):
            result.add((left[-1], verb.lastindex, recipient[0]))
    return result


def event_changed(source: str, claim: str) -> bool:
    prior = _transfers(source)
    if prior and (current := _transfers(claim)) and not current <= prior:
        return True
    paths = set(_PATH.findall(source.casefold()))
    if paths and any((b, a) in paths for a, b in set(_PATH.findall(claim.casefold())) - paths):
        return True
    old = {m.lastindex for m in _EVENT.finditer(source)}
    if not old:
        return False
    new = {m.lastindex for m in _EVENT.finditer(claim)}
    return bool(new and old.isdisjoint(new))
