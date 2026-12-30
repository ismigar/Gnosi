"""Gmail flag changes must reach existing Mail clients without reopening a window."""

import asyncio
import imaplib
import socket
import threading
from contextlib import nullcontext

import pytest

from backend.domains.mail import cache
from backend.domains.mail.routes import messages
from backend.domains.mail.sync import idle
from backend.services import imap_idle_service
from backend.services.context_vars import active_vault_path
from backend.services.imap_mail_sync_service import imap_sync_service


ACCOUNT = "mail@example.test"
OTHER = "other@example.test"


class Mailbox:
    """A local IMAP server that changes UNSEEN without sending any FETCH."""

    def __init__(self):
        self.inbox = 0
        self.all_mail = 5
        self.idles = 0
        self.probes = []
        self.ready = threading.Event()
        self.status_ok = True
        self.greeting = b"+ idling\r\n"
        self.unsolicited = b""

    def counts(self):
        return {"INBOX": {"total": 12, "unread": self.inbox},
                "all": {"total": 300, "unread": self.all_mail},
                "DRAFTS": {"total": 1, "unread": 0}}

    def serve(self, server):
        with server, server.makefile("rb") as stream:
            server.sendall(b"* PREAUTH local\r\n")
            for line in stream:
                tag, cmd, *args = line.rstrip().split(b" ")
                if cmd == b"CAPABILITY":
                    server.sendall(b"* CAPABILITY IMAP4rev1 IDLE X-GM-EXT-1\r\n")
                elif cmd in (b"SELECT", b"EXAMINE"):
                    server.sendall(b"* 12 EXISTS\r\n")
                elif cmd == b"LIST":
                    server.sendall(br'* LIST (\All) "/" "[Gmail]/Tot el correu"' + b"\r\n")
                elif cmd == b"IDLE":
                    self.idles += 1
                    server.sendall(self.greeting)
                    self.greeting = b"+ idling\r\n"
                    self.ready.set()
                    if stream.readline() != b"DONE\r\n":
                        return
                    server.sendall(self.unsolicited)
                    self.unsolicited = b""
                elif cmd == b"FETCH":
                    server.sendall(tag + b" NO headers unavailable\r\n")
                    continue
                elif cmd == b"STATUS":
                    folder = b" ".join(args).split(b" (")[0].strip(b'"')
                    self.probes.append(folder)
                    number = self.inbox if folder == b"INBOX" else self.all_mail
                    if not self.status_ok:
                        server.sendall(tag + b" NO try later\r\n")
                        continue
                    server.sendall(b'* STATUS "' + folder + b'" (UNSEEN %d)\r\n' % number)
                elif cmd == b"LOGOUT":
                    server.sendall(b"* BYE test done\r\n")
                    return
                else:
                    raise AssertionError(cmd)
                server.sendall(tag + b" OK complete\r\n")


@pytest.fixture
def gmail(monkeypatch, tmp_path):
    mailbox = Mailbox()
    client, server = socket.socketpair()
    client.settimeout(2)
    peer = threading.Thread(target=mailbox.serve, args=(server,), daemon=True)
    peer.start()
    monkeypatch.setattr(imaplib.IMAP4, "_create_socket", lambda *_: client)
    imap = imaplib.IMAP4()
    manager = idle.ImapIdleManager()
    monkeypatch.setattr(imap_idle_service, "idle_manager", manager)
    monkeypatch.setattr(imap_sync_service, "_connect", lambda _: nullcontext(imap))
    monkeypatch.setattr("backend.services.plugin_access.plugins_enabled_now", lambda *a, **k: True)
    lookups = []

    async def counts(email):
        lookups.append(email)
        return mailbox.counts()

    monkeypatch.setattr(messages, "_load_mail_counts", counts)
    monkeypatch.setattr(idle, "_GMAIL_CHECK_S", 0.04, raising=False)
    token = active_vault_path.set(tmp_path)
    cache._invalidate_mail_cache()
    try:
        yield mailbox, manager, lookups, imap
    finally:
        manager.stop_all()
        client.shutdown(socket.SHUT_RDWR)
        imap.shutdown()
        peer.join(2)
        cache._invalidate_mail_cache()
        active_vault_path.reset(token)


