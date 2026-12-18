"""AI-powered meeting reminder engine (agenda).

Scans upcoming meetings, generates an AGENDA with AI, and fires notifications
(native macOS + BD + Markdown via `notify()`). Keeps persistent state in
`LOCAL_DATA/system/meeting_reminders.json` so that:
  - the same meeting isn't notified twice (dedup by key `id|start`),
  - the frontend can read the ACTIVE reminders (banner) with the agenda already
    generated, without calling the AI again.

Run by the scheduler's `meeting_reminders` task (every minute). The whole path
degrades gracefully: if there's no AI provider, the reminder is still sent
without an agenda; if events can't be collected, the task doesn't crash.
"""
from __future__ import annotations

from backend.services.agent_behavior import task_input

import json
import logging
import threading
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Optional, cast

from backend.config.data_dir import resolve_data_dir
from backend.utils.safe_io import safe_write_json

log = logging.getLogger(__name__)
JsonObject = dict[str, Any]

# Serializes the WHOLE load→modify→save cycle of meeting_reminders.json. There are
# FOUR concurrent mutators: `scan_and_notify` (scheduler thread, every
# minute), `dismiss` and `update_settings` (API handlers), and the prune of
# `get_active` (banner GET). Without a lock, two mutations would read the same
# snapshot and the last write clobbered the other (e.g. a lost dismiss
# because the scan saved afterward with the old state). It's a threading.Lock (not
# asyncio.Lock) because the scheduler runs on its own thread, outside the event loop.
_state_lock = threading.Lock()

DEFAULT_SETTINGS = {
    "enabled": False,
    "lead_minutes": 10,
}
_GRACE_MINUTES = 5            # keeps the reminder active until X min after the start
_NOTIFIED_TTL_HOURS = 24      # cleans up dedup keys older than this


# ── Persistent state ─────────────────────────────────────────────────────────

def _state_path() -> Path:
    # Reminder state is per-device. Reads need neither vault configuration nor
    # directory creation; the atomic writer prepares its parent when needed.
    return resolve_data_dir() / "system" / "meeting_reminders.json"


def _load_state() -> JsonObject:
    path = _state_path()
    if path and path.exists():
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                data.setdefault("settings", {})
                data.setdefault("notified", {})
                data.setdefault("active", [])
                for k, v in DEFAULT_SETTINGS.items():
                    data["settings"].setdefault(k, v)
                return cast(JsonObject, data)
        except Exception as e:
            log.warning(f"meeting_reminders: unreadable state ({e}); starting clean.")
    return {"settings": dict(DEFAULT_SETTINGS), "notified": {}, "active": []}


def _save_state(state: JsonObject) -> None:
    path = _state_path()
    if not path:
        return
    try:
        safe_write_json(path, state, indent=2)
    except Exception as e:
        log.warning(f"meeting_reminders: could not save state: {e}")


# ── Settings ─────────────────────────────────────────────────────────────────

def get_settings() -> JsonObject:
    return cast(JsonObject, _load_state()["settings"])


def update_settings(patch: JsonObject) -> JsonObject:
    with _state_lock:
        state = _load_state()
        s = cast(JsonObject, state["settings"])
        if "enabled" in patch:
            s["enabled"] = bool(patch["enabled"])
        if "lead_minutes" in patch:
            try:
                s["lead_minutes"] = max(1, min(120, int(patch["lead_minutes"])))
            except (TypeError, ValueError):
                pass
        _save_state(state)
        return s


# ── Time helpers ─────────────────────────────────────────────────────────

def _parse_dt(value: object) -> Optional[datetime]:
    """Parses an event's ISO date into an aware datetime (UTC if it has no tz)."""
    if not value:
        return None
    raw = str(value).strip()
    try:
        if len(raw) == 10:  # all-day "2026-06-21"
            dt = datetime.fromisoformat(raw)
        else:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def _event_key(ev: JsonObject) -> str:
    return f"{ev.get('id', '')}|{ev.get('start', '')}"


def _attendees_str(attendees: object) -> str:
    if not isinstance(attendees, list):
        return ""
    names = []
    for a in attendees:
        if isinstance(a, dict):
            label = a.get("name") or a.get("email")
            if label:
                names.append(str(label))
    return ", ".join(names)


# ── AI agenda generation ──────────────────────────────────────

def _generate_agenda(ev: JsonObject) -> str:
    """Generates a brief agenda (Markdown bullets) from the event's title +
    description. Returns "" if the AI fails or there's no provider."""
    title = str(ev.get("title") or "").strip()
    desc = str(ev.get("description") or "").strip()
    location = str(ev.get("location") or "").strip()
    who = _attendees_str(ev.get("attendees"))

    prompt = task_input("meeting.agenda", title=title, description=desc,
                        location=location, attendees=who)
    try:
        from functools import partial
        from backend.services.agent_execution import generate_for

        generate_text = partial(generate_for, "meeting")
        content, _model = generate_text(prompt, user_message=title)
        return str(content or "").strip()
    except Exception as e:
        log.info(f"meeting_reminders: AI agenda unavailable ({e}).")
        return ""


# ── Notification (native macOS + BD + MD) ─────────────────────────────────────────────

