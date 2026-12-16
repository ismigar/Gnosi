from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, field_serializer, field_validator
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import relationship

from backend.data.management_db import Base
from backend.models._datetime_utils import normalize_utc
from backend.models.management import Workspace  # noqa: F401 - registers Workspace table


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    workspace_id = Column(String, ForeignKey("workspaces.id"), nullable=False, index=True)

    level = Column(String, default="INFO", nullable=False)  # INFO, SUCCESS, WARNING, ERROR
    category = Column(String, default="system", nullable=False, index=True)
    title = Column(String, nullable=False)
    message = Column(Text, nullable=False)
    is_read = Column(Boolean, default=False)
    deliver_os = Column(Boolean, default=False, nullable=False)
    only_when_unfocused = Column(Boolean, default=False, nullable=False)
    action_target = Column(Text, nullable=True)
    dedup_key = Column(String, nullable=True)

    # `timezone=True` so that SQLAlchemy persists the offset and the response
    # ISO output includes `+00:00`. See backend/models/_datetime_utils.py.
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    workspace = relationship("Workspace")


class NotificationBase(BaseModel):
    title: str
    message: str
    level: str = "INFO"
    category: str = "system"
    deliver_os: bool = False
    only_when_unfocused: bool = False
    action_target: dict[str, Any] | None = None
    dedup_key: str | None = None


class NotificationCreate(NotificationBase):
    workspace_id: str


class NotificationResponse(NotificationBase):
    id: str
    workspace_id: str
    is_read: bool
    created_at: datetime

    # Pydantic v2: ConfigDict instead of class Config
    model_config = ConfigDict(from_attributes=True)

    @field_validator("action_target", mode="before")
    @classmethod
    def _parse_action_target(cls, value: Any) -> dict[str, Any] | None:
        if value is None or isinstance(value, dict):
            return value
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return None
            try:
                parsed = json.loads(raw)
            except (TypeError, ValueError):
                return None
            return parsed if isinstance(parsed, dict) else None
        return None

    @field_serializer("created_at")
    def _ser_created_at(self, v: datetime) -> str:
        return normalize_utc(v)
