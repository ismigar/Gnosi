"""Resolve new arrivals on the selected connection after leaving IDLE."""

from __future__ import annotations

import logging
import re
import unicodedata
from collections.abc import Callable
from email import policy
from email.parser import BytesHeaderParser
from typing import Any

from backend.domains.mail.sync.inbox_moves import was_moved
from backend.platform.notification_i18n import notification_text

log = logging.getLogger(__name__)
_FIELDS = "(UID BODY.PEEK[HEADER.FIELDS (FROM SUBJECT MESSAGE-ID)]<0.8192>)"


def _clean(value: object, limit: int) -> str:
    text = " ".join(str(value or "").split())
    return "".join(c for c in text if unicodedata.category(c) not in {"Cc", "Cf"})[:limit]


def _alert(account: str, generation: str, uid: str = "", data: bytes = b"") -> None:
    from backend.platform.notifications import notify

    sender = subject = message_id = ""
    try:
        headers = BytesHeaderParser(policy=policy.default).parsebytes(data[:8192])
        message_id = str(headers.get("Message-ID", "")).strip()
        subject = _clean(headers.get("Subject"), 240)
        sender = _clean(headers.get("From"), 150)
    except Exception:
        pass  # Use any available fields even if a header was malformed.
    if was_moved(account, generation, uid, message_id):
        return
    title = sender or notification_text("mail.new.title", account=account)
    body = subject or notification_text("mail.no_subject" if sender else "mail.new.body")
    if sender:
        body += f"\n{account}"
    target = {"view": "mail", "account": account}
    internet_id = message_id.strip("<>").strip()
    if uid and (generation or internet_id):
        target["imap_uid"] = uid
        if generation:
            target["uidvalidity"] = generation
        if internet_id:
            target["internet_message_id"] = internet_id
    try:
        notify(
            title,
            body,
            level="INFO",
            category="mail",
            deliver_os=True,
            only_when_unfocused=True,
            action_target=target,
        )
    except Exception:
        log.debug("Could not deliver a mail notification")


class InboxListener:
    """Track message positions through EXPUNGE until FETCH can safely run."""

    def __init__(self, account: str, total: int, changed: Callable[[str, str, str], None]) -> None:
        self.account = account
        self.total = total
        self.changed = changed
        self.pending = 0
        self.generation = ""
        self.fetching = False

    def __call__(self, line: str) -> None:
        match = re.match(r"^\* ([0-9]+) (EXISTS|EXPUNGE|FETCH)(?: |$)", line, re.I)
        if not match:
            return
        number, kind = int(match[1]), match[2].upper()
        if kind == "EXISTS":
            previous, self.total = self.total, number
            if previous == number:
                return
            if number > previous:
                # Pending arrivals form a contiguous suffix. Keep the entire
                # suffix in constant space and limit only the size of each FETCH.
                self.pending += number - previous
                event = "new_message"
            else:
                self.pending = 0  # positions unknown without EXPUNGE
                event = "message_removed"
        elif kind == "EXPUNGE":
            if self.total - self.pending < number <= self.total:
                self.pending -= 1
            self.total = max(0, self.total - 1)
            event = "message_removed"
        else:
            event = "flags_changed"
        self.changed(self.account, event, line)

    def connection_lost(self) -> None:
        # A fresh SELECT will absorb these arrivals into its baseline. Retain
        # a single generic alert when their identities cannot be recovered.
        if self.pending:
            self.pending = 0
            _alert(self.account, self.generation)

    def flush(self, imap: Any) -> None:
        first = self.total - self.pending + 1
        positions = range(first, first + min(self.pending, 20))
        self.pending -= len(positions)
        headers: dict[int, tuple[str, bytes]] = {}
        self.fetching = True
        try:
            status, rows = imap.fetch(",".join(map(str, positions)), _FIELDS)
            if status == "OK":
                for index, row in enumerate(rows):
                    if isinstance(row, bytes) and re.match(rb"^\d+ \(FLAGS\b", row, re.I):
                        n, flags = row.decode(errors="replace").split(" ", 1)
                        self(f"* {n} FETCH {flags}")
                    if not isinstance(row, tuple) or not isinstance(row[1], bytes):
                        continue
                    prefix = row[0]
                    if b"BODY[HEADER.FIELDS" not in prefix.upper():
                        continue
                    tail = rows[index + 1] if index + 1 < len(rows) else b""
                    uid = re.search(
                        rb"\bUID +(\d+)\b",
                        prefix
                        + (tail if isinstance(tail, bytes) and not tail[:1].isdigit() else b""),
                        re.I,
                    )
                    headers[int(prefix.split()[0])] = (uid[1].decode() if uid else "", row[1])
        except Exception:
            log.debug("IMAP notification headers unavailable")
        finally:
            self.fetching = False
        for position in positions:
            _alert(self.account, self.generation, *headers.get(position, ("", b"")))
