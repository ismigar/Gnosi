"""Conservative, source-local guards for bounds, fractions, powers and SI scale."""
from __future__ import annotations

from collections import Counter
from fractions import Fraction
import re

from backend.domains.llm_wiki.quantity_checks import _NUMBER, _POWER, _DIGITS, _MEASURE

# Normalize an SI scale only when a single, complete statement is otherwise identical.
_SCALE = {"kg": ("g", 1000000000), "g": ("g", 1000000), "mg": ("g", 1000),
          "µg": ("g", 1), "μg": ("g", 1), "mcg": ("g", 1),
          "km": ("m", 1000000), "m": ("m", 1000), "cm": ("m", 10), "mm": ("m", 1),
          "L": ("L", 1000), "mL": ("L", 1)}
_DECIMAL = re.compile(r"[+−-]?[0-9]{1,24}(?:[.,][0-9]{1,24})?")
_BOUND = re.compile(
    r"<=|>=|≤|≥|<|>|≠|≈|±|=|\b(?:at least|at most|up to|no more than|no less than|"
    r"less than|more than|above|below|under|over|maxim(?:um|al)?|minim(?:um|al)?|"
    r"m[àá]xim[oa]?|mínim[oa]?|menys de|més de|menos de|más de|inferior a|superior a|"
    r"moins de|plus de|au moins|au plus|inférieur à|supérieur à|com a poc)\b", re.I)
_FRACTION = r"[¼½¾⅓⅔⅕⅖⅗⅘⅙⅚⅛⅜⅝⅞]"
_EXPRESSION = re.compile(
    rf"(?<!\w)(?:{_DIGITS}{_POWER}(?:\s*[/⁄]\s*{_DIGITS}{_POWER})?|[+−-]?{_FRACTION})(?:\s*{_MEASURE})?", re.I)
_SPECIAL = re.compile(r"(?<!\w)[+−-]\s*(?=\d)|[/⁄^⁰¹²³⁴⁵⁶⁷⁸⁹]|" + _FRACTION)


def _scaled(text: str) -> tuple[str, str, Fraction] | None:
    match = _NUMBER.search(text)
    if not match or match[2] not in _SCALE or not _DECIMAL.fullmatch(match[1]):
        return None
    raw = match[1].replace("−", "-").replace(",", ".")
    # Reject ambiguous thousands separators and compound units.
    if re.fullmatch(r"[+-]?[1-9]\d{0,2}\.\d{3}", raw):
        return None
    tail = text[match.end():].strip().rstrip(".!?")
    if tail.startswith(("/", "·", "*", "^")):
        return None
    frame = text[:match.start()] + "#" + tail
    if any(c.isnumeric() for c in frame):
        return None
    unit, scale = _SCALE[match[2]]
    return " ".join(frame.split()), unit, Fraction(raw) * scale


def converted_statement(claim: str, quotes: list[str]) -> bool:
    value = _scaled(claim)
    return value is not None and any(_scaled(q) == value for q in quotes)


def same_measurement(claim: str, source: str) -> bool:
    if claim == source or not any(c.isdigit() for c in claim):
        return False
    value = _scaled(claim)
    return value is not None and value == _scaled(source)


def _bound(text: str) -> str:
    if re.fullmatch(r"maxim(?:um|al)?|m[àá]xim[oa]?", text, re.I):
        return "maximum"
    if re.fullmatch(r"minim(?:um|al)?|mínim[oa]?", text, re.I):
        return "minimum"
    return text.casefold()


def _signatures(text: str) -> Counter[tuple[str, tuple[str, ...]]]:
    values: Counter[tuple[str, tuple[str, ...]]] = Counter()
    for part in re.split(r"(?<=[.!?;])\s+|\n+", text):
        part = re.sub(r"(?<!\w)([+−-])\s+(?=\d)", r"\1", part)
        last = 0
        matches = list(_EXPRESSION.finditer(part))
        for i, match in enumerate(matches):
            bounds = tuple(_bound(m[0]) for m in _BOUND.finditer(part[last:match.start()]))
            if i == len(matches) - 1:
                bounds += tuple("after:" + _bound(m[0]) for m in _BOUND.finditer(part[match.end():]))
            values[re.sub(r"\s+", "", match[0]).replace("−", "-"), bounds] += 1
            last = match.end()
    return values


def math_conflict(claim: str, quotes: list[str]) -> bool:
    """Check that the value is supported with its own mathematical operators."""
    if not any(c.isnumeric() for c in claim) or claim in quotes:
        return False
    from backend.domains.llm_wiki.reading_evidence import evidence_conflict
    if evidence_conflict(claim, quotes):
        return True
    if not any(_SPECIAL.search(q) or _BOUND.search(q) for q in [claim, *quotes]):
        return False
    required = _signatures(claim)
    available: Counter[tuple[str, tuple[str, ...]]] = Counter()
    for quote in quotes:
        available.update(_signatures(quote))
    return any(key not in available for key in required)
