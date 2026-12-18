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
            starts[(identity, start)] = (source, end)
    pairs = set()
    for (identity, _), (source, end) in starts.items():
        following = starts.get((identity, end))
        if following is not None:
            pairs.add((segment_source_key(source), segment_source_key(following[0])))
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


def _matching_citation_texts(citations: list[dict[str, object]], source: dict[str, object]) -> list[str]:
    return [
        quote.strip() for citation in citations
        if citation.get("segment_id") == source["id"]
        and isinstance(quote := citation.get("quote"), str)
        and quote in str(source["text"])
        and ("source_locator" not in citation or citation["source_locator"] == source.get("locator"))
    ]


def body_quote_has_linked_citations(citation: dict[str, object], notes: list[dict[str, object]],
                                    sources: list[dict[str, object]],
                                    page_pairs: tuple[tuple[str, str], ...]) -> bool:
    """Release a dangling inline quote only when one note cites both exact edges."""
    by_key = {segment_source_key(source): source for source in sources}
    for left_key, right_key in page_pairs:
        left, right = by_key.get(left_key), by_key.get(right_key)
        if not left or not right:
            continue
        left_locator, right_locator = (record(source.get("locator")) for source in (left, right))
        left_page, right_page = left_locator.get("page"), right_locator.get("page")
        if (type(left_page) is not int or type(right_page) is not int or right_page != left_page + 1
                or left.get("origin_label") != right.get("origin_label")):
            continue
        tail, head = str(left["text"]).rstrip(), str(right["text"]).lstrip()
        if not tail or not head or tail.rstrip('»”")]}’').endswith((".", "!", "?", "…", "。", "！", "？")):
            continue
        old_text = str(citation.get("quote", "")).strip()
        matching = [side for side in (left, right) if _matching_citation_texts([citation], side)]
        if len(matching) != 1 or not old_text:
            continue
        if not (tail.endswith(old_text) if matching[0] is left else head.startswith(old_text)):
            continue
        for note in notes:
            exact = records(note.get("citations"))
            # Never mistake an occurrence of the same words on another page
            # for the original bound locator. Do not mix citations from notes.
            a = _matching_citation_texts(exact, left)
            b = _matching_citation_texts(exact, right)
            if (old_text in (a if matching[0] is left else b)
                    and any(x and y and x != y and tail.endswith(x) and head.startswith(y) for x in a for y in b)):
                return True
    return False



_INLINE_LITERAL = re.compile(r'«([^»\n]+)»|“([^”\n]+)”|(?<!\w)"([^"\n]+)"')


def has_synthetic_boundary_quote(note: dict[str, object], sources: list[dict[str, object]],
                                 page_pairs: tuple[tuple[str, str], ...]) -> bool:
    """A continuous interpretation may not be passed off as one verbatim PDF span."""
    inline = {" ".join(next(x for x in m.groups() if x is not None).split())
              for m in _INLINE_LITERAL.finditer(str(note.get("body_md", "")))}
    if not inline or not page_pairs:
        return False
    by_key = {segment_source_key(source): source for source in sources}
    citations = records(note.get("citations"))
    per_source = {key: _matching_citation_texts(citations, src) for key, src in by_key.items()}
    for left_key, right_key in page_pairs:
        left, right = by_key.get(left_key), by_key.get(right_key)
        if not left or not right:
            continue
        tail, head = str(left["text"]).rstrip(), str(right["text"]).lstrip()
        for a in per_source[left_key]:
            if not a or not tail.endswith(a):
                continue
            for b in per_source[right_key]:
                if not b or not head.startswith(b):
                    continue
                joined = {" ".join((a + " " + b).split())}
                if a.endswith(("-", "‐", "\u00ad")):
                    joined.add(" ".join((a[:-1] + b).split()))
                if joined & inline:
                    return True
    return False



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
        left_quotes = _matching_citation_texts(citations, left)
        right_quotes = _matching_citation_texts(citations, right)
        for a in left_quotes:
            for b in right_quotes:
                if (a and b and a != b and tail.endswith(a) and head.startswith(b)
                        and evidence_quote.strip() in (a, b)):
                    return True
    return False
