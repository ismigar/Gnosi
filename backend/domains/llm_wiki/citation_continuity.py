"""Resolve a proven break in an original without making a synthetic quotation."""

from __future__ import annotations

import re

from backend.domains.llm_wiki.chunking import record, records
from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key

_CITATION = re.compile(r"\b(?:cit\w*|quot\w*|pasaje|passatg\w*|passage|source|original)\b", re.I)
_BOUNDARY = re.compile(
    r"trunc\w*|tallad\w*|incomplet\w*|cut off|split|continuac\w*|continuation|page break|"
    r"saut de page|pàgina següent|página siguiente|next page",
    re.I,
)
_OTHER_DEFECT = re.compile(
    r"misattribut\w*|false attribution|wrong (?:author|source)|atribuci[oó]n? (?:errónea|falsa|incorrecta)|"
    r"sin (?:evidencia|respaldo)|not supported|unsupported|invent\w*|fabricat\w*|causal\w*|"
    r"inventad\w*|sense (?:suport|evidència)|wrongly attributed", re.I,
)


def slice_continuities(sources: list[dict[str, object]]) -> set[tuple[str, str]]:
    """Only join mechanically split, contiguous offsets of the same original."""
    starts = {}
    for source in sources:
        locator = record(source.get("locator"))
        start, end = locator.get("char_start"), locator.get("char_end")
        if type(start) is int and type(end) is int and start < end:
            identity = (source["id"], source.get("origin_label"), tuple(
                sorted((k, repr(v)) for k, v in locator.items() if k not in ("char_start", "char_end"))))
            starts[(identity, start)] = source
    pairs = set()
    for (identity, _), source in starts.items():
        end = record(source.get("locator"))["char_end"]
        following = starts.get((identity, end))
        if following is not None:
            pairs.add((segment_source_key(source), segment_source_key(following)))
    return pairs


def preserves_continuity_citations(old: dict[str, object], note: dict[str, object]) -> bool:
    """Retain literals and allow unambiguous offset enrichment of legacy cites."""
    current = records(note.get("citations"))
    for former in records(old.get("citations")):
        if former in current:
            continue
        if "source_locator" in former:
            return False
        matching = [cite for cite in current if {k: v for k, v in cite.items() if k != "source_locator"} == former]
        if len(matching) != 1 or not isinstance(matching[0].get("source_locator"), dict):
            return False
    return True


def supports_linked_citation_finding(
    note: dict[str, object],
    primary: dict[str, object],
    issue: str,
    evidence_quote: str,
    sources: list[dict[str, object]],
    page_pairs: tuple[tuple[str, str], ...],
) -> bool:
    """Close a citation-boundary finding only with both original boundary edges cited."""
    if not (_CITATION.search(issue) and _BOUNDARY.search(issue)) or _OTHER_DEFECT.search(issue):
        return False
    if not evidence_quote.strip():
        return False
    originals = {segment_source_key(source): source for source in sources}
    primary_key = segment_source_key(primary)
    citations = records(note.get("citations"))
    for left_key, right_key in sorted(set(page_pairs) | slice_continuities(sources)):
        left, right = originals.get(left_key), originals.get(right_key)
        if left is None or right is None:
            continue
        if not (primary_key in (left_key, right_key) or (
            primary["id"] in (left["id"], right["id"])
            and any(s["id"] == primary["id"] and s.get("origin_label") == primary.get("origin_label")
                    and str(s["text"]) in str(primary["text"]) for s in (left, right))
        )):
            continue
        tail = str(left["text"]).rstrip()
        # Do not relabel separate complete sentences as a cross-boundary quote.
        if not tail or tail.endswith((".", "!", "?", "…", "。", "！", "？")):
            continue
        head = str(right["text"]).lstrip()
        left_quotes = [str(c["quote"]).strip() for c in citations if c.get("segment_id") == left["id"]
                       and isinstance(c.get("quote"), str) and c["quote"] in str(left["text"])
                       and ("source_locator" not in c or c["source_locator"] == left.get("locator"))]
        right_quotes = [str(c["quote"]).strip() for c in citations if c.get("segment_id") == right["id"]
                        and isinstance(c.get("quote"), str) and c["quote"] in str(right["text"])
                        and ("source_locator" not in c or c["source_locator"] == right.get("locator"))]
        for a in left_quotes:
            for b in right_quotes:
                if (a and b and a != b and tail.endswith(a) and head.startswith(b)
                        and evidence_quote.strip() in (a, b)):
                    return True
    return False
