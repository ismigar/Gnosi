"""Bounded academic search and synthesis over persisted search results."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import HTTPException

from backend.domains.literature import open_full_text
from backend.domains.literature.connectors.normalization import filter_works
from backend.domains.literature.search import _read_search
from backend.domains.literature.study_metadata import is_retracted
from backend.services import literature_ai_service, literature_service
from backend.services.literature_models import deduplicate_works
from backend.services.workspace_service import WorkspaceContext


async def build_report(
    review: dict[str, Any], source_ids: list[str], filters: dict[str, Any], context: WorkspaceContext
) -> dict[str, Any]:
    """Plan focused academic queries, run them, and ground the report in retrieved sources."""
    eligible = {
        item["id"]: item for item in literature_service.catalog(context.vault_path)
        if item.get("available") and item.get("automated")
    }
    if source_ids and not set(source_ids) <= eligible.keys():
        raise HTTPException(422, "A selected academic source is unavailable.")
    selected_sources = set(source_ids) or {
        identifier for identifier, item in eligible.items() if item.get("enabled")
    }
    graph_sources = selected_sources & {"openalex", "semantic-scholar"}
    question = review["question"]
    plan = await asyncio.to_thread(
        literature_ai_service.run_operation,
        "query_strategy",
        {"question": question, "framework": "AUTO", "languages": ["en"]},
    )
    queries = [question]
    boolean_query = plan["result"].get("boolean_query")
    if isinstance(boolean_query, str) and boolean_query.strip() and boolean_query.strip() != question:
        queries.append(boolean_query.strip()[:2000])

    async def lookup(query: str) -> dict[str, Any]:
        started = literature_service.start_search(
            context.vault_path, query=query, filters={},
            source_ids=source_ids, limit_per_source=20, owner_user_id=context.user_id,
        )
        search_id = started["id"]
        try:
            async with asyncio.timeout(90):
                while True:
                    job = await asyncio.to_thread(_read_search, context.vault_path, search_id)
                    if job["state"] in {"completed", "failed", "cancelled"}:
                        return job
                    await asyncio.sleep(0.5)
        except (TimeoutError, asyncio.CancelledError):
            literature_service.cancel_search(context.vault_path, search_id)
            raise

    searches = await asyncio.gather(*(lookup(query) for query in queries), return_exceptions=True)
    completed = [job for job in searches if isinstance(job, dict)]
    search_works = [work for job in completed for work in job.get("results", [])]

    async def select_works(raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
        retracted_ids = {work["id"] for work in raw if is_retracted(work)}
        works = [
            work for work in filter_works(deduplicate_works(raw), filters)
            if work["id"] not in retracted_ids and not is_retracted(work) and work.get("abstract")
        ]
        if not works:
            raise HTTPException(422, "The selected sources returned no studies with an available abstract.")
        ranking = await asyncio.to_thread(
            literature_ai_service.run_operation,
            "rerank", {"mode": "local", "query": question, "works": works},
        )
        by_id = {item["id"]: item for item in works}
        return [by_id[item["id"]] for item in ranking["result"]["ranking"] if item["id"] in by_id][:30]

    selected = await select_works(search_works)
    citation_queries: dict[str, Any] = {}
    citation_partial = False
    if graph_sources:
        try:
            neighbors = await literature_service.discover_citation_neighbors(
                context.vault_path, selected[:3], limit_per_seed=5, allowed_sources=graph_sources,
                retain_seed_matches=True, allow_partial=True,
            )
        except HTTPException:
            citation_partial = True
        else:
            citation_partial = neighbors["partial"]
            citation_queries = neighbors["exact_queries"]
            if neighbors["works"]:
                selected = await select_works(search_works + neighbors["works"])

    async def open_article(work: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
        try:
            return work["id"], await open_full_text.retrieve(work)
        except HTTPException:
            return work["id"], None

    opened = await asyncio.gather(*(open_article(work) for work in [
        candidate for candidate in selected
        if (candidate.get("open_access") or {}).get("is_oa") and (candidate.get("identifiers") or {}).get("pmcid")
    ][:5]))
    full_texts = {identifier: text for identifier, text in opened if text}
    evidence = [
        {**work, "full_text": full_texts[work["id"]]["text"], "verified_full_text": True}
        if work["id"] in full_texts else work
        for work in selected
    ]
    synthesis = await asyncio.to_thread(
        literature_ai_service.run_operation,
        "synthesize", {"question": question, "criteria": review["criteria"], "works": evidence},
    )
    return {
        "analysis": synthesis,
        "works": selected,
        "full_texts": full_texts,
        "search_ids": [job["id"] for job in completed],
        "queries": queries,
        "citation_queries": citation_queries,
        "partial": citation_partial or len(completed) != len(queries) or any(
            job["state"] != "completed" or job.get("errors") for job in completed
        ),
    }
