"""Per-device notification preferences and Quiet Hours evaluation."""

from __future__ import annotations

import copy
import json
import re
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from backend.config.data_dir import resolve_data_dir
from backend.config.logger_config import get_logger
from backend.utils.safe_io import safe_write_json

log = get_logger(__name__)

VALID_CATEGORIES = ("calendar", "tasks", "scheduler", "agent", "mail", "system")
_HHMM_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
_settings_lock = threading.Lock()

DEFAULT_NOTIFICATION_SETTINGS: dict[str, Any] = {
    "enabled": True,
    "sound": True,
    "only_when_unfocused_default": False,
    "tray_on_close": False,
    "quiet_hours": {
        "enabled": False,
        "start": "22:00",
        "end": "08:00",
    },
    "categories": {
        "calendar": True,
        "tasks": True,
        "scheduler": True,
        "agent": True,
        "mail": False,
        "system": True,
    },
}


def _settings_path(data_dir: Path | None = None) -> Path:
    root = data_dir or resolve_data_dir()
    return root / "system" / "notification_settings.json"


def _normalize_hhmm(value: object, fallback: str) -> str:
    if isinstance(value, str) and _HHMM_RE.match(value.strip()):
        return value.strip()
    return fallback


def _merge_settings(raw: object) -> dict[str, Any]:
    merged = copy.deepcopy(DEFAULT_NOTIFICATION_SETTINGS)
    if not isinstance(raw, dict):
        return merged

    for key in ("enabled", "sound", "only_when_unfocused_default", "tray_on_close"):
        if key in raw and isinstance(raw[key], bool):
            merged[key] = raw[key]

    raw_qh = raw.get("quiet_hours")
    if isinstance(raw_qh, dict):
        if isinstance(raw_qh.get("enabled"), bool):
            merged["quiet_hours"]["enabled"] = raw_qh["enabled"]
        merged["quiet_hours"]["start"] = _normalize_hhmm(
            raw_qh.get("start"), merged["quiet_hours"]["start"]
        )
        merged["quiet_hours"]["end"] = _normalize_hhmm(
            raw_qh.get("end"), merged["quiet_hours"]["end"]
        )

    raw_cats = raw.get("categories")
    if isinstance(raw_cats, dict):
        for category in VALID_CATEGORIES:
            if isinstance(raw_cats.get(category), bool):
                merged["categories"][category] = raw_cats[category]

    return merged


def get_notification_settings(data_dir: Path | None = None) -> dict[str, Any]:
    """Read per-device notification settings with safe defaults."""
    path = _settings_path(data_dir)
    if not path.exists():
        return copy.deepcopy(DEFAULT_NOTIFICATION_SETTINGS)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return _merge_settings(data)
    except Exception as error:  # noqa: BLE001 - corrupt settings recover cleanly
        log.warning("notification_settings: unreadable file (%s); using defaults", error)
        return copy.deepcopy(DEFAULT_NOTIFICATION_SETTINGS)


def update_notification_settings(
    patch: dict[str, Any],
    *,
    data_dir: Path | None = None,
) -> dict[str, Any]:
    """Merge and atomically persist a partial notification settings update."""
    with _settings_lock:
        current = get_notification_settings(data_dir)
        if "enabled" in patch and patch["enabled"] is not None:
            current["enabled"] = bool(patch["enabled"])
        if "sound" in patch and patch["sound"] is not None:
            current["sound"] = bool(patch["sound"])
        if (
            "only_when_unfocused_default" in patch
            and patch["only_when_unfocused_default"] is not None
        ):
            current["only_when_unfocused_default"] = bool(
                patch["only_when_unfocused_default"]
            )
        if "tray_on_close" in patch and patch["tray_on_close"] is not None:
            current["tray_on_close"] = bool(patch["tray_on_close"])

        raw_qh = patch.get("quiet_hours")
        if isinstance(raw_qh, dict):
            if "enabled" in raw_qh and raw_qh["enabled"] is not None:
                current["quiet_hours"]["enabled"] = bool(raw_qh["enabled"])
            if "start" in raw_qh and raw_qh["start"] is not None:
                current["quiet_hours"]["start"] = _normalize_hhmm(
                    raw_qh["start"], current["quiet_hours"]["start"]
                )
            if "end" in raw_qh and raw_qh["end"] is not None:
                current["quiet_hours"]["end"] = _normalize_hhmm(
                    raw_qh["end"], current["quiet_hours"]["end"]
                )

        raw_cats = patch.get("categories")
        if isinstance(raw_cats, dict):
            for category in VALID_CATEGORIES:
                if category in raw_cats and raw_cats[category] is not None:
                    current["categories"][category] = bool(raw_cats[category])

        path = _settings_path(data_dir)
        safe_write_json(path, current, indent=2)
        return current


def is_in_quiet_hours(settings: dict[str, Any], now: datetime | None = None) -> bool:
    """Return whether `now` (local time) falls inside configured Quiet Hours."""
    qh = settings.get("quiet_hours")
    if not isinstance(qh, dict) or not qh.get("enabled"):
        return False

    start_str = _normalize_hhmm(qh.get("start"), "22:00")
    end_str = _normalize_hhmm(qh.get("end"), "08:00")
    start_h, start_m = (int(part) for part in start_str.split(":"))
    end_h, end_m = (int(part) for part in end_str.split(":"))
    start_mins = start_h * 60 + start_m
    end_mins = end_h * 60 + end_m
    if start_mins == end_mins:
        return False

    current = now or datetime.now()
    current_mins = current.hour * 60 + current.minute

    if start_mins < end_mins:
        return start_mins <= current_mins < end_mins
    return current_mins >= start_mins or current_mins < end_mins


def should_deliver_os(
    category: str,
    *,
    deliver_os: bool,
    now: datetime | None = None,
    settings: dict[str, Any] | None = None,
    data_dir: Path | None = None,
) -> bool:
    """Decide whether a notification should trigger a native OS popup."""
    if not deliver_os:
        return False
    effective = settings if settings is not None else get_notification_settings(data_dir)
    if not effective.get("enabled", True):
        return False
    categories = effective.get("categories", {})
    normalized_cat = category if category in VALID_CATEGORIES else "system"
    if not categories.get(normalized_cat, True):
        return False
    if is_in_quiet_hours(effective, now=now):
        return False
    return True
