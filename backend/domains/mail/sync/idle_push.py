"""Read INBOX pushes in wire order and fetch previews between IDLE windows."""

from __future__ import annotations

import select
import ssl
import threading
import time
from collections.abc import Callable
from typing import Any

from backend.domains.mail.sync.inbox_notifications import InboxListener


def _buffered(imap: Any) -> bool:
    """Check imaplib's buffered reader (also over TLS) before waiting on its fd."""
    sock = imap.socket()
    timeout = sock.gettimeout()
    try:
        # A timed-out read can permanently poison a socket.makefile reader.
        sock.setblocking(False)
        return bool(imap.file.peek(1))
    except (BlockingIOError, ssl.SSLWantReadError):
        return False
    finally:
        sock.settimeout(timeout)


def _idle_window(
    imap: Any,
    stop: threading.Event,
    next_check: float,
    deadline: float,
    subscribed: Callable[[], bool],
    interval: float,
    listener: InboxListener,
) -> None:
    """Forward pushes immediately, including those buffered beside + or DONE."""
    tag = imap._new_tag()
    imap.send(tag + b" IDLE\r\n")
    while imap._get_response() is not None:
        if imap.tagged_commands.get(tag) is not None:
            raise OSError("IMAP server rejected IDLE")
    while not stop.is_set() and not listener.pending and time.monotonic() < deadline:
        timeout = max(0.0, min(deadline, next_check) - time.monotonic())
        if _buffered(imap) or select.select([imap.socket()], [], [], timeout)[0]:
            imap._get_response()
            if imap.tagged_commands.get(tag) is not None:
                raise OSError("IMAP server ended IDLE")
        if time.monotonic() >= next_check:
            if subscribed():
                break
            next_check = time.monotonic() + interval
    imap.send(b"DONE\r\n")
    if imap._command_complete("IDLE", tag)[0] != "OK":
        raise OSError("IMAP server did not finish IDLE")


def _push_lines(imap: Any, deliver: InboxListener) -> None:
    for name in ("EXPUNGE", "EXISTS", "FETCH"):
        if name == "FETCH" and deliver.fetching:
            continue  # imap.fetch owns its literals and any interleaved flags.
        for data in imap.response(name)[1]:
            if isinstance(data, bytes):
                number, _, detail = data.decode("utf-8", errors="replace").partition(" ")
                deliver(f"* {number} {name} {detail}".rstrip())


def watch_inbox(
    imap: Any,
    stop: threading.Event,
    listener: InboxListener,
    lifetime: float,
    *,
    interval: float = 10.0,
    subscribed: Callable[[], bool] = lambda: False,
    probe: Callable[[], None] | None = None,
) -> None:
    """Never issue FETCH during IDLE or within another command's response."""
    imap.response("EXISTS")
    generation = imap.response("UIDVALIDITY")[1][0]
    if isinstance(generation, bytes) and generation.isdigit():
        listener.generation = generation.decode("ascii")

    # imaplib groups responses by type. Drain them individually so a repeated
    # EXISTS before an EXPUNGE is never mistaken for a subsequent arrival.
    get_response = imap._get_response

    def read_response(*args: Any, **kwargs: Any) -> Any:
        response = get_response(*args, **kwargs)
        if not stop.is_set():
            _push_lines(imap, listener)
        return response

    imap._get_response = read_response
    try:
        deadline = time.monotonic() + lifetime
        next_check = time.monotonic()
        while not stop.is_set():
            if listener.pending:
                listener.flush(imap)
                continue
            if time.monotonic() >= deadline:
                break
            if time.monotonic() >= next_check:
                if probe and subscribed():
                    probe()
                next_check = time.monotonic() + interval
            if not listener.pending and not stop.is_set():
                _idle_window(imap, stop, next_check, deadline, subscribed, interval, listener)
    finally:
        imap._get_response = get_response
        if not stop.is_set():
            listener.connection_lost()
