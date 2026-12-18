"""Tests for cross-platform notification settings, broker, routes, and task reminders."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.api import system_routes
from backend.data.management_db import Base, get_mgmt_db
from backend.models.management import Workspace
from backend.models.notification import Notification
from backend.platform import notification_settings, notifications
from backend.platform.notification_broker import NotificationBroker
from backend.services import task_reminders


def test_notification_settings_quiet_hours_and_category_filtering(tmp_path: Path) -> None:
    defaults = notification_settings.get_notification_settings(tmp_path)
    assert defaults["enabled"] is True
    assert defaults["categories"]["calendar"] is True
    assert defaults["categories"]["mail"] is False

    updated = notification_settings.update_notification_settings(
        {
            "sound": False,
            "tray_on_close": True,
            "quiet_hours": {"enabled": True, "start": "22:00", "end": "08:00"},
            "categories": {"mail": True, "scheduler": False},
        },
        data_dir=tmp_path,
    )
    assert updated["sound"] is False
    assert updated["tray_on_close"] is True
    assert updated["categories"]["mail"] is True
    assert updated["categories"]["scheduler"] is False

    # Midnight wrap-around Quiet Hours: 23:30 and 07:15 suppressed, 10:00 allowed
    late_night = datetime(2026, 12, 16, 23, 30)
    early_morning = datetime(2026, 12, 16, 7, 15)
    daytime = datetime(2026, 12, 16, 10, 0)

    assert notification_settings.is_in_quiet_hours(updated, now=late_night) is True
    assert notification_settings.is_in_quiet_hours(updated, now=early_morning) is True
    assert notification_settings.is_in_quiet_hours(updated, now=daytime) is False

    assert notification_settings.should_deliver_os(
        "calendar", deliver_os=True, now=late_night, settings=updated
    ) is False
    assert notification_settings.should_deliver_os(
        "calendar", deliver_os=True, now=daytime, settings=updated
    ) is True
    assert notification_settings.should_deliver_os(
        "scheduler", deliver_os=True, now=daytime, settings=updated
    ) is False
    assert notification_settings.should_deliver_os(
        "calendar", deliver_os=False, now=daytime, settings=updated
    ) is False


def test_macos_channel_is_skipped_when_electron_owns_native_delivery(monkeypatch) -> None:
    broker = NotificationBroker()
    channel = notifications.MacOSChannel(broker=broker)
    monkeypatch.setattr(notifications.sys, "platform", "darwin")
    monkeypatch.setenv("GNOSI_NATIVE_NOTIFIER", "electron")

    called = False

    def _unexpected_run(*_args: Any, **_kwargs: Any) -> None:
        nonlocal called
        called = True

    monkeypatch.setattr(notifications.subprocess, "run", _unexpected_run)
    event = notifications.NotificationEvent(
        title="Meeting",
        message="Starts soon",
        deliver_os=True,
        effective_deliver_os=True,
    )
    assert channel.send_event(event) is False
    assert called is False


def test_notification_broker_fans_out_events_with_workspace_isolation() -> None:
    async def _exercise() -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        broker = NotificationBroker()
        sub_a = broker.subscribe(workspace_id="ws-a")
        sub_b = broker.subscribe(workspace_id="ws-b")
        try:
            count = broker.publish("notification", {"id": "n-1", "workspace_id": "ws-a", "title": "Hello"})
            assert count == 1
            return await sub_a.pop(timeout=0.5), await sub_b.pop(timeout=0.05)
        finally:
            broker.unsubscribe(sub_a)
            broker.unsubscribe(sub_b)

    received_a, received_b = asyncio.run(_exercise())
    assert received_a == {"type": "notification", "data": {"id": "n-1", "workspace_id": "ws-a", "title": "Hello"}}
    assert received_b is None


def test_notification_i18n_reads_nested_config_settings_language(monkeypatch) -> None:
    from types import SimpleNamespace
    from backend.platform import notification_i18n

    fake_cfg = SimpleNamespace(settings={"language": "fr"})
    monkeypatch.setattr("backend.config.app_config.load_params", lambda strict_env=False: fake_cfg)
    assert notification_i18n.resolve_language() == "fr"
    assert "test Gnosi" in notification_i18n.notification_text("test.title")


def test_task_reminders_notifies_timed_pending_tasks_once(tmp_path: Path, monkeypatch) -> None:
    now = datetime(2026, 12, 16, 15, 0, tzinfo=timezone.utc)
    due_soon = (now + timedelta(minutes=10)).isoformat()
    dispatched: list[dict[str, Any]] = []

    def _capture(title: str, message: str, **kwargs: Any) -> None:
        dispatched.append({"title": title, "message": message, **kwargs})

    monkeypatch.setattr(task_reminders, "notify", _capture)

    entries = [
        {"path": "tasks/send-report.md", "title": "Send report", "metadata": {"due_at": due_soon, "status": "open"}},
        {"path": "tasks/already-done.md", "title": "Done", "metadata": {"due_at": due_soon, "status": "done"}},
        {"path": "tasks/date-only.md", "title": "Date only", "metadata": {"due_date": "2026-12-16"}},
    ]

    first = task_reminders.scan_and_notify_tasks(entries=entries, now=now, data_dir=tmp_path)
    second = task_reminders.scan_and_notify_tasks(entries=entries, now=now, data_dir=tmp_path)

    assert first == {"scanned": 3, "notified": 1}
    assert second == {"scanned": 3, "notified": 0}
    assert len(dispatched) == 1
    assert dispatched[0]["category"] == "tasks"
    assert dispatched[0]["deliver_os"] is True
    assert dispatched[0]["action_target"] == {"view": "vault", "path": "tasks/send-report.md"}


def test_task_reminders_iter_vault_entries_converts_page_info_models(monkeypatch) -> None:
    from backend.domains.vault.schemas.pages import PageInfo

    sample = PageInfo(
        id="tasks/demo.md",
        title="Demo Task",
        path="tasks/demo.md",
        last_modified="2026-12-16T15:00:00+00:00",
        size=42,
        metadata={"due_at": "2026-12-16T15:10:00+00:00", "status": "open"},
    )
    monkeypatch.setattr("backend.api.vault_routes._get_pages_snapshot", lambda: [sample])
    entries = task_reminders._iter_vault_entries()
    assert len(entries) == 1
    assert entries[0]["path"] == "tasks/demo.md"
    assert entries[0]["metadata"]["due_at"] == "2026-12-16T15:10:00+00:00"


def test_system_notification_routes_read_filter_and_settings(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "mgmt.sqlite"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    with SessionLocal() as seed:
        seed.add(Workspace(id="default", name="Default", slug="default"))
        seed.add(Workspace(id="ws-other", name="Other", slug="other"))
        seed.add(Notification(id="n-cal", workspace_id="default", title="Meeting", message="In 5m", category="calendar", deliver_os=True))
        seed.add(Notification(id="n-sys", workspace_id="default", title="Log", message="Info", category="system", deliver_os=False))
        seed.add(Notification(id="n-other", workspace_id="ws-other", title="Other WS", message="Hidden", category="calendar", deliver_os=True))
        seed.commit()

    def _override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    from backend.services.workspace_service import WorkspaceContext, get_workspace_context

    def _override_ctx() -> WorkspaceContext:
        return WorkspaceContext(user_id="local", workspace_id="default", role="owner", vault_path=tmp_path)

    monkeypatch.setattr(notification_settings, "resolve_data_dir", lambda create=False: tmp_path)

    app = FastAPI()
    app.include_router(system_routes.router, prefix="/api/system")
    app.dependency_overrides[get_mgmt_db] = _override_db
    app.dependency_overrides[get_workspace_context] = _override_ctx

    try:
        client = TestClient(app)

        all_resp = client.get("/api/system/notifications")
        assert all_resp.status_code == 200
        assert all_resp.json()["unread_count"] == 2
        assert all(item["workspace_id"] == "default" for item in all_resp.json()["items"])

        # Cross-workspace mutation must return 404
        assert client.patch("/api/system/notifications/n-other/read").status_code == 404

        cal_resp = client.get("/api/system/notifications", params={"category": "calendar"})
        assert cal_resp.status_code == 200
        assert len(cal_resp.json()["items"]) == 1
        assert cal_resp.json()["items"][0]["id"] == "n-cal"

        mark_one = client.patch("/api/system/notifications/n-cal/read")
        assert mark_one.status_code == 200
        assert mark_one.json() == {"success": True, "id": "n-cal", "is_read": True}

        unread_resp = client.get("/api/system/notifications", params={"unread_only": True})
        assert unread_resp.status_code == 200
        assert unread_resp.json()["unread_count"] == 1
        assert [item["id"] for item in unread_resp.json()["items"]] == ["n-sys"]

        mark_all = client.post("/api/system/notifications/read-all")
        assert mark_all.status_code == 200
        assert mark_all.json() == {"success": True, "updated": 1}

        settings_put = client.put("/api/system/notifications/settings", json={"sound": False, "tray_on_close": True})
        assert settings_put.status_code == 200
        assert settings_put.json()["sound"] is False
        assert settings_put.json()["tray_on_close"] is True
    finally:
        engine.dispose()


def test_resource_processing_outcome_notifications(monkeypatch) -> None:
    from backend.platform import notifications
    from backend.services import llm_wiki

    sent: list[dict[str, object]] = []

    def _capture(title: str, message: str, level: str = "INFO", workspace_id: str = "default", **kwargs):
        sent.append({"title": title, "message": message, "level": level, "workspace_id": workspace_id, **kwargs})
        return None

    monkeypatch.setattr(notifications, "notify", _capture)

    llm_wiki.notify_resource_processing_outcome(
        "job-done", "Zettelkasten", {"phase": "done", "warnings": []}, language="ca"
    )
    llm_wiki.notify_resource_processing_outcome(
        "job-warn", "Zettelkasten", {"phase": "done", "published_with_warnings": True}, language="en"
    )
    llm_wiki.notify_resource_processing_outcome(
        "job-budget", "Zettelkasten", {"phase": "partial", "error": "reading_budget_forecast_exceeded"}, language="es"
    )
    llm_wiki.notify_resource_processing_outcome(
        "job-err", "Zettelkasten", {"phase": "error", "error": "Provider unavailable"}, language="fr"
    )
    llm_wiki.notify_resource_processing_outcome(
        "job-cancel", "Zettelkasten", {"phase": "error", "error": "Cancelled"}, cancelled=True, language="ca"
    )

    assert len(sent) == 4
    assert sent[0]["level"] == "INFO"
    assert sent[0]["deliver_os"] is True
    assert sent[0]["category"] == "agent"
    assert "Processament completat: Zettelkasten" == sent[0]["title"]
    assert sent[1]["level"] == "WARNING"
    assert "observations" in str(sent[1]["title"])
    assert sent[2]["level"] == "WARNING"
    assert "Procesamiento en pausa: Zettelkasten" == sent[2]["title"]
    assert sent[3]["level"] == "ERROR"
    assert "attention" in str(sent[3]["title"])


def test_personal_mode_routes_default_workspace_notifications_to_personal_sse(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Background notifications without an explicit workspace_id must reach personal-mode OS subscribers."""
    from types import SimpleNamespace
    from backend.platform.notification_broker import NotificationBroker
    from backend.platform.notifications import NotificationDispatcher, SSEChannel

    broker = NotificationBroker()
    monkeypatch.setattr(
        "backend.config.app_config.load_params",
        lambda strict_env=False: SimpleNamespace(gnosi_mode="personal"),
    )

    dispatcher = NotificationDispatcher(
        channels={"sse": SSEChannel(broker=broker)},
        data_dir=tmp_path,
    )

    async def _run() -> dict[str, object] | None:
        sub = broker.subscribe(workspace_id="personal")
        event = dispatcher.notify(
            "Processament en pausa: Llibre",
            "Cal revisar el pressupost.",
            level="WARNING",
            category="agent",
            deliver_os=True,
        )
        assert event is not None
        assert event.workspace_id == "personal"
        received = await sub.pop(timeout=1.0)
        broker.unsubscribe(sub)
        return received

    payload = asyncio.run(_run())
    assert payload is not None
    assert payload["type"] == "notification"
    data = payload["data"]
    assert isinstance(data, dict)
    assert data["workspace_id"] == "personal"
    assert data["deliver_os"] is True


