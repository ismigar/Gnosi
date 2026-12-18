"""Travel synchronization uses the real Gnosi event routes with fake Google I/O."""
from __future__ import annotations

import asyncio
import builtins
from copy import deepcopy
from types import SimpleNamespace
from typing import Any

import pytest

from backend.api import calendar_routes
from backend.domains.calendar import api_contracts, google_travel_blocks, provider_operations
from backend.services import google_calendar_service, hybrid_calendar_service
from backend.services.integration_manager import integration_manager

USER = "owner@example.test"


class GoogleFailure(Exception):
    def __init__(self, status: int) -> None:
        self.resp = SimpleNamespace(status=status)


class MemoryGoogle:
    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}
        self.log: list[tuple[str, str, dict[str, Any]]] = []
        self.fail_travel = False

    def events(self) -> MemoryGoogle:
        return self

    def list(self, **kwargs: Any) -> Any:
        def execute() -> dict[str, Any]:
            raw = kwargs.get("privateExtendedProperty")
            rows = [row for row in self.rows.values() if row.get("status") != "cancelled"]
            if raw:
                key, value = raw.split("=", 1)
                rows = [row for row in rows if row.get("extendedProperties", {}).get("private", {}).get(key) == value]
            return {"items": deepcopy(rows)}
        return SimpleNamespace(execute=execute)

    def get(self, *, calendarId: str, eventId: str) -> Any:
        def execute() -> dict[str, Any]:
            return deepcopy(self.rows[eventId])
        return SimpleNamespace(execute=execute)

    def insert(self, *, calendarId: str, body: dict[str, Any], **kwargs: Any) -> Any:
        def execute() -> dict[str, Any]:
            event_id = body.get("id") or f"appointment{len(self.rows)}"
            if event_id in self.rows:
                raise GoogleFailure(409)
            if self.fail_travel and google_travel_blocks.is_travel_block(body):
                raise GoogleFailure(503)
            self.log.append(("insert", event_id, {**deepcopy(body), **kwargs}))
            row = {**deepcopy(body), "id": event_id}
            self.rows[event_id] = row
            return deepcopy(row)
        return SimpleNamespace(execute=execute)

    def patch(self, *, calendarId: str, eventId: str, body: dict[str, Any], **kwargs: Any) -> Any:
        def execute() -> dict[str, Any]:
            self.log.append(("patch", eventId, {**deepcopy(body), **kwargs}))
            row = self.rows[eventId]
            for key, value in body.items():
                if key != "extendedProperties":
                    row[key] = value
                    continue
                props = row.setdefault(key, {}).setdefault("private", {})
                for prop, stored in value["private"].items():
                    if stored is None:
                        props.pop(prop, None)
                    else:
                        props[prop] = stored
            return deepcopy(row)
        return SimpleNamespace(execute=execute)

    def delete(self, *, calendarId: str, eventId: str, **kwargs: Any) -> Any:
        def execute() -> None:
            self.log.append(("delete", eventId, kwargs))
            self.rows[eventId]["status"] = "cancelled"
        return SimpleNamespace(execute=execute)

    def children(self) -> builtins.list[dict[str, Any]]:
        return [row for row in self.rows.values() if row.get("status") != "cancelled"
                and google_travel_blocks.is_travel_block(row)]


@pytest.fixture
def remote(monkeypatch: pytest.MonkeyPatch) -> MemoryGoogle:
    service = MemoryGoogle()
    monkeypatch.setattr(google_calendar_service, "get_google_calendar_service", lambda _: service)
    monkeypatch.setattr(hybrid_calendar_service, "_google_service", lambda _: service)
    monkeypatch.setattr(hybrid_calendar_service, "_cached_calendar_list", lambda *_: [{"id": "primary"}])
    monkeypatch.setattr(provider_operations, "configured_account", lambda *_: {"provider": "google"})
    monkeypatch.setattr(integration_manager, "get_all_safe", lambda: {})
    monkeypatch.setattr(calendar_routes, "_invalidate_calendar_cache", lambda: None)
    monkeypatch.setattr(google_travel_blocks, "resolve_language", lambda: "ca")
    monkeypatch.setattr("backend.services.plugin_access.plugins_enabled_now", lambda *_: True)
    return service


def make_event(before: str | None = "30", after: str | None = "45", **extra: Any) -> dict[str, Any]:
    private = {"exampleOtherProperty": "keep"}
    if before:
        private["gnosiTravelBeforeMinutes"] = before
    if after:
        private["gnosiTravelAfterMinutes"] = after
    return asyncio.run(calendar_routes.post_event(
        email=USER, calendar_id="primary", event_data=api_contracts.CalendarEventCreateRequest.model_validate({
            "provider": "google", "summary": "Private appointment", "gnosi_travel_blocks": True,
            "start": {"dateTime": "2026-10-25T02:15:00+01:00"}, "end": {"dateTime": "2026-10-25T03:30:00+01:00"},
            "extendedProperties": {"private": private}, **extra,
        }),
    ))


