"""Restore optional long quotations from their exact boundaries within a correction slot."""

from __future__ import annotations

from copy import deepcopy
import re
import unicodedata
from typing import Any

from backend.domains.llm_wiki.semantic_context import source_view

INSTRUCTION = (
    " For a long replacement note quote you may return @span(N) FIRST || LAST. "
    "N is the source position in this passage: 1 for the original, followed by its support in order. "
    "FIRST and LAST must each contain at least three exact words and occur once in that source. "
    "The quote includes both boundaries and every character between them. Use a verbatim quote "
    "when boundaries are ambiguous. Keep evidence_quote a short verbatim primary quote."
)
_SELECTOR = re.compile(r"@span\(([1-9][0-9]{0,2})\) (.+?) \|\| (.+)", re.DOTALL)


def _word_count(boundary: str) -> int:
    return sum(any(char.isalnum() for char in token) for token in boundary.split())


def _inside_word(text: str, offset: int) -> bool:
    def part(char: str) -> bool:
        return char.isalnum() or char == "_" or unicodedata.category(char).startswith("M")

    def joined(index: int) -> bool:
        if not 0 <= index < len(text):
            return False
        if part(text[index]):
            return True
        return (
            text[index] in "'’·‐‑-\u00ad"
            and 0 < index < len(text) - 1
            and part(text[index - 1])
            and part(text[index + 1])
        )

    return joined(offset - 1) and joined(offset)


def _restore(selector: str, views: list[dict[str, Any]], sources: list[dict[str, Any]]) -> str:
    match = _SELECTOR.fullmatch(selector)
    if not match:
        raise ValueError("Invalid quote span syntax")
    index = int(match[1]) - 1
    first, last = match[2], match[3]
    if index >= len(views) or min(_word_count(first), _word_count(last)) < 3 or " || " in last:
        raise ValueError("Invalid quote span source or boundaries")
    view = views[index]
    text = view.get("text")
    if not isinstance(text, str):
        raise ValueError("Quote source has no transcript")
    start, end = text.find(first), text.find(last)
    if (
        start < 0
        or end < start + len(first)
        or start != text.rfind(first)
        or end != text.rfind(last)
    ):
        raise ValueError("Quote span boundaries are absent, ambiguous or out of order")
    if any(
        _inside_word(text, point) for point in (start, start + len(first), end, end + len(last))
    ):
        raise ValueError("Quote span splits a word")
    literal = text[start : end + len(last)]
    owners = [source for source in sources if literal in source["text"]]
    if len(owners) != 1 or source_view(owners[0]) != view:
        raise ValueError("Quote span must identify exactly one supplied source")
    return literal


def restore_quotes(
    decision: dict[str, Any], views: list[dict[str, Any]], sources: list[dict[str, Any]]
) -> dict[str, Any]:
    restored = deepcopy(decision)
    for change in restored.get("changes", []):
        replacement = change.get("replacement") or {}
        quotes = replacement.get("quotes", [])
        for index, quote in enumerate(quotes):
            if quote.startswith("@span(") and not any(quote in view["text"] for view in views):
                quotes[index] = _restore(quote, views, sources)
    return restored


class SpanReview(dict[str, object]):
    """Response to a request that explicitly offered quote span selection."""


def span_binding(original: str) -> str:
    from backend.domains.llm_wiki.contextual_reading import fingerprint

    return fingerprint([original, "literal-quote-spans-v1"])


def span_request(worker: Any, reviewer: Any, payload: dict[str, Any]) -> dict[str, Any] | None:
    """Offer the optional syntax only within the same visual request's input budget."""
    from backend.domains.llm_wiki.chunking import encoded

    png = getattr(reviewer, "correction_crop", None)
    if not png or "facsimile" not in payload or len(payload.get("passages", {})) != 1:
        return None
    request = {
        **payload,
        "source_binding": span_binding(payload["source_binding"]),
        "instruction": payload["instruction"] + INSTRUCTION,
    }
    prompt = encoded(
        {
            "phase": "source-audit-batch",
            "resource": worker.title,
            "language": worker.language,
            **request,
        }
    )
    cost = reviewer.count_structured_tokens(prompt) + 4 * ((len(png) + 2) // 3) + 256
    return request if cost <= reviewer.input_budget else None
