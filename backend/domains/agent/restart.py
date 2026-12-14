"""Short-lived recovery for a verified local reply interrupted before journal delivery."""
from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from backend.services import agent_stream_journal as journal
from backend.services.agent_cancellation import is_cancelled
from backend.services.agent_steps import Turn, active, digest, get, load, put, transaction

_BOOT = uuid4().hex


def register(db: Any, turn: Turn, workspace: Any, agent: str, session: str, turn_id: str) -> None:
    from backend.domains.agent.routes.shared import chat_stream_scope
    if not turn_id:
        return
    owner = journal.scope_digest(chat_stream_scope(workspace, agent, session))
    put(db, turn.scope.chat, "restart", {"trace": turn.trace, "owner": owner, "turn": turn_id,
        "role": workspace.role, "boot": _BOOT}, journal.RETENTION_SECONDS)


def save_verified(reply: dict[str, Any]) -> None:
    """Store no prompt, grants, tool arguments, page contents or confirmation cards."""
    turn = active()
    if not turn or is_cancelled(turn.cancel) or not reply.get("messages"):
        return
    answer = reply["messages"][-1]
    verification = answer.additional_kwargs.get("gnosi_verification") or {}
    if (answer.tool_calls or verification.get("status") != "passed" or not isinstance(answer.content, str)
            or not answer.content.strip() or len(answer.content) > 20000):
        return
    with transaction() as db:
        item = get(db, turn.scope.chat, "restart")
        if item.get("trace") != turn.trace or item.get("boot") != _BOOT:
            return
        payload = {**item, "content": answer.content, "verification": verification}
        encrypted = journal._fernet().encrypt(json.dumps(payload).encode()).decode()
        put(db, item["owner"], "reply:" + digest(turn.trace), {"sealed": encrypted}, journal.RETENTION_SECONDS)


def restored(events: list[str], stream: str, owner: str, role: str) -> list[str]:
    """Never re-run tools. A complete stream or any unresolved confirmation takes precedence."""
    if not events:
        return events
    from backend.domains.agent.stream_protocol import encode_event
    try:
        rows = [json.loads(e) for e in events]
        if rows[0].get("type") != "stream_open" or any(
                row.get("type") in {"message", "error", "done", "confirmation_required", "clarification"} for row in rows):
            return events
        sealed = load(owner, "reply:" + digest(stream)).get("sealed")
        if not sealed:
            return events
        saved = json.loads(journal._fernet().decrypt(sealed.encode(), ttl=journal.RETENTION_SECONDS))
        if (saved["boot"] == _BOOT or saved["owner"] != owner or saved["role"] != role or saved["trace"] != stream
                or any(row.get("stream_id") != stream or row.get("turn_id") != saved["turn"] for row in rows)):
            return events
        sequence = int(rows[-1]["sequence"])
        extra = [{"type": "message", "role": "ai", "content": saved["content"], "verification": saved["verification"],
                  "recovered": True, "assistant_profile": rows[0].get("assistant_profile")},
                 {"type": "done", "has_response": True, "message_count": 1}]
        return events + [encode_event(event, stream_id=stream, trace_id=stream, turn_id=saved["turn"], sequence=sequence+i)
                         for i, event in enumerate(extra, 1)]
    except Exception:
        return events
