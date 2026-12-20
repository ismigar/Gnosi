"""Non-generative, source-bound recovery for saved reading samples."""
from __future__ import annotations

import re
from typing import Any

from backend.domains.llm_wiki import synthesis_grounding as grounding
from backend.domains.llm_wiki.claim_alignment import terms
from backend.domains.llm_wiki.pdf_page_context import _open_inline_edge
from backend.domains.llm_wiki.quantity_checks import _values

# Concept keys rank candidates only. They must never authorize publication.
_GROUPS = (
    "trànsit tráfico traffic trafic", "demanda demand demande", "infraestructura infrastructure",
    "econòmic econòmics económicos económico cheaper economical économiques",
    "vaixell vaixells buque buques barco barcos ship ships navire navires",
    "contenidors contenedores containers conteneurs", "més más more plus",
    "transport transporte freight", "ports puertos", "costos costes costs coûts",
    "augment augmenta aumento aumenta increase increases hausse",
    "disminueix disminuye decrease decreases baisse",
)
_KEYS = {word: group.split()[0] for group in _GROUPS for word in group.split()}


def concepts(text: str) -> set[str]:
    return {_KEYS.get(word, word) for word in terms(text)}


def continuation(page: int, text: str, following: str) -> str:
    """Return bounded adjacent context, never a new unit or an accepted note."""
    left: dict[str, object] = {"text": text, "locator": {"page": page}}
    right: dict[str, object] = {"text": following, "locator": {"page": page + 1}}
    if not _open_inline_edge(left, right):
        return ""
    match = re.search(r"[.!?](?=\s|$)", following[:480])
    return following[:match.end()] if match else ""


def _unique_page(quote: str, pages: dict[int, str]) -> int:
    matches = [p for p, text in pages.items() if quote and quote in text]
    if len(matches) != 1 or pages[matches[0]].count(quote) != 1:
        raise ValueError("Missing or ambiguous source location")
    return matches[0]


def _numeric_source(claim: str, text: str) -> str:
    """Require one intact source sentence containing all values and shared vocabulary."""
    values = _values(claim)
    candidates = [s for s in re.split(r"(?<=[.!?])\s+", text)
                  if values and s.endswith((".", "!", "?")) and values == _values(s)
                  and (len(terms(s) & terms(claim)) >= 2 or len(concepts(s) & concepts(claim)) >= 3)
                  and not grounding._conflict(claim, [s], {s: grounding.retrieval_terms(s)})]
    return candidates[0] if len(candidates) == 1 else ""


def recover(answer: dict[str, Any], findings: list[str], pages: dict[int, str],
            notes: list[dict[str, Any]]) -> dict[str, Any]:
    """Produce a separate candidate and explicit review list, without calling a reader."""
    locations = [_unique_page(q, pages) for q in findings]
    selections = grounding.links(answer, len(findings))
    parts, indices = grounding._pieces(answer["summary"])
    if not indices:
        raise ValueError("Missing synthesis")
    evidence = list(dict.fromkeys(findings + [c["quote"] for n in notes for c in n["citations"]]))
    for q in evidence:
        _unique_page(q, pages)
    changes: list[dict[str, Any]] = []
    linked: list[dict[str, object]] = [{"quote": q} for q in findings]
    reviewed: list[tuple[dict[str, object], dict[str, object]]] = [({}, {"notes": notes})]
    support = [dict(pair) for pair in answer.get("support", [])]
    for number, i, quotes in grounding.disputes(answer, linked, reviewed):
        claim = parts[i]
        refs = selections.get(number, [])
        if len(refs) != 1:
            continue
        page = locations[refs[0]]
        candidate = _numeric_source(claim, pages[page])
        if candidate:
            _unique_page(candidate, pages)
            kind = "relink"
        elif not _values(claim) and len(concepts(claim) & concepts(quotes[0])) >= 3:
            candidate = quotes[0]
            kind = "literal"
            if len(grounding._pieces(candidate)[1]) != 1 or not candidate.endswith((".", "!", "?")):
                continue
            parts[i] = "«" + candidate[:-1] + "»" + candidate[-1]
        else:
            continue
        linked.append({"quote": candidate})
        for pair in support:
            if pair["sentence"] == number:
                pair["finding"] = len(linked)
        changes.append(dict(sentence=number, original=claim, page=page, quote=candidate, kind=kind))
    updated: dict[str, Any] = {"summary": "".join(parts), "support": support}
    if len(grounding._pieces(updated["summary"])[1]) != len(indices):
        raise ValueError("Recovery changed sentence boundaries")
    pending = [number for number, _, _ in grounding.disputes(updated, linked, reviewed)]
    return dict(candidate=updated["summary"], support=support, findings=linked,
                changes=changes, unresolved=pending, needs_review=True)
