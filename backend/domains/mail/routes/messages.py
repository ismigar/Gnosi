"""Canonical mail messages."""

from __future__ import annotations

import asyncio
import importlib
import logging
import time
from collections.abc import AsyncIterator
from collections.abc import Callable
from typing import Any, Optional, cast

import yaml
from fastapi import Depends, HTTPException, Query
from fastapi.responses import StreamingResponse

from backend.domains.mail.cache import (
    _COUNTS_CACHE,
    _MAIL_CACHE,
    _CountsReadGeneration,
    _invalidate_mail_cache,
    _listing_key,
    _mail_cache_scope,
)
from backend.domains.mail.repositories.vault import (
    _find_message_files,
    _load_vault_drafts,
    local_draft_count,
    get_mail_vault_path,
    get_unix_timestamp,
    parse_frontmatter,
)
from backend.domains.mail.routing import router
from backend.domains.mail import schemas as mail_schemas
from backend.domains.mail.services.accounts import _is_imap_account
from backend.services.google_mail_service import (
    get_thread_details,
)
from backend.services.vault_mail_sync_service import sync_service
from backend.services.workspace_service import require_role
from backend.utils.errors import safe_error_detail
from backend.utils.metadata_io import MetadataUnavailable, read_vault_text
from backend.utils.safe_io import safe_write_text

log = logging.getLogger(__name__)

_COUNTS_INFLIGHT: dict[
    tuple[asyncio.AbstractEventLoop, str, _CountsReadGeneration], asyncio.Task[Any]
] = {}
_COUNTS_READ_TIMEOUT_S = 30
_MESSAGE_READ_TIMEOUT_S = 25


