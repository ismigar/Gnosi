"""Ask for self-contained answers and compare related drafts inside the existing reviews."""
from __future__ import annotations

import re
from typing import Any, TYPE_CHECKING

from backend.domains.llm_wiki.chunking import record, records

if TYPE_CHECKING:
    from backend.domains.llm_wiki.semantic_review_execution import ReviewBatch

# A continuation that actually gives the missing information is harmless.
# Target directions to the reader and deferred explanations, not every mention of a page.
_PASSAGE = (r"(?:pasaje|passatge|passage|párrafo|paràgraf|paragraphe|apartado|apartat|nota|note|secci[oó](?:ne?)?|"
            r"section|cap[ií]tol|capítulo|chapitre|p[áàa]gina|pàgine|page)s?")
_RELATIVE = r"(?:siguiente|següent|anteriore?|precedent|précédente?|suivante?|posteriore?|pr[oòó]xim[ao]?)s?"
_NEIGHBOUR = rf"(?:{_PASSAGE}\s+{_RELATIVE}|{_RELATIVE}\s+{_PASSAGE})"
_ENGLISH = r"(?:next|previous|preceding|following|prior)\s+(?:passage|paragraph|section|note|chapter|page)s?"
_REPORTS = (r"(?:explic|expliqu|aport|aclar|indic|assenyal|señal|abord|analiz|analitz|conté|contien|décrit|describ|"
            r"tract|trat|precis|précis|mostr|muestr|detall|recog|especific|explain|show|clarif|specif|"
            r"address|present|discuss|contain|cover|detail|enumer|matiz|matis|trait|list|desarroll|desenvolup|"
            r"outlin|review|explor|estudi|exam|développ|étudi|discu|expos|analys|elaborat|consider)\w*")
_REF = re.compile(
    rf"\b(?:{_NEIGHBOUR}|{_ENGLISH}|(?P<direction>"
    r"(?:as (?:explained|discussed|described|shown)|see) (?:above|below)|"
    r"(?:como (?:veremos|se explica)|véase) más (?:adelante|arriba)|"
    r"(?:com (?:veurem|s’explica|s'explica)|vegeu) més (?:endavant|amunt)|"
    r"(?:comme expliqué|voir) ci-(?:dessous|dessus)))\b", re.I)
_QUOTED = re.compile(r'«[^»\n]*»|“[^”\n]*”|"[^"\n]*"|‘[^’\n]*’')
_ARTICLE = r"(?:(?:els?|las?|les?|los|un|una|une|the)\s+|l[’'])?"
# Infinitives and ordinary verbs describe what a citation does. Require
# an imperative clause before treating them as directions to the reader.
_LOOK_UP = re.compile(
    rf"(?:\b(?:véase|véanse|vegeu|consulteu)|(?:^|[.!?;:,(—\n])\s*(?:for (?:the )?exceptions\s+)?(?:please\s+)?"
    rf"(?:vea|consulte|voir|consulter|see|consult|refer to))\s+{_ARTICLE}$", re.I)
# A note or page can itself be the subject of a rule (e.g. how to use
# ibidem). A reporting verb alone does not mean an answer was deferred.
_PENDING = (r"(?:excep\w*|condici\w*|conditions?|salvedades|exclusions?|requisitos?|requirements?|"
            r"alcance|abast|scope|portée|limitaci\w*|limitations?|matisos|matices|caveats?)")
_QUESTION = (r"(?:cuándo|cómo|qué|cuál(?:es)?|por qué|quan|com|quin\w*|when|how|what|which|why|"
             r"quand|comment|quell?e?s?)")
_AUX = (r"(?:(?:will|shall)(?:\s+be)?|is|are|was|were|has been|have been|"
        r"ser[àáa]n?|seront|sont|est|són|és|está|están|estan)")
_VOICE = rf"(?:(?:se|es|{_AUX}|queda|queden|quedan)\s+|s[’'])"
# A rule conditional on the contents of the preceding note describes
# citation practice. An actual direction to look it up still takes priority.
_CONDITION = re.compile(rf"\b(?:si|quan|cuando|lorsque|quand|when|if)\s+{_ARTICLE}$", re.I)
_NOTE = re.compile(r"\b(?:not[ae]s?)\b", re.I)
# Stay within the same clause, without crossing into an answer or condition.
_QUALIFIER = r"(?:(?!(?:que|that|si|if|when|quan|cuando)\b)\w+\s+){0,4}"
_LATER = re.compile(
    rf"\b{_PENDING}\s+{_QUALIFIER}(?:s[’'])?{_REPORTS}\s+{_QUALIFIER}"
    r"(?:más adelante|més endavant|later|below|above|plus loin|ci-dessous)\b"
    r"(?!\s*[:—])", re.I)
