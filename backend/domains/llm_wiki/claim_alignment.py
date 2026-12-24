"""Find source-local conflicts before a draft or synthesis is accepted."""
from __future__ import annotations

import re
from collections import Counter

from backend.domains.llm_wiki.claim_roles import semantic_conflict as semantic_conflict
from backend.domains.llm_wiki.quantity_checks import _NUMBER, _values

CONDITION = re.compile(
    r"\b(?:només|únicament|solament|si|sempre que|solo|sólo|solamente|siempre que|"
    r"only|if|solely|as long as|seulement|uniquement|à condition que|unless|except\w*|excepte|salvo|sauf)\b", re.I)
_SPLIT = re.compile(r"(?<=[.!?;])\s+|\n+")
_RISE = re.compile(r"\b(?:creix\w*|puja\w*|augment\w*|sube\w*|aument\w*|increas\w*|ris(?:e\w*|ing)|rose|grew|hausse\w*)\b", re.I)
_FALL = re.compile(r"\b(?:baix\w*|dismin\w*|redu(?:c|eix|ï|i|í)\w*|baja\w*|decreas\w*|fell|fall\w*|drop\w*|baisse\w*|diminu\w*)\b", re.I)
_COMMON = set("the its with that and from for this are was his les des del dels los las una amb par pour con que dans "
              "his her their have has they had were will can does which about into over these those only this "
              "la el un le du on de en is by to of at in".split())


def terms(text: str) -> set[str]:
    return {w.casefold() for w in re.findall(r"[^\W\d_]+", _NUMBER.sub(" ", text))
            if (len(w) > 1 or w.isupper()) and w.casefold() not in _COMMON}


def _direction(text: str) -> tuple[bool, bool]:
    return bool(_RISE.search(text)), bool(_FALL.search(text))


def _numbers(value: str) -> tuple[str, ...]:
    return tuple(m[1].replace("−", "-") + " ".join((m[2] or "").split()) for m in _NUMBER.finditer(value))


def _side(value: str) -> frozenset[str]:
    return frozenset(terms(value) | {f"{i}:{n}" for i, n in enumerate(_numbers(value))})


_SEPARATOR = re.compile(r",\s+|\s+(?:and|i|y|et|while|mentre|mientras|whereas)\s+", re.I)


def clauses(text: str) -> list[str]:
    """Keep lead-ins with their first assertion and ranges with their subject."""
    result = []
    for sentence in _SPLIT.split(text):
        start = 0
        separators = list(_SEPARATOR.finditer(sentence))
        for i, match in enumerate(separators):
            left = sentence[start:match.start()]
            end = separators[i + 1].start() if i + 1 < len(separators) else len(sentence)
            right = sentence[match.end():end]
            if ((match[0].strip().lower() in {"and", "i", "y", "et"} and _NUMBER.search(left)
                 and re.match(r"(?:provides?|reports?|gives?|indica|ofereix|ofrece|fournit)\s+", right, re.I))
                    or (CONDITION.search(left) and CONDITION.search(right))
                    or (_NUMBER.search(left) and _NUMBER.search(right) and terms(right))):
                result.append(left)
                start = match.end()
        if sentence[start:].strip():
            result.append(sentence[start:])
    return result


def conditional_frames(text: str) -> Counter[tuple[frozenset[str], frozenset[str]]]:
    frames: Counter[tuple[frozenset[str], frozenset[str]]] = Counter()
    for part in clauses(text):
        for match in CONDITION.finditer(part):
            frames[_side(part[:match.start()]), _side(part[match.end():])] += 1
    return frames


def _alternatives(text: str) -> tuple[str, str] | None:
    # Preserve both sides of a whether/or question. Never drop a second condition.
    markers = list(CONDITION.finditer(text))
    if len(markers) != 1 or markers[0][0].casefold() != "si":
        return None
    marker = markers[0]
    if not re.fullmatch(r"(?:determinar|investigar|preguntar|esbrinar|averiguar)\s+",
                        text[:marker.start()].lstrip(), re.I):
        return None
    parts = re.split(r"\s+o\s+", text[marker.end():].casefold())
    if len(parts) != 2 or re.search(r"\b(?:no|mai|nunca|sin|sense|ni)\b", text, re.I):
        return None
    return parts[0], parts[1]


