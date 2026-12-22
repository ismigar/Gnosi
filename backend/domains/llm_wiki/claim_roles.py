"""Flag changed participants, certainty and measurement basis in aligned claims."""
from __future__ import annotations

import re

_WORD = re.compile(r"[^\W_]+(?:[-’'][^\W_]+)*")
_SKIP = set("the a an la les los el un una le des de del d en to by per por par és es is was were été est va ha".split())
_PASSIVE = re.compile(r"\b(?:by|per|por|par)\b", re.I)
_ACTIONS = (
    r"critic\w*|critiqu\w*|critíc\w*", r"prais\w*|elogi\w*|loué\w*|loue",
    r"accus\w*|acus\w*", r"cit(?:e|es|ed|a|à|at|ada|ado|é|ée)",
    r"refut\w*|réfut\w*|rebut\w*", r"defend\w*|defens\w*|défend\w*",
    r"disput\w*|contesta|cuestion\w*|question\w*", r"contradi\w*", r"oppos\w*", r"reject\w*",
    r"teach\w*|taught", r"influ\w*", r"inspir\w*", r"persuad\w*|convenç\w*|convinc\w*",
    r"admir\w*", r"support\w*", r"ajud\w*|ayud\w*|help\w*", r"attack\w*|atac\w*|attaque\w*",
)
_RELATION = re.compile(r"\b(?:" + "|".join(f"({action})" for action in _ACTIONS) + r")\b", re.I)
_POPULATIONS = tuple(re.compile(r"\b(?:" + group + r")\b", re.I) for group in (
    r"(?<!older )adults?|adultes?|adult[oa]s?", r"child(?:ren)?|infants?|nens?|nenes|niñ[oa]s?|enfants?",
    r"mice|mouse|ratolins?|ratones|souris", r"humans?|humanos?|humains?",
    r"adolescents?|adolescentes?|teenagers?", r"women|woman|dones(?! naturales\b)|mujer(?:es)?|femmes?",
    r"men|man|homes|hombres?|hommes?", r"elderly|older adults?|gent gran|personas mayores|personnes âgées",
))

_ENTITY = re.compile(r"\b(?:sample|mostra|muestra|échantillon|reactiu|reactivo|reagent|réactif|"
                     r"group|grup|grupo|groupe|cohort|cohorte|patient|pacient|paciente|treatment|tractament|"
                     r"tratamiento|traitement|fluid|solution|solució|solución|compound|compost|compuesto)\b", re.I)
_COLOURS = re.compile(r"\b(?:red|blue|green|yellow|white|black|vermell\w*|blau\w*|blava|verd\w*|groc\w*|"
                      r"blanc\w*|negr\w*|roj\w*|azul\w*|amarill\w*|rouge\w*|bleu\w*|vert\w*|jaune\w*|noir\w*)\b", re.I)
_LABEL = re.compile(r"\s+(?:#\s*)?([A-Z]\d*|\d+[A-Z]?|[A-Z]{2,})\b")
_POSSIBLE = re.compile(r"\b(?:may|might|could|possibly|potentially|probably|likely|uncertain\w*|"
                       r"podria\w*|podría\w*|pot|poden|potser|possible\w*|posible\w*|puede\w*|"
                       r"pourrait|peut|peuvent|probabl\w*|incert\w*|inciert\w*)\b", re.I)
_APPROX = re.compile(r"\b(?:approximately|about|roughly|aprox\w*|approxim\w*|environ|gairebé|almost|"
                     r"casi|presque|around|uns|unes|unos|unas)\s+(?=\d)|[≈~]", re.I)
