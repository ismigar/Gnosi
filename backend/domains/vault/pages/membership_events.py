"""Small, vault-scoped notifications for record moves into and out of Trash."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator, Iterator
from contextlib import contextmanager
from typing import Literal

from backend.services.context_vars import get_active_vault_path

MembershipAction = Literal["deleted", "restored"]
# HTTP handlers and the SSE generator run on the server event loop.
_subscribers: dict[str, set[asyncio.Queue[str]]] = {}
_RESET_FRAME = 'event: page-membership\ndata: {"action":"reset"}\n\n'


def publish_page_membership(action: MembershipAction, page_id: str) -> None:
    vault = get_active_vault_path()
    if vault is None:
        return
    frame = f"event: page-membership\ndata: {json.dumps({'action': action, 'pageId': page_id})}\n\n"
    for queue in tuple(_subscribers.get(str(vault), ())):
        if queue.full():
            while not queue.empty():
                queue.get_nowait()
            # A slow client must reconcile once; don't leave it with silently
            # lost events and don't queue an unbounded sequence of identifiers.
            queue.put_nowait(_RESET_FRAME)
        else:
            queue.put_nowait(frame)


@contextmanager
def subscribe_page_membership(vault_key: str) -> Iterator[asyncio.Queue[str]]:
    queue: asyncio.Queue[str] = asyncio.Queue(maxsize=128)
    if vault_key:
        _subscribers.setdefault(vault_key, set()).add(queue)
    try:
        yield queue
    finally:
        if vault_key:
            subscribers = _subscribers[vault_key]
            subscribers.discard(queue)
            if not subscribers:
                del _subscribers[vault_key]


async def merge_membership_stream(
    vault_key: str, synced_queue: asyncio.Queue[str],
) -> AsyncGenerator[str, None]:
    with subscribe_page_membership(vault_key) as membership:
        synced_pending = asyncio.create_task(synced_queue.get())
        membership_pending = asyncio.create_task(membership.get())
        try:
            yield "event: ready\ndata: {}\n\n"
            while True:
                ready, _ = await asyncio.wait(
                    (synced_pending, membership_pending), timeout=25,
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if not ready:
                    yield "event: ping\ndata: {}\n\n"
                if synced_pending in ready:
                    sync_id = synced_pending.result()
                    synced_pending = asyncio.create_task(synced_queue.get())
                    yield f"data: {json.dumps({'syncId': sync_id})}\n\n"
                if membership_pending in ready:
                    frame = membership_pending.result()
                    membership_pending = asyncio.create_task(membership.get())
                    yield frame
        finally:
            synced_pending.cancel()
            membership_pending.cancel()
            await asyncio.gather(synced_pending, membership_pending, return_exceptions=True)
