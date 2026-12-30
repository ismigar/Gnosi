"""Provider-neutral notification channels for local Gnosi operations."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import uuid
from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.config.data_dir import resolve_data_dir
from backend.config.logger_config import get_logger
from backend.data.management_db import get_mgmt_session
from backend.models.notification import Notification
from backend.platform.notification_broker import NotificationBroker, notification_broker
from backend.platform.notification_settings import (
    VALID_CATEGORIES,
    get_notification_settings,
    should_deliver_os,
)

log = get_logger(__name__)

_NOTIFICATION_HEADER = (
    "# Gnosi System Notifications\n\n"
    "| Timestamp | Level | Title | Message |\n"
    "| --- | --- | --- | --- |\n"
)
_DEDUP_TTL_SECONDS = 300.0


@dataclass
class NotificationEvent:
    """Rich notification payload shared across persistence and live channels."""

    title: str
    message: str
    level: str = "INFO"
    workspace_id: str = "default"
    category: str = "system"
    deliver_os: bool = False
    only_when_unfocused: bool = False
    action_target: dict[str, Any] | None = None
    dedup_key: str | None = None
    effective_deliver_os: bool = False
    silent: bool = False
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_sse_payload(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "workspace_id": self.workspace_id,
            "level": self.level,
            "category": self.category,
            "title": self.title,
            "message": self.message,
            "is_read": False,
            "deliver_os": self.effective_deliver_os,
            "only_when_unfocused": self.only_when_unfocused,
            "silent": self.silent,
            "action_target": self.action_target,
            "dedup_key": self.dedup_key,
            "created_at": self.created_at,
        }


class BaseNotificationChannel(ABC):
    """Deliver one notification through a concrete local channel."""

    @abstractmethod
    def send(
        self,
        title: str,
        message: str,
        level: str = "INFO",
        workspace_id: str = "default",
    ) -> bool:
        """Return whether the channel accepted the notification."""

    def send_event(self, event: NotificationEvent) -> bool:
        """Deliver a rich event; custom channels default to legacy 4-arg send()."""
        return self.send(event.title, event.message, event.level, event.workspace_id)


class DBChannel(BaseNotificationChannel):
    """Persist notifications in the management database."""

    def send(
        self,
        title: str,
        message: str,
        level: str = "INFO",
        workspace_id: str = "default",
    ) -> bool:
        db = get_mgmt_session()
        try:
            db.add(
                Notification(
                    workspace_id=workspace_id,
                    title=title,
                    message=message,
                    level=level,
                )
            )
            db.commit()
            return True
        except Exception as error:  # noqa: BLE001 - channel failures are isolated
            log.error("Failed to save notification to DB: %s", error)
            db.rollback()
            return False
        finally:
            db.close()

    def send_event(self, event: NotificationEvent) -> bool:
        db = get_mgmt_session()
        try:
            serialized_target = (
                json.dumps(event.action_target, ensure_ascii=False)
                if event.action_target is not None
                else None
            )
            row = Notification(
                id=event.id,
                workspace_id=event.workspace_id,
                title=event.title,
                message=event.message,
                level=event.level,
                category=event.category,
                deliver_os=event.effective_deliver_os,
                only_when_unfocused=event.only_when_unfocused,
                action_target=serialized_target,
                dedup_key=event.dedup_key,
            )
            db.add(row)
            db.commit()
            return True
        except Exception as error:  # noqa: BLE001 - channel failures are isolated
            log.error("Failed to save notification to DB: %s", error)
            db.rollback()
            return False
        finally:
            db.close()


class MDChannel(BaseNotificationChannel):
    """Append operational notifications below the per-device data root."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self._data_dir = data_dir
        self.log_file: Path | None = None
        self._initialized = False

    def send_event(self, event: NotificationEvent) -> bool:
        if event.category == "mail":
            # Sender and subject belong in the notification, not operational logs.
            return self.send("Mail", "", event.level, event.workspace_id)
        return super().send_event(event)

    def _init_paths(self) -> None:
        if self._initialized:
            return
        try:
            local_data = self._data_dir or resolve_data_dir(create=True)
            self.log_file = local_data / "logs" / "notifications.md"
            self.log_file.parent.mkdir(parents=True, exist_ok=True)
            if not self.log_file.exists():
                self.log_file.write_text(_NOTIFICATION_HEADER, encoding="utf-8")
            self._initialized = True
        except OSError as error:
            log.error("Failed to initialize Markdown notification channel: %s", error)

    def send(
        self,
        title: str,
        message: str,
        level: str = "INFO",
        workspace_id: str = "default",
    ) -> bool:
        self._init_paths()
        if self.log_file is None:
            return False

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        clean_message = message.replace("|", "\\|").replace("\n", " ")
        row = f"| {timestamp} | {level} | {title} | {clean_message} |\n"
        try:
            with self.log_file.open("a", encoding="utf-8") as handle:
                handle.write(row)
            return True
        except OSError as error:
            log.error("Failed to write notification to Markdown: %s", error)
            return False


