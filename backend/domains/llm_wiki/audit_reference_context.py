"""Keep numbered references in saved findings bound to their original review slot."""

from __future__ import annotations

from collections import Counter
import re
from typing import Any

from backend.domains.llm_wiki.contextual_reading import fingerprint
from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key


def reference_source_key(source: dict[str, Any]) -> str:
    key = segment_source_key(source)
    owner = source.get("origin_id")
    return fingerprint([owner, key]) if owner is not None else key


def save_references(
    case_id: str,
    findings: list[str],
    source_keys: list[str | None],
    slot: dict[str, Any],
    quotes: list[dict[str, Any]],
) -> dict[str, Any]:
    numbers = [slot["primary"], *slot["support"]]
    original = {str(number): source_keys[number - 1] for number in numbers}
    used = {i for draft in slot["drafts"] for i in draft["quote_ids"]}
    literals = {str(i): quotes[i - 1] for i in sorted(used) if quotes[i - 1]["source"] in numbers}
    return {
        "occurrence": case_id,
        "findings": findings,
        "originals": original,
        "quotes": literals,
        "binding": fingerprint([case_id, findings, original, literals]),
    }


def bound_references(
    saved: Any,
    occurrence: str,
    findings: list[str],
    evidence: list[dict[str, Any]],
    ambiguous: set[str] | frozenset[str] = frozenset(),
) -> dict[str, Any] | None:
    if not isinstance(saved, dict) or saved.get("occurrence") != occurrence:
        return None
    issues, original, quotes = (saved.get(k) for k in ("findings", "originals", "quotes"))
    if (
        not isinstance(issues, list)
        or not isinstance(original, dict)
        or not isinstance(quotes, dict)
    ):
        return None
    if saved.get("binding") != fingerprint([occurrence, issues, original, quotes]):
        return None
    matched = [f for f in issues if f in findings]
    known_numbers = original.keys() | quotes.keys()
    if not any(
        known_numbers.intersection(re.findall(r"(?<!\d)[1-9]\d*(?!\d)", finding))
        for finding in matched
    ):
        return None
    keys = [reference_source_key(source) for source in evidence]
    counts = Counter(keys)
    current = {
        key: (i, source)
        for i, (key, source) in enumerate(zip(keys, evidence, strict=True), 1)
        if counts[key] == 1
        and (source.get("origin_id") is not None or segment_source_key(source) not in ambiguous)
    }
    remap = {old: current[key][0] for old, key in original.items() if key in current}
    bound_quotes = {}
    for old, quote in quotes.items():
        number = str(quote["source"])
        if number not in remap:
            continue
        text = current[original[number]][1]["text"]
        literal = quote.get("literal", text)
        if literal and literal in text:
            bound_quotes[old] = {
                "current_original": remap[number],
                **({"literal": literal} if literal != text else {}),
            }
    return {
        "applies_to_findings": matched,
        "past_original_to_current": remap,
        "past_quotes": bound_quotes,
        "unavailable_originals": [number for number in original if number not in remap],
        "usage": "Earlier original and quote numbers apply only to these findings. Use the mapped source for each number; keep any unmapped reference unresolved unless the supplied text independently identifies it.",
    }
