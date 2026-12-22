"""Flag unsupported numeric claims for verification. Never rewrite a value locally."""
from __future__ import annotations

import re
from typing import Any

from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.review_selection import passage_key

_UNIT = (r"%|‰|[$€£¥]|°[cf]|(?:da|[qryzafpnµμmcdhkgtpe])?"
         r"(?:g|l|m|s|h|a|mol|cd|k|hz|n|pa|j|w|v|c|f|Ω|ohm|bq|gy|sv|wh|ev|b|byte|bit|cal|rad)|"
         r"mcg|mmhg|rpm|ppm|ppb|min|ft|mph|lbs?|oz|bar|ha|eur|usd|gbp|"
         r"dies|días|days|jours|months|mesos|meses|mois|hores|horas|hours|heures|years|anys|años|ans")
_DIGITS = r"[+−-]?\d+(?:[.,]\d+)*(?:[eE][+−-]?\d+)?"
_POWER = r"(?:[⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+|\^[+−-]?\d+)?"
_FACTOR = rf"(?:{_UNIT}){_POWER}(?!\w)"
_MEASURE = rf"{_FACTOR}(?:(?:[ \t]+|\s*[/·⋅×*]\s*){_FACTOR})*"
_NUMBER = re.compile(rf"(?<!\w)({_DIGITS})(?:\s*({_MEASURE}))?", re.I)
_CURRENCY = re.compile(rf"[$€£¥]\s*{_DIGITS}")
_DATE = re.compile(r"(?<!\d)\d{1,4}[-/.]\d{1,4}(?:[-/.]\d{1,4})?(?!\d)")
_MONTH = (r"jan\w*|feb\w*|mar\w*|apr\w*|may|jun\w*|jul\w*|aug\w*|sep\w*|oct\w*|nov\w*|dec\w*|"
          r"gener|enero|abr\w*|mai\w*|mayo|ago\w*|setembre|desembre|dic\w*|fév\w*|avr\w*|août|déc\w*")
_WRITTEN_DATE = re.compile(
    rf"\b(?:\d{{1,2}}\s+(?:de\s+|d['’])?(?:{_MONTH})|(?:{_MONTH})\.?\s+(?:de\s+)?(?:\d{{4}}|\d{{1,2}}))"
    rf"(?:,?\s+(?:de\s+)?\d{{4}})?\b", re.I)
_RANGE = re.compile(
    rf"(?<!\w){_DIGITS}(?:\s*{_MEASURE})?(?:\s+(?:and|i|y|et|to|a|à)\s+|\s*[-–—]\s*)"
    rf"{_DIGITS}(?:\s*{_MEASURE})?", re.I)


def _values(text: str) -> set[tuple[str, str]]:
    return {(m[1].replace("−", "-"), re.sub(r"\s+", " ", m[2] or "")) for m in _NUMBER.finditer(text)}


def _numeric_prose(text: str, literals: set[str]) -> str:
    """Isolate complete verbatim evidence paragraphs from the author's own figures."""
    paragraphs = text.split("\n\n")
    if len(paragraphs) < 2:
        return text
    retained: list[str] = []
    for part in paragraphs:
        if (retained and retained[-1].endswith((".", "!", "?")) and part.startswith("“")
                and part.endswith((".”", "!”", "?”")) and part[1:-1] in literals
                and part[1].isupper() and part.count("“") == part.count("”") == 1):
            continue
        retained.append(part)
    return "\n\n".join(retained)


def _structures(claim: str, evidence: str) -> bool:
    # Preserve ordered dates and ranges even when every individual digit is supported.
    digits = set(re.findall(r"\d+", claim))
    for pattern in (_DATE, _WRITTEN_DATE, _RANGE, _CURRENCY):
        asserted = set(pattern.findall(claim))
        original = set(pattern.findall(evidence))
        if asserted - original:
            return True
        if any(digits.intersection(re.findall(r"\d+", value)) for value in original - asserted):
            return True
    return False


