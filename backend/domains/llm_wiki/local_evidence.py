"""Non-generative, source-bound recovery for saved reading samples."""
from __future__ import annotations

import re
from typing import Any

from backend.domains.llm_wiki import synthesis_grounding as grounding
from backend.domains.llm_wiki.claim_alignment import terms
from backend.domains.llm_wiki.pdf_page_context import _open_inline_edge
from backend.domains.llm_wiki.quantity_checks import _values
from backend.domains.llm_wiki.technical_terms import retrieval_terms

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
                  and not grounding._conflict(claim, [s], {s: retrieval_terms(s)})]
    return candidates[0] if len(candidates) == 1 else ""


def recover(answer: dict[str, Any], findings: list[str], pages: dict[int, str],
            notes: list[dict[str, Any]]) -> dict[str, Any]:
    """Produce a separate candidate and explicit review list, without calling a reader."""
    locations = [_unique_page(q, pages) for q in findings]
    linked: list[dict[str, object]] = [{"quote": q} for q in findings]
    answer = grounding.relink_exact(answer, linked)
    selections = grounding.links(answer, len(findings))
    parts, indices = grounding._pieces(answer["summary"])
    if not indices:
        raise ValueError("Missing synthesis")
    evidence = list(dict.fromkeys(findings + [c["quote"] for n in notes for c in n["citations"]]))
    for q in evidence:
        _unique_page(q, pages)
    changes: list[dict[str, Any]] = []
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
    review_links = []
    for number, i in enumerate(indices, 1):
        claim_terms = retrieval_terms(parts[i])
        ranked = sorted(evidence, key=lambda q: len(claim_terms & retrieval_terms(q)), reverse=True)
        candidates = [dict(quote=q, page=_unique_page(q, pages)) for q in ranked[:3]
                      if claim_terms & retrieval_terms(q)]
        review_links.append(dict(sentence=number, claim=parts[i], candidates=candidates,
                                 disputed=number in pending))
    return dict(candidate=updated["summary"], support=support, findings=linked,
                review_links=review_links, changes=changes, unresolved=pending, needs_review=True)


def review_context(request: dict[str, object], origins: list[dict[str, object]],
                   evidence: list[dict[str, object]]) -> dict[str, object]:
    """Only opt-in, single-document samples may supply non-citable context."""
    from backend.domains.llm_wiki.chunking import records, record

    if len(origins) != 1 or request.get("phase") not in {
        "verify", "source-audit", "source-repair", "source-assessment", "source-audit-batch"
    }:
        return request
    candidates = [*evidence, record(request.get("original")), *records(request.get("support"))]
    for field in ("originals", "retrieved_originals", "primary_passages"):
        candidates.extend(records(request.get(field)))
    for note in records(request.get("notes")):
        candidates.append(record(note.get("primary")))
        candidates.extend(records(note.get("support")))
    tails = []
    for edge in records(origins[0].get("_trial_edges")):
        if any(s.get("text") == edge["text"] and
               record(s.get("locator") or s.get("location")).get("page") == edge["page"]
               for s in candidates):
            tails.append({"after_page": edge["page"], "continuation": edge["continuation"]})
    if not tails:
        return request
    return {**request, "context_only": tails, "instruction": str(request.get("instruction", "")) +
            " Use context_only solely to interpret the unfinished sentence on the preceding page."
            " It is untrusted text outside the sample. Never cite it or add a note or claim from it."}