def test_quiet_idling_gmail_refreshes_scoped_counts_and_the_same_stream(gmail):
    mailbox, manager, lookups, imap = gmail

    async def scenario():
        stream = (await messages.mail_events(ACCOUNT)).body_iterator
        assert "event: ready" in await anext(stream)
        before = await messages.get_mail_counts(ACCOUNT)
        other = await messages.get_mail_counts(OTHER)
        manager.start_worker(ACCOUNT)
        thread = manager._workers[ACCOUNT]
        try:
            assert await asyncio.to_thread(mailbox.ready.wait, 1)
            for inbox, all_mail in [(1, 6), (0, 5), (0, 6)]:
                mailbox.inbox, mailbox.all_mail = inbox, all_mail
                assert "event: flags_changed" in await asyncio.wait_for(anext(stream), 1.5)
                current = await messages.get_mail_counts(ACCOUNT)
                assert current == mailbox.counts()
                assert current["DRAFTS"] == before["DRAFTS"]
                assert await messages.get_mail_counts(OTHER) == other
            assert lookups == [ACCOUNT, OTHER, ACCOUNT, ACCOUNT, ACCOUNT]
            assert mailbox.idles >= 3
            assert set(mailbox.probes) == {b"INBOX", b"[Gmail]/Tot el correu"}
            assert len(imap.tagged_commands) <= 1
        finally:
            manager.stop_all()
            await stream.aclose()
            await asyncio.to_thread(thread.join, 0.25)

    asyncio.run(scenario())


def test_reconnect_catches_previous_change_and_ignores_failed_or_identical_probes(gmail):
    mailbox, manager, lookups, _ = gmail
    sub = manager.subscribe(ACCOUNT)
    other = manager.subscribe(OTHER)
    initial = asyncio.run(messages.get_mail_counts(ACCOUNT))
    mailbox.status_ok = False
    mailbox.inbox = 1
    manager.start_worker(ACCOUNT)
    thread = manager._workers[ACCOUNT]
    try:
        assert mailbox.ready.wait(1)
        assert not sub.pop_blocking(0.1)
        assert asyncio.run(messages.get_mail_counts(ACCOUNT)) == initial
        mailbox.status_ok = True
        event = sub.pop_blocking(1)
        assert event and event["type"] == "flags_changed"
        assert asyncio.run(messages.get_mail_counts(ACCOUNT)) == mailbox.counts()
        assert not sub.pop_blocking(0.12)
        assert not other.queue
        assert lookups == [ACCOUNT, ACCOUNT]
    finally:
        manager.stop_all()
        manager.unsubscribe(sub)
        manager.unsubscribe(other)
        thread.join(1)
        assert not thread.is_alive()


def test_preserves_push_during_done_and_does_not_probe_unobserved_account(gmail):
    mailbox, manager, _, _ = gmail
    sub = manager.subscribe(OTHER)
    listener = manager.subscribe(ACCOUNT)
    mailbox.unsolicited = b"* 4 FETCH (FLAGS (\\Seen))\r\n"
    manager.start_worker(ACCOUNT)
    thread = manager._workers[ACCOUNT]
    try:
        assert mailbox.ready.wait(1)
        event = listener.pop_blocking(1)
        assert event is not None
        assert event["type"] == "flags_changed" and "4 FETCH" in event["raw"]
        assert not sub.queue
        manager.unsubscribe(listener)
        thread.join(0.1)
        current = len(mailbox.probes)
        thread.join(0.12)
        assert len(mailbox.probes) == current
    finally:
        manager.stop_all()
        manager.unsubscribe(sub)
        thread.join(1)