async def _read_message_provider(function: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    try:
        return await asyncio.wait_for(
            asyncio.to_thread(function, *args, **kwargs), timeout=_MESSAGE_READ_TIMEOUT_S,
        )
    except MetadataUnavailable:
        raise
    except (OSError, RuntimeError) as error:
        raise HTTPException(
            status_code=503,
            detail="Mail content is temporarily unavailable. Try again shortly.",
            headers={"Retry-After": "3"},
        ) from error


async def _load_mail_counts(email: str) -> Any:
    from backend.services.integration_manager import integration_manager

    acc = await asyncio.to_thread(integration_manager.get_mail_account, email, resolve_secrets=False)
    if acc and integration_manager.is_microsoft_account(acc):
        from backend.services.microsoft_mail_service import microsoft_get_counts

        counts = await asyncio.to_thread(microsoft_get_counts, email)
    elif acc and integration_manager.is_imap_account(acc):
        provider = await asyncio.to_thread(
            importlib.import_module, "backend.services.hybrid_mail_service"
        )
        counts = await asyncio.to_thread(provider.imap_get_counts, email)
    else:
        raise RuntimeError("Mail account configuration is unavailable")
    drafts = counts.get("DRAFTS", {"total": 0, "unread": 0})
    local = await asyncio.to_thread(local_draft_count, email, include_mirrors=not drafts.get("total"))
    if local:
        counts = {**counts, "DRAFTS": {**drafts, "total": drafts["total"] + local}}
    return counts


async def _load_current_mail_counts(
    email: str, cache_key: str, generation: _CountsReadGeneration,
) -> Any:
    counts = await _load_mail_counts(email)
    if not _COUNTS_CACHE.set_if_current(cache_key, generation, counts):
        raise RuntimeError("Mail counts changed while this read was in progress")
    return counts


@router.get(
    "/counts",
    response_model=mail_schemas.MailCountsResponse,
    response_model_exclude_unset=True,
)
async def get_mail_counts(email: str = Query(...)) -> Any:
    """Returns unread and total counts per folder/category via IMAP or Microsoft Graph.

    XOAUTH2 migration: Google accounts go through the IMAP path (is_imap_account
    includes Google with refresh_token). Microsoft 365 still uses the Graph API.

    """
    cache_key = _mail_cache_scope(email)
    cached = _COUNTS_CACHE.get(cache_key)
    if cached is not None:
        return cached

    # Deduplicate work only while it is in progress, preserving the existing
    # cache lifetime. Cancellation of one tab must not cancel another reader.
    generation = _COUNTS_CACHE.read_generation(cache_key)
    key = (asyncio.get_running_loop(), cache_key, generation)
    task = _COUNTS_INFLIGHT.get(key)
    if task is None or task.done():
        task = asyncio.create_task(_load_current_mail_counts(email, cache_key, generation))
        _COUNTS_INFLIGHT[key] = task

        def completed(finished: asyncio.Task[Any]) -> None:
            if _COUNTS_INFLIGHT.get(key) is finished:
                _COUNTS_INFLIGHT.pop(key, None)
            if not finished.cancelled():
                finished.exception()  # Retrieve a failure even if every waiter left.

        task.add_done_callback(completed)
    try:
        return await asyncio.wait_for(asyncio.shield(task), timeout=_COUNTS_READ_TIMEOUT_S)
    except Exception as error:
        log.warning("Mail counts unavailable (%s)", type(error).__name__)
        raise HTTPException(
            status_code=503,
            detail="Mail folder counts are temporarily unavailable. Try again shortly.",
            headers={"Retry-After": "3"},
        ) from error


@router.get(
    "/messages",
    response_model=mail_schemas.MailMessagesResponse,
    response_model_exclude_unset=True,
)
async def get_messages(
    email: str = Query("ismigar@gmail.com"),
    folder: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    limit: int = Query(50),
    offset: int = Query(0),
    page_token: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    force: bool = Query(False),
) -> Any:
    """Hybrid: query IMAP (Google and manual accounts) or Microsoft Graph directly."""
    from backend.services.integration_manager import integration_manager

    cache_key = _listing_key(email, folder, category, page_token, offset, search, limit)
    if not force:
        cached = _MAIL_CACHE.get(cache_key)
        if cached is not None:
            return cached
    # A forced revalidation bypasses a valid snapshot but does not discard it.
    # Only a successful provider read replaces the cache or restarts its TTL.

    acc = await asyncio.to_thread(integration_manager.get_mail_account, email, resolve_secrets=False)
    # Hard cap on remote mail listings. IMAP servers in particular can hang
    # for minutes on flaky networks, leaving the HTTP request pending and
    # blocking the frontend tab. 30s aligns with the IMAP socket timeout in
    # imap_mail_sync_service and the axios default on the frontend.
    REMOTE_LIST_TIMEOUT_S = 30
    include_drafts = bool(folder and folder.upper() in ("DRAFTS", "DRAFT"))
    vault_drafts = await asyncio.to_thread(_load_vault_drafts, email) if include_drafts else []
    term = (search or "").strip().casefold()
    matching = [
        draft for draft in vault_drafts if not term or any(
            term in str(draft.get(key) or "").casefold()
            for key in ("subject", "sender", "recipient", "cc", "bcc", "body_text")
        )
    ]
    local = [draft for draft in matching if not draft.get("internet_message_id")]
    try:
        if acc and integration_manager.is_microsoft_account(acc):
            from backend.services.microsoft_mail_service import microsoft_list_messages

            result = await asyncio.wait_for(
                asyncio.to_thread(
                    microsoft_list_messages,
                    email,
                    folder=folder or "INBOX",
                    category=cast(str, category),
                    search=cast(str, search),
                    limit=limit,
                    page_token=cast(str, page_token),
                ),
                timeout=REMOTE_LIST_TIMEOUT_S,
            )
        else:
            provider = await asyncio.to_thread(
                importlib.import_module, "backend.services.hybrid_mail_service"
            )
            result = await asyncio.wait_for(
                asyncio.to_thread(
                    provider.imap_list_messages,
                    email,
                    folder=folder or "INBOX",
                    search=search,
                    limit=limit,
                    # The UI offsets include local rows prepended to page one.
                    offset=max(0, offset - len(local)),
                ),
                timeout=REMOTE_LIST_TIMEOUT_S,
            )
    except asyncio.TimeoutError:
        result = {"error": "Mail server timed out while listing messages. Try again shortly."}
    except Exception as read_error:
        log.warning("Mail message list unavailable (%s)", type(read_error).__name__)
        result = {"error": "Mail server temporarily unavailable. Try again shortly."}
    if include_drafts:
        # Keep local work accessible even when the remote folder cannot be
        # opened. Preserve any error so the UI can report partial results.
        if result.get("error") or not result.get("total", len(result.get("messages", []))):
            local = matching
        mirrors = {
            draft["internet_message_id"]: draft for draft in vault_drafts
            if draft.get("internet_message_id")
        }
        rows = []
        for message in result.get("messages", []):
            mirror = mirrors.get(message.get("internet_message_id"))
            if mirror and (not mirror.get("imap_uid") or mirror["imap_uid"] == message.get("imap_uid")):
                message = mirror
            rows.append(message)
        result = {
            **result,
            "messages": (local if not offset and not page_token else []) + rows,
            "total": result.get("total", len(rows)) + len(local),
        }

    error = result.get("error")
    data = {
        "messages": result.get("messages", []),
        "next_page_token": result.get("next_page_token"),
        "total": result.get("total", len(result.get("messages", []))),
    }
    if error:
        data["error"] = error
    else:
        # Only cache if there's no error
        _MAIL_CACHE.set(cache_key, data)
    return data


@router.get(
    "/messages/{message_id}",
    response_model=mail_schemas.MailMessageResponse,
    response_model_exclude_unset=True,
)
async def get_message(
    message_id: str,
    email: Optional[str] = Query(None),
    folder: Optional[str] = Query(None),
) -> Any:
    """Hybrid: gets the detail of a message via IMAP or Microsoft Graph.

    All messages carry the `imap_` prefix except Microsoft ones. For
    backward compatibility, bare decimal IDs for IMAP accounts are also UIDs.
    Saved RFC message identifiers use local storage without remote UID commands.

    """
    from backend.services.integration_manager import integration_manager

    if email:
        acc = await asyncio.to_thread(integration_manager.get_mail_account, email, resolve_secrets=False)
        if acc and integration_manager.is_microsoft_account(acc):
            from backend.services.microsoft_mail_service import microsoft_get_message

            result = await _read_message_provider(microsoft_get_message, email, message_id)
        elif acc and integration_manager.is_imap_account(acc):
            uid = message_id[5:] if message_id.startswith("imap_") else message_id
            if not uid.isascii() or not uid.isdigit():
                result = None  # Saved RFC identifiers are local IDs, never remote UIDs.
            else:
                provider = await asyncio.to_thread(
                    importlib.import_module, "backend.services.hybrid_mail_service"
                )
                result = await _read_message_provider(
                    provider.imap_get_message, email, uid, folder or "INBOX"
                )
        else:
            result = None

        if result:
            return result

    return await asyncio.to_thread(_get_saved_message, message_id, email)


def _get_saved_message(message_id: str, account_email: str | None = None) -> Any:
    # Fallback: search the vault (manually saved messages)
    mail_path = get_mail_vault_path()
    files = _find_message_files(mail_path, message_id)
    if not files:
        raise HTTPException(status_code=404, detail="Message not found")

    for file_path in files:
        content = read_vault_text(file_path, root=mail_path.parent)
        metadata, body = parse_frontmatter(content, file_path)
        if account_email and str(metadata.get("account", "")).casefold() != account_email.casefold():
            continue
        if metadata.get("id") and metadata["id"] != message_id:
            continue
        break
    else:
        raise HTTPException(status_code=404, detail="Message not found")
    html_path = file_path.with_suffix(".html")
    try:
        body_html = read_vault_text(html_path, root=mail_path.parent)
    except FileNotFoundError:
        body_html = None
    date_val = metadata.get("date")
    return {
        "id": metadata.get("id") or message_id,
        "thread_id": metadata.get("thread_id") or message_id,
        "internet_message_id": metadata.get("internet_message_id") or None,
        "subject": metadata.get("title") or "Untitled",
        "sender": metadata.get("sender") or "Unknown",
        "recipient": metadata.get("recipients") or "",
        "cc": metadata.get("cc") or "",
        "bcc": metadata.get("bcc") or "",
        "date": str(date_val) if date_val else "",
        "timestamp": get_unix_timestamp(date_val),
        "body_text": body or "",
        "body_html": body_html,
        "is_read": metadata.get("is_read", False),
        "is_starred": metadata.get("is_starred", False),
        "has_attachments": metadata.get("has_attachments", False),
        "archived": metadata.get("archived", False),
        "category": metadata.get("category", "Main"),
        "type": metadata.get("type", "Received"),
        "account": metadata.get("account", ""),
        "source": "vault",
    }


@router.get(
    "/threads/{thread_id}",
    response_model=mail_schemas.MailThreadResponse,
    response_model_exclude_unset=True,
)
async def get_thread(thread_id: str, email: str = Query(...)) -> Any:
    """Returns all messages in a thread.

    For IMAP-OAuth accounts (Gmail via XOAUTH2): uses `X-GM-THRID` searching
    in "All Mail" to group INBOX + SENT from the same thread.
    For Microsoft accounts: for now returns just the single message (not implemented).
    Google accounts without IMAP-OAuth (no refresh_token): falls back to the
    traditional Gmail API.

    """
    from backend.services.integration_manager import integration_manager

    acc = await asyncio.to_thread(integration_manager.get_mail_account, email, resolve_secrets=False)
    if not acc:
        return {"messages": []}

    # IMAP-XOAUTH2 path with X-GM-THRID
    if integration_manager.is_imap_oauth_account(acc):
        from backend.services.imap_mail_sync_service import imap_sync_service

        # If thread_id comes from imap_get_message it's the gm_thrid (numeric)
        # If it comes from an old view it may be a Message-ID, look it up first
        gm_thrid = thread_id
        if not thread_id.isdigit():
            # Not an X-GM-THRID, check whether it's a current UID
            uid_only = thread_id[5:] if thread_id.startswith("imap_") else thread_id
            provider = await asyncio.to_thread(
                importlib.import_module, "backend.services.hybrid_mail_service"
            )
            mail = await _read_message_provider(provider.imap_get_message, email, uid_only, "INBOX")
            if mail and mail.get("gm_thrid"):
                gm_thrid = mail["gm_thrid"]
            else:
                # Can't resolve the thread; return only the current message.
                return {"messages": [mail] if mail else []}

        messages = await _read_message_provider(
            imap_sync_service.fetch_thread_by_gm_thrid, email, gm_thrid
        )
        return {"messages": messages}

    # Fallback: Gmail API (only if some account still has no refresh_token)
    if acc and integration_manager.is_google_account(acc):
        provider = await asyncio.to_thread(
            importlib.import_module, "backend.services.hybrid_mail_service"
        )

        thread = await _read_message_provider(get_thread_details, email, thread_id)
        if not thread:
            return {"messages": []}
        messages = []
        for msg in thread.get("messages", []):
            try:
                messages.append(provider._parse_gmail_meta(msg, email))
            except Exception:
                pass
        messages.sort(key=lambda m: m.get("timestamp", 0))
        return {"messages": messages}

    return {"messages": []}


@router.get("/events", response_class=StreamingResponse, response_model=None)
async def mail_events(email: Optional[str] = Query(None)) -> StreamingResponse:
    """Server-Sent Events stream with IMAP IDLE push notifications.

    The client (frontend) can subscribe via `EventSource` and will receive:
      - `event: new_message` when EXISTS increments on the server
      - `event: message_removed` on EXPUNGE
      - `event: flags_changed` on FETCH (FLAGS ...)
      - `event: ping` every 25s to keep the connection alive

    If `email` is present, the stream filters to only that account.

    """
    from backend.services.imap_idle_service import idle_manager

    sub = idle_manager.subscribe(account_filter=email)

    async def event_generator() -> AsyncIterator[str]:
        last_ping = time.monotonic()
        try:
            yield "event: ready\ndata: {}\n\n"
            while sub.alive:
                evt = await sub.pop(5.0)
                if evt:
                    name = evt.get("type", "event")
                    import json as _json

                    payload = _json.dumps(
                        {
                            "account": evt.get("account"),
                            "type": name,
                            "raw": evt.get("raw"),
                        }
                    )
                    yield f"event: {name}\ndata: {payload}\n\n"

                # Heartbeat ping every ~25s so proxies don't cut the connection.
                now = time.monotonic()
                if now - last_ping > 25:
                    yield "event: ping\ndata: {}\n\n"
                    last_ping = now
        except asyncio.CancelledError:
            raise
        finally:
            idle_manager.unsubscribe(sub)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # nginx: deshabilita buffering
        },
    )


