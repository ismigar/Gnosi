"""Correlate Gnosi moves with INBOX pushes without muting unrelated deliveries."""

from __future__ import annotations

import hashlib
import re
import threading
from collections import Counter
from email.parser import BytesHeaderParser
from typing import Any

from backend.domains.mail.cache import _mail_cache_scope
from backend.utils.cache import SimpleCache

_condition = threading.Condition()
_pending: Counter[str] = Counter()
_receipts = SimpleCache(default_ttl=90, max_size=2048)


def _identity(message_id: str) -> str:
    return hashlib.sha256(message_id.strip().encode()).hexdigest()


def _source_id(imap: Any, uid: bytes) -> str:
    try:
        status, rows = imap.uid("fetch", uid, "(UID BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)]<0.2048>)")
        if status == "OK":
            for i, row in enumerate(rows):
                if not isinstance(row, tuple) or b"BODY[HEADER.FIELDS" not in row[0].upper():
                    continue
                tail = rows[i + 1] if i + 1 < len(rows) else b""
                metadata = row[0] + (
                    tail if isinstance(tail, bytes) and tail.startswith(b" ") else b""
                )
                if re.search(rb"\bUID +" + uid + rb"\b", metadata, re.I):
                    return str(BytesHeaderParser().parsebytes(row[1]).get("Message-ID", "")).strip()
    except Exception:
        pass  # A server without header support must still allow the move.
    return ""


def transfer(imap: Any, command: str, uid: bytes, destination: str, account: str) -> Any:
    if destination.upper() != "INBOX" or not account:
        return imap.uid(command, uid, destination)
    scope = _mail_cache_scope(account.casefold())
    message_id = _source_id(imap, uid)
    receipt = ""
    with _condition:
        _pending[scope] += 1
    try:
        result = imap.uid(command, uid, destination)
        if result[0] == "OK":
            if message_id:
                receipt = f"{scope}:id:{_identity(message_id)}"
            try:
                for value in imap.response("COPYUID")[1]:
                    if not isinstance(value, bytes):
                        continue
                    match = re.fullmatch(rb"(\d+) " + uid + rb" (\d+)", value)
                    if match:
                        receipt = f"{scope}:uid:{int(match[1])}:{int(match[2])}"
            except Exception:
                pass  # Never retry a successful transfer because metadata is missing.
        return result
    finally:
        with _condition:
            if receipt:
                _receipts.set(receipt, (_receipts.get(receipt) or 0) + 1)
            _pending[scope] -= 1
            if not _pending[scope]:
                del _pending[scope]
            _condition.notify_all()


def was_moved(account: str, generation: str, uid: str, message_id: str) -> bool:
    scope = _mail_cache_scope(account.casefold())
    keys = []
    if generation and uid:
        keys.append(f"{scope}:uid:{generation}:{uid}")
    if message_id:
        keys.append(f"{scope}:id:{_identity(message_id)}")
    if not keys:
        return False
    with _condition:
        # IDLE can beat the tagged MOVE response on the other connection.
        _condition.wait_for(lambda: not _pending[scope] or any(_receipts.get(k) for k in keys), 3)
        for key in keys:
            count = _receipts.get(key)
            if count:
                if count > 1:
                    _receipts.set(key, count - 1)
                else:
                    _receipts.pop(key)
                return True
    return False