def test_notify_resource_processing_outcome_forwards_workspace_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from backend.platform import notifications
    from backend.services import llm_wiki

    captured: list[dict[str, object]] = []

    def _capture(title: str, message: str, level: str = "INFO", workspace_id: str = "default", **kwargs):
        captured.append({"workspace_id": workspace_id, **kwargs})
        return None

    monkeypatch.setattr(notifications, "notify", _capture)
    llm_wiki.notify_resource_processing_outcome(
        "job-ws",
        "Zettelkasten",
        {"phase": "partial", "error": "reading_budget_forecast_exceeded"},
        language="ca",
        workspace_id="personal",
    )
    assert len(captured) == 1
    assert captured[0]["workspace_id"] == "personal"
    assert captured[0]["deliver_os"] is True


def test_scheduler_notifications_use_clear_localized_task_names_and_messages(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from backend.scheduler import execution
    from backend.scheduler.contracts import ScheduledTask

    captured: list[dict[str, object]] = []
    history_messages: list[str] = []

    def _capture(title: str, message: str, **kwargs):
        captured.append({"title": title, "message": message, **kwargs})
        return None

    monkeypatch.setattr(execution, "notify", _capture)
    monkeypatch.setattr(execution, "_start_history", lambda *args, **kwargs: "hist-1")
    monkeypatch.setattr(
        execution,
        "_finish_history",
        lambda _hid, _task, msg, _dur=None: history_messages.append(msg),
    )

    # Routine background sync/polling tasks record localized history without spamming notifications.
    cal_task = ScheduledTask(
        name="fetch_calendar",
        description="Calendar sync",
        enabled=True,
        interval_minutes=60,
    )
    execution.run_task(
        cal_task,
        None,
        execute=lambda _name: {"new_events": 0, "message": "hybrid mode — no vault sync"},
        save_config=lambda: None,
        quiet=False,
        language="ca",
    )
    social_task = ScheduledTask(
        name="publish_scheduled_social",
        description="Publish due scheduled social posts",
        enabled=True,
        interval_minutes=5,
    )
    execution.run_task(
        social_task,
        None,
        execute=lambda _name: {"published": 0},
        save_config=lambda: None,
        quiet=False,
        language="ca",
    )
    mail_task = ScheduledTask(
        name="fetch_mail",
        description="Mail sync",
        enabled=True,
        interval_minutes=30,
    )
    execution.run_task(
        mail_task,
        None,
        execute=lambda _name: {"details": [{"success": True}, {"success": True}, {"success": True}]},
        save_config=lambda: None,
        quiet=False,
        language="ca",
    )

    assert captured == []
    assert history_messages == [
        "Ha acabat correctament.",
        "Ha acabat correctament.",
        "S'han completat 3 de 3 passos correctament.",
    ]

    # Podcast completion still notifies with localized title/body and OS delivery.
    podcast_task = ScheduledTask(
        name="generate_podcast",
        description="Generate daily podcast",
        enabled=True,
        interval_minutes=1440,
    )
    execution.run_task(
        podcast_task,
        None,
        execute=lambda _name: {"success": True},
        save_config=lambda: None,
        quiet=False,
        language="ca",
    )
    assert len(captured) == 2
    assert captured[0]["title"] == "En curs: Generació del podcast"
    assert captured[0]["deliver_os"] is False
    assert captured[1]["title"] == "Tasca completada: Generació del podcast"
    assert captured[1]["message"] == "Ha finalitzat la generació del podcast."
    assert captured[1]["deliver_os"] is True

    # Errors on routine tasks still alert immediately with OS delivery.
    execution.run_task(
        cal_task,
        None,
        execute=lambda _name: (_ for _ in ()).throw(RuntimeError("token expired")),
        save_config=lambda: None,
        quiet=False,
        language="ca",
    )
    assert len(captured) == 3
    assert captured[2]["title"] == "Error a la tasca: Sincronització del calendari"
    assert "token expired" in str(captured[2]["message"])
    assert captured[2]["level"] == "ERROR"
    assert captured[2]["deliver_os"] is True
