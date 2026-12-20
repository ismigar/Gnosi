"""Shorten optional navigation only, retaining complete source and evidence envelopes."""
from __future__ import annotations

from collections.abc import Callable
import re
from typing import Any

from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.review_risk import _SIGNAL
from backend.domains.llm_wiki.technical_terms import retrieval_terms


def navigation(engine: Any, chunks: list[dict[str, Any]], overview: str) -> str:
    if not engine.state.get("reading_efficiency") or len(overview) < 800:
        return overview
    query = " ".join(str(s["text"]) for chunk in chunks for s in records(chunk.get("segments")))
    return _shorten(engine.deps.count_tokens, query, overview)


def _shorten(count: Callable[[str], int], query: str, overview: str) -> str:
    if len(overview) < 800 or _SIGNAL.search(query):
        return overview
    # Keep whole paragraphs or sentences in order. Never splice pieces into a new claim.
    parts = re.split(r"(?<=[.!?])\s+|\n{2,}", overview)
    if len(parts) < 5:
        return overview
    words = retrieval_terms(query)
    matches = {i for i, part in enumerate(parts) if retrieval_terms(part) & words}
    if not matches:
        return overview
    keep = {0, 1, len(parts) - 1, *matches}
    for i, part in enumerate(parts):
        if _SIGNAL.search(part) or i in matches:
            keep.update((i - 1, i, i + 1))
    short = "\n".join(part for i, part in enumerate(parts) if i in keep)
    if len(short) >= len(overview) * .85:
        return overview
    candidate = "Selected overview excerpts in source order:\n" + short
    return candidate if count(candidate) < count(overview) else overview


def focus_review(reader: Any, payload: dict[str, object], targets: list[Any]) -> None:
    """Replace only navigation. Never filter the originals, catalogue or evidence questions."""
    from backend.domains.llm_wiki.reading_hierarchy import path
    from backend.domains.llm_wiki.chunking import encoded
    from backend.domains.llm_wiki.review_risk import high_risk
    if (not targets or any(high_risk(str(t[3]["text"]), t[2]) for t in targets)
            or any(payload.get(k) for k in ("prior_findings", "provisional_review", "disputed_claims", "evidence_lookup", "separate_pdf_assessment"))
            or any(e.get("validation_issues") or e.get("prior_observations") for e in records(payload.get("notes")))):
        return
    selected = [reader.chunks[i] for i in dict.fromkeys(t[0] for t in targets)]
    headings = [str(n["title"]) for c in selected for n in path(c)]
    if not headings:
        return
    query = " ".join(dict.fromkeys(headings)) + " " + " ".join(
        f"{t[2]['title']} {t[2]['body_md']} {t[3]['text']}" for t in targets)
    if _SIGNAL.search(query):
        return
    count = reader.dependencies.count_tokens
    proposed = dict(payload)
    for field in ("global_map", "all_notes_map"):
        proposed[field] = _shorten(count, query, str(payload[field]))
    if proposed == payload:
        return
    proposed["review_headings"] = list(dict.fromkeys(headings))
    proposed["instruction"] = str(payload["instruction"]).replace(
        "the joint map of ALL notes", "the supplied navigation excerpts") + (
        " Maps may be partial. Absence is not evidence. Request additional originals for unresolved context.")
    if count(encoded(proposed)) < count(encoded(payload)):
        payload.update(proposed)