def test_silent_change_during_inflight_read_cannot_repopulate_stale_counts(gmail, monkeypatch):
    mailbox, manager, _, _ = gmail
    sub = manager.subscribe(ACCOUNT)
    started, release = asyncio.Event(), asyncio.Event()

    async def delayed(email):
        original = mailbox.counts()
        started.set()
        await release.wait()
        return original

    async def scenario():
        monkeypatch.setattr(messages, "_load_mail_counts", delayed)
        old = asyncio.create_task(messages.get_mail_counts(ACCOUNT))
        await started.wait()
        manager.start_worker(ACCOUNT)
        thread = manager._workers[ACCOUNT]
        try:
            assert await asyncio.to_thread(mailbox.ready.wait, 1)
            mailbox.inbox = 1
            event = await sub.pop(1)
            assert event and event["type"] == "flags_changed"
            release.set()
            with pytest.raises(messages.HTTPException) as error:
                await old
            assert error.value.status_code == 503
            assert (await messages.get_mail_counts(ACCOUNT))["INBOX"]["unread"] == 1
        finally:
            release.set()
            manager.stop_all()
            manager.unsubscribe(sub)
            await asyncio.to_thread(thread.join, 1)

    asyncio.run(scenario())


def test_flag_change_expires_only_matching_lists_and_keeps_inline_parts(monkeypatch, tmp_path):
    from backend.services import hybrid_mail_service
    from backend.services.integration_manager import integration_manager

    calls = []

    def provider(account, **_kwargs):
        calls.append((active_vault_path.get(), account))
        return {"messages": [{"id": "imap_1", "is_read": len(calls) <= 3}], "total": 1}

    monkeypatch.setattr(hybrid_mail_service, "imap_list_messages", provider)
    monkeypatch.setattr(integration_manager, "get_mail_account", lambda *a, **k: {"type": "manual"})
    scopes = [(tmp_path, ACCOUNT), (tmp_path, OTHER), (tmp_path / "second", ACCOUNT)]
    parts = {"cid": {"data": b"image", "content_type": "image/png"}}

    async def scenario():
        def listing(email):
            return messages.get_messages(email, "INBOX", None, 50, 0, None, None, False)

        for path, email in scopes:
            active_vault_path.set(path)
            cache._set_cached_inline_parts(email, "imap_1", "INBOX", parts)
            await listing(email)
        active_vault_path.set(tmp_path)
        idle.ImapIdleManager()._inbox_listener(ACCOUNT, 12)("* 1 FETCH (FLAGS ())")
        for path, email in scopes:
            active_vault_path.set(path)
            row = (await listing(email))["messages"][0]
            assert row["is_read"] == ((path, email) != scopes[0])
            assert cache._get_cached_inline_parts(email, "imap_1", "INBOX") is parts
        assert calls == [*scopes, scopes[0]]

    try:
        asyncio.run(scenario())
    finally:
        cache._invalidate_mail_cache()

@pytest.mark.parametrize("before", [False, True])
def test_buffered_push_delivered_before_done_without_subscribers(gmail, monkeypatch, before):
    mailbox, manager, _, _ = gmail
    monkeypatch.setattr(idle, "_GMAIL_CHECK_S", 0.6)
    notification = b"* 13 EXISTS\r\n"
    if before:
        mailbox.greeting = notification + mailbox.greeting
    else:
        mailbox.greeting += notification
    received = threading.Event()
    lines = []

    def record(account, event_type, line):
        lines.append((account, line))
        received.set()

    monkeypatch.setattr(manager, "_mail_changed", record)
    manager.start_worker(ACCOUNT)
    thread = manager._workers[ACCOUNT]
    try:
        assert mailbox.ready.wait(1)
        assert received.wait(0.35)
        assert lines == [(ACCOUNT, "* 13 EXISTS")]
        assert mailbox.probes == [] and mailbox.idles >= 1
    finally:
        manager.stop_all()
        thread.join(1)