# Look for the missing object in the same clause. A short qualifier may
# occur on either side of the verb ("will explain in detail when ...").
_REPORT_SUBJECT = re.compile(
    rf"\s*,?\s*(?:{_VOICE}?{_QUALIFIER}{_REPORTS}\s+{_QUALIFIER}{_ARTICLE}(?:{_PENDING}|{_QUESTION})"
    rf"|{_ARTICLE}{_PENDING}\s+{_VOICE}{_QUALIFIER}{_REPORTS})\b", re.I)
# "Is listed in the previous note" can describe a citation. In a passive
# construction, require a missing condition or an explicit explanation.
_DELEGATE = re.compile(
    rf"\b(?:{_PENDING}\s+(?:(?:{_AUX}|figura\w*)\s+|{_VOICE}?{_QUALIFIER}{_REPORTS}\s+{_QUALIFIER})?"
    rf"|{_VOICE}(?:explic|expliqu|explain|aclar|clarif|matiz|matis)\w*\s+{_QUALIFIER})"
    rf"(?:en|a|al|dans|au|in|to|from)\s+{_ARTICLE}$", re.I)
_INLINE = re.compile(
    rf"(?:[^.!?;:\n]*?[:—]|\s*,?\s*{_VOICE}?(?:{_REPORTS}|diu|dice|states)\s+{_QUALIFIER}(?:que|that)\b)"
    r"\s*(?P<clause>[^.!?;:\n]+)", re.I)
# More detail about a future discussion still supplies no substantive answer.
_DEFERRED = re.compile(
    r"\b(?:allí|ahí|allà|là|there|elsewhere|anteriormente|anteriorment|previously|ci-dessus|ci-dessous)\b|"
    r"^(?:donde|dónde|on|où|where|see|vegeu|véase|voir|consulteu|consultar)\b|"
    rf"^(?:(?:they|it|elles?|ils?)\s+)?(?:se|es|s[’']hi|hi|sont|est|{_AUX})\s+{_REPORTS}\b"
    r"(?!\s+(?:que|that)\b)|\b(?:en|amb|con|in|avec)\s+(?:\w+\s+){0,2}(?:detall[e]?|détails?|detail|depth)\s*$",
    re.I)


def _explained(text: str, ref: re.Match[str]) -> bool:
    inline = _INLINE.match(text, ref.end())
    if not inline:
        return False
    clause = inline["clause"].strip()
    return len(clause.split()) >= 2 and not _DEFERRED.search(clause)


def relies_on_context(text: str) -> bool:
    """Flag unresolved directions for editorial review, excluding quoted examples of them."""
    text = _QUOTED.sub("…", text)
    if _LATER.search(text):
        return True
    for ref in _REF.finditer(text):
        if _explained(text, ref):
            continue
        prefix = text[:ref.start()]
        if ref["direction"] or _LOOK_UP.search(prefix) or _DELEGATE.search(prefix):
            return True
        if _NOTE.search(ref[0]) and _CONDITION.search(prefix):
            continue
        if _REPORT_SUBJECT.match(text, ref.end()):
            return True
    return False


def request_claims(payload: dict[str, object], schema: dict[str, Any]) -> None:
    """Scope optional nominations to this batch. Neither a hint nor its absence authorizes a merge."""
    payload["standalone_review"] = True
    instruction = (
        " State conditions and exceptions in the note itself. Replace pointers to earlier/later passages"
        " with the supported distinction. Preserve conditional language and identify the example's subject."
        " Keep every classification field in every replacement, even for an unchanged classification.")
    flagged = [i for i, row in enumerate(records(payload["notes"]), 1)
               if any(relies_on_context(str(record(row["note"]).get(k, ""))) for k in ("title", "body_md"))]
    if flagged:
        instruction += f" Resolve context dependencies in notes {flagged}."
    pairs = payload.get("unit_candidates")
    if isinstance(pairs, list) and pairs:
        schema["properties"]["same_claims"] = {
            "type": "array", "maxItems": min(3, len(pairs)),
            "items": {"type": "string", "enum": [f"{i}+{j}" for i, j in pairs]}}
        instruction += (
            " In same_claims list up to three strongest unit_candidates as 'i+j' (local note numbers),"
            " strongest first. Prefer a principle and its worked example that answer the same practical"
            " question, even with disjoint citations. Give that question in assessment. Exclude independent"
            " decisions even when they use the same example. Use [] if none. Keep both notes.")
    payload["instruction"] = str(payload["instruction"]) + instruction


