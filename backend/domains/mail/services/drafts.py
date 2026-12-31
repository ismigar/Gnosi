"""Storage and verified IMAP mirrors for drafts composed in Gnosi."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from fastapi import HTTPException

from backend.domains.mail import schemas as mail_schemas
from backend.domains.mail.cache import _invalidate_mail_cache
from backend.domains.mail.repositories.vault import (
    _validate_message_id,
    get_mail_vault_path,
    read_draft,
)
from backend.utils.safe_io import safe_write_text

log = logging.getLogger(__name__)


def _saved_draft(draft_id: str) -> tuple[Path, dict[str, Any]] | None:
    mail_path = get_mail_vault_path()
    for path in [mail_path / f"{draft_id}.md", *mail_path.glob(f"{draft_id}_*.md")]:
        if not path.is_file() or path.is_symlink():
            continue
        metadata, _ = read_draft(path, mail_path)
        if metadata.get("id") == draft_id and metadata.get("type") == "Draft":
            return path, metadata
    return None


def save_composer_draft(payload: mail_schemas.MailDraftSaveRequest) -> dict[str, Any]:
    from backend.services.integration_manager import integration_manager

    draft_id = _validate_message_id(payload.draft_id) if payload.draft_id else f"draft_{uuid.uuid4().hex[:12]}"
    previous = _saved_draft(draft_id) if payload.draft_id else None
    if payload.draft_id and not previous:
        raise HTTPException(status_code=409, detail="This draft no longer exists.")
    old = previous[1] if previous else {}
    sender = payload.account
    acc = integration_manager.get_mail_account(sender) if sender else None
    if sender and not acc:
        acc = integration_manager.get_account_by_alias(sender)
    account = (acc or {}).get("email") or (acc or {}).get("username") or sender
    if previous and str(old.get("account")).casefold() not in {account.casefold(), sender.casefold()}:
        raise HTTPException(status_code=409, detail="This draft belongs to another account.")

    # Never trust a UID supplied by the editor. Each revision has its own marker.
    message_id = f"gnosi-draft-{uuid.uuid4().hex}@gnosi.invalid"
    subject = payload.subject
    body = payload.body
    receipt = None
    pending = old.get("draft_pending_cleanup")
    old_marker = old.get("draft_message_id")
    old_uid = old.get("imap_uid")
    if acc and integration_manager.is_imap_account(acc):
        from backend.services.imap_mail_sync_service import imap_sync_service

        try:
            # Do not keep appending copies while the previous cleanup is blocked.
            if pending and _retire(account, pending):
                pending = None
            if not pending and bool(old_uid) == bool(old_marker):
                receipt = imap_sync_service.append_draft(
                    account, payload.to, subject, body, cc=payload.cc, bcc=payload.bcc,
                    sender=sender, message_id=message_id,
                    replace_uid=str(old_uid) if old_uid else None,
                    previous_message_id=old_marker,
                )
        except Exception:
            log.warning("Unable to synchronize draft, preserving local work")

    # Vault local (cache + fallback)
    mail_path = get_mail_vault_path()
    mail_path.mkdir(parents=True, exist_ok=True)
    # Keep one stable file. A case-only or Unicode-normalized subject
    # rename can resolve to the very same file on a Mac.
    target = previous[0] if previous else mail_path / f"{draft_id}.md"
    metadata: dict[str, Any] = {
        "title": subject or "(Esborrany)",
        "id": draft_id,
        "gmail_id": draft_id,
        "thread_id": draft_id,
        "type": "Draft",
        "sender": sender,
        "recipients": payload.to,
        "cc": payload.cc,
        "bcc": payload.bcc,
        "date": datetime.now(timezone.utc).isoformat(),
        "is_read": True,
        "is_starred": False,
        "has_attachments": False,
        "has_html": False,
        "category": "Main",
        "archived": False,
        "spam": False,
        "account": account,
        "database_table_id": "mail",
    }
    if receipt and receipt.previous_retained:
        pending = {"imap_uid": old_uid, "draft_message_id": old_marker}
    if pending:
        metadata["draft_pending_cleanup"] = pending
    if receipt:
        metadata["draft_message_id"] = message_id
        if receipt.uid:
            metadata["imap_uid"] = receipt.uid
    else:
        for field in ("imap_uid", "draft_message_id"):
            if old.get(field):
                metadata[field] = old[field]
    yaml_front = yaml.dump(metadata, default_flow_style=False, sort_keys=False, allow_unicode=True)
    safe_write_text(target, f"---\n{yaml_front}---\n\n{body}\n")
    _invalidate_mail_cache(account)
    return {
        "status": "success",
        "draft_id": draft_id,
        # A null UID reports that only the local state can be confirmed.
        "imap_uid": receipt.uid if receipt and not pending else None,
    }


def _retire(account: str, metadata: dict[str, Any]) -> bool:
    from backend.services.imap_mail_sync_service import imap_sync_service

    return bool(imap_sync_service.remove_draft_copy(
        account, str(metadata.get("imap_uid") or ""), metadata["draft_message_id"],
    ))


def delete_saved_draft(draft_id: str) -> dict[str, str]:
    saved = _saved_draft(draft_id)
    if not saved:
        return {"status": "not_found"}
    path, metadata = saved
    try:
        for copy in (metadata.get("draft_pending_cleanup"), metadata):
            if not copy or not copy.get("draft_message_id"):
                continue
            if not _retire(metadata["account"], copy):
                raise HTTPException(status_code=503, detail="Unable to remove the server draft.")
            if _saved_draft(draft_id) != saved:
                raise HTTPException(status_code=409, detail="The draft changed while it was being removed.")
        path.unlink(missing_ok=True)
    finally:
        # One verified revision can already be gone when the next fails.
        _invalidate_mail_cache(metadata.get("account"))
    return {"status": "deleted"}