def _unbound_claim(note: dict[str, Any], evidence: str) -> bool:
    # Token equality alone cannot prove that a quantity still qualifies the
    # same subject. Escalate nonliteral numeric sentences for human/model
    # judgement instead of treating a paraphrase as a proven discrepancy.
    def sentences(text: str) -> set[str]:
        return {" ".join(piece.split()).rstrip(".!?") for piece in re.split(r"(?<=[.!?])\s+", text)
                if any(c.isnumeric() for c in piece)}

    quoted = sentences(evidence)
    literals = {" ".join(str(c.get("quote", "")).split()) for c in records(note.get("citations"))}

    def unbound(text: str) -> bool:
        for piece in sentences(text) - quoted:
            # Only a complete, explicitly quoted sentence can carry its own
            # punctuation. Keep surrounding assertions and partial quotes strict.
            if (piece.startswith("“") and piece.endswith((".”", "!”", "?”"))
                    and piece[1:-1] in literals and "“" not in piece[1:] and "”" not in piece[:-1]):
                continue
            return True
        return False

    return any(unbound(str(note.get(field, ""))) for field in ("title", "body_md"))


def _cut_quote(note: dict[str, Any], sources: list[dict[str, object]]) -> bool:
    # A literal substring may still omit a denominator, range endpoint or sign.
    # Require the numeric sentences to be complete in the bound original too.
    for citation in records(note.get("citations")):
        quote = str(citation.get("quote", ""))
        if not any(c.isnumeric() for c in quote):
            continue
        matches = {str(s.get("text", "")) for s in sources
                   if s.get("id") == citation.get("segment_id")
                   and s.get("locator") == citation.get("source_locator", s.get("locator"))
                   and quote in str(s.get("text", ""))}
        if len(matches) != 1:
            return True
        source = next(iter(matches))
        # Line wrapping is not a sentence boundary, including OCR continuations.
        # Ambiguous occurrences may have different trailing qualifiers.
        if source.count(quote) != 1 or _unbound_claim({"body_md": quote}, source):
            return True
    return False


def discrepancies(note: dict[str, Any], sources: list[dict[str, object]] | None = None) -> list[str]:
    claim = f"{note.get('title', '')} {note.get('body_md', '')}"
    asserted = _values(claim)
    if not any(c.isnumeric() for c in claim):
        return []
    evidence = "\n".join(str(c.get("quote", "")) for c in records(note.get("citations")))
    from backend.domains.llm_wiki.measurement_guard import same_measurement, math_conflict

    if (not any(c.isnumeric() for c in str(note.get("title", "")))
            and same_measurement(str(note.get("body_md", "")), evidence)
            and (sources is None or not _cut_quote(note, sources))):
        return []
    if math_conflict(f"{note.get('title', '')}\n{note.get('body_md', '')}".strip(), [evidence]):
        return ["Verify the bound, sign, fraction, exponent and units against the original."]
    available = _values(evidence)
    if asserted and not available:
        return ["Verify the numbers or dates in this note against the original. Its quotes contain no digits."]
    missing = {n + unit for n, unit in asserted if (n, unit) not in available}
    if not missing:
        if sources is not None and _cut_quote(note, sources):
            return ["Verify the full numeric statement in the original beyond the quoted boundaries."]
        literals = {str(c.get("quote", "")) for c in records(note.get("citations"))}
        body = _numeric_prose(str(note.get("body_md", "")), literals)
        if body != note.get("body_md", ""):
            note = dict(note, body_md=body)
            claim = f"{note.get('title', '')} {body}"
        if _structures(claim, evidence):
            return ["Verify the full date or range, including both endpoints."]
        from backend.domains.llm_wiki.quantity_equivalence import equivalent
        if _unbound_claim(note, evidence) and not equivalent(note, evidence):
            return ["Verify the numeric paraphrase, its subject, date and complete units. Retain it if supported."]
        return []
    kind = "range and its endpoints" if _RANGE.search(evidence) else "number, date, sign or unit"
    return [f"Verify the {kind} against the original. Unsupported in quoted form: " + ", ".join(sorted(missing))]


def flag_quantities(chunks: list[dict[str, object]], plans: dict[str, Any]) -> set[str]:
    """Record the concern on a disposable projection, keeping extraction receipts immutable."""
    flags: set[str] = set()
    for chunk in chunks:
        plan = plans.get(str(chunk["id"]), {})
        sources = [*records(chunk.get("segments")), *records(plan.get("evidence_segments"))]
        checks: dict[str, list[str]] = {}
        for note in records(plan.get("notes")):
            if issues := discrepancies(note, sources):
                checks.setdefault(str(note["source_segment_id"]), []).extend(issues)
        if checks:
            plan["_quantity_checks"] = checks
            flags.update(passage_key(s) for s in records(chunk.get("segments")) if str(s["id"]) in checks)
    return flags
