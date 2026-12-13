"""Short-lived, server-owned chat receipts. Scope hashes include the current profile."""
from __future__ import annotations

from contextlib import closing, contextmanager
from dataclasses import dataclass
from hashlib import sha256
import json
import sqlite3
import time
from typing import Any, Iterator

from backend.services.turn_idempotency import _db

DAY = 86400


def digest(*values: Any) -> str:
    return sha256(json.dumps(values, sort_keys=True, default=str).encode()).hexdigest()


@dataclass(frozen=True)
class Scope:
    profile: str
    chat: str

    @classmethod
    def from_request(cls, scope: dict[str, str], agent: str, profile: str, session: str) -> Scope:
        owner = digest(scope["vault_scope"], scope["workspace_id"], scope["user_id"], agent, profile)
        return cls(owner, digest(owner, session))


@dataclass(frozen=True)
class Turn:
    scope: Scope
    trace: str
    request_hash: str
    operation: str
    target: str
    cancel: str = ''


def active() -> Turn | None:
    from backend.services.agent_reliability import current
    trace = current.get()
    return trace.turn if trace else None


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    with closing(_db()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM agent_steps WHERE expires<=?", (time.time(),))
        yield db


def get(db: sqlite3.Connection, owner: str, slot: str) -> dict[str, Any]:
    row = db.execute("SELECT payload FROM agent_steps WHERE owner=? AND slot=? AND expires>?",
                     (owner, slot, time.time())).fetchone()
    return dict(json.loads(row[0])) if row else {}


def put(db: sqlite3.Connection, owner: str, slot: str, value: dict[str, Any], ttl: int = DAY) -> None:
    db.execute("INSERT OR REPLACE INTO agent_steps VALUES (?,?,?,?)",
               (owner, slot, json.dumps(value), time.time() + ttl))


def load(owner: str, slot: str) -> dict[str, Any]:
    with closing(_db()) as db:
        return get(db, owner, slot)


def begin(state: Any, request: Any, vault: str, workspace: Any, agent: str, session: str, cancel: str) -> None:
    selected = state.llm_selection
    scope = Scope.from_request({"vault_scope": vault, "workspace_id": workspace.workspace_id, "user_id": workspace.user_id},
                               agent, request.profile_id or agent, session)
    op = str(selected.get("operation") or "") if selected.get("mode") in ("routine", "page_format") else ""
    refs = [(r.type, r.ref, r.scope) for r in request.context_refs]
    turn = Turn(scope, state.trace_id, digest(request.message.strip(), refs), op, selected.get("step_target", ""), cancel)
    with transaction() as db:
        from backend.domains.agent.recovery import checkpoint
        checkpoint(db, turn, request, workspace, agent, session, bool(selected.get("recovery_excluded")))
        put(db, scope.chat, "last", {"trace": turn.trace}, 1800)
    state.diagnostics.turn = turn


def finish(state: Any) -> None:
    turn = state.diagnostics.turn
    if not turn or state.quality_verification.get("status") != "passed" or not turn.operation:
        return
    with transaction() as db:
        last = get(db, turn.scope.chat, "last")
        if last.get("trace") == turn.trace:
            put(db, turn.scope.chat, "last", {"trace": turn.trace, "op": turn.operation,
                "mode": state.llm_selection.get("mode")}, 1800)


def reserve_creation(tool: str, *args: Any) -> str:
    """Atomic across workers, including the interval before the first write returns."""
    turn = active()
    if not turn:
        return ""
    slot = "create:" + digest(tool, turn.request_hash, args)
    with transaction() as db:
        if get(db, turn.scope.chat, slot):
            return "duplicate"
        from backend.domains.agent.recovery import progress
        progress(db, turn, "attempt")
        put(db, turn.scope.chat, slot, {"trace": turn.trace, "state": "pending",
                                        "kind": "row" if tool == "create_table_row" else "page"}, 600)
    return slot


def created(slot: str, page: str) -> None:
    turn = active()
    if not turn or not slot:
        return
    with transaction() as db:
        from backend.domains.agent.recovery import progress
        reservation = get(db, turn.scope.chat, slot)
        if reservation.get("trace") != turn.trace or reservation.get("state") != "pending":
            return
        progress(db, turn, reservation["kind"])
        put(db, turn.scope.chat, slot, {"trace": turn.trace, "state": "saved", "page": page}, 600)
        put(db, turn.scope.chat, "edit", {"kind": "creation", "trace": turn.trace})


def recall_creation() -> str:
    return "An identical creation was already attempted in this chat. No second copy was made. Check the original before retrying."
