from datetime import datetime, timedelta, timezone

from icalendar import Alarm, Event

from backend.domains.calendar.appointment_reminders import (
    caldav_reminder_minutes,
    default_minutes,
    patch_caldav_alarms,
    popup_minutes,
    popup_payload,
)
from backend.domains.calendar.caldav_resources import patch_component
from backend.domains.calendar.google import _event_patch_body


def test_defaults_preserve_explicit_none_and_validate_offsets() -> None:
    assert default_minutes(None) == [120, 10]
    assert default_minutes({"minutes": []}) == []
    assert default_minutes({"minutes": [30, 60, 30, True, -1, 0]}) == [60, 30, 0]


def test_google_popup_reminders_round_trip_and_are_not_touched_on_title_edit() -> None:
    google_event = {"summary": "Original", "reminders": popup_payload([120, 10])}
    assert popup_minutes(google_event["reminders"]) == [120, 10]
    assert popup_minutes({"useDefault": True}) is None
    assert _event_patch_body({"summary": "Changed"}, google_event, google_event) == {"summary": "Changed"}
    assert _event_patch_body({"reminders": popup_payload([])}, google_event, google_event) == {"reminders": popup_payload([])}


def test_caldav_display_alarms_can_be_replaced_and_cleared_without_removing_provider_alarms() -> None:
    event = Event()
    event.add("SUMMARY", "Appointment")
    event.add("DTSTART", datetime(2026, 12, 21, 12, tzinfo=timezone.utc))
    email_alarm = Alarm()
    email_alarm.add("ACTION", "EMAIL")
    email_alarm.add("TRIGGER", timedelta(minutes=-15))
    event.add_component(email_alarm)

    patch_component(event, {"reminders": popup_payload([120, 10])})
    assert caldav_reminder_minutes(event) == [120, 10]
    patch_component(event, {"summary": "Renamed"})
    assert caldav_reminder_minutes(event) == [120, 10]
    patch_caldav_alarms(event, popup_payload([]))
    assert caldav_reminder_minutes(event) == []
    assert event.subcomponents == [email_alarm]
