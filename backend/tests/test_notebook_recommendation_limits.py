"""Public notebook recommendations keep the provider throttle explicit and scoped."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from fastapi import APIRouter, HTTPException

from backend.api.literature_research_routes import register_research_routes
from backend.domains.literature.connectors.transport import ConnectorError
from backend.domains.literature import recommendations
from backend.services.workspace_service import WorkspaceContext


@pytest.mark.parametrize(
    ("upstream_status", "retry_after", "status", "detail", "headers"),
    [
        (429, 120, 429, {"code": "notebook_recommendations_rate_limited", "retry_after_seconds": 120},
         {"Retry-After": "120"}),
        (429, None, 429, {"code": "notebook_recommendations_rate_limited"}, None),
        (503, None, 502, "Provider failed.", None),
    ],
)
def test_notebook_recommendations_preserve_provider_rate_limit(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, upstream_status: int,
    retry_after: int | None, status: int, detail: object, headers: dict[str, str] | None,
) -> None:
    router = APIRouter()
    register_research_routes(router)
    endpoint = next(route.endpoint for route in router.routes if route.path.endswith("/recommendations"))

    async def limited(_notebook_id: str, _context: WorkspaceContext) -> dict[str, object]:
        raise HTTPException(502, "Provider failed.") from ConnectorError(
            "Provider failed.", status_code=upstream_status, retry_after=retry_after,
        )

    monkeypatch.setattr(recommendations, "recommend", limited)
    context = WorkspaceContext("workspace", "tester", "editor", tmp_path, ["read"])
    with pytest.raises(HTTPException) as result:
        asyncio.run(endpoint("notebook", context))
    assert (result.value.status_code, result.value.detail, result.value.headers) == (status, detail, headers)
