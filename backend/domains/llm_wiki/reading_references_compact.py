"""Lossless aliases in the model input only. Stored evidence stays literal."""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from backend.domains.llm_wiki.chunking import encoded


def share_observations(payload: dict[str, Any]) -> None:
    notes = payload["notes"]
    keys = [encoded(n.get("prior_observations")) for n in notes]
    counts = Counter(keys)
    refs: dict[str, str] = {}
    catalog = {}
    updated = []
    if "shared_observations" in payload or any("observation_set" in n for n in notes):
        return
    for key, note in zip(keys, notes, strict=True):
        if counts[key] < 2 or not note.get("prior_observations"):
            updated.append(note)
            continue
        name = refs.setdefault(key, str(len(refs) + 1))
        item = dict(note, observation_set=name)
        catalog[name] = item.pop("prior_observations")
        updated.append(item)
    instruction = " Apply all shared_observations[observation_set] as prior_observations to each referencing note."
    replacement = {"notes": updated, "shared_observations": catalog}
    if catalog and len(encoded(replacement)) + len(instruction) < len(encoded({"notes": notes})):
        payload.update(replacement)
        payload["instruction"] += instruction


def share_provisional(payload: dict[str, Any], quotes: dict[int, str], sources: dict[int, str]) -> None:
    """A common string in two originals is never enough to resolve an evidence ID."""
    provisional = payload.get("provisional_review")
    if not isinstance(provisional, dict) or not provisional.get("changes"):
        return
    ids: dict[tuple[str, str], list[int]] = defaultdict(list)
    for i, quote in quotes.items():
        if sources.get(i):
            ids[quote, sources[i]].append(i)
    updated = []
    for change in provisional["changes"]:
        note = change.get("replacement", {})
        words, owners = note.get("quotes", []), note.get("quote_source_keys", [])
        if words and len(words) == len(owners) and "provisional_quote_ids" not in note:
            matches = [ids[q, k] for q, k in zip(words, owners, strict=True)]
            if all(len(group) == 1 for group in matches):
                item = {k: v for k, v in note.items() if k not in ("quotes", "quote_source_keys")}
                item["provisional_quote_ids"] = [group[0] for group in matches]
                change = {**change, "replacement": item}
        updated.append(change)
    instruction = " provisional_quote_ids reference the exact quotes and originals in source_quotes in order. Reassess each."
    if len(encoded(updated)) + len(instruction) < len(encoded(provisional["changes"])):
        provisional["changes"] = updated
        payload["instruction"] += instruction
