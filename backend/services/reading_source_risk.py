"""Shadow selection only. Never grant approval or suppress an independent check."""
from collections import defaultdict
import re

from backend.domains.llm_wiki.claim_alignment import CONDITION
from backend.domains.llm_wiki.claim_roles import _CAUSE, _QUALIFIERS
from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.services.reading_claim_guard import conflict
from backend.services.reading_claim_logic import challenge
from backend.services.reading_source_fields import units

_SENSITIVE = re.compile(
    r"\d|[%≈<>?!…;:]|\.\.|\b(?:one|two|three|dos|dues|tres|deux|trois|if|may|could)\b|\b(?:no|not|never|neither|without|unless|except\w*|ne|pas|jamais|sans|si|sauf|"
    r"mai|sense|cap|tampoc|sin|nunca|ni|tampoco|salvo|because|perquè|porque|donc|therefore|"
    r"always|sempre|siempre|toujours|must|might|would|should|cannot|can|debe\w*|cal|doit|"
    r"tots?|totes?|todos?|todas?|all|every|each|cada|more|less|més|menys|más|menos)\b|n['’]t\b", re.I)


def textual_risk(text, quote):
    """Only near-verbatim, unqualified support may enter the audit pool."""
    if not text.strip() or not quote.strip():
        return "missing"
    both = text + "\n" + quote
    if any(pattern.search(both) for pattern in (CONDITION, _SENSITIVE, _CAUSE, *_QUALIFIERS)):
        return "qualifier"
    if conflict(text, [quote]) or challenge(text, [quote]).get("reason"):
        return "conflict"
    # Preserve case, punctuation, argument order and attribution. No synonym dictionary.
    if " ".join(text.split()).removesuffix(".") != " ".join(quote.split()).removesuffix("."):
        return "paraphrase"
    return ""


def classify(notes, original, links, checks, *, seed, flagged=(), disputed=()):
    """Classify a reviewed draft without access to second votes or reference labels."""
    grouped = defaultdict(list)
    for check in checks:
        grouped[check["unit"]].append(check)
    changed = {i for i, note in enumerate(notes, 1) if i > len(original) or note != original[i-1]}
    recovered = {link["note"] for link in links}
    mandatory, pool = {}, []
    for key, (i, text) in units(notes).items():
        votes = grouped[key]
        if not key.startswith(f"N{i}S"):
            reason = "title_or_thesis"
        elif i in recovered:
            reason = "recovered"
        elif i in changed or i in disputed:
            reason = "edited_or_disputed"
        elif key in flagged:
            reason = "reviewer"
        elif len(votes) != 1 or votes[0]["status"] != "faithful":
            reason = "missing_or_mixed"
        else:
            vote = votes[0]
            evidence = dict(page=vote["page"], quote=vote["quote"])
            if (vote["note"] != i or vote["evidence"] != text
                    or notes[i-1]["citations"] != [evidence]):
                reason = "indirect"
            else:
                reason = textual_risk(text, vote["quote"])
        if reason:
            mandatory[key] = reason
        else:
            pool.append(key)
    pool.sort(key=lambda key: canonical_hash([seed, key]))
    count = (len(pool) + 9) // 10
    return dict(mandatory=mandatory, sample=pool[:count], deferred=pool[count:])


def audit_selection(plan, material_errors):
    """Backtest against a complete second pass. Any miss vetoes selective release."""
    errors = set(material_errors)
    unsafe = errors.intersection(plan["sample"] + plan["deferred"])
    if unsafe:
        return set(plan["mandatory"]) | set(plan["sample"]) | set(plan["deferred"])
    return set(plan["mandatory"]) | set(plan["sample"])
