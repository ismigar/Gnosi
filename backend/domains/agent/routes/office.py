"""Authenticated Workspace Agentic Office routes."""
from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from backend.services.agent_execution_scope import bind_request_scope, current_scope
from backend.services.agent_office_org import (
    OfficeAgentCreateRequest,
    OfficeDepartmentOverride,
    OfficeNodePosition,
    OfficeOrgConfig,
    OfficeProcessRef,
    RoomId,
    create_office_agent,
    load_office_org,
    save_office_org_overrides,
)
from backend.services.agent_office_sessions import (
    OfficeArtifactRef,
    RoomDispatchPlan,
    extract_artifact_refs,
    list_room_processes,
    resolve_room_mentions,
)
from backend.services.agent_office_state import (
    OfficeSnapshot,
    build_office_snapshot,
    notify_office_change,
    office_event_stream,
)
from backend.services.ai_usage_dashboard import office_usage_report
from backend.services.plugin_access import require_plugins

router = APIRouter(
    prefix="/api/agent/office",
    tags=["Agent Office"],
    dependencies=[
        Depends(require_plugins("ai-platform")),
        Depends(bind_request_scope),
    ],
)


class OfficeOrgUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    departments: list[OfficeDepartmentOverride] = Field(default_factory=list, max_length=12)
    reports_to: dict[str, str] | None = None
    node_positions: dict[str, OfficeNodePosition] | None = None


@router.get("", response_model=OfficeSnapshot)
async def get_office_snapshot() -> OfficeSnapshot:
    """Return the live Workspace Agentic Office snapshot."""
    return await asyncio.to_thread(build_office_snapshot, current_scope())


@router.get("/events")
async def stream_office_events(
    heartbeat_seconds: float = Query(15.0, ge=1.0, le=60.0),
) -> StreamingResponse:
    """Stream real-time Workspace office state changes as NDJSON."""
    scope = current_scope()
    return StreamingResponse(
        office_event_stream(scope, heartbeat_seconds=heartbeat_seconds),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/org", response_model=OfficeOrgConfig)
async def get_office_org() -> OfficeOrgConfig:
    """Return the effective five-room organizational model."""
    return await asyncio.to_thread(load_office_org)


@router.put("/org", response_model=OfficeOrgConfig)
async def update_office_org(payload: OfficeOrgUpdateRequest) -> OfficeOrgConfig:
    """Persist admin-reviewed department overrides, hierarchy edges, and canvas positions."""
    scope = current_scope()
    if scope.role not in {"admin", "owner"}:
        raise HTTPException(status_code=403, detail="agent_office_admin_required")
    updated = await asyncio.to_thread(
        save_office_org_overrides,
        payload.departments,
        reports_to=payload.reports_to,
        node_positions=payload.node_positions,
    )
    notify_office_change(scope.workspace_id)
    return updated


@router.post("/agents")
async def create_agent_in_office(payload: OfficeAgentCreateRequest) -> dict[str, Any]:
    """Create a governed agent profile directly from the Office Org Chart."""
    scope = current_scope()
    if scope.role not in {"admin", "owner"}:
        raise HTTPException(status_code=403, detail="agent_office_admin_required")
    created = await asyncio.to_thread(create_office_agent, payload)
    notify_office_change(scope.workspace_id)
    return created


@router.get("/usage")
async def get_office_usage(
    days: int = Query(30, ge=1, le=365),
    timezone: str = Query("UTC"),
) -> dict[str, Any]:
    """Return AI usage grouped by department, workspace user, and subscription ROI."""
    return await asyncio.to_thread(office_usage_report, current_scope(), days=days, timezone=timezone)


class RoomMentionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=1, max_length=12_000)
    existing_participants: list[str] = Field(default_factory=list, max_length=32)


class ArtifactExtractRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(default="", max_length=64_000)


@router.post("/rooms/{department_id}/resolve-mentions", response_model=RoomDispatchPlan)
async def resolve_room_dispatch(department_id: RoomId, payload: RoomMentionRequest) -> RoomDispatchPlan:
    """Resolve @mention routing for a room session without duplicate participants."""
    try:
        return await asyncio.to_thread(
            resolve_room_mentions,
            department_id,
            payload.message,
            payload.existing_participants,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/rooms/{department_id}/processes", response_model=list[OfficeProcessRef])
async def get_room_processes(department_id: RoomId) -> list[OfficeProcessRef]:
    """List executable workflows and Vault SOP notes assigned to a room."""
    try:
        return await asyncio.to_thread(list_room_processes, current_scope(), department_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/artifacts/extract", response_model=list[OfficeArtifactRef])
async def extract_office_artifacts(payload: ArtifactExtractRequest) -> list[OfficeArtifactRef]:
    """Extract typed in-vault artifact references for the embedded office viewer."""
    return extract_artifact_refs(payload.text)
