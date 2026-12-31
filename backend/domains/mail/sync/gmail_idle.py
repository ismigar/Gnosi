"""Reconcile Gmail flags on the existing IMAP connection between IDLE windows."""

from __future__ import annotations

import imaplib
import re
import threading
from collections.abc import Callable
from typing import Any

from backend.domains.mail.cache import _COUNTS_CACHE, _mail_cache_scope
from backend.domains.mail.sync.idle_push import watch_inbox
from backend.domains.mail.sync.inbox_notifications import InboxListener
from backend.domains.mail.sync.imap_protocol import _find_all_mail_folder, _imap_name


def _unseen(imap: Any, name: str) -> int | None:
    try:
        status, data = imap.status(_imap_name(name, always_quote=True), "(UNSEEN)")
    except imaplib.IMAP4.abort:
        raise
    except imaplib.IMAP4.error:
        # A mailbox can stop being selectable while IDLE is still healthy.
        return None
    if status != "OK" or not data or not isinstance(data[0], bytes):
        return None
    match = re.search(rb"\bUNSEEN (\d+)", data[0], re.IGNORECASE)
    return int(match[1]) if match else None


def _reconcile(
    imap: Any, email: str, folders: dict[str, str], previous: dict[str, int],
) -> bool:
    observed = {}
    for key, name in folders.items():
        value = _unseen(imap, name)
        if value is not None:
            observed[key] = value

    # A completed count catches changes missed on reconnect. Compare to the
    # last probe independently: a badge refresh can precede the list update.
    cached = _COUNTS_CACHE.get(_mail_cache_scope(email)) or {}
    changed = False
    for key, value in observed.items():
        expected = cached.get(key, {}).get("unread")
        if value != previous.get(key, value) or (expected is not None and value != expected):
            changed = True
    previous.update(observed)
    return changed


def watch_gmail(
    imap: Any,
    email: str,
    stop: threading.Event,
    *,
    previous: dict[str, int],
    subscribed: Callable[[], bool],
    deliver: InboxListener,
    changed: Callable[[], None],
    interval: float,
    lifetime: float,
) -> None:
    """Gmail can omit an IDLE FETCH for changes made in another client."""
    folders = {"INBOX": "INBOX"}

    def probe() -> None:
        if len(folders) == 1 and (all_mail := _find_all_mail_folder(imap)):
            folders["all"] = all_mail
        if _reconcile(imap, email, folders, previous) and not stop.is_set():
            changed()

    watch_inbox(imap, stop, deliver, lifetime, interval=interval, subscribed=subscribed, probe=probe)
