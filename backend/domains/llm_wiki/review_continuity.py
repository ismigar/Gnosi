"""Supply intact continuations of a PDF review's outermost notes within its evidence allowance."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import replace
import json
from typing import Any, TYPE_CHECKING

from backend.domains.llm_wiki.chunking import encoded, record, records
from backend.domains.llm_wiki.pdf_review_excerpts import partial_citations, quote_bindings
from backend.domains.llm_wiki.review_transport import pack_review_sources
from backend.domains.llm_wiki.semantic_context import auxiliary_limit, source_view
from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key, share_review_sections
from backend.domains.llm_wiki.semantic_repairs import quote_choices

if TYPE_CHECKING:
    from backend.domains.llm_wiki.contextual_reading import ContextualReader
    from backend.domains.llm_wiki.semantic_review_execution import ReviewBatch

Source = dict[str, object]
Excerpts = dict[str, dict[str, list[tuple[int, int]]]]


def _page(source: Source) -> int:
    number = record(source.get("locator")).get("page")
    return number if type(number) is int and number > 0 else 0


def _pages(chunks: list[Source], batch: ReviewBatch) -> list[list[Source]]:
    ids = {chunks[t[0]].get("origin_id") for t in batch.targets}
    if len(ids) != 1 or not (origin := ids.pop()):
        return []
    label = chunks[batch.targets[0][0]].get("origin_label")
    if not label or any(c.get("origin_label") == label and c.get("origin_id") != origin for c in chunks):
        return []
    pages: dict[int, list[Source]] = defaultdict(list)
    positions: dict[str, set[int]] = defaultdict(set)
    for chunk in chunks:
        if chunk.get("origin_id") != origin or chunk.get("origin_label") != label or chunk.get("kind") != "pdf":
            continue
        for source in records(chunk.get("segments")):
            if number := _page(source):
                pages[number].append({**source, "origin_label": label})
                positions[str(source["id"])].add(number)
    order = []
    for direction, target in ((-1, batch.targets[0]), (1, batch.targets[-1])):
        primary = target[3]
        here = _page(primary)
        if here not in pages:
            continue
        def interrupted(source: Source) -> bool:
            text = str(source.get("text", "")).strip()
            if direction < 0:
                return text[:1].islower()
            return bool(text) and not text.endswith((".", "?", "!", "…", "»", "”", '"'))
        anchor = interrupted(primary)
        edge = interrupted(pages[here][0 if direction < 0 else -1])
        cited = [positions[str(c["segment_id"])] for c in records(target[2].get("citations"))]
        far = max([0, *(direction * (n - here) for group in cited if len(group) == 1 for n in group)])
        if not (anchor or edge or far):
            continue
        depth = max(2 if anchor or (direction < 0 and edge) else 1, min(far, 3))
        for distance in range(depth + 1):
            order.append(((far < 2, distance, not anchor, not edge, not far), here + distance * direction))
    return [pages[n] for n in dict.fromkeys(n for _, n in sorted(order)) if n in pages]


def _catalog_size(anchors: list[Source], extra: list[Source], count: Callable[[str], int],
                  excerpts: Excerpts | None = None) -> int:
    """Count the escaped quote catalog, not internal metadata absent from the model input."""
    sources = anchors + extra
    catalog, _, ids = quote_choices([source_view(s) for s in sources], bindings=quote_bindings(sources),
                                    pdf_excerpts=excerpts)
    labels = {row.get("document") for row in catalog}
    payload: dict[str, Any] = {"phase": "verify", "instruction": "", "source_quotes": catalog,
                              "retrieved_originals": [{"source": i} for i in ids[len(anchors):]]}
    if len(labels) == 1 and (label := labels.pop()):
        payload["source_document"] = label
        for row in catalog:
            del row["document"]
    share_review_sections(payload)
    pack_review_sources(payload)
    return count(json.dumps(encoded(payload), ensure_ascii=False)[1:-1])


def complete_edges(reader: ContextualReader, batch: ReviewBatch) -> ReviewBatch:
    """Append whole pages only. Keep the existing retrieval even on a tight model budget."""
    if not batch.continuity or batch.payload.get("prior_findings") or batch.payload.get("evidence_lookup"):
        return batch
    groups = _pages(reader.chunks, batch)
    if not groups:
        return batch
    from backend.services.agent_context_budget import reading_price_counter
    executor = getattr(reader.dependencies, "reviewer", None) if batch.pdf_reviewer else reader.dependencies
    model = str(getattr(executor, "model", ""))
    # This is the estimated marginal price of optional context only. The full
    # provider envelope still has to pass the runtime's hard input and cost gates.
    count, _ = reading_price_counter(str(getattr(executor, "provider", "")), model)
    limit = auxiliary_limit(min(reader.budget, getattr(executor, "input_budget", reader.budget)), 10, 8000)
    anchors = [source for target in batch.targets for source in target[4]]
    allowance = limit * 15 // 16
    retrieved = _select(anchors, batch, groups, count, allowance)
    if retrieved is not batch.retrieved:
        # Verified PDF fragments can repeat text and add dozens of quote IDs.
        # Price those exact alternatives for the shortlist before accepting it.
        excerpts = _excerpts(reader, batch, anchors + retrieved)
        if excerpts:
            shortlisted = {segment_source_key(s) for s in anchors + retrieved}
            eligible = [g for g in groups if all(segment_source_key(s) in shortlisted for s in g)]
            retrieved = _select(anchors, batch, eligible, count, allowance, excerpts)
    if retrieved is batch.retrieved:
        return batch
    return replace(batch, retrieved=retrieved, payload={**batch.payload,
                   "retrieved_originals": [source_view(s) for s in retrieved]})


def _excerpts(reader: ContextualReader, batch: ReviewBatch, evidence: list[Source]) -> Excerpts:
    finder = getattr(reader.dependencies, "pdf_quote_excerpts", None)
    if not finder:
        return {}
    retained = partial_citations([t[2] for t in batch.targets], evidence) if getattr(reader.dependencies, "reviewer", None) else []
    if not batch.pdf_reviewer and not retained:
        return {}
    return dict(finder(evidence, reader.origins, retained))


def _select(anchors: list[Source], batch: ReviewBatch, groups: list[list[Source]], count: Callable[[str], int],
            limit: int, excerpts: Excerpts | None = None) -> list[Source]:
    allowance = _catalog_size(anchors, [], count, excerpts) + limit
    retrieved = batch.retrieved
    known = {segment_source_key(s) for s in batch.evidence}
    for group in groups:
        new = {key: s for s in group if (key := segment_source_key(s)) not in known}
        if not new:
            continue
        candidate = [*retrieved, *new.values()]
        if _catalog_size(anchors, candidate, count, excerpts) <= allowance:
            retrieved = candidate
            known.update(new)
    return retrieved
