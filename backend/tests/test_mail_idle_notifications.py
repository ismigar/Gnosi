"""Simulate one INBOX connection through the worker and notification boundary."""

import threading
from contextlib import nullcontext
from unittest.mock import Mock

import pytest

from backend.domains.mail.sync.idle import ImapIdleManager
from backend.services.imap_mail_sync_service import imap_sync_service


@pytest.mark.parametrize(("updates", "expected"), [
    (["3 EXPUNGE", "11 EXISTS", "11 EXISTS"], ["message_removed"]),
    (["11 EXISTS"], ["message_removed"]),
    (["12 EXISTS", "2 FETCH (FLAGS (\\Seen))"], ["flags_changed"]),
    (["3 EXPUNGE", "12 EXISTS"], ["message_removed", "new_message"]),
    (["13 EXISTS", "13 EXISTS"], ["new_message"]),
    (["1 EXPUNGE", "2 EXPUNGE", "10 EXISTS", "11 EXISTS"],
     ["message_removed", "message_removed", "new_message"]),
])
def test_idle_inbox_changes(monkeypatch, tmp_path, updates, expected):
    stop = threading.Event()
    imap = Mock()
    imap.capability.return_value = ("OK", [b"IDLE"])
    imap.select.return_value = ("OK", [b"12"])
    imap._new_tag.return_value = b"A01"
    imap.tagged_commands = {}
    imap._command_complete.return_value = ("OK", [])
    imap.fetch.return_value = ("NO", [])
    pending = {}
    lines = iter(updates)
    imap.response.side_effect = lambda name: (name, [pending.pop(name, None)])
    monkeypatch.setattr("backend.domains.mail.sync.idle_push._buffered", lambda _: True)

    def send(command):
        if command.endswith(b" IDLE\r\n"):
            pending["continuation"] = True

    def read():
        if pending.pop("continuation", False):
            return None
        line = next(lines, None)
        if line is None:
            stop.set()
            return b""
        number, kind, *args = line.split()
        pending[kind] = " ".join([number, *args]).encode()
        return line.encode()

    imap.send.side_effect = send
    imap._get_response.side_effect = read
    monkeypatch.setattr(imap_sync_service, "_connect", lambda _: nullcontext(imap))
    monkeypatch.setattr("backend.services.plugin_access.plugins_enabled_now", lambda *a, **k: True)
    notify = Mock()
    monkeypatch.setattr("backend.platform.notifications.notify", notify)
    manager = ImapIdleManager()
    events = []
    monkeypatch.setattr(manager, "_broadcast", lambda event: events.append(event["type"]))
    monkeypatch.setattr(stop, "wait", lambda _: True)
    manager._run_worker("mail@example.test", stop, tmp_path)
    assert notify.call_count == expected.count("new_message")
    assert events == expected
