"""IMAP IDLE service: push notifications when new messages arrive.

How it works:
  - For each enabled IMAP account, spawns a daemon thread that keeps an
    open IMAP connection to INBOX and uses the IDLE command (RFC 2177).
  - The server sends notifications without a request when the folder
    changes (EXISTS, EXPUNGE, FETCH).
  - Each relevant notification is published to an internal queue that
    SSE consumers can subscribe to.
  - Every ~28 minutes the worker restarts the IDLE connection (Gmail and
    other servers cut idle connections at 30' per RFC).

Limitations:
  - imaplib has no IDLE helper; we use direct access to `_new_tag` and the
    internal socket. Works from Python 3.8+ with standard imaplib.
  - If the network drops, the worker does exponential backoff until it
    reconnects.
  - The OAuth2 access_token refresh is done via `_connect`, same as other
    IMAP services. If it expires, the worker stops and logs a clear error.
"""

from __future__ import annotations

import asyncio
import logging
import re
import socket
import threading
import time
from collections import deque
from collections.abc import Callable
from contextvars import Context
from pathlib import Path
from typing import Any, Deque, Optional

log = logging.getLogger(__name__)


_IDLE_REFRESH_S = 28 * 60  # renew IDLE every 28 min
_RECONNECT_BACKOFF_S = (1, 15, 60, 120, 300)  # exponential backoff for reconnect
# First retry at 1s because Gmail often cuts IDLE at ~60s; we want
# reduce the push coverage gap (1s between cycles instead of 5s).