class SSEChannel(BaseNotificationChannel):
    """Broadcast live notification events to Electron Main and browser SSE clients."""

    def __init__(self, broker: NotificationBroker | None = None) -> None:
        self._broker = broker or notification_broker

    def send(
        self,
        title: str,
        message: str,
        level: str = "INFO",
        workspace_id: str = "default",
    ) -> bool:
        event = NotificationEvent(
            title=title,
            message=message,
            level=level,
            workspace_id=workspace_id,
        )
        return self.send_event(event)

    def send_event(self, event: NotificationEvent) -> bool:
        self._broker.publish("notification", event.to_sse_payload())
        return True


class MacOSChannel(BaseNotificationChannel):
    """Best-effort CLI-only macOS fallback when neither Electron nor SSE owns OS delivery."""

    def __init__(self, broker: NotificationBroker | None = None) -> None:
        self._broker = broker or notification_broker

    def _should_use_osascript(self, effective_deliver_os: bool) -> bool:
        if not effective_deliver_os:
            return False
        if sys.platform != "darwin":
            return False
        if os.environ.get("GNOSI_NATIVE_NOTIFIER", "").strip().lower() == "electron":
            return False
        if self._broker.subscriber_count > 0:
            return False
        return True

    def send(
        self,
        title: str,
        message: str,
        level: str = "INFO",
        workspace_id: str = "default",
    ) -> bool:
        if not self._should_use_osascript(True):
            return False
        clean_message = message.replace("\\", "\\\\").replace('"', '\\"')
        clean_title = title.replace("\\", "\\\\").replace('"', '\\"')
        command = f'display notification "{clean_message}" with title "{clean_title}"'
        try:
            subprocess.run(
                ["osascript", "-e", command],
                check=True,
                timeout=5,
            )
            return True
        except (OSError, subprocess.SubprocessError):
            return False

    def send_event(self, event: NotificationEvent) -> bool:
        if not self._should_use_osascript(event.effective_deliver_os):
            return False
        return self.send(event.title, event.message, event.level, event.workspace_id)


def _resolve_notification_workspace_id(workspace_id: str) -> str:
    """Map the legacy 'default' workspace to 'personal' in personal desktop mode."""
    cleaned = str(workspace_id or "").strip()
    if cleaned and cleaned != "default":
        return cleaned
    try:
        from backend.config.app_config import load_params

        if load_params(strict_env=False).gnosi_mode == "personal":
            return "personal"
    except Exception:  # noqa: BLE001
        pass
    return "default"


