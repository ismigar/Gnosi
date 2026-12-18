"""Portable reminder offsets shared by Calendar UI providers and Vault."""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from icalendar import Alarm

DEFAULT_REMINDERS = (120, 10)
MAX_MINUTES = 40_320
MAX_COUNT = 5


def normalize_minutes(value: object) -> list[int] | None:
    if not isinstance(value, list):
        return None
    return sorted({n for n in value if type(n) is int and 0 <= n <= MAX_MINUTES}, reverse=True)[:MAX_COUNT]


def default_minutes(config: object) -> list[int]:
    offsets = normalize_minutes(config.get("minutes")) if isinstance(config, dict) else None
    return offsets if offsets is not None else list(DEFAULT_REMINDERS)


def popup_payload(offsets: list[int]) -> dict[str, Any]:
    return {"useDefault": False, "overrides": [{"method": "popup", "minutes": n} for n in offsets]}


def popup_minutes(payload: object) -> list[int] | None:
    if not isinstance(payload, dict) or payload.get("useDefault") is not False:
        return None
    overrides = payload.get("overrides")
    if not isinstance(overrides, list):
        return []
    return normalize_minutes([
        item.get("minutes") for item in overrides
        if isinstance(item, dict) and item.get("method") == "popup"
    ])


def display_alarm_offset(alarm: Any) -> int | None:
    if alarm.name != "VALARM" or str(alarm.get("ACTION")).upper() != "DISPLAY" or alarm.get("REPEAT"):
        return None
    trigger = alarm.get("TRIGGER")
    if trigger is None or str(trigger.params.get("RELATED", "START")).upper() != "START":
        return None
    delta = getattr(trigger, "dt", None)
    if not isinstance(delta, timedelta):
        return None
    seconds = -delta.total_seconds()
    return int(seconds // 60) if 0 <= seconds <= MAX_MINUTES * 60 and seconds % 60 == 0 else None


def caldav_reminder_minutes(event: Any) -> list[int]:
    return normalize_minutes([display_alarm_offset(child) for child in event.subcomponents]) or []


def patch_caldav_alarms(event: Any, reminders: object) -> None:
    offsets = popup_minutes(reminders)
    if offsets is None or offsets == caldav_reminder_minutes(event):
        return
    # Retain provider alarms this editor does not represent (email, absolute
    # triggers, repeating alarms, and triggers relative to the event's end).
    event.subcomponents = [child for child in event.subcomponents if display_alarm_offset(child) is None]
    for minutes in offsets:
        alarm = Alarm()
        alarm.add("ACTION", "DISPLAY")
        alarm.add("TRIGGER", timedelta(minutes=-minutes))
        alarm.add("DESCRIPTION", str(event.get("SUMMARY") or "Reminder"))
        event.add_component(alarm)
