"""Private, busy Google events linked to a timed appointment created by Gnosi."""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from typing import Any

from backend.domains.calendar.google_travel import google_travel_times, private_event_properties
from backend.platform.notification_i18n import resolve_language

_MANAGED = "gnosiTravelBlocks"
_PARENT = "gnosiTravelParent"
_LEG = "gnosiTravelLeg"
_LABELS = {
    "ca": {"before": "Desplaçament d’anada", "after": "Desplaçament de tornada"},
    "es": {"before": "Desplazamiento de ida", "after": "Desplazamiento de vuelta"},
    "en": {"before": "Outbound travel", "after": "Return travel"},
    "fr": {"before": "Trajet aller", "after": "Trajet retour"},
}


def is_travel_block(event: dict[str, Any]) -> bool:
    props = private_event_properties(event)
    return bool(props.get(_PARENT)) and props.get(_LEG) in ("before", "after")


def manages_travel_blocks(event: dict[str, Any]) -> bool:
    return private_event_properties(event).get(_MANAGED) == "1"


def prepare_appointment(event: dict[str, Any]) -> None:
    """Mark new ordinary appointments, including drafts with no duration yet."""
    if event.get("eventType", "default") != "default" or is_travel_block(event):
        return
    extended = event.get("extendedProperties")
    extended = dict(extended) if isinstance(extended, dict) else {}
    extended["private"] = {**private_event_properties(event), _MANAGED: "1"}
    event["extendedProperties"] = extended


def _instant(value: object) -> datetime | None:
    raw = value.get("dateTime") if isinstance(value, dict) else None
    if not isinstance(raw, str):
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc) if dt.utcoffset() is not None else None
    except ValueError:
        return None


def travel_block_payloads(event: dict[str, Any], language: str) -> dict[str, dict[str, Any]]:
    """Build only timed, single-occurrence blocks; durations are elapsed minutes."""
    parent = event.get("id")
    if not isinstance(parent, str) or not parent or not manages_travel_blocks(event):
        return {}
    if (event.get("status") == "cancelled" or event.get("recurrence")
            or event.get("recurringEventId") or event.get("eventType", "default") != "default"):
        return {}
    start, end = _instant(event.get("start")), _instant(event.get("end"))
    if start is None or end is None or end <= start:
        return {}
    travel = google_travel_times(event)
    labels = _LABELS.get(language, _LABELS["ca"])
    desired: dict[str, dict[str, Any]] = {}
    for leg, key in (("before", "travel_time"), ("after", "travel_time_after")):
        if key not in travel:
            continue
        minutes = timedelta(minutes=int(travel[key]))
        lo, hi = (start - minutes, start) if leg == "before" else (end, end + minutes)
        desired[leg] = {
            "summary": labels[leg],
            "start": {"dateTime": lo.isoformat()},
            "end": {"dateTime": hi.isoformat()},
            "visibility": "private",
            "transparency": "opaque",
            "reminders": {"useDefault": False, "overrides": []},
            "extendedProperties": {"private": {_PARENT: parent, _LEG: leg}},
        }
    return desired


def _status(error: Exception) -> int | None:
    value = getattr(getattr(error, "resp", None), "status", None)
    return value if isinstance(value, int) else None


def _owned(event: dict[str, Any], parent: str, leg: str | None = None) -> bool:
    props = private_event_properties(event)
    return is_travel_block(event) and props.get(_PARENT) == parent and (
        leg is None or props.get(_LEG) == leg
    )


def _active_blocks(events: Any, calendar_id: str, parent: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    token = None
    while True:
        params: dict[str, Any] = {
            "calendarId": calendar_id, "privateExtendedProperty": f"{_PARENT}={parent}",
            "showDeleted": False, "maxResults": 50,
        }
        if token:
            params["pageToken"] = token
        response = events.list(**params).execute()
        found.extend(item for item in response.get("items", [])
                     if item.get("status") != "cancelled" and _owned(item, parent))
        token = response.get("nextPageToken")
        if not token:
            return found


def _delete(events: Any, calendar_id: str, event_id: str) -> None:
    try:
        events.delete(calendarId=calendar_id, eventId=event_id, sendUpdates="none").execute()
    except Exception as error:
        if _status(error) not in (404, 410):
            raise


def _patch(events: Any, calendar_id: str, block: dict[str, Any], payload: dict[str, Any]) -> None:
    current = {key: block.get(key) for key in ("summary", "visibility", "transparency")}
    changes = {key: payload[key] for key, old in current.items() if old != payload[key]}
    for key in ("start", "end"):
        if _instant(block.get(key)) != _instant(payload[key]):
            changes[key] = payload[key]
    # Google may omit an empty overrides list. If the user added attendees or
    # reminders directly in Google, restore the invariant without sending mail.
    reminders = block.get("reminders") or {}
    if reminders.get("useDefault") is not False or reminders.get("overrides"):
        changes["reminders"] = payload["reminders"]
    if block.get("attendees"):
        changes["attendees"] = []
    if changes:
        events.patch(calendarId=calendar_id, eventId=block["id"], body=changes, sendUpdates="none").execute()


def _insert(events: Any, calendar_id: str, parent: str, leg: str, payload: dict[str, Any]) -> None:
    # Same ID on retries; confirmed tombstones advance the generation so
    # clearing and re-adding a duration does not reuse a deleted Google ID.
    for generation in range(32):
        digest = hashlib.sha256(f"gnosi-travel:{parent}:{leg}:{generation}".encode()).hexdigest()
        block_id = f"g{digest}"
        try:
            events.insert(calendarId=calendar_id, body={**payload, "id": block_id}, sendUpdates="none").execute()
            return
        except Exception as error:
            if _status(error) != 409:
                raise
            try:
                existing = events.get(calendarId=calendar_id, eventId=block_id).execute()
            except Exception as missing:
                if _status(missing) == 410:
                    continue
                raise
            if existing.get("status") == "cancelled":
                continue
            if not _owned(existing, parent, leg):
                raise ValueError("Google travel block identifier is already in use") from error
            _patch(events, calendar_id, existing, payload)
            return
    raise ValueError("No unused Google travel block identifier is available")


def reconcile_travel_blocks(
    events: Any, calendar_id: str, appointment: dict[str, Any], *, deleting: bool = False,
) -> None:
    """Write or remove only events tagged as our own children of this appointment."""
    parent = appointment.get("id")
    if not isinstance(parent, str) or not parent or not manages_travel_blocks(appointment):
        return
    desired = {} if deleting else travel_block_payloads(appointment, resolve_language())
    for block in _active_blocks(events, calendar_id, parent):
        leg = private_event_properties(block)[_LEG]
        payload = desired.pop(leg, None)
        if payload:
            _patch(events, calendar_id, block, payload)
        else:
            _delete(events, calendar_id, block["id"])
    for leg, payload in desired.items():
        _insert(events, calendar_id, parent, leg, payload)