@router.post(
    "/sync",
    response_model=mail_schemas.MailSyncResponse,
    dependencies=[Depends(require_role("editor"))],
)
async def sync_mail_accounts(email: Optional[str] = Query(None), limit: int = 50) -> Any:
    """Triggers a manual synchronization for one or all mail accounts."""
    try:
        from backend.services.imap_mail_sync_service import imap_sync_service
        from backend.services.integration_manager import integration_manager

        all_accounts = integration_manager.get_all_mail_accounts()
        accounts_to_sync: list[str]

        if email:
            accounts_to_sync = [email]
        else:
            seen: set[str] = set()
            accounts_to_sync = []
            for account_entry in all_accounts:
                if not account_entry.get("enabled", True):
                    continue
                addr = account_entry.get("email") or account_entry.get("username")
                if isinstance(addr, str) and addr and addr not in seen:
                    seen.add(addr)
                    accounts_to_sync.append(addr)

        total_synced = 0
        failed_accounts = []
        for account_email in accounts_to_sync:
            log.info(f"Manual sync for {account_email}...")
            account = integration_manager.get_mail_account(account_email)
            if account and integration_manager.is_imap_account(account):
                # Offload the blocking imaplib socket I/O to a worker thread so it
                # doesn't freeze the event loop (and every other request) for the
                # duration of the sync.
                count = await asyncio.to_thread(
                    imap_sync_service.sync_account, account_email, limit=limit
                )
                if count is None:
                    log.warning(f"[Sync] IMAP connection failed for {account_email}")
                    failed_accounts.append(account_email)
                    count = 0
            else:
                count = await asyncio.to_thread(
                    sync_service.sync_emails, account_email, limit=limit
                )
            total_synced += count or 0

        if failed_accounts and not total_synced and len(failed_accounts) == len(accounts_to_sync):
            raise HTTPException(
                status_code=503,
                detail=(
                    f"Could not connect: {', '.join(failed_accounts)}. "
                    "Check the IMAP credentials in Settings."
                ),
            )

        return {
            "status": "partial" if failed_accounts else "success",
            "synced_count": total_synced,
            "accounts": accounts_to_sync,
            "failed": failed_accounts,
        }
    except Exception as e:
        log.error(f"Error en POST /api/mail/sync: {e}")
        raise HTTPException(
            status_code=500,
            detail=safe_error_detail(e, "POST /api/mail/sync"),
        )


