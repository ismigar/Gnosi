"""PDF attachment contract for saved bibliographic results."""

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Response

from backend.domains.literature.result_pdf import (
    LiteraturePdfUnavailable,
    download_result_pdf,
    result_pdf_url,
)
from backend.services import literature_service
from backend.services.workspace_service import WorkspaceContext, require_role


router = APIRouter()


@router.get(
    "/searches/{search_id}/results/{result_id}/pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}}}},
)
async def get_result_pdf(
    search_id: str,
    result_id: str,
    context: WorkspaceContext = Depends(require_role("editor")),
) -> Response:
    """Download only the open PDF link from a result already saved in this vault."""
    work = await asyncio.to_thread(literature_service.get_search_result, context.vault_path, search_id, result_id)
    url = result_pdf_url(work)
    if not url:
        raise HTTPException(404, "No direct open PDF is available for this result.")
    try:
        body = await download_result_pdf(url)
    except LiteraturePdfUnavailable as error:
        raise HTTPException(502, "The provider did not return an accessible PDF.") from error
    return Response(
        content=body,
        media_type="application/pdf",
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                 "Content-Disposition": 'attachment; filename="article.pdf"'},
    )