class NotificationDispatcher:
    """Fan out one event while isolating failures between channels."""

    def __init__(
        self,
        channels: Mapping[str, BaseNotificationChannel] | None = None,
        *,
        data_dir: Path | None = None,
    ) -> None:
        self._data_dir = data_dir
        self._dedup_lock = threading.Lock()
        self._recent_dedup: dict[str, float] = {}
        self.channels = (
            dict(channels)
            if channels is not None
            else {
                "db": DBChannel(),
                "md": MDChannel(data_dir=data_dir),
                "sse": SSEChannel(),
                "os": MacOSChannel(),
            }
        )

    def _is_duplicate(self, dedup_key: str | None) -> bool:
        if not dedup_key:
            return False
        now = time.monotonic()
        with self._dedup_lock:
            expired = [
                key
                for key, ts in self._recent_dedup.items()
                if now - ts > _DEDUP_TTL_SECONDS
            ]
            for key in expired:
                self._recent_dedup.pop(key, None)
            if dedup_key in self._recent_dedup:
                return True
            self._recent_dedup[dedup_key] = now
            return False

    def notify(
        self,
        title: str,
        message: str,
        level: str = "INFO",
        workspace_id: str = "default",
        *,
        category: str = "system",
        deliver_os: bool = False,
        only_when_unfocused: bool | None = None,
        action_target: dict[str, Any] | None = None,
        dedup_key: str | None = None,
        bypass_preferences: bool = False,
    ) -> NotificationEvent | None:
        if self._is_duplicate(dedup_key):
            return None

        resolved_workspace = _resolve_notification_workspace_id(workspace_id)
        normalized_category = category if category in VALID_CATEGORIES else "system"
        settings = get_notification_settings(self._data_dir)
        effective_deliver_os = (
            bool(deliver_os)
            if bypass_preferences
            else should_deliver_os(
                normalized_category,
                deliver_os=deliver_os,
                settings=settings,
            )
        )
        resolved_unfocused = (
            bool(settings.get("only_when_unfocused_default", False))
            if only_when_unfocused is None
            else bool(only_when_unfocused)
        )
        event = NotificationEvent(
            title=title,
            message=message,
            level=level,
            workspace_id=resolved_workspace,
            category=normalized_category,
            deliver_os=bool(deliver_os),
            only_when_unfocused=resolved_unfocused,
            action_target=action_target,
            dedup_key=dedup_key,
            effective_deliver_os=effective_deliver_os,
            silent=not bool(settings.get("sound", True)),
        )

        log.info(
            "Broadcasting notification: %s [%s/%s, os=%s]",
            "Mail" if normalized_category == "mail" else title,
            level,
            normalized_category,
            effective_deliver_os,
        )
        for name, channel in self.channels.items():
            try:
                channel.send_event(event)
            except Exception as error:  # noqa: BLE001 - one channel cannot block another
                log.error("Error in notification channel '%s': %s", name, error)
        return event


_dispatcher = NotificationDispatcher()


def notify_agent_approval_async(
    trace_id: str,
    tool_name: object,
    pending_confirmation: Mapping[str, Any],
) -> None:
    """Offload an agent approval notification so async streaming never blocks."""
    try:
        import asyncio
        from functools import partial
        from backend.platform.notification_i18n import notification_text

        summary = str(
            pending_confirmation.get("summary")
            or pending_confirmation.get("tool")
            or tool_name
            or ""
        ).strip()
        dispatch = partial(
            notify,
            notification_text("agent.approval.title"),
            notification_text("agent.approval.body", summary=summary or "action"),
            level="WARNING",
            category="agent",
            deliver_os=True,
            only_when_unfocused=True,
            action_target={"view": "agent", "trace_id": trace_id},
            dedup_key=f"agent-approval:{trace_id}:{tool_name}",
        )
        try:
            asyncio.get_running_loop().run_in_executor(None, dispatch)
        except RuntimeError:
            threading.Thread(target=dispatch, daemon=True).start()
    except Exception:  # noqa: BLE001 - notification failure never breaks streaming
        pass


def notify(
    title: str,
    message: str,
    level: str = "INFO",
    workspace_id: str = "default",
    *,
    category: str = "system",
    deliver_os: bool = False,
    only_when_unfocused: bool | None = None,
    action_target: dict[str, Any] | None = None,
    dedup_key: str | None = None,
    bypass_preferences: bool = False,
) -> NotificationEvent | None:
    """Broadcast a notification through every configured local channel."""
    return _dispatcher.notify(
        title,
        message,
        level,
        workspace_id,
        category=category,
        deliver_os=deliver_os,
        only_when_unfocused=only_when_unfocused,
        action_target=action_target,
        dedup_key=dedup_key,
        bypass_preferences=bypass_preferences,
    )
