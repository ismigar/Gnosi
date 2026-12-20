"""Shorten optional navigation only, retaining complete source and evidence envelopes."""
from __future__ import annotations

import re
from typing import Any

from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.review_risk import _SIGNAL
from backend.domains.llm_wiki.semantic_context import terms


def navigation(engine: Any, chunks: list[dict[str, Any]], overview: str) -> str:
    if not engine.state.get("reading_efficiency") or len(overview) < 800:
        return overview
    query = " ".join(str(s["text"]) for chunk in chunks for s in records(chunk.get("segments")))
    if _SIGNAL.search(query):
        return overview
    # Keep whole paragraphs or sentences in order. Never splice pieces into a new claim.
    parts = re.split(r"(?<=[.!?])\s+|\n{2,}", overview)
    if len(parts) < 5:
        return overview
    words = terms(query)
    matches = {i for i, part in enumerate(parts) if terms(part) & words}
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
    count = engine.deps.count_tokens
    return candidate if count(candidate) < count(overview) else overview
