"""Deterministic grouping and lexical retrieval over immutable reading evidence."""
from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Callable, Iterator
from typing import Any

from backend.domains.llm_wiki.chunking import encoded, records, section_material
from backend.domains.llm_wiki.reading_quality import REVIEW_QUALITY_VERSION
from backend.domains.llm_wiki.technical_terms import retrieval_terms as retrieval_terms


def auxiliary_limit(budget: int, divisor: int, maximum: int) -> int:
    """Bound recurring navigation context independently of a large model window."""
    return min(budget // divisor, maximum)


def source_view(segment: dict[str, object]) -> dict[str, object]:
    return {"text": segment["text"], "location": segment.get("locator", {}), "document": segment.get("origin_label", "")}


def chunk_view(chunk: dict[str, object]) -> dict[str, object]:
    shared, segments = section_material(records(chunk.get("segments")))
    return {**shared, "document": chunk.get("origin_label"), "passages": [source_view(s) for s in segments]}


def iter_groups(values: list[Any], count: Callable[[str], int], limit: int,
                maximum: int, *, encoded_values: list[str] | None = None) -> Iterator[list[Any]]:
    total = len(values)
    encoded_items: list[str | None] = list(encoded_values) if encoded_values is not None else [None] * total

    def _item(index: int) -> str:
        raw = encoded_items[index]
        if raw is None:
            raw = encoded(values[index])
            encoded_items[index] = raw
        return raw

    start = 0
    while start < total:
        if count("[" + _item(start) + "]") > limit:
            raise RuntimeError("A reading item exceeds the selected model's context budget")
        cap = min(total, start + max(1, maximum))
        lo = start + 1
        if lo < cap:
            hi = cap
            step = 1
            while lo < cap:
                probe = min(cap, lo + step)
                if count("[" + ",".join(_item(i) for i in range(start, probe)) + "]") <= limit:
                    lo = probe
                    step *= 2
                else:
                    hi = probe
                    break
            while lo + 1 < hi:
                mid = (lo + hi) // 2
                if count("[" + ",".join(_item(i) for i in range(start, mid)) + "]") <= limit:
                    lo = mid
                else:
                    hi = mid
        yield values[start:lo]
        start = lo


def groups(values: list[Any], count: Callable[[str], int], limit: int,
           maximum: int = 1000000) -> list[list[Any]]:
    return list(iter_groups(values, count, limit, maximum))


def extraction_groups(chunks: list[dict[str, object]], remaining: list[dict[str, object]],
                      count: Callable[[str], int], budget: int, cap: int,
                      visual: dict[str, dict[int, tuple[str, ...]]] | None = None) -> list[list[Any]]:
    """Audit keys encode contiguous spans. Never bridge a reused or staged chunk."""
    from backend.domains.llm_wiki.reading_hierarchy import section_batches
    positions = {str(c["id"]): i for i, c in enumerate(chunks) if "id" in c}
    runs: list[list[Any]] = []
    previous = -2
    for i, chunk in enumerate(remaining):
        position = positions.get(str(chunk.get("id")), i)
        if position != previous + 1:
            runs.append([])
        runs[-1].append(chunk)
        previous = position
    return [batch for run in runs for batch in section_batches(run, [chunk_view(c) for c in run], count, budget // 5, cap, visual)]


def overview_groups(chunks: list[dict[str, object]], count: Callable[[str], int], budget: int) -> list[list[Any]]:
    # Larger source-only windows give the overview continuity without inflating
    # the detailed note response. All passages participate, including the ending.
    return groups([chunk_view(c) for c in chunks], count, max(2000, budget // 3))


def terms(text: str) -> set[str]:
    return {word for word in re.findall(r"\w+", text.casefold()) if len(word) > 3}


def relevant(values: list[dict[str, object]], query: str, count: Callable[[str], int], limit: int,
             *, text_key: str = "text", min_score: float = 0.0,
             measure: Callable[[list[dict[str, object]]], int] | None = None,
             project: Callable[[dict[str, object]], dict[str, object] | None] | None = None) -> list[dict[str, object]]:
    """Inverse document frequency reduces dominance of repeated generic words."""
    wordsets = [retrieval_terms(str(row.get(text_key, ""))) for row in values]
    frequencies = Counter(word for words in wordsets for word in words)
    requested = retrieval_terms(query)
    scores = [math.fsum(math.log(1 + len(values) / frequencies[word]) for word in sorted(words & requested))
              for words in wordsets]
    ranked = sorted(range(len(values)), key=lambda i: (-scores[i], i))
    result: list[dict[str, object]] = []
    for index in ranked:
        if scores[index] <= min_score:
            break
        candidate = project(values[index]) if project else values[index]
        if candidate is None:
            continue
        proposed = [*result, candidate]
        if (measure(proposed) if measure else count(encoded(proposed))) <= limit:
            result.append(candidate)
    return result


_QUALIFIER = re.compile(
    r"\b(?:if|when|only|but|however|unless|except\w*|si|quan|només|però|tanmateix|excepte|"
    r"cuando|solo|pero|sin embargo|sólo|quand|mais|seulement|sauf|tret|altrament|otherwise)\b", re.I)


def _excerpt(text: str, query: set[str]) -> str | None:
    from backend.domains.llm_wiki.review_risk import _SIGNAL
    if len(text) <= 320:
        return text
    parts = re.split(r"(?<=[.!?])\s+", text)
    matches = [retrieval_terms(part) & query for part in parts]
    frequency = Counter(word for words in matches for word in words)
    scores = [math.fsum(1 / frequency[w] for w in sorted(words)) for words in matches]
    best = max(range(len(parts)), key=scores.__getitem__)
    start = end = best
    def qualified(i: int) -> bool:
        return bool(_SIGNAL.search(parts[i]) or _QUALIFIER.search(parts[i]))
    while start and (qualified(start) or qualified(start - 1)):
        start -= 1
    while end + 1 < len(parts) and qualified(end + 1):
        end += 1
    # A partial condition can reverse the meaning. Drop the optional hint if it does not fit.
    excerpt = ("… " if start else "") + " ".join(parts[start:end + 1]) + (" …" if end + 1 < len(parts) else "")
    return excerpt if len(excerpt) <= 320 else None


def _preview(note: dict[str, object], query: set[str]) -> dict[str, object] | None:
    excerpt = _excerpt(str(note.get("body_md") or ""), query)
    if excerpt is None:
        return None
    positions = note.get("_positions")
    preview = {"title": note.get("title"), "body_md": excerpt}
    if isinstance(positions, list) and len(positions) > 1:
        preview.update(occurrences=len(positions), source_chunk_numbers=sorted(set(positions)))
    return preview


def reading_context(chunks: list[dict[str, object]], selected: list[dict[str, object]],
                    plans: dict[str, Any], count: Callable[[str], int], budget: int) -> dict[str, object]:
    primary = [{**s, "origin_label": c.get("origin_label")} for c in selected for s in records(c.get("segments"))]
    query = " ".join(str(s["text"]) for s in primary)
    excluded = {s["id"] for s in primary}
    neighbours = list({str(s["id"]): {**s, "origin_label": c.get("origin_label")} for c in selected
                       for s in records(c.get("context_segments")) if s["id"] not in excluded}.values())
    excluded.update(s["id"] for s in neighbours)
    originals = [{**s, "origin_label": c.get("origin_label")} for c in chunks for s in records(c.get("segments"))
                 if s["id"] not in excluded]
    min_original_score = 2.0 if len(originals) >= 8 else 0.0
    from backend.domains.llm_wiki.reading_hierarchy import landmarks, local_sources
    allowance = auxiliary_limit(budget, 12, 4000)
    anchors = local_sources(landmarks(chunks, selected, excluded), count, allowance // 2)
    reserved = {s["id"] for s in anchors}
    retrieved = anchors + relevant([s for s in originals if s["id"] not in reserved], query, count,
                                   allowance - (count(encoded(anchors)) if anchors else 0), min_score=min_original_score)
    from backend.domains.llm_wiki.interpretation_context import distinct_previews
    prior = distinct_previews(chunks, plans)
    query_terms = retrieval_terms(query)
    notes = relevant(prior, query, count, auxiliary_limit(budget, 14, 3500),
                     project=lambda row: _preview(row, query_terms))
    return {"evidence": [*primary, *neighbours, *retrieved],
            "neighbours": [source_view(s) for s in neighbours],
            "retrieved_originals": [source_view(s) for s in retrieved],
            "related_notes": notes}


def state_progress(state: dict[str, Any]) -> tuple[int, ...]:
    # Obsolete reviews are discarded before acceptance; they cannot outrank
    # reusable current reviews simply because an older job finished more batches.
    reviews = len(state.get("reviewed_groups", {})) if state.get("review_quality_version") == REVIEW_QUALITY_VERSION else 0
    return (len(state.get("plans", {})), reviews,
            int(bool(state.get("notes_map"))), int(bool(state.get("global_map"))), len(state.get("maps", [])),
            len(state.get("independent_reviews", {})), int(bool(state.get("independent_synthesis"))),
            sum(len(draft["chunks"]) for draft in state.get("review_drafts", {}).values()),
            sum(bool(p.get("manual_review_key")) for p in state.get("pending_audits", {}).values())
            + sum(bool(p.get("manual_review_key")) for p in state.get("pending_review_groups", {}).values()))


def order_extraction(state: dict[str, Any], chunks: list[dict[str, object]]) -> None:
    # A failed earlier batch may be completed on resume after a paid sibling.
    # Keep retrieval ties and synthesis material in source order either way.
    from backend.domains.llm_wiki.contextual_reading import fingerprint
    plans = state["plans"]
    state["plans"] = {str(c["id"]): plans[str(c["id"])] for c in chunks if str(c["id"]) in plans}
    observations = state["observations"]
    ordered = {}
    for start in range(len(chunks)):
        ids: list[object] = []
        for chunk in chunks[start:start + state.get("observation_span", 4)]:
            ids.append(chunk["id"])
            key = "semantic-extract-" + fingerprint(ids)[:20]
            if key in observations:
                ordered[key] = observations[key]
    state["observations"] = {**ordered, **observations}