@router.patch(
    "/messages/{message_id}",
    response_model=mail_schemas.MailStatusResponse,
    dependencies=[Depends(require_role("editor"))],
)
async def update_message(
    message_id: str,
    update: mail_schemas.MailMessageUpdateRequest,
) -> Any:
    """Updates metadata fields in Vault and propagates flag changes to IMAP server."""
    return await asyncio.to_thread(_update_saved_message, message_id, update)


def _update_saved_message(message_id: str, update: mail_schemas.MailMessageUpdateRequest) -> Any:
    mail_path = get_mail_vault_path()
    files = _find_message_files(mail_path, message_id)
    if not files:
        raise HTTPException(status_code=404, detail="Message not found")

    file_path = files[0]
    content = read_vault_text(file_path, root=mail_path.parent)
    metadata, body = parse_frontmatter(content, file_path)

    update_values = update.model_dump(exclude_unset=True)
    allowed_fields = {"is_read", "is_starred", "snoozed_until", "category"}
    for key, value in update_values.items():
        if key in allowed_fields:
            metadata[key] = value

    new_front = yaml.dump(metadata, default_flow_style=False, sort_keys=False, allow_unicode=True)
    safe_write_text(file_path, f"---\n{new_front}---\n\n{body}\n")

    _invalidate_mail_cache()

    # Propagate flag changes to IMAP server
    account_email = metadata.get("account", "")
    if account_email and _is_imap_account(account_email):
        from backend.services.imap_mail_sync_service import imap_sync_service

        if "is_read" in update_values:
            imap_sync_service.mark_read(
                account_email,
                message_id,
                bool(update_values["is_read"]),
            )
        if "is_starred" in update_values:
            imap_sync_service.star_message(
                account_email,
                message_id,
                bool(update_values["is_starred"]),
            )

    return {"status": "success"}
