"""Recognize narrow, reversible restatements of a single measurement."""
from __future__ import annotations

import re
from typing import Any

from backend.domains.llm_wiki.review_risk import _SIGNAL

_TIME = re.compile(r"(?:durant|during) (?:l['’]|la |the )?[\w-]+(?: \d{4})?")
_UNSAFE = re.compile(r"\b(?:aproximadament|quasi|gairebé|menys|més|about|almost|less|more|at least|"
                     r"abans|després|before|after|pot|podria|may|can|exactament|exactly|fins|entre|between)\b", re.I)


def _frame(text: str) -> tuple[str, str] | None:
    text = " ".join(text.strip().rstrip(".").split()).replace("’", "'")
    if _SIGNAL.search(text) or _UNSAFE.search(text) or re.search(r"[;:!?]|\.(?!\d)", text):
        return None
    text = re.sub(r"(?<=\d)\s+%", "%", text)
    text = re.sub(r"^(The|El|La|Les|Els|Durant|During) ", lambda m: m[0].lower(), text)
    times = [m for m in _TIME.finditer(text) if not any(c.isdigit() for c in m[0].split()[1])]
    if len(times) > 1:
        return None
    time = ""
    if times:
        match = times[0]
        if match.start() and match.end() != len(text):
            return None
        time = match[0]
        text = (text[:match.start()] + text[match.end():]).strip(" ,")
    text = text.replace(" es va reduir un ", " va disminuir un ")
    text = text.replace(" decreased by ", " fell by ")
    # Moving a time adjunct across a second predicate can change which event it dates.
    if time and not re.fullmatch(
        r"(?:(?:el|la) [\w-]+(?: de [\w-]+)? va disminuir un |the [\w-]+ fell by )\d+(?:[.,]\d+)?%", text
    ):
        return None
    # Transform only known grammatical roles, never sort subject and object tokens.
    text = re.sub(r"^el calibratge utilitza una massa de ", "la massa de calibratge és de ", text)
    text = re.sub(r"^el (registre|arxiu|servidor)( local)? conserva dades durant (\d+ \w+)$",
                  r"les dades resten al \1\2 durant \3", text)
    return text, time


def equivalent(note: dict[str, Any], evidence: str) -> bool:
    from backend.domains.llm_wiki.quantity_checks import _NUMBER
    body = str(note.get("body_md", ""))
    if any(c.isnumeric() for c in str(note.get("title", ""))) or "\n" in evidence:
        return False
    if len(list(_NUMBER.finditer(body))) != 1 or len(list(_NUMBER.finditer(evidence))) != 1:
        return False
    original = _frame(evidence)
    return bool(original and _frame(body) == original)
