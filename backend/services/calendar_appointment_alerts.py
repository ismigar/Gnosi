"""Deliver explicit reminders for local calendar appointments without a model."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone, tzinfo
from pathlib import Path
from typing import Any

from dateutil.rrule import rrulestr
from dateutil.tz import tzlocal

from backend.config.data_dir import resolve_data_dir
from backend.config.logger_config import get_logger
from backend.platform.notification_i18n import notification_text
from backend.platform.notifications import notify
from backend.services.task_reminders import _is_completed, _iter_vault_entries
from backend.utils.safe_io import safe_write_json

log = get_logger(__name__)
_state_lock = threading.Lock()
_grace = timedelta(minutes=2)


def _offsets(value: object) -> list[int]:
    if not isinstance(value, list):
        return []
    return sorted({item for item in value if type(item) is int and 0 <= item <= 40320})[:5]


def _parse_start(value: object, local_zone: tzinfo) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return instant if instant.tzinfo else instant.replace(tzinfo=local_zone)


def _occurrences(
    start: datetime,
    metadata: dict[str, Any],
    low: datetime,
    high: datetime,
    local_zone: tzinfo,
    all_day: bool,
) -> Iterator[datetime]:
    rule = metadata.get("rrule")
    if not rule:
        candidates = [start]
    elif isinstance(rule, str):
        try:
            compact = rule.strip().upper().removeprefix("RRULE:")
            params = dict(part.split("=", 1) for part in compact.split(";"))
            if (
                params.get("FREQ") not in {"DAILY", "WEEKLY", "MONTHLY", "YEARLY"}
                or any(int(params.get(k, "1")) <= 0 for k in ("COUNT", "INTERVAL"))
                or any(k in params for k in ("BYHOUR", "BYMINUTE", "BYSECOND"))
            ):
                return
            # The editor writes UTC UNTIL. Accept old date-only end dates, too.
            until = params.get("UNTIL", "")
            if len(until) == 8 and until.isdigit():
                local_end = datetime.strptime(until, "%Y%m%d").replace(
                    hour=23,
                    minute=59,
                    second=59,
                    tzinfo=start.tzinfo,
                )
                params["UNTIL"] = local_end.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            normalized = ";".join(f"{key}={value}" for key, value in params.items())
            candidates = rrulestr(normalized, dtstart=start).between(low, high, inc=True)
        except (OverflowError, TypeError, ValueError):
            return
    else:
        return

    excluded = metadata.get("exdates")
    if isinstance(excluded, str):
        excluded = excluded.split(",")
    excluded_values = (
        [value.strip() for value in excluded if isinstance(value, str)]
        if isinstance(excluded, list)
        else []
    )
    excluded_days = {value[:10] for value in excluded_values if all_day or len(value) == 10}
    excluded_minutes = {
        parsed.astimezone(timezone.utc).replace(second=0, microsecond=0)
        for value in excluded_values
        if not all_day and len(value) > 10
        if (parsed := _parse_start(value, local_zone)) is not None
    }
    for candidate in candidates:
        utc = candidate.astimezone(timezone.utc)
        if (
            low <= utc <= high
            and candidate.astimezone(local_zone).date().isoformat() not in excluded_days
            and utc.replace(second=0, microsecond=0) not in excluded_minutes
        ):
            yield utc


def _load_state(path: Path, now: datetime) -> dict[str, str]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        log.warning("calendar_appointment_alerts: unreadable state (%s)", error)
        return {}
    if not isinstance(raw, dict):
        return {}
    cutoff = (now - timedelta(hours=48)).isoformat()
    return {key: value for key, value in raw.items() if isinstance(value, str) and value >= cutoff}


def scan_and_notify_appointments(
    *,
    entries: list[dict[str, Any]] | None = None,
    now: datetime | None = None,
    data_dir: Path | None = None,
    local_zone: tzinfo | None = None,
) -> dict[str, int]:
    """Only offset-specific, due local alerts; never notify for old or external events."""
    local_zone = local_zone or tzlocal()
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    lower = current - _grace
    pages = entries if entries is not None else _iter_vault_entries()
    state_file = (data_dir or resolve_data_dir()) / "system" / "calendar_appointment_alerts.json"
    delivered = 0

    with _state_lock:
        notified = _load_state(state_file, current)
        for entry in pages:
            metadata = entry.get("metadata")
            if not isinstance(metadata, dict) or _is_completed(metadata):
                continue
            offsets = _offsets(metadata.get("reminder_minutes"))
            path = str(entry.get("path") or "")
            event_id = str(metadata.get("id") or entry.get("id") or path)
            source = metadata.get("source") or "Gnosi"
            if (
                not offsets
                or not event_id
                or source not in ("Gnosi", "Gnosi Vault")
                or "calendar/external" in path.lower()
            ):
                continue
            raw_start = metadata.get("date")
            if not isinstance(raw_start, str):
                continue
            all_day = bool(metadata.get("all_day", len(raw_start) == 10))
            start = _parse_start(raw_start[:10] if all_day else raw_start, local_zone)
            if start is None:
                continue
            for occurrence in _occurrences(
                start,
                metadata,
                lower + timedelta(minutes=min(offsets)),
                current + timedelta(minutes=max(offsets)),
                local_zone,
                all_day,
            ):
                for offset in offsets:
                    due = occurrence - timedelta(minutes=offset)
                    if not lower <= due <= current:
                        continue
                    key = f"appointment:{event_id}|{occurrence.isoformat()}|{offset}"
                    if key in notified:
                        continue
                    local_start = occurrence.astimezone(local_zone)
                    when = local_start.strftime("%Y-%m-%d" if all_day else "%Y-%m-%d %H:%M")
                    notify(
                        notification_text(
                            "calendar.appointment_reminder.title",
                            title=str(metadata.get("title") or entry.get("title") or event_id),
                        ),
                        notification_text("calendar.appointment_reminder.body", when=when),
                        category="calendar",
                        deliver_os=True,
                        action_target={"view": "calendar", "event_id": event_id},
                        dedup_key=key,
                    )
                    notified[key] = current.isoformat()
                    delivered += 1
        if delivered:
            try:
                safe_write_json(state_file, notified, indent=2)
            except OSError as error:
                log.warning("calendar_appointment_alerts: could not save state (%s)", error)
    return {"scanned": len(pages), "notified": delivered}
