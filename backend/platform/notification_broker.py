"""Thread-safe Server-Sent Events broker for live notification delivery."""

from __future__ import annotations

import asyncio
import threading
from typing import Any


class NotificationSubscriber:
    """One active SSE listener with a bounded async event queue."""

    def __init__(
        self,
        loop: asyncio.AbstractEventLoop,
        *,
        workspace_id: str | None = None,
        maxsize: int = 128,
    ) -> None:
        self._loop = loop
        self._queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=maxsize)
        self.workspace_id = workspace_id
        self.alive = True

    def push_threadsafe(self, event: dict[str, Any]) -> None:
        """Enqueue one event from any thread without blocking."""
        if not self.alive:
            return
        try:
            self._loop.call_soon_threadsafe(self._enqueue_nowait, event)
        except RuntimeError:
            self.alive = False

    def _enqueue_nowait(self, event: dict[str, Any]) -> None:
        if not self.alive:
            return
        if self._queue.full():
            try:
                self._queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        try:
            self._queue.put_nowait(event)
        except asyncio.QueueFull:
            pass

    async def pop(self, timeout: float = 5.0) -> dict[str, Any] | None:
        """Wait up to `timeout` seconds for the next queued event."""
        try:
            return await asyncio.wait_for(self._queue.get(), timeout=timeout)
        except asyncio.TimeoutError:
            return None


class NotificationBroker:
    """Fan out live notification and settings events to all SSE clients."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: set[NotificationSubscriber] = set()

    @property
    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._subscribers)

    def subscribe(
        self,
        loop: asyncio.AbstractEventLoop | None = None,
        *,
        workspace_id: str | None = None,
    ) -> NotificationSubscriber:
        active_loop = loop or asyncio.get_running_loop()
        subscriber = NotificationSubscriber(active_loop, workspace_id=workspace_id)
        with self._lock:
            self._subscribers.add(subscriber)
        return subscriber

    def unsubscribe(self, subscriber: NotificationSubscriber) -> None:
        subscriber.alive = False
        with self._lock:
            self._subscribers.discard(subscriber)

    def publish(self, event_type: str, payload: dict[str, Any]) -> int:
        """Publish an event to matching connected subscribers and return fan-out count."""
        message = {"type": event_type, "data": payload}
        event_workspace = payload.get("workspace_id") if event_type == "notification" else None
        with self._lock:
            subscribers = tuple(self._subscribers)
        delivered = 0
        for subscriber in subscribers:
            if not subscriber.alive:
                continue
            if (
                event_workspace is not None
                and subscriber.workspace_id is not None
                and subscriber.workspace_id != event_workspace
            ):
                continue
            subscriber.push_threadsafe(message)
            delivered += 1
        return delivered


notification_broker = NotificationBroker()
