"""Partial logical forms for the shadow verifier. Unknowns cannot prove entailment."""
from __future__ import annotations

from dataclasses import dataclass
from itertools import product
import re

from backend.domains.llm_wiki.claim_predicates import _NEG
from backend.domains.llm_wiki.claim_roles import _CAUSE, _POSSIBLE

_IF = re.compile(r"\b(?:(only |només |solo |sólo |seulement )?(?:if|si)|unless|llevat que|a menos que)\b", re.I)
_NEED = re.compile(r"\b(?:requires?|requereix\w*|requiere\w*|exige\w*|necessita\w*|necesita\w*)\b", re.I)
_ONLY = re.compile(r"\b(?:only|només|solo|sólo|seulement)\b", re.I)
_ATTR = re.compile(r"\b(?:says?|said|argues?|claims?|diu|afirma\w*|sost[ée]n?\w*|dice|declara\w*|segons|según|according to)\b", re.I)
_MIND = re.compile(r"\b(?:intends?|intenta\w*|vol|volen|quiere\w*|wants?|creu\w*|cree\w*|believes?|desitja\w*|desea\w*|wishes?|tem\w*|fears?)\b", re.I)
_OBLIGATION = re.compile(r"\b(?:must|ha de|han de|debe\w*|obligatori\w*)\b", re.I)
_ACTION = re.compile(r"\b(?:is|are|és|es|són|son|ha|va|was|were|has|té|tiene|\w+(?:ed|ava|aba))\b", re.I)
_WORD = re.compile(r"\w+")
_NOISE = frozenset("el la els les los the un una hi ha hay que de l d".split())


def tokens(text: str) -> tuple[str, ...]:
    return tuple(w for w in _WORD.findall(text.casefold()) if w not in _NOISE)


@dataclass(frozen=True)
class Implication:
    premise: tuple[str, ...]
    consequence: tuple[str, ...]
    exception: bool = False

    def holds(self, world):
        return world[self.premise] == self.exception or world[self.consequence]


def implication(text: str) -> Implication | None:
    """Parse a single link, retaining ordered arguments and signed clauses."""
    links = list(_IF.finditer(text)) + list(_NEED.finditer(text))
    if len(links) != 1:
        return None
    link = links[0]
    event, condition = text[:link.start()], text[link.end():]
    if not event.strip():
        condition, _, event = condition.partition(",")
    necessary = link.re == _NEED or link[1] or _ONLY.search(event)
    exception = link.re == _IF and link[0].casefold() in {"unless", "llevat que", "a menos que"}
    if necessary and not exception:
        event, condition = condition, _ONLY.sub("", event)
    left, right = tokens(condition), tokens(event)
    if left and right and left != right:
        return Implication(left, right, exception)
    return None


def counterexample(source: Implication, claim: Implication):
    """Enumerate at most 16 worlds. A witness shows non-entailment, not contradiction."""
    atoms = sorted({source.premise, source.consequence, claim.premise, claim.consequence})
    for values in product((False, True), repeat=len(atoms)):
        world = dict(zip(atoms, values, strict=True))
        if source.holds(world) and not claim.holds(world):
            return {" ".join(k): v for k, v in world.items()}
    return None


@dataclass(frozen=True)
class Frame:
    subject: tuple[str, ...]
    predicate: str
    object: tuple[str, ...]
    negative: bool
    modality: str
    quantities: tuple[str, ...]
    attribution: tuple[str, ...]
    rule: Implication | None


def frame(text: str) -> Frame:
    attribution = _ATTR.search(text)
    verb = _CAUSE.search(text) or attribution or _MIND.search(text) or _ACTION.search(text)
    left, right = (text[:verb.start()], text[verb.end():]) if verb else ("", "")
    speaker = ()
    if attribution:
        prefix = text[:attribution.start()]
        speaker = tokens(prefix.strip() or text[attribution.end():].partition(",")[0])
    modality = "possible" if _POSSIBLE.search(text) else "required" if _OBLIGATION.search(text) else ""
    return Frame(tokens(left), verb[0].casefold() if verb else "", tokens(right),
                 bool(_NEG.search(text)), modality, tuple(re.findall(r"\d+(?:[.,]\d+)?%?", text)),
                 speaker, implication(text))


def challenge(text: str, quotes: list[str]) -> dict:
    """Challenge a positive source vote. Never authorize a claim by this test alone."""
    claim = frame(text)
    sources = [frame(q) for q in quotes]
    if not sources:
        return dict(reason="no_source")
    if claim.rule and all(s.rule for s in sources):
        worlds = [counterexample(s.rule, claim.rule) for s in sources]
        if all(worlds):
            return dict(reason="unproven_implication", witnesses=worlds)
    for cue, name in ((_CAUSE, "cause"), (_MIND, "mental_state"), (_ATTR, "attribution")):
        if cue.search(text) and not any(cue.search(q) for q in quotes):
            return dict(reason="added_" + name)
    if not claim.attribution and all(s.attribution for s in sources) and claim.predicate:
        return dict(reason="removed_attribution")
    if claim.quantities and not any(set(claim.quantities) <= set(s.quantities) for s in sources):
        return dict(reason="unverified_quantity")
    if claim.modality == "required" and all(s.modality != "required" for s in sources):
        return dict(reason="added_obligation")
    if claim.attribution and all(s.attribution and not set(s.attribution).intersection(claim.attribution)
                                 for s in sources):
        return dict(reason="unmatched_speaker")
    if len(sources) == 1:
        source = sources[0]
        if (claim.predicate and source.predicate == claim.predicate and claim.subject and claim.object
                and source.subject == claim.object and source.object == claim.subject
                and claim.subject != claim.object):
            return dict(reason="role_reversal")
        if (claim.negative != source.negative and tokens(_NEG.sub("", text)) == tokens(_NEG.sub("", quotes[0]))
                and len(_NEG.findall(text)) + len(_NEG.findall(quotes[0])) == 1
                and not (source.rule or claim.rule) and re.search(r"\b(?:no|not)\b", text + " " + quotes[0], re.I)):
            return dict(reason="polarity", contradiction=True)
    return {}
