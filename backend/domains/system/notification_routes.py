"""HTTP and SSE routes for system notifications and per-device preferences."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from backend.data.management_db import get_mgmt_db
from backend.domains.system.schemas import (
    ClearNotificationsResponse,
    NotificationCreate,
    NotificationPageResponse,
    NotificationReadAllResponse,
    NotificationReadResponse,
    NotificationSettingsResponse,
    NotificationSettingsUpdate,
    NotificationTestResponse,
)
from backend.models.notification import Notification, NotificationResponse
from backend.platform.notification_broker import notification_broker
from backend.platform.notification_i18n import notification_text
from backend.platform.notification_settings import (
    VALID_CATEGORIES,
    get_notification_settings,
    should_deliver_os,
    update_notification_settings,
)
from backend.platform.notifications import notify as dispatch_notification
from backend.services.workspace_service import (
    WorkspaceContext,
    get_workspace_context,
    require_role,
)
from backend.utils.errors import safe_error_detail

router = APIRouter()


@router.get("/notifications", response_model=NotificationPageResponse)
async def get_notifications(
    limit: int = 50,
    offset: int = 0,
    category: str | None = Query(None),
    unread_only: bool = Query(False),
    db: Session = Depends(get_mgmt_db),
    ctx: WorkspaceContext = Depends(get_workspace_context),
) -> dict[str, object]:
    """Return system notifications for the caller's workspace with pagination and filters."""
    query = db.query(Notification).filter(Notification.workspace_id == ctx.workspace_id)
    if category and category in VALID_CATEGORIES:
        query = query.filter(Notification.category == category)
    if unread_only:
        query = query.filter(Notification.is_read.is_(False))
    total = query.count()
    unread_query = db.query(Notification).filter(
        Notification.workspace_id == ctx.workspace_id,
        Notification.is_read.is_(False),
    )
    if category and category in VALID_CATEGORIES:
        unread_query = unread_query.filter(Notification.category == category)
    unread_count = unread_query.count()
    items = query.order_by(Notification.created_at.desc()).offset(offset).limit(limit).all()

    return {
        "items": [NotificationResponse.model_validate(i) for i in items],
        "total": total,
        "unread_count": unread_count,
        "limit": limit,
        "offset": offset,
        "has_more": total > offset + limit,
    }


@router.post("/notifications", response_model=NotificationResponse)
async def create_notification(
    payload: NotificationCreate,
    db: Session = Depends(get_mgmt_db),
    ctx: WorkspaceContext = Depends(get_workspace_context),
) -> NotificationResponse:
    """Persist a notification to the central log for the caller's workspace."""
    try:
        level = (payload.level or "INFO").strip().upper()
        if level not in {"INFO", "SUCCESS", "WARNING", "ERROR"}:
            level = "INFO"
        category = (
            payload.category
            if payload.category in VALID_CATEGORIES
            else "system"
        )
        settings = get_notification_settings()
        effective_deliver_os = should_deliver_os(
            category,
            deliver_os=bool(payload.deliver_os),
            settings=settings,
        )
        serialized_target = (
            json.dumps(payload.action_target, ensure_ascii=False)
            if payload.action_target is not None
            else None
        )
        notif = Notification(
            workspace_id=ctx.workspace_id,
            title=(payload.title or "").strip()[:200] or "(untitled)",
            message=(payload.message or "")[:4000],
            level=level,
            category=category,
            deliver_os=effective_deliver_os,
            only_when_unfocused=bool(payload.only_when_unfocused),
            action_target=serialized_target,
            dedup_key=payload.dedup_key,
        )
        db.add(notif)
        db.commit()
        db.refresh(notif)
        response = NotificationResponse.model_validate(notif)
        notification_broker.publish(
            "notification",
            {
                **response.model_dump(mode="json"),
                "silent": not bool(settings.get("sound", True)),
            },
        )
        return response
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=safe_error_detail(e, "POST /notifications"),
        )


