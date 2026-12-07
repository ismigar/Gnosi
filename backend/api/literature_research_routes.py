"""Evidence extraction and expanded bibliographic workflows."""

import json

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from backend.domains.literature.schemas import (
    DeepReviewRequest, EvidenceCellRequest, EvidenceColumnsRequest,
    LiteratureCandidateResponse, LiteratureDeepReviewResponse, LiteratureOpenTextResponse,
    LiteratureRecommendationsResponse, LiteratureReviewResponse,
)
from backend.services import literature_review_service
from backend.services.workspace_service import WorkspaceContext, require_role


def register_research_routes(router: APIRouter) -> None:
    @router.post(
        "/notebooks/{notebook_id}/recommendations",
        response_model=LiteratureRecommendationsResponse,
        response_model_exclude_unset=True,
    )
    async def recommend_notebook_works(
        notebook_id: str,
        context: WorkspaceContext = Depends(require_role("editor")),
    ) -> LiteratureRecommendationsResponse:
        from backend.domains.literature.connectors.transport import ConnectorError
        from backend.domains.literature.recommendations import recommend

        try:
            result = await recommend(notebook_id, context)
        except HTTPException as error:
            provider_error = error.__cause__
            if not isinstance(provider_error, ConnectorError) or provider_error.status_code != 429:
                raise
            delay = provider_error.retry_after
            detail: dict[str, int | str] = {"code": "notebook_recommendations_rate_limited"}
            headers = None
            if delay is not None and delay > 0:
                detail["retry_after_seconds"] = delay
                headers = {"Retry-After": str(delay)}
            raise HTTPException(429, detail=detail, headers=headers) from error
        return LiteratureRecommendationsResponse.model_validate(result)


    @router.post(
        "/reviews/{review_id}/deep",
        response_model=LiteratureDeepReviewResponse,
        response_model_exclude_unset=True,
    )
    async def run_deep_review(
        review_id: str,
        payload: DeepReviewRequest,
        background_tasks: BackgroundTasks,
        context: WorkspaceContext = Depends(require_role("editor")),
    ) -> LiteratureDeepReviewResponse:
        from backend.domains.literature.deep_review import build_report

        review = literature_review_service.get_review(review_id)
        report = await build_report(review, payload.source_ids, payload.filters, context)
        await literature_review_service.append_activity(
            review_id, "deep_review",
            {
                "strategy": {"queries": report["queries"], "search_ids": report["search_ids"]},
                "exact_queries": report["citation_queries"],
                "counts": {"analyzed": len(report["works"]), "partial": report["partial"]},
                "ai_audit": report["analysis"]["audit"],
                "notes": json.dumps(report, ensure_ascii=False),
            },
            background_tasks,
            context,
        )
        return LiteratureDeepReviewResponse.model_validate(report)


    @router.put(
        "/reviews/{review_id}/evidence-columns",
        response_model=LiteratureReviewResponse,
        response_model_exclude_unset=True,
    )
    async def update_evidence_columns(
        review_id: str,
        payload: EvidenceColumnsRequest,
        background_tasks: BackgroundTasks,
        context: WorkspaceContext = Depends(require_role("editor")),
    ) -> LiteratureReviewResponse:
        return LiteratureReviewResponse.model_validate(
            await literature_review_service.update_evidence_columns(
                review_id, [column.model_dump() for column in payload.columns], background_tasks, context
            ),
        )


    @router.post(
        "/reviews/{review_id}/candidates/{candidate_id}/open-text",
        response_model=LiteratureOpenTextResponse,
        response_model_exclude_unset=True,
    )
    async def retrieve_candidate_open_text(
        review_id: str,
        candidate_id: str,
        background_tasks: BackgroundTasks,
        context: WorkspaceContext = Depends(require_role("editor")),
    ) -> LiteratureOpenTextResponse:
        return LiteratureOpenTextResponse.model_validate(
            await literature_review_service.retrieve_open_full_text(review_id, candidate_id, background_tasks, context),
        )


    @router.put(
        "/reviews/{review_id}/candidates/{candidate_id}/evidence",
        response_model=LiteratureCandidateResponse,
        response_model_exclude_unset=True,
    )
    async def update_candidate_evidence(
        review_id: str,
        candidate_id: str,
        payload: EvidenceCellRequest,
        background_tasks: BackgroundTasks,
        context: WorkspaceContext = Depends(require_role("editor")),
    ) -> LiteratureCandidateResponse:
        return LiteratureCandidateResponse.model_validate(
            await literature_review_service.update_evidence_cell(
                review_id, candidate_id, payload, background_tasks, context
            ),
        )