def confirmed_pairs(batch: ReviewBatch, hints: list[str], notes: list[dict[str, object]],
                    reviewed: list[tuple[dict[str, object], dict[str, Any]]],
                    ) -> list[tuple[str, str]]:
    """Bind the reviewer’s local numbers to unchanged, independently eligible notes."""
    from backend.domains.llm_wiki.cross_fragment_units import signature
    pairs = batch.payload.get("unit_candidates")
    if not hints or not isinstance(pairs, list):
        return []
    allowed = {f"{i}+{j}": (i - 1, j - 1) for i, j in pairs}
    result = []
    for hint in hints:
        if not isinstance(hint, str) or hint not in allowed:
            continue
        i, j = allowed[hint]
        if any("_review_omission" in notes[k] for k in (i, j)) or batch.targets[i][0] != batch.targets[j][0]:
            continue
        origin = reviewed[batch.targets[i][0]][0].get("origin_id")
        result.append((signature({**notes[i], "origin_id": origin}), signature({**notes[j], "origin_id": origin})))
    return result


def _words(text: str) -> set[str]:
    """Match inflections of a subject in a title and an explanation, excluding short function words."""
    topic = _CASE.sub(" ", _RULE.sub(" ", without_case_qualifier(text)))
    words = (word.removesuffix("s") for word in re.findall(r"[^\W\d_]+", topic.casefold()))
    return {w[:-1] if w.endswith(("o", "a")) else w for w in words if len(w) >= 5}


_RULE = re.compile(r"\b(?:depend\w*|dépend\w*|determina\w*|determine\w*|détermin\w*|según|segons|selon)\b", re.I)
_CASE = re.compile(r"\b(?:cas|casos|caso|cases?|exemples?|ejemplos?|examples?|ilustra\w*|illustr\w*|exemplif\w*)\b", re.I)
_GENERAL_CASE = re.compile(
    r"\b(?:en (?:cada|todo|cualquier|qualsevol) cas(?:o)?|in (?:any|each|every) case|"
    r"dans chaque cas|en tout cas)\b\s*,?\s*", re.I)


def without_case_qualifier(text: str) -> str:
    """Distinguish a general quantifier ('in each case') from a worked example."""
    return _GENERAL_CASE.sub(" ", text).strip()


def shared_questions(items: list[tuple[object, dict[str, Any]]], single: set[str],
                     claims: list[tuple[str, str]]) -> list[tuple[float, int, int]]:
    """Prioritize reviewed relationships, then nearby rule/application pairs using prose alone."""
    from backend.domains.llm_wiki.cross_fragment_units import signature

    identities = [signature(n) for _, n in items]
    hints = {pair: 1 / rank for rank, pair in enumerate(dict.fromkeys(claims), 1)}
    titles = [_words(n["title"]) for _, n in items]
    bodies = [_words(n["body_md"]) for _, n in items]
    titled_examples = [bool(_CASE.search(without_case_qualifier(n["title"]))) for _, n in items]
    examples = [titled_examples[i] or bool(_CASE.search(without_case_qualifier(n["body_md"])))
                for i, (_, n) in enumerate(items)]
    rules = [bool(_RULE.search(n["title"])) for _, n in items]
    scores = []
    for i, (origin, note) in enumerate(items):
        for j in range(max(0, i - 3), i):
            other_origin, other = items[j]
            if (other_origin != origin or other.get("_section_key") != note.get("_section_key")
                    or any(record(note.get("dimensions")).get(k) != record(other.get("dimensions")).get(k)
                           for k in single)):
                continue
            hint = hints.get((identities[j], identities[i]), 0.)
            common = titles[i] & titles[j]
            cross = (titles[i] & bodies[j]) | (titles[j] & bodies[i])
            # A worked example may name the rule's subject in its title and
            # the decisive detail only in the explanation. Topic overlap alone is insufficient.
            # A rule may figure in the example's title too. Two shared details in the
            # explanations allow the titles to use different vocabulary.
            illustration = (titled_examples[i] and rules[j]) or (titled_examples[j] and rules[i])
            details = bodies[i] & bodies[j]
            worked = illustration and (len(details) >= 2 or bool(common and cross and details - common))
            application = worked or (examples[i] != examples[j] and rules[i] and rules[j] and bool(common)
                                     and len(cross) >= 2 and len(common | cross) >= 3)
            if hint or (note.get("_section_key") and application):
                scores.append((2 * bool(hint) + application + hint + min(len(common | cross), 8) / 10, j, i))
    return sorted(scores, reverse=True)
