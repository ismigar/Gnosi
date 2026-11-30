"""Recommend scholarly works related to public identifiers in a saved notebook."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from backend.domains.literature.citation_map import aliases
from backend.domains.literature.repositories import _credential_value
from backend.domains.literature.study_metadata import is_retracted
from backend.domains.notebooks.repository import _connect, authorize
from backend.domains.notebooks.resources import _current_resource_snapshot
from backend.services import literature_import_service, literature_service
from backend.services.workspace_service import WorkspaceContext


async def recommend(notebook_id: str, context: WorkspaceContext) -> dict[str, Any]:
    notebook = authorize(notebook_id, context)
    _, _, pages = _current_resource_snapshot(notebook)
    with _connect() as connection:
        members = {
            row["resource_id"] for row in connection.execute(
                "SELECT resource_id FROM notebook_resources WHERE notebook_id=?",
                (notebook_id,),
            )
        }

    def scholarly_ids(work: dict[str, Any]) -> dict[str, Any]:
        identifiers = work.get("identifiers") or {}
        return {name: identifiers[name] for name in ("doi", "pmid", "arxiv") if identifiers.get(name)}

    saved = []
    for page in pages:
        if str(page.id) not in members:
            continue
        work = literature_import_service.suggested_resource_to_work(
            page.metadata or {}, provider="gnosi", provider_id=str(page.id),
        )
        if identifiers := scholarly_ids(work):
            saved.append({"id": work["id"], "identifiers": identifiers})
    if not saved:
        raise HTTPException(422, "Add at least one resource with a DOI, PMID, or arXiv identifier.")
    if not _credential_value("semantic_scholar_api_key") and _credential_value("openalex_api_key"):
        eligible = [work for work in saved if work["identifiers"].get("doi")]
        if not eligible:
            raise HTTPException(422, "OpenAlex recommendations need a DOI. Semantic Scholar also supports PMID and arXiv.")
    else:
        eligible = saved
    result = await literature_service.discover_citation_neighbors(
        context.vault_path, eligible[:5], direction="both", limit_per_seed=10,
    )
    existing = {key for work in saved for key in aliases(work)}
    works = [
        work for work in result["works"]
        if not is_retracted(work) and existing.isdisjoint(aliases(work))
    ]
    return {"provider": result["provider"], "works": works[:20], "seed_count": min(5, len(eligible))}
