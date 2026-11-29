"""Manage immutable source references and custom evidence fields in reviews."""

from typing import Any, cast
from urllib.parse import urlencode

from fastapi import BackgroundTasks, HTTPException

from backend.domains.literature import evidence
from backend.domains.literature.schemas import EvidenceCellRequest
from backend.services.workspace_service import WorkspaceContext


async def retrieve_open_full_text(
    review_id: str, candidate_id: str, background_tasks: BackgroundTasks, context: WorkspaceContext,
) -> dict[str, Any]:
    from backend.domains.literature.open_full_text import retrieve, write_snapshot
    from backend.services import literature_review_service as review_service

    row = review_service._record(review_service.CANDIDATES_TABLE_ID, candidate_id)
    if row.get("Review ID") != review_id:
        raise HTTPException(404, "Candidate does not belong to this review.")
    candidate = review_service._candidate_public(row)
    if candidate["open_full_text"]:
        return cast(dict[str, Any], candidate["open_full_text"])
    full_text = await retrieve(candidate["work"])
    write_snapshot(review_id, candidate_id, candidate["work"], full_text)
    return full_text


async def update_evidence_columns(
    review_id: str, columns: list[dict[str, Any]], background_tasks: BackgroundTasks, context: WorkspaceContext,
) -> dict[str, Any]:
    from backend.services import literature_review_service as review_service

    ids = [column["id"] for column in columns]
    labels = [column["label"].strip() for column in columns]
    if len(set(ids)) != len(ids) or len({label.casefold() for label in labels}) != len(labels) or not all(labels):
        raise HTTPException(422, "Evidence columns require distinct names and identifiers.")
    row = review_service._record(review_service.REVIEWS_TABLE_ID, review_id)
    normalized = [{"id": key, "label": label} for key, label in zip(ids, labels)]
    await review_service._patch_record(review_id, {"Evidence Columns": review_service._json(normalized)}, background_tasks, context)
    return review_service._review_public({**row, "Evidence Columns": normalized})


def _pin_cited_revision(request: EvidenceCellRequest, candidate_id: str) -> None:
    if request.cell and (ref := request.cell.notebook):
        from backend.domains.notebooks.resources import pin_notebook_revision

        pin_notebook_revision(
            ref.notebook_id, revision=ref.revision, pin_type="literature_evidence",
            pin_id=f"{candidate_id}:{request.field}",
        )


async def update_evidence_cell(
    review_id: str,
    candidate_id: str,
    request: EvidenceCellRequest,
    background_tasks: BackgroundTasks,
    context: WorkspaceContext,
) -> dict[str, Any]:
    from backend.services import literature_review_service as review_service

    review = review_service.get_review(review_id)
    custom = evidence.configured_fields(review.get("configuration", {}))
    if request.field not in evidence.EVIDENCE_FIELDS and request.field not in custom:
        raise HTTPException(422, "Choose an existing evidence column.")
    candidate = review_service._candidate_public(review_service._record(review_service.CANDIDATES_TABLE_ID, candidate_id), custom)
    if candidate["review_id"] != review_id:
        raise HTTPException(404, "Candidate does not belong to this review.")

    cell: dict[str, Any] | None = None
    if request.cell is not None:
        value = request.cell.value.strip()
        excerpt = request.cell.excerpt.strip()
        if not value or not excerpt:
            raise HTTPException(422, "A value and quotation are required.")
        if ref := request.cell.notebook:
            from backend.services import notebook_service

            notebook = notebook_service.authorize(ref.notebook_id, context)
            if notebook["visibility"] != "workspace":
                raise HTTPException(422, "Choose evidence from a workspace-visible notebook.")
            try:
                source = notebook_service.read_notebook_evidence(
                    ref.notebook_id, ref.chunk_id, revision=ref.revision
                )
            except KeyError as exc:
                raise HTTPException(404, "The original fragment is unavailable.") from exc
            resource_id = candidate.get("resource_id") or candidate["work"].get("resource_id")
            if source["resource_id"] != resource_id or not evidence.contains_quote(source["text"], excerpt):
                raise HTTPException(422, "The quotation must match a fragment of this candidate's resource.")
            query = {
                "res": source["resource_id"], "notebook": ref.notebook_id,
                "revision": ref.revision, "chunk": ref.chunk_id,
                "highlightText": excerpt,
            }
            href = "gnosi-cite:?" + urlencode(query)
            label = source["citation"]["label"]
        elif request.cell.source_kind == "open_text":
            open_text = candidate["open_full_text"] or {}
            if not evidence.contains_quote(open_text.get("text", ""), excerpt):
                raise HTTPException(422, "The quotation does not match the saved article body.")
            href = open_text["url"]
            label = "open_text"
        else:
            if not evidence.contains_quote(str(candidate["work"].get("abstract") or ""), excerpt):
                raise HTTPException(422, "The quotation does not match the saved abstract.")
            href = ""
            label = "abstract"
        cell = {"value": value, "excerpt": excerpt, "href": href, "label": label}
        if label == "open_text":
            cell["source_kind"] = "open_text"
        if request.cell.notebook:
            cell["notebook"] = request.cell.notebook.model_dump()
    _pin_cited_revision(request, candidate_id)
    await review_service.ensure_tables()
    await review_service._patch_record(
        candidate_id, {evidence.cell_property(request.field): review_service._json(cell)}, background_tasks, context
    )
    if cell is None:
        candidate["evidence_cells"].pop(request.field, None)
    else:
        candidate["evidence_cells"][request.field] = cell
    return candidate
