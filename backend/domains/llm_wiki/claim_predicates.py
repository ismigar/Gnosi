"""Small multilingual safeguards for aligned assertions and post-review edits."""
from __future__ import annotations

import re
from collections import Counter

_NEG = re.compile(r"\b(?:not|no|never|mai|nunca|pas|jamais|without|sense|sin|sans)\b|n['’]t\b", re.I)
_BEFORE = re.compile(r"\b(?:before|abans|antes|avant)\b", re.I)
_AFTER = re.compile(r"\b(?:after|després|después|après)\b", re.I)
_IF = re.compile(r"\b(?:if|si|provided that|à condition que|sempre que|siempre que)\b", re.I)
_SOME = re.compile(r"\b(?:some|alguns?|algunes|algunos|algunas|certains?|certaines)\b", re.I)
_ALL = re.compile(r"\b(?:all|every|tots|totes|todos|todas|tous|toutes)\b", re.I)
_SCALE = re.compile(r"\d[\d.,]*\s+(thousand|million|billion|trillion|mil|milió|milions|millón|millones|milliard)s?\b", re.I)
_ORDER = re.compile(r"\b(?:causes?|causa|provoque|provoca|than|que|versus|vs)\b", re.I)
_COMPARATIVE = re.compile(r"\b(?:more|less|better|worse|més|menys|más|menos|plus|moins)\b", re.I)
_SPEAKER = re.compile(r"\b([A-ZÀ-Þ][\w’-]+)\s+(?:states?|says?|said|argues?|afirma|diu|dice|dit|affirme)\b")
_LIMIT = re.compile(r"\b(?:only|només|solamente|seulement|únicamente)\b", re.I)
_WORD = re.compile(r"\b\w+\b")


def _order(text: str) -> tuple[str, str] | None:
    match = _ORDER.search(text)
    if not match or (match[0].casefold() == "que" and not _COMPARATIVE.search(text)):
        return None
    left, right = text[:match.start()], text[match.end():]
    left = _COMPARATIVE.split(left)[0]
    a = [w for w in _WORD.findall(left) if w.casefold() not in {"is", "és", "es", "est"}]
    b = _WORD.findall(right)
    return (a[-1].casefold(), b[-1].casefold()) if a and b else None


_MORE = re.compile(r"\b(?:greater|higher|more|larger|major|més|mayor|más|plus|supérieur)\b", re.I)
_LESS = re.compile(r"\b(?:smaller|lower|less|fewer|menor|menys|menos|moins|inférieur)\b", re.I)
_DIRECT = re.compile(r"([A-ZÀ-Þ]\w+)\s+(?:(loves?|estima|ama|aime)|(admires?|admira)|(supports?|dona suport|dóna suport|apoya|soutient)|"
                     r"(helps?|ajuda|ayuda|aide))\s+(?:a )?([A-ZÀ-Þ]\w+)")


def _relations(text: str) -> Counter[tuple[str, int, str]]:
    return Counter((m[1], next(i for i in range(2, 6) if m[i]), m[6]) for m in _DIRECT.finditer(text))


def _reversed(source: str, claim: str) -> bool:
    def comparisons(text: str) -> list[bool]:
        return [sign for _, sign in sorted((m.start(), positive) for positive, pattern in
                ((True, _MORE), (False, _LESS)) for m in pattern.finditer(text))]

    before, after = comparisons(source), comparisons(claim)
    if before and after and before != after:
        return True
    prior = _relations(source)
    return any((b, verb, a) in prior for a, verb, b in _relations(claim) - prior)


def changed(source: str, claim: str) -> bool:
    from backend.domains.llm_wiki.claim_events import event_changed
    if event_changed(source, claim) or _reversed(source, claim):
        return True
    if (_BEFORE.search(source) and _AFTER.search(claim)) or (_AFTER.search(source) and _BEFORE.search(claim)):
        return True
    if _SOME.search(source) and _ALL.search(claim):
        return True
    if _SPEAKER.search(source) and _SPEAKER.search(claim) and _SPEAKER.findall(source) != _SPEAKER.findall(claim):
        return True
    if _SCALE.search(source) or _SCALE.search(claim):
        if _SCALE.findall(source) != _SCALE.findall(claim):
            return True
    a, b = _order(source), _order(claim)
    if a and b and a != b and a == b[::-1]:
        return True
    if bool(_NEG.search(source)) != bool(_NEG.search(claim)):
        from backend.domains.llm_wiki.claim_alignment import terms
        common = terms(source) & terms(claim)
        return len(common) >= 2 and len(common) >= min(len(terms(source)), len(terms(claim))) / 2
    return False


def translation_changed(source: str, claim: str) -> bool:
    from backend.domains.llm_wiki.claim_alignment import _direction
    from backend.domains.llm_wiki.measurement_guard import math_conflict

    from backend.domains.llm_wiki.quantity_checks import _values
    from backend.domains.llm_wiki.claim_roles import _POPULATIONS
    # A partial parse alone cannot establish that a relation was lost in translation.
    prior, translated = _relations(source), _relations(claim)
    if prior and translated and not (prior <= translated or translated <= prior):
        return True
    if math_conflict(claim, [source]) or _values(source) != _values(claim):
        return True
    if any(bool(group.search(source)) != bool(group.search(claim)) for group in (*_POPULATIONS, _IF)):
        return True
    old, new = source.splitlines(), claim.splitlines()
    def features(lines: list[str]) -> Counter[tuple[bool, bool, bool, bool]]:
        return Counter((bool(_NEG.search(part)), bool(_LIMIT.search(part)), *_direction(part))
                       for line in lines for part in re.split(r"(?<=[.!?;])\s+", line)
                       if _NEG.search(part) or _LIMIT.search(part) or any(_direction(part)))
    return features(old) != features(new) or changed(source, claim)


def unsupported_event(source: str, claim: str) -> bool:
    """One shared noun does not establish a newly asserted event."""
    from backend.domains.llm_wiki.claim_alignment import terms
    passive = re.search(r"\b(?:was|were|is|are) (\w{3,})ed by\b", claim, re.I)
    return bool(passive and passive[1].casefold() not in source.casefold()
                and len(terms(claim) & terms(source)) <= 1 and len(terms(claim)) >= 4)


# Restricted grammatical frames. Reject unmatched modifiers or trailing clauses.
_BENEFIT = re.compile(
    r"(?:only|només|solo|seulement) (?:els |los |les )?"
    r"(children|infants|niños|enfants|adults|adultos|adultes) "
    r"(?:benefit from|es beneficien de|se benefician de|bénéficient de) "
    r"(?:the |la )?(therapy|teràpia|terapia|thérapie|treatment|tractament|tratamiento|traitement)\.?", re.I)


def benefit_frame(text: str) -> tuple[bool, bool] | None:
    match = _BENEFIT.fullmatch(text.strip())
    if not match:
        return None
    return match[1].casefold().startswith("adult"), match[2].casefold().startswith("tr")