class _Subscriber:
    """An event consumer. Contains a local thread-safe queue."""

    def __init__(self: Any, account_filter: Optional[str] | None = None) -> None:
        self.account_filter = account_filter
        self.queue: Deque[dict[str, Any]] = deque(maxlen=1024)
        self.cond = threading.Condition()
        self.alive = True
        self._async_waiters: set[asyncio.Future[None]] = set()

    @staticmethod
    def _wake(waiter: asyncio.Future[None]) -> None:
        if not waiter.done():
            waiter.set_result(None)

    def _notify_async(self) -> None:
        # Called with cond held. Only the owning loop may complete its futures.
        waiters = tuple(self._async_waiters)
        self._async_waiters.clear()
        for waiter in waiters:
            try:
                waiter.get_loop().call_soon_threadsafe(self._wake, waiter)
            except RuntimeError:
                # A disconnected client's loop may already be closed.
                pass

    def push(self: Any, event: dict[str, Any]) -> None:
        if self.account_filter and event.get("account") != self.account_filter:
            return
        with self.cond:
            if not self.alive:
                return
            self.queue.append(event)
            self.cond.notify()
            self._notify_async()

    async def pop(self, timeout: float = 30.0) -> Optional[dict[str, Any]]:
        """Wait for a push without reserving a shared executor worker."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while True:
            with self.cond:
                if not self.alive:
                    return None
                if self.queue:
                    return dict(self.queue.popleft())
                remaining = deadline - loop.time()
                if remaining <= 0:
                    return None
                waiter = loop.create_future()
                # Register under the queue lock so a push cannot be lost
                # between checking the queue and starting to wait.
                self._async_waiters.add(waiter)
            try:
                async with asyncio.timeout(remaining):
                    await waiter
            except asyncio.TimeoutError:
                return None
            finally:
                with self.cond:
                    self._async_waiters.discard(waiter)

    def close(self) -> None:
        with self.cond:
            self.alive = False
            self.cond.notify_all()
            self._notify_async()

    def pop_blocking(self: Any, timeout: float = 30.0) -> Optional[dict[str, Any]]:
        with self.cond:
            if not self.queue and self.alive:
                self.cond.wait(timeout=timeout)
            if self.queue:
                return dict(self.queue.popleft())
            return None


class ImapIdleManager:
    """Manages IDLE workers for each account and distributes events to subscribers."""

    def __init__(self: Any) -> None:
        self._workers: dict[str, threading.Thread] = {}
        self._stop_flags: dict[str, threading.Event] = {}
        self._subscribers: list[_Subscriber] = []
        self._sub_lock = threading.Lock()
        self._running = False
        self._lifecycle_lock = threading.RLock()

    # ── Subscribers (SSE clients) ───────────────────────────────────────

    def subscribe(self: Any, account_filter: Optional[str] | None = None) -> _Subscriber:
        sub = _Subscriber(account_filter)
        with self._sub_lock:
            self._subscribers.append(sub)
        return sub

    def unsubscribe(self: Any, sub: _Subscriber) -> None:
        sub.close()
        with self._sub_lock:
            try:
                self._subscribers.remove(sub)
            except ValueError:
                pass

    def _broadcast(self: Any, event: dict[str, Any]) -> None:
        with self._sub_lock:
            subs = list(self._subscribers)
        for s in subs:
            try:
                s.push(event)
            except Exception:
                pass

    # ── Worker lifecycle ──────────────────────────────────────

    def start_all(self: Any) -> None:
        """Launch enabled account workers only while Mail is currently active."""
        with self._lifecycle_lock:
            from backend.services.plugin_access import plugins_enabled_now

            if not plugins_enabled_now("mail"):
                return
            if self._running:
                return
            self._running = True

            try:
                from backend.services.integration_manager import integration_manager
            except Exception as e:
                log.error(f"[IDLE] Could not load integration_manager: {e}")
                self._running = False
                return

            accounts = integration_manager.get_all_mail_accounts(only_enabled=True)
            for acc in accounts:
                if not integration_manager.is_imap_account(acc):
                    continue
                email = acc.get("email") or acc.get("username")
                if not email:
                    continue
                self.start_worker(email)

    def start_worker(self: Any, email_account: str) -> None:
        with self._lifecycle_lock:
            from backend.services.context_vars import active_vault_path, get_active_vault_path
            from backend.services.plugin_access import plugins_enabled_now

            vault = get_active_vault_path()
            if vault is None or not plugins_enabled_now("mail", vault_path=vault):
                return
            if email_account in self._workers and self._workers[email_account].is_alive():
                return
            stop = threading.Event()
            self._stop_flags[email_account] = stop
            # Carry only the vault, never a long-lived HTTP actor/request scope.
            context = Context()
            context.run(active_vault_path.set, vault)
            t = threading.Thread(
                target=context.run,
                args=(self._worker_loop, email_account, stop),
                name=f"imap-idle-{email_account}",
                daemon=True,
            )
            self._workers[email_account] = t
            t.start()
            log.info(f"[IDLE] Worker started for {email_account}")

    def stop_worker(self: Any, email_account: str) -> None:
        with self._lifecycle_lock:
            stop = self._stop_flags.get(email_account)
            if stop:
                stop.set()
            self._workers.pop(email_account, None)
            self._stop_flags.pop(email_account, None)

    def refresh(self: Any) -> None:
        """Reconcile against current state, never an older lifecycle response."""
        from backend.services.plugin_access import plugins_enabled_now

        with self._lifecycle_lock:
            if plugins_enabled_now("mail"):
                self.start_all()
            else:
                self.stop_all()

    def stop_all(self: Any) -> None:
        with self._lifecycle_lock:
            for em in list(self._workers.keys()):
                self.stop_worker(em)
            self._running = False

    # ── IDLE Worker (one per account) ─────────────────────────────────────

    def _worker_loop(self: Any, email_account: str, stop: threading.Event) -> None:
        from backend.services.context_vars import active_vault_path, get_active_vault_path

        vault = get_active_vault_path()
        token = active_vault_path.set(vault)
        try:
            self._run_worker(email_account, stop, vault)
        finally:
            active_vault_path.reset(token)

    def _run_worker(self: Any, email_account: str, stop: threading.Event, vault: Path | None) -> None:
        from backend.services.imap_mail_sync_service import imap_sync_service
        from backend.services.plugin_access import plugins_enabled_now

        attempt = 0
        while not stop.is_set():
            if vault is None or not plugins_enabled_now("mail", vault_path=vault):
                return
            try:
                with imap_sync_service._connect(email_account) as imap:  # noqa: SLF001
                    if imap is None:
                        # Auth fallida (token caducat, etc.). Backoff llarg.
                        log.warning(f"[IDLE] Auth fallida per {email_account}; reintent en 5 min")
                        if stop.wait(300):
                            return
                        continue

                    # IDLE capability?
                    try:
                        _, caps_data = imap.capability()
                        caps = b" ".join(caps_data).decode().upper() if caps_data else ""
                        if "IDLE" not in caps:
                            log.info(f"[IDLE] Server has no IDLE capability for {email_account}")
                            return
                    except Exception:
                        return

                    status, counts = imap.select("INBOX")
                    if status != "OK" or not counts or counts[-1] is None:
                        raise OSError("Unable to select INBOX for IDLE")
                    deliver = self._inbox_listener(email_account, int(counts[-1]))
                    attempt = 0  # reset backoff after successful connection
                    self._idle_session(imap, email_account, stop, deliver)
            except Exception as e:
                log.exception(f"[IDLE] Error al worker {email_account}: {e}")

            if stop.is_set():
                return

            delay = _RECONNECT_BACKOFF_S[min(attempt, len(_RECONNECT_BACKOFF_S) - 1)]
            attempt += 1
            log.info(f"[IDLE] Reconnectant {email_account} en {delay}s (intent #{attempt})")
            if stop.wait(delay):
                return

    def _inbox_listener(self, email_account: str, total: int) -> Callable[[str], None]:
        """Track the selected mailbox across IDLE windows until the next SELECT."""
        def deliver(raw_line: str) -> None:
            nonlocal total
            match = re.match(r"^\* ([0-9]+) (EXISTS|EXPUNGE|FETCH)(?: |$)", raw_line, re.I)
            if not match:
                return
            number, response = match.groups()
            kind = response.upper()
            if kind == "EXISTS":
                previous, total = total, int(number)
                if total == previous:
                    return
                event_type = "new_message" if total > previous else "message_removed"
            elif kind == "EXPUNGE":
                # The number is a sequence position. Each EXPUNGE removes one.
                total = max(0, total - 1)
                event_type = "message_removed"
            else:
                event_type = "flags_changed"
            self._mail_changed(email_account, event_type, raw_line)

        return deliver

    def _mail_changed(self, email_account: str, event_type: str, raw_line: str) -> None:
        self._broadcast({"account": email_account, "type": event_type, "raw": raw_line})
        if event_type == "new_message":
            try:
                from backend.platform.notification_i18n import notification_text
                from backend.platform.notifications import notify

                notify(
                    notification_text("mail.new.title", account=email_account),
                    notification_text("mail.new.body"),
                    level="INFO",
                    category="mail",
                    deliver_os=True,
                    only_when_unfocused=True,
                    action_target={"view": "mail", "account": email_account},
                )
            except Exception as exc:  # noqa: BLE001 - notification failure never disrupts IDLE
                log.debug("[IDLE] Notification skipped for %s: %s", email_account, exc)

    def _read_idle_lines(
        self: Any,
        imap: Any,
        email_account: str,
        stop: threading.Event,
        started_at: float,
        deliver: Callable[[str], None],
    ) -> None:
        while not stop.is_set() and time.monotonic() - started_at <= _IDLE_REFRESH_S:
            try:
                line = imap.readline()
            except socket.timeout:
                continue
            except OSError as exc:
                log.debug(f"[IDLE] Socket OSError per {email_account}: {exc}")
                return
            if not line:
                return
            deliver(line.decode("utf-8", errors="replace").strip())

    def _idle_session(
        self, imap: Any, email_account: str, stop: threading.Event, deliver: Callable[[str], None],
    ) -> None:
        """An IDLE session: sends IDLE, reads events, exits every ~28 min or on stop."""
        tag = imap._new_tag().decode()  # noqa: SLF001 — internal protocol access
        try:
            imap.send(f"{tag} IDLE\r\n".encode())
        except OSError as e:
            log.warning(f"[IDLE] Could not send IDLE to {email_account}: {e}")
            return

        # Read initial line "+ idling"
        sock = imap.socket()
        prev_timeout = sock.gettimeout()
        try:
            sock.settimeout(10)
            try:
                line = imap.readline()
            except OSError as e:
                log.debug(f"[IDLE] Timed out waiting for '+ idling' for {email_account}: {e}")
                return

            if not line.startswith(b"+ "):
                log.warning(f"[IDLE] Unexpected IDLE response for {email_account}: {line!r}")
                return

            log.debug(f"[IDLE] {email_account}: idling…")
            start = time.monotonic()
            sock.settimeout(60)  # timeout for regular polling of the stop event
            self._read_idle_lines(imap, email_account, stop, start, deliver)
        finally:
            # DONE to exit IDLE
            try:
                sock.settimeout(10)
                imap.send(b"DONE\r\n")
                # Consume the final tag confirmation
                while True:
                    line = imap.readline()
                    if not line or line.startswith(tag.encode()):
                        break
            except OSError:
                pass
            try:
                sock.settimeout(prev_timeout)
            except Exception:
                pass


# Singleton
idle_manager = ImapIdleManager()
