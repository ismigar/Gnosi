from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from backend.domains.calendar.runtime import project_vault_events
from backend.domains.vault.schemas.pages import PageInfo
from backend.scheduler.manager import SchedulerManager
from backend.scheduler.task_handlers import execute_task
from backend.services import calendar_appointment_alerts as alerts
from backend.services import meeting_reminders

_BASE = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)


def _entry(**metadata: Any) -> dict[str, Any]:
    return {
        "id": "appointment",
        "path": "Calendar/appointment.md",
        "title": "Appointment",
        "metadata": {"source": "Gnosi", "date": _BASE.isoformat(), **metadata},
    }


def _capture(monkeypatch):
    captured = []
    monkeypatch.setattr(alerts, "notify", lambda *args, **kwargs: captured.append(kwargs))
    return captured


def test_scheduler_delivers_each_offset_once_using_vault_snapshot(tmp_path, monkeypatch):
    captured = _capture(monkeypatch)
    clock = [_BASE - timedelta(minutes=121)]
    source = _entry(reminder_minutes=[120, 10, 10])
    sample = PageInfo(
        **source,
        last_modified=_BASE.isoformat(),
        size=42,
    )
    monkeypatch.setattr("backend.api.vault_routes._get_pages_snapshot", lambda: [sample])
    monkeypatch.setattr(alerts, "resolve_data_dir", lambda: tmp_path)
    scan = alerts.scan_and_notify_appointments
    monkeypatch.setattr(alerts, "scan_and_notify_appointments", lambda: scan(now=clock[0]))
    monkeypatch.setattr("backend.scheduler.manager.run_personal_schedule", lambda job: job())
    manager = SchedulerManager.__new__(SchedulerManager)
    run = lambda: execute_task(
        manager, "calendar_appointment_alerts", dict, lambda _, plugin: plugin == "calendar"
    )

    assert run()["notified"] == 0  # never early
    clock[0] += timedelta(minutes=1)
    assert run()["notified"] == 1
    assert run()["notified"] == 0
    clock[0] = _BASE - timedelta(minutes=9)  # one scheduler tick late
    assert run()["notified"] == 1
    assert run()["notified"] == 0
    assert len(captured) == 2
    assert captured[0]["dedup_key"].endswith("|120")
    assert captured[1]["dedup_key"].endswith("|10")
    assert captured[0]["action_target"] == {"view": "calendar", "event_id": "appointment"}
    assert captured[0]["deliver_os"] is True
    assert captured[0]["category"] == "calendar"


def test_recurrence_occurrences_and_exclusions_are_checked_in_local_time(tmp_path, monkeypatch):
    captured = _capture(monkeypatch)
    madrid = ZoneInfo("Europe/Madrid")
    entry = _entry(
        reminder_minutes=[0],
        rrule="FREQ=DAILY;COUNT=4",
        date="2026-03-27T09:30:00",
        exdates=["2026-03-28T09:30:00"],
    )
    for day, expected in [(27, 1), (28, 0), (29, 1), (30, 1), (31, 0)]:
        now = datetime(2026, 3, day, 9, 30, tzinfo=madrid).astimezone(timezone.utc)
        assert (
            alerts.scan_and_notify_appointments(
                entries=[entry],
                now=now,
                data_dir=tmp_path,
                local_zone=madrid,
            )["notified"]
            == expected
        )
    assert len({message["dedup_key"] for message in captured}) == 3


def test_all_day_uses_local_midnight_with_previous_day_alert(tmp_path, monkeypatch):
    _capture(monkeypatch)
    madrid = ZoneInfo("Europe/Madrid")
    entry = _entry(reminder_minutes=[120], date="2026-12-19", all_day=True)
    assert (
        alerts.scan_and_notify_appointments(
            entries=[entry],
            now=datetime(2026, 12, 18, 21, 0, tzinfo=timezone.utc),
            data_dir=tmp_path,
            local_zone=madrid,
        )["notified"]
        == 1
    )


def test_legacy_empty_archived_external_and_expired_appointments_do_not_send(tmp_path, monkeypatch):
    captured = _capture(monkeypatch)
    archived_external = _entry(reminder_minutes=[0])
    archived_external["path"] = "Calendar/External/demo.md"
    entries = [
        _entry(reminder="10"),
        _entry(reminder_minutes=[]),
        _entry(reminder_minutes=[120]),  # already more than two minutes late
        _entry(reminder_minutes=[0], source="Google"),
        _entry(reminder_minutes=[0], status="cancelled"),
        _entry(reminder_minutes=[False, -1, 40321, 1.5, "0"]),
        _entry(reminder_minutes=[0], rrule="FREQ=MINUTELY;INTERVAL=0"),
        archived_external,
    ]
    assert (
        alerts.scan_and_notify_appointments(entries=entries, now=_BASE, data_dir=tmp_path)[
            "notified"
        ]
        == 0
    )
    assert not captured


def test_explicit_setting_projects_to_calendar_and_skips_generic_ai_reminder(tmp_path, monkeypatch):
    now = datetime.now(timezone.utc)
    sources = []
    for name, metadata in (
        ("explicit", {"reminder_minutes": [10]}),
        ("silent", {"reminder_minutes": []}),
        ("legacy", {}),
    ):
        source = _entry(date=now.isoformat(), **metadata)
        source.update(id=name, title=name)
        sources.append(PageInfo(**source, last_modified=now.isoformat(), size=1))
    projected = project_vault_events(
        (now - timedelta(minutes=5)).isoformat(),
        (now + timedelta(minutes=5)).isoformat(),
        None,
        lambda **_: sources,
    )
    indexed = {event["id"]: event for event in projected}
    assert indexed["explicit"]["reminder_minutes"] == [10]
    assert indexed["silent"]["reminder_minutes"] == []
    assert "reminder_minutes" not in indexed["legacy"]

    state = {"settings": {"enabled": True}, "notified": {}, "active": []}
    evaluations = []
    monkeypatch.setattr(
        "backend.api.calendar_routes.collect_all_events", lambda *args, **kwargs: projected
    )
    monkeypatch.setattr(meeting_reminders, "_load_state", lambda: state)
    monkeypatch.setattr(meeting_reminders, "_save_state", lambda _state: None)
    monkeypatch.setattr(
        meeting_reminders, "_generate_agenda", lambda event: evaluations.append(event["id"]) or ""
    )
    monkeypatch.setattr(meeting_reminders, "_dispatch_notification", lambda _reminder: None)
    meeting_reminders.scan_and_notify()
    assert evaluations == ["legacy"]
