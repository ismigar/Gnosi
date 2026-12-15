"""Recover literal support across sections without treating old prose as evidence."""
from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable
from typing import Any

from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.reading_hierarchy import Chunk, path, route
from backend.domains.llm_wiki.semantic_context import source_view
from backend.domains.llm_wiki.semantic_repairs import original_spans

Links = dict[str, list[tuple[Chunk, str]]]
_NUMBER = r"(?:[IVXLCDM]+|\d+)(?:\.\d+){1,5}(?![\d.]\d)"
_HEADING = re.compile(r"^\s*(" + _NUMBER + r")(?=\W|$)", re.I)
_REFERENCE = re.compile(r"(?:\b(?:vegeu|veg\.|véase|ver|see|cf\.|apartat|apartado|section)|§)\s+(" + _NUMBER + r")\b", re.I)


def _references(chunks: list[Chunk]) -> dict[str, str]:
    """Only unambiguous numbered destinations in this document are navigation anchors."""
    headings: dict[str, dict[tuple[str, ...], str]] = defaultdict(dict)
    for chunk in chunks:
        headings_path = path(chunk)
        if headings_path and (match := _HEADING.match(str(headings_path[-1]["title"]))):
            first = records(chunk["segments"])[0]
            headings[match[1].upper()].setdefault(route(chunk), str(first["id"]))
    return {key: next(iter(targets.values())) for key, targets in headings.items() if len(targets) == 1}


Citation = tuple[str, str, str]


def saved_citations(checkpoint: object) -> dict[Citation, None]:
    """Take only source identifiers and literals from an explicit resume lineage."""
    result: dict[Citation, None] = {}
    if not isinstance(checkpoint, dict) or not isinstance(checkpoint.get("plans"), dict):
        return result
    for plan in checkpoint["plans"].values():
        if not isinstance(plan, dict):
            continue
        for note in records(plan.get("notes")):
            for citation in records(note.get("citations")):
                quote = str(citation.get("quote") or "")
                if quote.strip():
                    result[str(note.get("source_segment_id")), str(citation.get("segment_id")), quote] = None
    return result


def section_links(chunks: list[Chunk], citations: dict[Citation, None]) -> Links:
    """Freeze once for pricing and dispatch. All text comes from the current origin."""
    segments = {str(s["id"]): {**s, "origin_label": c.get("origin_label", "")}
                for c in chunks for s in records(c["segments"])}
    links: Links = defaultdict(list)
    # Segment IDs bind document content hash, source order and literal text.
    for owner, identifier, quote in citations:
        target = segments.get(identifier)
        if owner in segments and target and quote in str(target["text"]):
            links[owner].append((target, quote))
    headings = _references(chunks)
    for owner, segment in segments.items():
        for number in _REFERENCE.findall(str(segment["text"])):
            if destination := headings.get(number.upper()):
                links[owner].append((segments[destination], ""))
    return links


def include_support(links: Links, selected: list[Chunk], payload: dict[str, Any],
                    evidence: list[Chunk]) -> list[tuple[str, str]]:
    targets = (pair for chunk in selected for primary in records(chunk["segments"])
               for pair in links.get(str(primary["id"]), []))
    return append_support(targets, payload, evidence)


def append_support(targets: Iterable[tuple[Chunk, str]], payload: dict[str, Any],
                   evidence: list[Chunk]) -> list[tuple[str, str]]:
    """Append originals only as context, and re-check non-standard spans against the PDF."""
    seen = {(s["id"], s["text"]) for s in evidence}
    partials: dict[tuple[str, str], None] = {}
    spans: dict[str, list[str]] = {}
    for target, quote in targets:
        key, text = str(target["id"]), str(target["text"])
        if (key, text) not in seen:
            payload["retrieved_originals"].append(source_view(target))
            evidence.append(target)
            seen.add((key, text))
        if key not in spans:
            spans[key] = original_spans(text)
        if quote and quote not in spans[key]:
            partials[key, quote] = None
    return list(partials)
