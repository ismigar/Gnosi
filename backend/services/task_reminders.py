"""Vault task due-date and reminder scanner for cross-platform notifications."""

from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from backend.config.data_dir import resolve_data_dir
from backend.config.logger_config import get_logger
from backend.platform.notification_i18n import notification_text
from backend.platform.notifications import notify
from backend.utils.safe_io import safe_write_json

log = get_logger(__name__)

_state_lock = threading.Lock()
_LEAD_MINUTES = 15
_GRACE_MINUTES = 15
_NOTIFIED_TTL_HOURS = 48
_DONE_STATUSES = frozenset({
    "done",
    "completed",
    "complete",
    "closed",
    "cancelled",
    "canceled",
    "archived",
    "fet",
    "feta",
    "completat",
    "completada",
    "tancat",
    "tancada",
    "hecho",
    "terminé",
    "terminée",
})
_DATE_FIELDS = ("reminder_at", "reminder", "due_at", "due_date", "due")


def _state_path(data_dir: Path | None = None) -> Path:
    root = data_dir or resolve_data_dir()
    return root / "system" / "task_reminders.json"


def _load_state(data_dir: Path | None = None) -> dict[str, Any]:
    path = _state_path(data_dir)
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("notified"), dict):
                return data
        except Exception as error:  # noqa: BLE001 - corrupt state recovers cleanly
            log.warning("task_reminders: unreadable state (%s); starting clean", error)
    return {"notified": {}}


def _save_state(state: dict[str, Any], data_dir: Path | None = None) -> None:
    try:
        safe_write_json(_state_path(data_dir), state, indent=2)
    except Exception as error:  # noqa: BLE001 - state persistence failure is non-fatal
        log.warning("task_reminders: could not save state: %s", error)


def _parse_due_datetime(value: object) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    raw = value.strip()
    if len(raw) <= 10:
        # Date-only values without a time component are skipped to avoid noisy midnight alerts.
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            local_tz = datetime.now().astimezone().tzinfo or timezone.utc
            dt = dt.replace(tzinfo=local_tz)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _is_completed(metadata: dict[str, Any]) -> bool:
    if metadata.get("completed") is True or metadata.get("done") is True:
        return True
    status = str(metadata.get("status") or metadata.get("state") or "").strip().lower()
    return status in _DONE_STATUSES


def _iter_vault_entries() -> list[dict[str, Any]]:
    try:
        from collections.abc import Mapping
        from backend.api.vault_routes import _get_pages_snapshot

        pages = _get_pages_snapshot()
        normalized: list[dict[str, Any]] = []
        for page in pages:
            if hasattr(page, "model_dump"):
                dumped = page.model_dump()
                if isinstance(dumped, dict):
                    normalized.append(dumped)
            elif isinstance(page, Mapping):
                normalized.append(dict(page))
        return normalized
    except Exception as error:  # noqa: BLE001 - vault may not be configured yet
        log.debug("task_reminders: vault index unavailable (%s)", error)
        return []


def scan_and_notify_tasks(
    *,
    entries: list[dict[str, Any]] | None = None,
    now: datetime | None = None,
    data_dir: Path | None = None,
) -> dict[str, Any]:
    """Scan Vault task records with timed due/reminder fields and dispatch OS reminders."""
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    window_start = current - timedelta(minutes=_GRACE_MINUTES)
    window_end = current + timedelta(minutes=_LEAD_MINUTES)

    pages = entries if entries is not None else _iter_vault_entries()
    notified_count = 0

    with _state_lock:
        state = _load_state(data_dir)
        notified: dict[str, str] = state.setdefault("notified", {})
        cutoff = current - timedelta(hours=_NOTIFIED_TTL_HOURS)
        for key in list(notified.keys()):
            try:
                ts = datetime.fromisoformat(str(notified[key]).replace("Z", "+00:00"))
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
                if ts < cutoff:
                    notified.pop(key, None)
            except ValueError:
                notified.pop(key, None)

        for entry in pages:
            metadata = entry.get("metadata") if isinstance(entry.get("metadata"), dict) else entry
            if not isinstance(metadata, dict) or _is_completed(metadata):
                continue

            raw_due = None
            for field_name in _DATE_FIELDS:
                candidate = metadata.get(field_name)
                if candidate:
                    raw_due = candidate
                    break
            due_dt = _parse_due_datetime(raw_due)
            if due_dt is None or due_dt < window_start or due_dt > window_end:
                continue

            rel_path = str(entry.get("path") or entry.get("rel_path") or entry.get("id") or "")
            dedup_key = f"{rel_path}|{due_dt.isoformat()}"
            if dedup_key in notified:
                continue

            title_text = str(entry.get("title") or metadata.get("title") or rel_path or "Task").strip()
            local_due = due_dt.astimezone().strftime("%H:%M")
            notify(
                notification_text("task.reminder.due_title", title=title_text),
                notification_text("task.reminder.due_body", due=local_due),
                level="INFO",
                category="tasks",
                deliver_os=True,
                only_when_unfocused=None,
                action_target={"view": "vault", "path": rel_path} if rel_path else {"view": "vault"},
                dedup_key=f"task:{dedup_key}",
            )
            notified[dedup_key] = current.isoformat()
            notified_count += 1

        if notified_count > 0 or _state_path(data_dir).exists():
            _save_state(state, data_dir)

    return {"scanned": len(pages), "notified": notified_count}
