"""Ask for support for a risky retitle inside the existing reviewer answer."""
from __future__ import annotations

import re
from typing import Any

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


def _specifics(title: str, body: str) -> set[str]:
    # Only flag for justification. Names and dates can be essential to the claim.
    words = re.findall(r"\w+", title)
    interior = set(re.findall(r"\b([A-ZÀ-Þ]\w+)", body))
    interior.difference_update({"El", "Els", "La", "Las", "Les", "Los", "Le", "Un", "Una", "Une", "The", "An"})
    return {w.casefold() for i, w in enumerate(words)
            if w[0].isdigit() or (w[0].isupper() and (i or w in interior))}


def _supported(proof: dict[str, Any], title: str, body: str, chosen: list[int]) -> bool:
    """Check the binding, not the grammar. The reviewer judges what the evidence means."""
    claim, why = proof["claim"].strip(), proof["why"].strip()
    if type(proof["cite"]) is not int or proof["cite"] not in chosen:
        return False
    if not claim or not title.endswith(claim) or claim == title or not title[:-len(claim)].endswith(" "):
        return False
    words = re.findall(r"[^\W\d_]+", claim)
    if len(words) < 2 or not words[0].islower() or not (terms(claim) & terms(body)):
        return False
    if words[0] in {"de", "del", "dels", "du", "des", "of", "d", "the", "el", "la", "els", "les", "las", "los"}:
        return False
    return (len(why.split()) >= 4 and why.casefold() not in {title.casefold(), claim.casefold()}
            and bool(terms(why) & terms(title + " " + body)))


def reviewed_title(value: Any, originals: list[str], body: str, chosen: list[int]) -> str | None:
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
        return title if _supported(value, title, body, chosen) else None
    specifics = _specifics(title, body)
    if _CASE.match(title) or any(specifics - _specifics(old, body) for old in originals):
        return None
    return title