def _dispatch_notification(reminder: JsonObject) -> None:
    from backend.platform.notification_i18n import notification_text

    mins = reminder.get("minutes_until", 0)
    event_title = str(reminder.get("title") or "")
    title = (
        notification_text("meeting.reminder.now", title=event_title)
        if mins <= 0
        else notification_text("meeting.reminder.in_minutes", minutes=mins, title=event_title)
    )
    parts = []
    if reminder.get("location"):
        parts.append(str(reminder["location"]))
    if reminder.get("agenda"):
        parts.append(f"{notification_text('meeting.reminder.agenda_header')}\n{reminder['agenda']}")
    else:
        parts.append(notification_text("meeting.reminder.fallback_body"))
    message = "\n".join(parts)
    try:
        from backend.platform.notifications import notify

        notify(
            title,
            message,
            level="INFO",
            category="calendar",
            deliver_os=True,
            only_when_unfocused=None,
            action_target={"view": "calendar", "event_id": reminder.get("id")},
            dedup_key=f"meeting:{reminder.get('key')}",
        )
    except Exception as e:
        log.warning(f"meeting_reminders: notification failed: {e}")


# ── Main scan (called by the scheduler) ──────────────────────────────

def scan_and_notify() -> JsonObject:
    """Scans meetings within [now, now+lead] and notifies about them (once per meeting).

    Returns a summary {enabled, new, active}. Designed to run every minute.
    
    """
    state = _load_state()
    settings = state["settings"]
    if not settings.get("enabled"):
        return {"enabled": False, "new": 0, "active": len(state.get("active", []))}

    lead = int(settings.get("lead_minutes", 10))
    now = datetime.now(timezone.utc)
    window_end = now + timedelta(minutes=lead)
    time_min = (now - timedelta(minutes=_GRACE_MINUTES)).isoformat()
    time_max = window_end.isoformat()

    try:
        from backend.api.calendar_routes import collect_all_events
        events = collect_all_events(time_min, time_max, include_vault=True)
    except Exception as e:
        log.warning(f"meeting_reminders: could not collect events: {e}")
        return {"enabled": True, "new": 0, "error": str(e)}

    notified = state["notified"]
    new_reminders: list[JsonObject] = []
    new_count = 0

    for ev in events:
        if ev.get("provider") == "vault" and isinstance(ev.get("reminder_minutes"), list):
            continue  # explicit reminders (including none) replace generic meeting alerts
        if ev.get("all_day"):
            continue  # all-day events are not point-in-time meetings
        start = _parse_dt(ev.get("start"))
        if not start:
            continue
        if start < now - timedelta(minutes=_GRACE_MINUTES) or start > window_end:
            continue
        key = _event_key(ev)
        if key in notified:
            continue  # ja avisat

        agenda = _generate_agenda(ev)
        minutes_until = max(0, int((start - now).total_seconds() // 60))
        reminder = {
            "id": ev.get("id"),
            "key": key,
            "title": ev.get("title") or "(sense títol)",
            "start": ev.get("start"),
            "end": ev.get("end"),
            "location": ev.get("location") or "",
            "attendees": ev.get("attendees") or [],
            "agenda": agenda,
            "provider": ev.get("provider"),
            "vault_path": ev.get("vault_path"),
            "minutes_until": minutes_until,
            "dismissed": False,
            "created_at": now.isoformat(),
        }
        notified[key] = now.isoformat()
        new_reminders.append(reminder)
        new_count += 1
        _dispatch_notification(reminder)

    # Merge under lock: AI agenda generation (above) can take
    # seconds. If meanwhile the user has dismissed it or touched settings,
    # saving the old snapshot would clobber it (dismissed reminders that
    # "resurrect"). We reload the FRESH state and apply only the deltas to it.
    with _state_lock:
        fresh = _load_state()
        fresh_active = {a["id"]: a for a in fresh.get("active", []) if a.get("id")}
        for reminder in new_reminders:
            if reminder["key"] in fresh["notified"]:
                continue  # another scan had already registered it
            fresh_active[reminder["id"]] = reminder
            fresh["notified"][reminder["key"]] = now.isoformat()
        fresh["active"] = _prune_active(list(fresh_active.values()), now)
        fresh["notified"] = _prune_notified(fresh["notified"], now)
        _save_state(fresh)
        return {"enabled": True, "new": new_count, "active": len(fresh["active"])}


def _prune_active(active: list[JsonObject], now: datetime) -> list[JsonObject]:
    out: list[JsonObject] = []
    for a in active:
        if a.get("dismissed"):
            continue
        start = _parse_dt(a.get("start"))
        if start and now - start > timedelta(minutes=_GRACE_MINUTES):
            continue  # meeting started a while ago → removes the banner
        out.append(a)
    return out


def _prune_notified(notified: JsonObject, now: datetime) -> JsonObject:
    out: JsonObject = {}
    for key, ts in notified.items():
        t = _parse_dt(ts)
        if t and now - t > timedelta(hours=_NOTIFIED_TTL_HOURS):
            continue
        out[key] = ts
    return out


# ── Query from the frontend (banner) ───────────────────────────────────────

def get_active(now: Optional[datetime] = None) -> list[JsonObject]:
    """Active reminders for the banner, with `minutes_until` recalculated."""
    now = now or datetime.now(timezone.utc)
    with _state_lock:
        state = _load_state()
        pruned = _prune_active(state.get("active", []), now)
        if len(pruned) != len(state.get("active", [])):
            state["active"] = pruned
            _save_state(state)
    result: list[JsonObject] = []
    for a in pruned:
        start = _parse_dt(a.get("start"))
        mins = max(0, int((start - now).total_seconds() // 60)) if start else 0
        item = dict(a)
        item["minutes_until"] = mins
        result.append(item)
    result.sort(key=lambda r: r.get("minutes_until", 0))
    return result


def dismiss(reminder_id: str) -> bool:
    with _state_lock:
        state = _load_state()
        before = len(state.get("active", []))
        state["active"] = [a for a in state.get("active", []) if a.get("id") != reminder_id]
        if len(state["active"]) != before:
            _save_state(state)
            return True
        return False