@router.patch("/notifications/{notification_id}/read", response_model=NotificationReadResponse)
async def mark_notification_read(
    notification_id: str,
    db: Session = Depends(get_mgmt_db),
    ctx: WorkspaceContext = Depends(get_workspace_context),
) -> dict[str, object]:
    """Mark a single notification in the caller's workspace as read."""
    notif = (
        db.query(Notification)
        .filter(
            Notification.id == notification_id,
            Notification.workspace_id == ctx.workspace_id,
        )
        .first()
    )
    if notif is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    setattr(notif, "is_read", True)
    db.commit()
    return {"success": True, "id": notif.id, "is_read": True}


@router.post("/notifications/read-all", response_model=NotificationReadAllResponse)
async def mark_all_notifications_read(
    category: str | None = Query(None),
    db: Session = Depends(get_mgmt_db),
    ctx: WorkspaceContext = Depends(get_workspace_context),
) -> dict[str, object]:
    """Mark all unread notifications in the caller's workspace as read."""
    query = db.query(Notification).filter(
        Notification.workspace_id == ctx.workspace_id,
        Notification.is_read.is_(False),
    )
    if category and category in VALID_CATEGORIES:
        query = query.filter(Notification.category == category)
    updated = query.update({Notification.is_read: True}, synchronize_session=False)
    db.commit()
    return {"success": True, "updated": int(updated)}


@router.get("/notifications/settings", response_model=NotificationSettingsResponse)
async def get_system_notification_settings() -> dict[str, object]:
    """Return current per-device notification settings."""
    return get_notification_settings()


@router.put(
    "/notifications/settings",
    response_model=NotificationSettingsResponse,
    dependencies=[Depends(require_role("admin"))],
)
async def update_system_notification_settings(
    payload: NotificationSettingsUpdate,
) -> dict[str, object]:
    """Update per-device notification settings and notify live desktop clients."""
    updated = update_notification_settings(payload.model_dump(exclude_none=True))
    notification_broker.publish("settings_updated", updated)
    return updated


@router.post(
    "/notifications/test",
    response_model=NotificationTestResponse,
    dependencies=[Depends(require_role("admin"))],
)
async def send_test_notification(
    language: str | None = Query(None),
    ctx: WorkspaceContext = Depends(get_workspace_context),
) -> dict[str, object]:
    """Dispatch a native test notification bypassing Quiet Hours and category toggles."""
    title = notification_text("test.title", language=language)
    message = notification_text("test.body", language=language)
    event = dispatch_notification(
        title,
        message,
        level="INFO",
        workspace_id=ctx.workspace_id,
        category="system",
        deliver_os=True,
        only_when_unfocused=False,
        bypass_preferences=True,
    )
    return {
        "success": True,
        "id": event.id if event else None,
        "title": title,
        "message": message,
    }


@router.get("/notifications/events", response_class=StreamingResponse, response_model=None)
async def notification_events(
    ctx: WorkspaceContext = Depends(get_workspace_context),
) -> StreamingResponse:
    """Server-Sent Events stream delivering live notifications and settings updates."""
    sub = notification_broker.subscribe(workspace_id=ctx.workspace_id)

    async def event_generator() -> AsyncIterator[str]:
        last_ping = time.monotonic()
        try:
            initial = json.dumps({"settings": get_notification_settings()})
            yield f"event: ready\ndata: {initial}\n\n"
            while sub.alive:
                evt = await sub.pop(5.0)
                if evt is not None:
                    event_name = str(evt.get("type") or "notification")
                    payload = json.dumps(evt.get("data", {}), ensure_ascii=False)
                    yield f"event: {event_name}\ndata: {payload}\n\n"
                now = time.monotonic()
                if now - last_ping > 25:
                    yield "event: ping\ndata: {}\n\n"
                    last_ping = now
        except asyncio.CancelledError:
            raise
        finally:
            notification_broker.unsubscribe(sub)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.delete(
    "/notifications",
    response_model=ClearNotificationsResponse,
    dependencies=[Depends(require_role("admin"))],
)
async def clear_notifications(
    db: Session = Depends(get_mgmt_db),
    ctx: WorkspaceContext = Depends(get_workspace_context),
) -> dict[str, object]:
    """Delete all system notifications for the caller's workspace."""
    try:
        db.query(Notification).filter(Notification.workspace_id == ctx.workspace_id).delete()
        db.commit()
        return {"success": True, "message": "All notifications deleted"}
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=safe_error_detail(e, "DELETE /notifications"),
        )