def _same_question(source: str, target: str) -> bool:
    from .parallel_contrast import trial_active
    if not trial_active():
        return False
    original, translated = _alternatives(source), _alternatives(target)
    if not original or not translated:
        return False

    def ordered_words(part: str) -> list[str]:
        import unicodedata
        folded = "".join(c for c in unicodedata.normalize("NFD", part)
                         if not unicodedata.combining(c))
        # Compare whole words, allowing the regular Spanish/Catalan -cto/-cte ending.
        return [re.sub(r"cto$", "cte", word) for word in re.findall(r"\w+|[^\w\s]", folded)]

    for left, right in zip(original, translated, strict=True):
        words = ordered_words(left)
        if words != ordered_words(right) or len({w[:5] for w in words if len(w) >= 6}) < 2:
            return False
    return True


def incompatible(claim: str, quotes: list[str]) -> bool:
    """Compare subject before considering value, including short names and row labels."""
    from backend.domains.llm_wiki.claim_predicates import benefit_frame
    if frame := benefit_frame(claim):
        return not any(benefit_frame(q) == frame for q in quotes)
    if semantic_conflict(claim, quotes):
        return True
    if not (_NUMBER.search(claim) or any(_direction(claim)) or any(CONDITION.search(q) for q in quotes)):
        return False
    sources = [part for q in quotes for part in clauses(q)]
    return any(_unmatched(part, sources) for part in clauses(claim))


def _unmatched(claim: str, clauses: list[str]) -> bool:
    subject = terms(claim)
    if not subject:
        return False
    scores = [len(subject & terms(part)) for part in clauses]
    peak = max(scores, default=0)
    if not peak:
        return False
    best = [part for part, score in zip(clauses, scores) if score == peak]
    direction = _direction(claim)
    values = _values(claim)
    from backend.domains.llm_wiki.measurement_guard import math_conflict, same_measurement
    if values and len(best) > 1:
        # A tie on subject vs predicate is ambiguous if different values
        # are attached to the competing terms.
        matches = {frozenset(terms(part) & subject) for part in best if _values(part)}
        if len(matches) > 1 and any(_values(part) and not values <= _values(part) for part in best):
            return True
    for part in best:
        if values and same_measurement(claim, part):
            return False
        if values and math_conflict(claim, [part]):
            continue
        if len(values) > 1 and _numbers(claim) != _numbers(part):
            continue
        if values and not values <= _values(part):
            continue
        if any(direction) and any(_direction(part)) and direction != _direction(part):
            continue
        if CONDITION.search(part) and not conditional_frames(part) <= conditional_frames(claim):
            from backend.domains.llm_wiki.parallel_contrast import preserved_compound, preserves_contrast
            if not values and not _values(part) and _same_question(part, claim):
                return False
            if not preserved_compound(part, claim) and not preserves_contrast(part, claim, clauses):
                continue
        return False
    return True


# Statements about the review process itself often have no source vocabulary.
_EDITORIAL = set("author opponent claim claims source reviewed checked verified review passage passages assessed "
                 "rejected rejects evidence supports summary conclusion distinction original originals note notes "
                 "text voices interpretation objection objections counterexample qualifications separated "
                 "qualifications grounded preserves between attribution synthesis arguments each against speaker speakers been all "
                 "autor autora autoría font fuente source auteur llibre libro livre".split())


def disconnected(claim: str, quotes: list[str], bridges: set[str]) -> bool:
    """Verified note wording can bridge a translated summary to the original."""
    from backend.domains.llm_wiki.claim_predicates import benefit_frame
    if frame := benefit_frame(claim):
        return not any(benefit_frame(q) == frame for q in quotes)
    content = terms(claim) - _EDITORIAL
    return (len(content) >= 2 and not content & bridges
            and not any(content & terms(quote) for quote in quotes))
