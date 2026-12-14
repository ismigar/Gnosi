"""Persistent FIFO for one authenticated reader and vault. Never replay a paid run on boot."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from contextvars import Context, copy_context
from decimal import Decimal
from typing import Any, Callable, Iterator

from backend.services import ai_usage_ledger as ledger
from backend.services.agent_execution_scope import current_scope, revalidate_scope
from backend.services.llm_wiki_actions import LlmWikiActionError

Launch = Callable[[str], dict[str, object]]
_lock = threading.RLock()
_contexts: dict[str, Context] = {}
_boot = uuid.uuid4().hex
logger = logging.getLogger(__name__)


def scoped() -> bool:
    try:
        current_scope()
    except RuntimeError:
        return False
    return True


def key() -> str:
    scope = current_scope()
    return hashlib.sha256(json.dumps([scope.user_id, scope.workspace_id, scope.vault_path]).encode()).hexdigest()


def schema(db: sqlite3.Connection) -> None:
    db.execute("CREATE TABLE IF NOT EXISTS reading_queues (id TEXT PRIMARY KEY, data TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS reading_queue_calls (call_id TEXT PRIMARY KEY, queue_id TEXT NOT NULL)")
    db.execute("CREATE INDEX IF NOT EXISTS reading_queue_usage ON reading_queue_calls(queue_id)")


def usage(db: sqlite3.Connection, owner: str) -> Decimal:
    rows = db.execute("""SELECT COALESCE(r.reported_usd,r.reserved_usd)
        FROM reading_queue_calls q JOIN reading_reservations r USING(call_id)
        WHERE q.queue_id=?""", (owner,))
    return sum((Decimal(row[0]) for row in rows), Decimal(0))


def try_reserve(db: sqlite3.Connection, owner: str, call: str, amount: Decimal) -> bool:
    """Called under the same BEGIN IMMEDIATE as the book reservation."""
    from backend.services.reading_budget import ReadingBudgetError

    row = db.execute("SELECT data FROM reading_queues WHERE id=?", (owner,)).fetchone()
    if not row:
        raise ReadingBudgetError("reading_queue_missing")
    data = json.loads(row[0])
    limit = data["limit_usd"]
    if limit is not None and usage(db, owner) + amount > Decimal(str(limit)):
        data["paused"] = True
        db.execute("UPDATE reading_queues SET data=? WHERE id=?", (json.dumps(data), owner))
        return False
    db.execute("INSERT INTO reading_queue_calls VALUES (?,?)", (call, owner))
    return True


@contextmanager
def _edit(owner: str, *, readonly: bool = False) -> Iterator[dict[str, Any]]:
    from backend.services import reading_budget

    with ledger.connect() as db:
        reading_budget.schema(db)
        schema(db)
        if not readonly:
            db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT data FROM reading_queues WHERE id=?", (owner,)).fetchone()
        data: dict[str, Any] = json.loads(row[0]) if row else dict(items=[], paused=False, concurrency=1, limit_usd=None)
        if data.get("boot") != _boot:
            for item in data["items"]:
                if item["state"] == "running":
                    try:
                        os.kill(item["pid"], 0)
                    except ProcessLookupError:
                        item["state"] = "interrupted"
                    else:
                        if item["pid"] != os.getpid():
                            raise LlmWikiActionError(409, "Queue active in another backend")
                        item["state"] = "interrupted"
            if data["items"]:
                data["paused"] = True
            data["boot"] = _boot
        data["spent_usd"] = float(usage(db, owner))
        yield data
        encoded = json.dumps(data)
        if not readonly and (not row or row[0] != encoded):
            db.execute("INSERT OR REPLACE INTO reading_queues VALUES (?,?)", (owner, encoded))


def _find(data: dict[str, Any], resource: str, table: str) -> Any:
    return next((i for i in data["items"] if i["item_id"] == resource and i["source_table_id"] == table), None)


def _status(item: dict[str, Any]) -> dict[str, object]:
    failed = item["state"] == "error"
    return dict(job_id=item["token"], resource_id=item["item_id"], source_table_id=item["source_table_id"],
                phase="error" if failed else "queued", running=not failed, error=item.get("error"))


def pending(resource: str, table: str) -> dict[str, object] | None:
    with _lock, ledger.connect() as db:
        schema(db)
        row = db.execute("SELECT data FROM reading_queues WHERE id=?", (key(),)).fetchone()
        if not row:
            return None
        data = json.loads(row[0])
        item = next((i for i in data["items"] if resource in (i["token"], i["item_id"])
                     and (not table or table == i["source_table_id"])), None)
        return _status(item) if item and item["state"] in ("waiting", "paused", "error") else None


def submit(title: str, params: dict[str, Any], launch: Launch) -> dict[str, object]:
    owner = key()
    token = str(uuid.uuid4())
    resource, table = params["resource_id"], params["source_table_id"]
    item = dict(item_id=resource, source_table_id=table, title=title, params=params, token=token, state="waiting")
    with _lock:
        with _edit(owner) as data:
            previous = _find(data, resource, table)
            if previous:
                if previous["state"] not in ("error", "interrupted"):
                    raise LlmWikiActionError(409, "Resource already queued")
                data["items"].remove(previous)
            data["items"].append(item)
        _contexts[token] = copy_context()
        result = _dispatch(owner, token, launch)
        if result is not None:
            return result
        return dict(status="queued", item_id=resource, resource_id=resource, source_table_id=table,
                    job_id=token, job=_status(item))


def _launch(owner: str, item: dict[str, Any]) -> dict[str, object]:
    from backend.services.llm_wiki_actions import start_source_process

    if owner != key():
        raise PermissionError("reading_queue_scope_changed")
    revalidate_scope(current_scope())
    return start_source_process(**item["params"], _queue_token=item["token"])


def _dispatch(owner: str, requested: str = "", launch: Launch | None = None) -> dict[str, object] | None:
    result = None
    while True:
        with _edit(owner) as data:
            items = data["items"]
            if data["paused"] or sum(i["state"] == "running" for i in items) >= data["concurrency"]:
                return result
            item = next((i for i in items if i["state"] == "waiting"), None)
            if not item:
                return result
            if data["limit_usd"] is not None and data["spent_usd"] >= data["limit_usd"]:
                data["paused"] = True
                return result
            item.update(state="running", pid=os.getpid())
        token = item["token"]
        try:
            context = _contexts.pop(token, copy_context())
            response = launch(token) if token == requested and launch else context.run(_launch, owner, item)
            if requested == token:
                result = response
        except Exception as exc:
            logger.exception("Could not launch queued reading")
            with _edit(owner) as data:
                entry = next(i for i in data["items"] if i["token"] == token)
                if requested == token:
                    data["items"].remove(entry)
                else:
                    entry.update(state="error", error=exc.detail if isinstance(exc, LlmWikiActionError)
                                 else "reading_queue_start_failed")
            if requested == token:
                raise


def run_worker(token: str, run: Callable[[str], None]) -> None:
    try:
        run(key() if token else "")
    finally:
        if token:
            finished(token)


def finished(token: str) -> None:
    with _lock:
        owner = key()
        with _edit(owner) as data:
            data["items"] = [i for i in data["items"] if i["token"] != token]
        _dispatch(owner)


def manage(command: dict[str, Any] | None = None) -> dict[str, Any]:
    owner = key()
    with _lock:
        if command:
            with _edit(owner) as data:
                _change(data, command)
            _dispatch(owner)
        with _edit(owner, readonly=True) as data:
            return {**data, "items": [{k: i[k] for k in ("item_id", "source_table_id", "title", "state")}
                                      for i in data["items"]]}


def _change(data: dict[str, Any], command: dict[str, Any]) -> None:
    action = command["action"]
    resource = command.get("item_id", "")
    if action == "configure":
        if command.get("concurrency") is not None:
            data["concurrency"] = command["concurrency"]
        if "limit_usd" in command:
            limit = command["limit_usd"]
            if limit is not None and limit < data["spent_usd"]:
                raise LlmWikiActionError(409, "reading_budget_below_committed_cost")
            data["limit_usd"] = limit
        return
    if not resource and action in ("pause", "resume"):
        data["paused"] = action == "pause"
        return
    items = data["items"]
    item = _find(data, resource, command.get("source_table_id", ""))
    if not item or item["state"] == "running":
        raise LlmWikiActionError(409, "Resource is no longer waiting")
    if action == "remove":
        items.remove(item)
        _contexts.pop(item["token"], None)
        return
    if item["state"] not in ("paused", "waiting"):
        raise LlmWikiActionError(409, "Review resource before retrying")
    if action in ("up", "down"):
        movable = [i for i in items if i["state"] in ("waiting", "paused")]
        target = movable.index(item) + (-1 if action == "up" else 1)
        if 0 <= target < len(movable):
            a, b = items.index(item), items.index(movable[target])
            items[a], items[b] = items[b], items[a]
    else:
        item["state"] = "paused" if action == "pause" else "waiting"
