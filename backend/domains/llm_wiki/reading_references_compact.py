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


def compact_section_quotes(payload: dict[str, Any]) -> None:
    """Shorten only plain choices, after binding IDs to literal text and full locators."""
    if not payload.get("section_paths"):
        return
    original = payload["source_quotes"]
    compact = []
    for source in original:
        loc = dict(source["location"])
        path = payload["section_paths"].get(loc.get("section_path_ref"))
        if path and isinstance(path[-1], dict) and loc.get("section") and loc["section"] == path[-1].get("title"):
            del loc["section"]
        quotes = [[q["quote_id"], q["text"]] if set(q) == {"quote_id", "text"} else q
                  for q in source["quotes"]]
        compact.append({**source, "location": loc, "quotes": quotes})
    rule = (" In source_quotes, a two-item array is [quote_id,text]. Keep object-format excerpts unchanged."
            " A shared section_path_ref supplies the final section title when omitted.")
    if len(encoded(compact)) + len(rule) < len(encoded(original)):
        payload["source_quotes"] = compact
        payload["instruction"] += rule


def pack_interpretation(payload: dict[str, Any]) -> None:
    """Shorten the wire after constructing authoritative source and quote bindings."""
    packed = []
    for item in payload["source_quotes"]:
        if set(item) != {"source", "location", "quotes"}:
            return
        loc = dict(item["location"])
        row = [item["source"], loc.pop("page", None), loc.pop("paragraph", None),
               loc.pop("section_path_ref", None), item["quotes"]]
        if loc:
            row.append(loc)
        packed.append(row)
    payload["source_quotes"] = packed
    payload["primary_passages"] = [p["source"] for p in payload["primary_passages"].values()]
    payload["instruction"] += (
        " primary_passages lists source numbers for passage_1 onward in order. Each source_quotes row is"
        " [source_number,page,paragraph,section_path_ref,quotes,optional_other_location_fields]."
        " A null field is unavailable. Use quote IDs for citations, never page or source numbers.")


def compact_catalog(payload: dict[str, Any]) -> None:
    from backend.domains.llm_wiki.semantic_quote_contracts import share_review_sections

    share_review_sections(payload)
    if payload.get("phase") == "interpret" and payload.pop("compact_reading_units", False):
        pack_interpretation(payload)