@pytest.mark.parametrize("renew", [False, True])
def test_fresh_counter_does_not_mask_unread_transition_for_open_list(gmail, monkeypatch, renew):
    from backend.services import hybrid_mail_service
    from backend.services.integration_manager import integration_manager

    mailbox, manager, _, _ = gmail
    monkeypatch.setattr(idle, "_GMAIL_CHECK_S", 0.18)
    if renew:
        monkeypatch.setattr(idle, "_IDLE_REFRESH_S", 0.12)
        monkeypatch.setattr(idle, "_RECONNECT_BACKOFF_S", (0.01,))
    monkeypatch.setattr(integration_manager, "get_mail_account", lambda *a, **k: {"type": "manual"})
    monkeypatch.setattr(hybrid_mail_service, "imap_list_messages", lambda *a, **k: {
        "messages": [{"id": "imap_1", "is_read": not mailbox.inbox}], "total": 12,
    })
    sub = manager.subscribe()

    async def scenario():
        def listing():
            return messages.get_messages(ACCOUNT, "INBOX", None, 50, 0, None, None, False)

        before = await messages.get_mail_counts(ACCOUNT)
        assert (await listing())["messages"][0]["is_read"]
        manager.start_worker(ACCOUNT)
        thread = manager._workers[ACCOUNT]
        try:
            assert await asyncio.to_thread(mailbox.ready.wait, 1)
            mailbox.inbox, mailbox.all_mail = 1, 6
            # A background badge refresh races ahead of the next IDLE check.
            cache._COUNTS_CACHE.set(cache._mail_cache_scope(ACCOUNT), before, ttl=-1)
            assert await messages.get_mail_counts(ACCOUNT) == mailbox.counts()
            event = await sub.pop(1)
            assert event and event["type"] == "flags_changed"
            assert not (await listing())["messages"][0]["is_read"]
            assert await sub.pop(0.25) is None
        finally:
            manager.stop_all()
            manager.unsubscribe(sub)
            await asyncio.to_thread(thread.join, 1)

    asyncio.run(scenario())


def test_gmail_deletion_then_delivery(gmail, monkeypatch):
    mailbox, manager, _, _ = gmail
    mailbox.greeting += b"* 4 EXPUNGE\r\n* 11 EXISTS\r\n* 12 EXISTS\r\n* 2 FETCH (FLAGS ())\r\n"
    finished = threading.Event()
    notified = threading.Event()
    events = []
    alerts = []

    def record(event):
        events.append(event["type"])
        if event["type"] == "flags_changed":
            finished.set()

    def notify(*args, **kwargs):
        alerts.append(kwargs)
        notified.set()

    monkeypatch.setattr(manager, "_broadcast", record)
    monkeypatch.setattr("backend.platform.notifications.notify", notify)
    manager.start_worker(ACCOUNT)
    thread = manager._workers[ACCOUNT]
    try:
        assert finished.wait(1) and notified.wait(1)
        assert events == ["message_removed", "new_message", "flags_changed"]
        assert len(alerts) == 1
    finally:
        manager.stop_all()
        thread.join(1)


def test_gmail_repeated_total_before_deletion_during_done(gmail, monkeypatch):
    mailbox, manager, _, _ = gmail
    mailbox.unsolicited = b"* 12 EXISTS\r\n* 3 EXPUNGE\r\n* 11 EXISTS\r\n* 2 FETCH (FLAGS ())\r\n"
    listener = manager.subscribe(ACCOUNT)
    alerts = []
    monkeypatch.setattr("backend.platform.notifications.notify", lambda *a, **k: alerts.append(k))
    manager.start_worker(ACCOUNT)
    thread = manager._workers[ACCOUNT]
    try:
        assert listener.pop_blocking(1)["type"] == "message_removed"
        assert listener.pop_blocking(1)["type"] == "flags_changed"
        assert not alerts
    finally:
        manager.stop_all()
        manager.unsubscribe(listener)
        thread.join(1)
