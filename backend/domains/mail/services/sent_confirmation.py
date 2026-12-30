"""Read back the exact Gmail submission without ever replaying the send."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from backend.domains.mail.services.submission import MailDeliveryUnknown, in_submission, transport_timeout


def _check(probe: Callable[[], bool]) -> None:
    for delay in (0.0, 0.5, 1.5, 3.0):
        if delay:
            time.sleep(transport_timeout(delay))
        transport_timeout()
        if probe():
            return
    raise MailDeliveryUnknown()


def confirm_gmail_api(service: Any, receipt: Any) -> None:
    if not in_submission():
        return
    try:
        message_id = receipt["id"]
        if not message_id:
            raise MailDeliveryUnknown()

        def found() -> bool:
            copy = service.users().messages().get(
                userId="me", id=message_id, format="minimal", fields="id,labelIds",
            ).execute()
            return bool(copy.get("id") == message_id and "SENT" in copy.get("labelIds", []))

        _check(found)
    except Exception as error:
        # Even a 4xx here is a failed lookup, not a rejected submission.
        raise MailDeliveryUnknown() from error


def _verify_sent_mailbox(imap: Any, message_id: str) -> bool:
    from backend.domains.mail.sync.imap_protocol import _imap_name, _parse_list_entry

    status, folders = imap.list()
    if status != "OK":
        return False

    # A user label such as Clients/Sent must never displace Gmail's localized
    # special-use folder. If Sent is hidden from IMAP we cannot confirm it.
    for raw in folders or []:
        parsed = _parse_list_entry(raw)
        if not parsed:
            continue
        flags, name, _ = parsed
        if "\\sent" not in flags or {"\\noselect", "\\nonexistent"}.intersection(flags):
            continue
        if imap.select(_imap_name(name), readonly=True)[0] != "OK":
            return False

        def found() -> bool:
            status, rows = imap.uid("SEARCH", None, "HEADER", "Message-ID", f'"{message_id}"')
            return bool(status == "OK" and rows and rows[0] and rows[0].strip().isdigit())

        _check(found)
        return True
    return False


def confirm_gmail_imap(account: str, message_id: str) -> None:
    from backend.services.imap_mail_sync_service import imap_sync_service

    confirmed = False
    try:
        transport_timeout()
        with imap_sync_service._connect(account) as imap:
            if imap is not None:
                try:
                    confirmed = _verify_sent_mailbox(imap, message_id)
                except Exception:
                    # Keep lookup errors out of the connection manager's login handler.
                    confirmed = False
    except Exception as error:
        if not confirmed:
            raise MailDeliveryUnknown() from error
    if not confirmed:
        raise MailDeliveryUnknown()