def patch(event_id: str, **body: Any) -> None:
    asyncio.run(calendar_routes.patch_event(event_id, USER, "primary", {"provider": "google", **body}))


def test_create_read_move_clear_readd_delete(remote: MemoryGoogle) -> None:
    parent = make_event()
    parent_id = parent["id"]
    before, after = remote.children()
    assert before["start"]["dateTime"] == "2026-10-25T00:45:00+00:00"
    assert after["start"]["dateTime"] == "2026-10-25T02:30:00+00:00"
    for block in (before, after):
        assert block["visibility"] == "private"
        assert block["transparency"] == "opaque"
        assert block["reminders"] == {"useDefault": False, "overrides": []}
        assert block["summary"] == "Temps de viatge"
        assert "attendees" not in block
    assert all(data["sendUpdates"] == "none" for _, _, data in remote.log[1:])
    assert remote.rows[parent_id]["start"] == parent["start"]
    normalized = hybrid_calendar_service.google_list_events(USER, "2026-10-01", "2026-11-01")
    assert [entry["id"] for entry in normalized] == [parent_id]
    assert normalized[0]["travel_time_after"] == "45"

    log_count = len(remote.log)
    patch(parent_id)
    assert len(remote.log) == log_count
    patch(parent_id, start="2026-10-25T14:00:00+01:00", end="2026-10-25T15:00:00+01:00")
    assert remote.rows[before["id"]]["start"]["dateTime"] == "2026-10-25T12:30:00+00:00"
    assert remote.rows[after["id"]]["start"]["dateTime"] == "2026-10-25T14:00:00+00:00"
    patch(parent_id, extendedProperties={"private": {"gnosiTravelAfterMinutes": None}})
    assert [item["id"] for item in remote.children()] == [before["id"]]
    patch(parent_id, extendedProperties={"private": {"gnosiTravelAfterMinutes": "15"}})
    assert len(remote.children()) == 2
    assert remote.children()[1]["id"] != after["id"]
    assert remote.rows[parent_id]["extendedProperties"]["private"]["exampleOtherProperty"] == "keep"
    asyncio.run(calendar_routes.delete_event(parent_id, USER, "primary", None, None, None, "google"))
    assert not remote.children()
    assert remote.rows[parent_id]["status"] == "cancelled"


def test_recover_after_partial_create_without_duplicate_appointment(remote: MemoryGoogle) -> None:
    remote.fail_travel = True
    parent = make_event()
    assert parent["travel_blocks_pending"] is True
    assert len(remote.rows) == 1
    remote.fail_travel = False
    patch(parent["id"])
    patch(parent["id"])
    assert len(remote.rows) == 3


def test_new_draft_gets_blocks_after_adding_travel_but_old_events_do_not(remote: MemoryGoogle) -> None:
    parent = make_event(None, None)
    assert not remote.children()
    patch(parent["id"], extendedProperties={"private": {"gnosiTravelAfterMinutes": "25"}})
    assert len(remote.children()) == 1
    # Another pre-existing Google appointment has no Gnosi-managed marker.
    remote.rows["old"] = {"id": "old", "start": parent["start"], "end": parent["end"]}
    patch("old", extendedProperties={"private": {"gnosiTravelBeforeMinutes": "10"}})
    assert len(remote.children()) == 1


@pytest.mark.parametrize("extra", [
    {"start": {"date": "2026-10-25"}, "end": {"date": "2026-10-26"}},
    {"recurrence": ["RRULE:FREQ=WEEKLY;BYDAY=SU"]},
])
def test_no_companion_events_for_all_day_or_repeating_appointments(remote: MemoryGoogle, extra: dict[str, Any]) -> None:
    make_event(**extra)
    assert not remote.children()


@pytest.mark.parametrize(("language", "title"), [
    ("ca-ES", "Temps de viatge"),
    ("es", "Tiempo de viaje"),
    ("en-GB", "Travel time"),
    ("fr-FR", "Temps de trajet"),
])
def test_both_blocks_use_gnosi_configured_language(
    remote: MemoryGoogle, monkeypatch: pytest.MonkeyPatch, language: str, title: str,
) -> None:
    from backend.config import app_config
    from backend.platform.notification_i18n import resolve_language

    monkeypatch.setattr(google_travel_blocks, "resolve_language", resolve_language)
    monkeypatch.setattr(app_config, "load_params", lambda **_: SimpleNamespace(settings={"language": language}))
    make_event()
    blocks = remote.children()
    assert [block["summary"] for block in blocks] == [title, title]
    assert [block["extendedProperties"]["private"]["gnosiTravelLeg"] for block in blocks] == ["before", "after"]
