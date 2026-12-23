"""Veto structural conflicts in the exact witnesses chosen for one claim."""
from __future__ import annotations

import re

from backend.domains.llm_wiki.claim_alignment import CONDITION, clauses, incompatible, terms
from backend.domains.llm_wiki.claim_predicates import _NEG
from backend.domains.llm_wiki.claim_roles import _CAUSE

# Necessary and sufficient conditions are not interchangeable. Compare cue roles
# before comparing content, allowing the condition to move to the front.
_REQUIRED = re.compile(
    r"\b(?:only if|only when|només (?:si|quan)|(?:solo|sólo) (?:si|cuando)|seulement si|"
    r"unless|llevat que|a menos que|requires?|requer\w*|requir\w*|exige\w*|cal(?:drà)?|"
    r"necess[àa]\w*|necesari\w*|nécess\w*|imprescindibl\w*|à condition que)\b", re.I)
_IF = re.compile(r"\b(?:if|si|sempre que|siempre que|as long as)\b", re.I)
_EXCEPT = re.compile(r"\b(?:except\w*|salvo|sauf)\b", re.I)
_WITHOUT = re.compile(r"\b(?:without|sense|sin|sans)\b", re.I)
_INABILITY = re.compile(r"\b(?:no (?:es |se )?(?:pot|poden|puede|pueden)|can(?:not| not)|"
                        r"ne (?:peut|peuvent) pas)\b", re.I)
_ABILITY = re.compile(r"\b(?:can|pot|poden|puede|pueden|peut|peuvent)\b", re.I)
_ASSERTION = re.compile(
    r"\b(?:is|are|was|were|has|have|will|must|does|did|shall|és|es|són|son|està|está|estava|"
    r"serà|será|seran|serán|era|eren|va|van|ha|han|hay|fou|fue|est|sont|sera|doit)\b", re.I)
_LINK = re.compile(r"\b(?:(only |només |solo |sólo |seulement )?(?:if|si)|unless)\b", re.I)
_WORD = re.compile(r"[^\W\d_]+")
_AUX = frozenset(("do does did is are was were be been will would can could may might must have has had "
                  "es se s ha han va van ser és són està estan está fue fueron el la les els los un una "
                  "a an the de l en à été est être il pas ne n").split())


def _condition(text: str) -> str:
    if _REQUIRED.search(text) or (_WITHOUT.search(text) and _INABILITY.search(text)):
        return "necessary"
    if _IF.search(text):
        return "sufficient"
    if _EXCEPT.search(text):
        return "exception"
    return "limited" if CONDITION.search(text) else ""


def _content(text: str) -> list[str]:
    return [t for t in _WORD.findall(text.casefold()) if t not in _AUX and not _NEG.fullmatch(t)]


def _negated(text: str) -> set[str]:
    """Bind the cue to a predicate instead of treating a negative passage as wholly negative."""
    return {tail[0] for cue in _NEG.finditer(text) if (tail := _content(text[cue.end():]))}


def _same_word(a: str, b: str) -> bool:
    return a == b or (min(len(a), len(b)) >= 4 and
                      any(a == b + ending or b == a + ending for ending in ("s", "es")))


def _implication(text: str):
    """For a single explicit if/only-if, recover the direction independent of word order."""
    links = list(_LINK.finditer(text))
    if len(links) != 1 or links[0][0].casefold() == "unless":
        return None
    link = links[0]
    main, condition = text[:link.start()], text[link.end():]
    if not main.strip():
        condition, _, main = condition.partition(",")
    event, premise = set(_content(main)), set(_content(condition))
    if event and premise and event != premise:
        return (event, premise) if link[1] else (premise, event)
    return None


def _topic(text: str, source: str) -> bool:
    """A heading with an asserted predicate cannot use the subject-only exception."""
    if _ASSERTION.search(text) or _ABILITY.search(text) or _NEG.search(text) or _condition(text):
        return False
    lead = set(_content(CONDITION.split(source)[0]))
    return not lead or not lead <= set(_content(text))


def _qualifier_conflict(text: str, source: str, heading: bool) -> bool:
    left, right = _condition(source), _condition(text)
    prior, current = _implication(source), _implication(text)
    if prior and current and prior == current[::-1]:
        return True
    if left != right and left and not (prior and current and prior == current):
        # A topic label need not repeat an entire conditional proposition.
        if not heading or not _topic(text, source):
            return True
    neg_a, neg_b = _negated(source), _negated(text)
    if not (neg_a or neg_b):
        return False
    if left == right == "necessary" and bool(_WITHOUT.search(text)) != bool(_WITHOUT.search(source)):
        # "Without X, Y cannot happen" can express "Y requires X", not "Y does not require X".
        return bool(_NEG.search(source if _WITHOUT.search(text) else text))
    a, b = _content(source), _content(text)
    if a == b and bool(_NEG.search(text)) != bool(_NEG.search(source)):
        return True
    for own, other, words in ((neg_a, neg_b, b), (neg_b, neg_a, a)):
        for token in own:
            if any(_same_word(token, w) for w in words) and not any(_same_word(token, w) for w in other):
                return True
    return False


def _causes(text: str):
    for part in clauses(text):
        links = list(_CAUSE.finditer(part))
        if len(links) != 1:
            continue
        verb = links[0]
        left, right = part[:verb.start()], part[verb.end():]
        if re.match(r"\s+(?:by|per|por|par)\b", right, re.I):
            left, right = right, left
        yield terms(left), terms(right)


def conflict(text: str, quotes: list[str], *, heading: bool = False) -> bool:
    """Only evaluated after a separate source-only judgment. Never grants support."""
    if not quotes:
        return True
    if incompatible(text, quotes):
        # The shared edition check also compares literal conditional frames and
        # sentence-wide polarity. Retain its other vetoes, then check scope below.
        def content(s):
            if _WITHOUT.search(s) and _condition(text) == "necessary":
                # In a requirement, inability without a prerequisite is not uncertainty.
                s = _INABILITY.sub(" ", s)
            if _condition(s) == "necessary" and (_condition(text) == "necessary"
                                                   or (heading and _topic(text, s))):
                # Conditional ability is not epistemic doubt. Retain possibility terms
                # such as "might" and "could", plus all other structural checks.
                s = _ABILITY.sub(" ", s)
            return _NEG.sub(" ", CONDITION.sub(" ", s))
        if incompatible(content(text), [content(q) for q in quotes]):
            return True
    parts = [part for q in quotes for part in clauses(q)]
    words = terms(text)
    matches = [len(words & terms(p)) for p in parts]
    best = max(matches, default=0)
    if parts and all(_qualifier_conflict(text, p, heading) for i, p in enumerate(parts) if matches[i] == best):
        return True
    for cause, effect in _causes(text):
        for quote in quotes:
            for first, last in _causes(quote):
                if cause & (last - first) and effect & (first - last) and not (cause & first and effect & last):
                    return True
    return False
