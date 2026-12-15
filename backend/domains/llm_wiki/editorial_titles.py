"""Ask for support for a risky retitle inside the existing reviewer answer."""
from __future__ import annotations

import re
from typing import Any

from backend.domains.llm_wiki.review_claims import without_case_qualifier
from backend.domains.llm_wiki.semantic_context import terms
from backend.domains.llm_wiki.semantic_contracts import TEXT, obj


# Empty explanations abstain locally, without a new repair request. The
# canonical note schema and all checks on its actual citations still apply.
JUSTIFIED = obj({"text": TEXT, "claim": {"type": "string"}, "why": {"type": "string"}, "cite": {"type": "integer"}})
GUIDANCE = (
    " Use plain titles normally. For a changed title led by a case/example or introducing a specific"
    " name/date, give {text,claim,why,cite}. Copy the title's final predicate into claim (2+ words from"
    " the explanation), justify the change in why, cite a selected quote ID of that note. Avoid case labels."
)
_CASE = re.compile(
    r"^(?:(?:els?|les?|las?|los|the|un|una|une|a|an|uns|unes|des)\s+|l[’'])?"
    r"(?:cas|casos|caso|cases?|exemples?|ejemplos?|examples?)\b", re.I)
_EXAMPLE_FRAME = re.compile(r"\b(?:exemples?|ejemplos?|examples?|cas|casos?|cases?)\b", re.I)
# The reviewer can include a connecting word in the cited span or leave
# it on the subject side. Neither split turns a topic into a predicate.
_NOUN_LINK = (
    r"(?:els?|las?|les?|los|the|un|una|une|an?|su|sus|seu|seus|seva|seves|its|their|sa|ses|"
    r"de|del|dels|of|du|des|sobre|sur|about|en|in|amb|con|with|avec|per|para|for|pour|y|i|and|et|"
    r"acerca|respecte|respecto|regarding|au|aux|al|als|dans|por|from|on|como|com|comme|as)")
_INCOMPLETE_SUBJECT = re.compile(rf"\b(?:{_NOUN_LINK}|son)\s+$", re.I)
_LINKED_TOPIC = re.compile(rf"^(?:{_NOUN_LINK}\b|[ld][’'])", re.I)
_FRAME_WORDS = re.compile(
    r"\b(?:els?|las?|les?|los|the|un|una|une|an?|l|de|del|dels|of|du|des|d|"
    r"en|in|dans|por|per|for|par|como|com|as|comme|est[aeo]s?|aquests?|aquesta|aquestes|this|these|ce|cet|ces)\b",
    re.I)
# A worked-example heading needs a positive signal in its cited predicate.
# Neither word endings nor the following article identify a verb reliably.
_RELATION = re.compile(
    r"\b(?:(?:mostr|muestr|demuestr|ilustr|il·lustr|explic|aclar|indic|oblig|ajud|ayud|revel|determin|exemplific|"
    r"ejemplific|justific|afect|implic|canvi|facilit|document|contrast|vari|varí|localit?z|identific)(?:a|an|en)|"
    r"permet(?:en|tent)?|permiten?|sirven?|(?:serv|exig|disting)eix(?:en)?|exige(?:n|nt)?|distingue(?:n|nt)?|"
    r"p(?:ot|oden|ueden?)|són|son|és|es|cal|dep[eè]ne?n?|"
    r"(?:show|explain|reveal|help|require|illustrate|demonstrate|determine|depend|allow|locate|support)s?|"
    r"(?:clarif|identif)(?:y|ies)|distinguish(?:es)?|is|are|can|may|must|"
    r"(?:montr|illustr|expliqu|aid|démontr|détermin|révèl|identifi|localis)(?:e|ent)|peut|peuvent|est|sont)\b", re.I)


def _case_title(title: str, standalone: bool) -> bool:
    if not standalone:
        return bool(_CASE.match(title))
    if not _EXAMPLE_FRAME.search(title):
        return False
    core = without_case_qualifier(title)
    return bool(_EXAMPLE_FRAME.search(core) or not _RELATION.search(core))