_RELATIVE = re.compile(r"\brelati(?:ve|ves|u|us|va|vo|vas|vos|f|fs)\b", re.I)
_ABSOLUTE = re.compile(r"\babsolut\w*|\babsolu\w*", re.I)
_POINTS = re.compile(r"\b(?:percentage points?|punts? percentuals?|puntos? porcentuales?|points? de pourcentage)\b", re.I)
_PERCENT = re.compile(r"%|\b(?:percent|per cent|por ciento|pour cent)\b", re.I)
_ASSOCIATION = re.compile(r"\b(?:correl\w*|associ\w*|asocia\w*|linked|relacion\w*)\b", re.I)
_CAUSE = re.compile(r"\b(?:causes?|caused|causing|causa\w*|causé\w*|provoc\w*|provoqu\w*|leads? to|"
                    r"entraîne\w*|results? in|produeix|produces?|genera\w*)\b", re.I)


_QUALIFIERS = (_POSSIBLE, _APPROX, _RELATIVE, _ABSOLUTE, _POINTS, *_POPULATIONS)


def _actors(text: str) -> list[str]:
    return [w for w in _WORD.findall(text) if w == "A" or w.casefold() not in _SKIP]


def _roles(text: str) -> set[tuple[str, int | None, str]]:
    """Recognize simple transitive clauses and their explicit passive equivalents."""
    roles = set()
    for verb in _RELATION.finditer(text):
        left = _actors(text[:verb.start()])
        tail = text[verb.end():]
        passive = _PASSIVE.match(tail.lstrip())
        right = _actors(tail)
        if left and right and left[-1][:1].isupper() and right[0][:1].isupper():
            a, b = left[-1].casefold(), right[0].casefold()
            roles.add((b, verb.lastindex, a) if passive else (a, verb.lastindex, b))
    return roles


def _labels(text: str) -> set[str]:
    labels = set()
    for subject in _ENTITY.finditer(text):
        suffix = text[subject.end():]
        if match := _LABEL.match(suffix):
            labels.add(match[1])
        for word in (text[:subject.start()].rstrip().split()[-1:], suffix.strip().split()[:1]):
            if word and (colour := _COLOURS.match(word[0])):
                labels.add(colour[0].casefold())
    return labels


def _changed(source: str, claim: str) -> bool:
    from backend.domains.llm_wiki.claim_predicates import changed, unsupported_event
    if changed(source, claim) or unsupported_event(source, claim):
        return True
    if _ENTITY.search(claim) and _ENTITY.search(source) and _labels(claim) != _labels(source):
        return True
    if (roles := _roles(claim)) and (prior := _roles(source)) and not roles <= prior:
        return True
    if (_ASSOCIATION.search(source) and _CAUSE.search(claim)
            and (not _CAUSE.search(source) or re.search(r"\b(?:not|no|sense|without|sin|sans|pas)\b", source, re.I))
            and not re.search(r"\b(?:not|no|sense|without|sin|sans|pas)\b", claim, re.I)):
        return True
    if _POINTS.search(claim) and _PERCENT.search(source) and not _POINTS.search(source):
        return True
    if "l’home" in claim.casefold() or "l'home" in claim.casefold():
        from backend.domains.llm_wiki.parallel_contrast import trial_active
        if trial_active():
            claim = re.sub(r"\bl[’']home\b", "hombre", claim, flags=re.I)
    # Catalan "dona" can also be the verb "gives". Only map the noun
    # when the Spanish original actually names a woman.
    if re.search(r"\bmujer\b", source, re.I):
        claim = re.sub(r"\bla dona\b", "la mujer", claim, flags=re.I)
    return any(pattern.search(source) and not pattern.search(claim)
               for pattern in _QUALIFIERS)


def semantic_conflict(claim: str, quotes: list[str]) -> bool:
    """Compare only best matching clauses. An exact sentence remains valid."""
    from backend.domains.llm_wiki.claim_alignment import clauses, terms

    if not claim.strip() or claim in quotes:
        return False
    sources = [part for q in quotes for part in clauses(q)]
    for sentence in clauses(claim):
        if sentence in sources:
            continue
        words = terms(sentence)
        scores = [len(words & terms(part)) for part in sources]
        peak = max(scores, default=0)
        if peak and all(_changed(part, sentence) for part, score in zip(sources, scores) if score == peak):
            return True
    return False