def _specifics(title: str, body: str, standalone: bool) -> set[str]:
    # Only flag for justification. Names and dates can be essential to the claim.
    if standalone:
        title = without_case_qualifier(title)
    words = re.findall(r"\w+", title)
    interior = set(re.findall(r"\b([A-ZÀ-Þ]\w+)", body))
    interior.difference_update({"El", "Els", "La", "Las", "Les", "Los", "Le", "Un", "Una", "Une", "The", "An"})
    if standalone:
        interior.difference_update({"En", "Al", "Si", "Quan", "Cuando", "In", "If", "When", "Dans", "Quand"})
    return {w.casefold() for i, w in enumerate(words)
            if w[0].isdigit() or (w[0].isupper() and (i or w in interior))}


def _has_subject(prefix: str) -> bool:
    """A claim needs a subject beyond a lead-in like 'For example, the ...'."""
    if _INCOMPLETE_SUBJECT.search(prefix):
        return False
    # A name in a separate heading cannot turn the following label into a predicate.
    prefix = re.split(r"[:;—–]|\s-\s", prefix)[-1]
    # A name inside "In the example of X, the ..." or a coordinated
    # noun phrase cannot justify treating a bare topic as a predicate.
    prefix = re.split(r",|\s+(?:y|i|and|et)\s+", prefix)[-1]
    # "Examples help ..." uses examples as the subject, without an introductory phrase.
    if _CASE.fullmatch(prefix.strip()):
        return True
    subject = _EXAMPLE_FRAME.sub(" ", without_case_qualifier(prefix))
    return bool(re.search(r"\w", _FRAME_WORDS.sub(" ", subject)))


def _predicate(claim: str, title: str, body: str, standalone: bool) -> bool:
    """Allow a qualifier after the cited predicate. Match complete words in the same clause."""
    if not standalone:
        return (title.endswith(" " + claim) and bool(terms(claim) & terms(body)))
    before, found, after = title.partition(claim)
    if not found or not before.endswith(" ") or (after and not re.match(r"[\s,.?!]", after)):
        return False
    if _EXAMPLE_FRAME.search(title) and (not _has_subject(before) or _LINKED_TOPIC.match(claim)):
        return False
    # Inspect the claim itself rather than guessing how many words qualify
    # the topic. Abstaining keeps both originals for manual review. Other
    # supported titles (including "in each case") need no verb heuristic.
    if _EXAMPLE_FRAME.search(without_case_qualifier(title)) and not _RELATION.match(claim):
        return False
    if re.search(r"\b(?:de|del|dels|of|du|des)\s+(?:(?:el|els|la|les|las|los|le|the|un|una|une|an?)\s+)?$", before, re.I):
        return False
    if re.search(r"\b(?:no|not|never|ne|pas|mai|nunca|sense|sin|without|sans)\s+$", before, re.I):
        return False
    # Singular/plural variation is common between a title and its explanation.
    return bool({w.removesuffix("s") for w in terms(claim)} & {w.removesuffix("s") for w in terms(body)})


def _supported(proof: dict[str, Any], title: str, body: str, chosen: list[int], standalone: bool) -> bool:
    """Check the binding, not the grammar. The reviewer judges what the evidence means."""
    claim, why = proof["claim"].strip(), proof["why"].strip()
    if type(proof["cite"]) is not int or proof["cite"] not in chosen:
        return False
    if not claim or not _predicate(claim, title, body, standalone):
        return False
    words = re.findall(r"[^\W\d_]+", claim)
    if len(words) < 2 or not words[0].islower():
        return False
    if words[0] in {"de", "del", "dels", "du", "des", "of", "d", "the", "el", "la", "els", "les", "las", "los"}:
        return False
    return (len(why.split()) >= 4 and why.casefold() not in {title.casefold(), claim.casefold()}
            and bool(terms(why) & terms(title + " " + body)))


def reviewed_title(value: Any, originals: list[str], body: str, chosen: list[int], *,
                   standalone: bool = True) -> str | None:
    """Return no new title on doubt. A retained title needs no new editorial decision."""
    raw = value.get("text") if isinstance(value, dict) else value
    if not isinstance(raw, str):
        return None
    title = raw.strip()
    if all(title == old.strip() for old in originals):
        return title
    if len(title.split()) < 2:
        return None
    if isinstance(value, dict):
        return title if _supported(value, title, body, chosen, standalone) else None
    specifics = _specifics(title, body, standalone)
    if _case_title(title, standalone) or any(specifics - _specifics(old, body, standalone) for old in originals):
        return None
    return title
