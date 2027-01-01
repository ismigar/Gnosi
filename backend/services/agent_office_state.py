"""Read-only Workspace projection and push event stream for the Agentic Office.

Aggregates live state from existing Gnosi stores (agent_runs, confirmations,
team proposals, workflow chains, watchdog alerts, and usage ledger) without
creating any duplicate source of truth.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import sqlite3
import threading
import time
from collections.abc import AsyncIterator
from datetime import date, timedelta
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.config.app_config import load_params
from backend.config.data_dir import resolve_data_dir
from backend.services import agent_execution_store as run_store
from backend.services.agent_execution_models import AgentRun, ExecutionScope
from backend.services.agent_office_org import (
    OfficeDepartment,
    OfficeDeskSlot,
    OfficeProcessRef,
    RoomId,
    department_for_agent,
    known_builtin_profile_map,
    load_office_org,
)

AgentOfficeStatus = Literal[
    "idle",
    "working",
    "waiting_user",
    "blocked",
    "done",
    "error",
    "suspended",
]

# Operations that carry personal data (ToolEffect.PERSONAL_DATA): other workspace
# members only see status and ownership, never prompt/detail strings.
PERSONAL_DATA_OPERATIONS = frozenset({
    "mail",
    "meeting",
    "calendar",
    "contacts",
    "inbox-triage",
    "meeting-preparation",
    "relationship-brief",
    "follow-up-manager",
})

RECENT_DONE_WINDOW_SECONDS = 600.0
RECENT_ERROR_WINDOW_SECONDS = 900.0


class OfficeAgentState(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agent_id: str
    name: str
    department_id: RoomId
    role: str = "worker"
    is_director: bool = False
    status: AgentOfficeStatus = "idle"
    provider: str = ""
    model: str = ""
    enabled: bool = True
    suspended: bool = False
    current_run_id: str = ""
    current_operation: str = ""
    summary: str = ""
    owner_user_id: str = ""
    private_to_owner: bool = False
    pending_confirmations: int = 0
    open_alerts: int = 0
    progress_pct: int | None = None
    updated_at: float | None = None
    slot: OfficeDeskSlot | None = None


class OfficeAttentionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    kind: Literal["confirmation", "watchdog_alert", "retention_proposal", "workflow_chain"]
    department_id: RoomId
    agent_id: str = ""
    run_id: str = ""
    title: str
    summary: str = ""
    action_id: str = ""
    session_id: str = ""
    created_at: float = 0.0
    can_act: bool = True


class OfficeDepartmentSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    department: OfficeDepartment
    agents: list[OfficeAgentState] = Field(default_factory=list)
    active_count: int = 0
    waiting_count: int = 0
    blocked_count: int = 0
    monthly_cost_usd: float = 0.0
    monthly_api_equivalent_usd: float = 0.0
    currency: dict[str, Any] = Field(default_factory=lambda: {"code": "EUR", "symbol": "€", "usd_rate": 1.0})
    monthly_calls: int = 0


class OfficeSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    protocol_version: int = 1
    workspace_id: str
    vault_path: str
    viewer_role: str
    generated_at: float
    revision: str
    departments: list[OfficeDepartmentSummary] = Field(default_factory=list)
    reports_to: dict[str, str] = Field(default_factory=dict)
    node_positions: dict[str, dict[str, float]] = Field(default_factory=dict)
    attention_items: list[OfficeAttentionItem] = Field(default_factory=list)
    active_chains: int = 0
    total_working: int = 0
    total_waiting: int = 0
    total_blocked: int = 0
    monthly_cost_usd: float = 0.0
    monthly_api_equivalent_usd: float = 0.0
    currency: dict[str, Any] = Field(default_factory=lambda: {"code": "EUR", "symbol": "€", "usd_rate": 1.0})


# In-process workspace change bus so local mutations wake SSE/NDJSON listeners immediately.
_BUS_LOCK = threading.Lock()
_WORKSPACE_LISTENERS: dict[str, set[tuple[asyncio.AbstractEventLoop, asyncio.Event]]] = {}


def notify_office_change(workspace_id: str) -> None:
    """Signal active office event streams for ``workspace_id`` to emit immediately."""
    if not workspace_id:
        return
    with _BUS_LOCK:
        targets = list(_WORKSPACE_LISTENERS.get(workspace_id, ()))
    for loop, event in targets:
        try:
            loop.call_soon_threadsafe(event.set)
        except RuntimeError:
            continue


def _register_listener(workspace_id: str, event: asyncio.Event) -> tuple[asyncio.AbstractEventLoop, asyncio.Event]:
    loop = asyncio.get_running_loop()
    token = (loop, event)
    with _BUS_LOCK:
        _WORKSPACE_LISTENERS.setdefault(workspace_id, set()).add(token)
    return token


def _unregister_listener(workspace_id: str, token: tuple[asyncio.AbstractEventLoop, asyncio.Event]) -> None:
    with _BUS_LOCK:
        bucket = _WORKSPACE_LISTENERS.get(workspace_id)
        if bucket:
            bucket.discard(token)
            if not bucket:
                _WORKSPACE_LISTENERS.pop(workspace_id, None)


def _is_personal_data_operation(operation: str) -> bool:
    normalized = (operation or "").strip().lower()
    if not normalized:
        return False
    return any(
        normalized == item or normalized.startswith(f"{item}.") or item in normalized
        for item in PERSONAL_DATA_OPERATIONS
    )


def _workspace_runs(scope: ExecutionScope, limit: int = 120) -> list[tuple[str, AgentRun]]:
    """Read recent runs across the workspace+vault without mutating any run rows."""
    path = resolve_data_dir(create=False) / "agent_runs.sqlite"
    if not path.exists():
        return []
    try:
        with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute(
                """SELECT user_id, payload FROM agent_runs
                   WHERE workspace_id=? AND vault_path=?
                   ORDER BY rowid DESC LIMIT ?""",
                (scope.workspace_id, scope.vault_path, max(1, min(300, limit))),
            ).fetchall()
    except sqlite3.Error:
        return []

    parsed: list[tuple[str, AgentRun]] = []
    for row in rows:
        try:
            run = AgentRun.model_validate_json(str(row["payload"]))
            parsed.append((str(row["user_id"]), run))
        except Exception:
            continue
    return parsed


def _workspace_confirmations(scope: ExecutionScope) -> list[dict[str, Any]]:
    try:
        from backend.agent.action_confirmations import list_workspace_confirmations

        return list_workspace_confirmations(
            {
                "vault_scope": scope.vault_path,
                "workspace_id": scope.workspace_id,
                "user_id": scope.user_id,
            }
        )
    except Exception:
        return []


def _workspace_watchdog_alerts(scope: ExecutionScope) -> list[dict[str, Any]]:
    path = resolve_data_dir(create=False) / "agent_watchdog.sqlite"
    if not path.exists():
        return []
    try:
        with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5) as db:
            db.row_factory = sqlite3.Row
            if scope.role in {"admin", "owner"}:
                rows = db.execute(
                    """SELECT * FROM watchdog_alerts
                       WHERE workspace_id=? AND vault_path=? AND status='open'
                       ORDER BY updated_at DESC LIMIT 50""",
                    (scope.workspace_id, scope.vault_path),
                ).fetchall()
            else:
                rows = db.execute(
                    """SELECT * FROM watchdog_alerts
                       WHERE workspace_id=? AND vault_path=? AND user_id=? AND status='open'
                       ORDER BY updated_at DESC LIMIT 50""",
                    (scope.workspace_id, scope.vault_path, scope.user_id),
                ).fetchall()
            return [dict(row) for row in rows]
    except sqlite3.Error:
        return []


def _workspace_active_chains(scope: ExecutionScope) -> list[dict[str, Any]]:
    path = resolve_data_dir(create=False) / "agent_workflow_chains.sqlite"
    if not path.exists():
        return []
    try:
        with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5) as db:
            db.row_factory = sqlite3.Row
            if scope.role in {"admin", "owner"}:
                rows = db.execute(
                    """SELECT * FROM workflow_chains
                       WHERE workspace_id=? AND vault_path=?
                         AND status IN ('pending','running','awaiting_confirmation')
                       ORDER BY updated_at DESC LIMIT 50""",
                    (scope.workspace_id, scope.vault_path),
                ).fetchall()
            else:
                rows = db.execute(
                    """SELECT * FROM workflow_chains
                       WHERE workspace_id=? AND vault_path=? AND user_id=?
                         AND status IN ('pending','running','awaiting_confirmation')
                       ORDER BY updated_at DESC LIMIT 50""",
                    (scope.workspace_id, scope.vault_path, scope.user_id),
                ).fetchall()
            return [dict(row) for row in rows]
    except sqlite3.Error:
        return []


def _workspace_retention_proposals(scope: ExecutionScope) -> list[dict[str, Any]]:
    try:
        from backend.services.agent_team_store import list_artifacts

        return [
            item
            for item in list_artifacts(scope, "proposal")
            if item.get("status") == "pending"
        ]
    except Exception:
        return []


def _department_monthly_usage(scope: ExecutionScope, ai_cfg: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Read current-month cost and API-equivalent cost grouped by department."""
    try:
        from backend.services.ai_usage_dashboard import department_monthly_rollup

        return department_monthly_rollup(scope, ai_cfg=ai_cfg)
    except Exception:
        return {}


def _derive_agent_status(
    *,
    enabled: bool,
    suspended: bool,
    pending_confirmations: int,
    open_alerts: int,
    latest_run: AgentRun | None,
    now: float,
) -> AgentOfficeStatus:
    if suspended or not enabled:
        return "suspended"
    if pending_confirmations > 0:
        return "waiting_user"
    if latest_run is not None:
        if latest_run.status in {"waiting", "awaiting_confirmation"}:
            return "waiting_user"
        if latest_run.status in {"running", "resuming", "queued"}:
            return "working"
    if open_alerts > 0:
        return "blocked"
    if latest_run is not None:
        age = max(0.0, now - latest_run.updated_at)
        if latest_run.status in {"failed", "interrupted"} and age <= RECENT_ERROR_WINDOW_SECONDS:
            return "error"
        if latest_run.status == "completed" and age <= RECENT_DONE_WINDOW_SECONDS:
            return "done"
    return "idle"


def build_office_snapshot(scope: ExecutionScope) -> OfficeSnapshot:
    """Build a complete read-only Workspace Agentic Office snapshot."""
    now = time.time()
    cfg = load_params(strict_env=False)
    ai_cfg = cfg.ai if isinstance(cfg.ai, dict) else {}
    org = load_office_org(ai_cfg)
    builtin_map = known_builtin_profile_map()

    profiles_by_id: dict[str, dict[str, Any]] = {}
    for entry in ai_cfg.get("agents", []) or []:
        if isinstance(entry, dict) and entry.get("id"):
            profiles_by_id[str(entry["id"])] = entry

    runs = _workspace_runs(scope)
    confirmations = _workspace_confirmations(scope)
    alerts = _workspace_watchdog_alerts(scope)
    chains = _workspace_active_chains(scope)
    proposals = _workspace_retention_proposals(scope)
    usage_by_dept = _department_monthly_usage(scope, ai_cfg)

    # Index latest run per agent_id (prefer active runs over completed ones).
    latest_run_by_agent: dict[str, tuple[str, AgentRun]] = {}
    active_statuses = {"running", "resuming", "queued", "waiting", "awaiting_confirmation"}
    for owner_id, run in runs:
        existing = latest_run_by_agent.get(run.agent_id)
        if existing is None:
            latest_run_by_agent[run.agent_id] = (owner_id, run)
        elif existing[1].status not in active_statuses and run.status in active_statuses:
            latest_run_by_agent[run.agent_id] = (owner_id, run)

    confirmations_by_agent: dict[str, list[dict[str, Any]]] = {}
    for conf in confirmations:
        aid = str(conf.get("agent_id") or "")
        confirmations_by_agent.setdefault(aid, []).append(conf)

    alerts_by_agent: dict[str, list[dict[str, Any]]] = {}
    for alert in alerts:
        aid = str(alert.get("agent_id") or "")
        alerts_by_agent.setdefault(aid, []).append(alert)

    attention_items: list[OfficeAttentionItem] = []
    for conf in confirmations:
        aid = str(conf.get("agent_id") or "")
        action_name = str(conf.get("action") or "action")
        dept_id = department_for_agent(aid, action_name, ai_cfg)
        preview = conf.get("preview") if isinstance(conf.get("preview"), dict) else {}
        attention_items.append(
            OfficeAttentionItem(
                id=f"conf:{conf.get('action_id', '')}",
                kind="confirmation",
                department_id=dept_id,
                agent_id=aid,
                title=str(preview.get("title") or action_name),
                summary=str(preview.get("summary") or ""),
                action_id=str(conf.get("action_id") or ""),
                session_id=str(conf.get("session_id") or ""),
                created_at=float(conf.get("created_at") or now),
                can_act=scope.role in {"editor", "admin", "owner"},
            )
        )

    for alert in alerts:
        aid = str(alert.get("agent_id") or "")
        op = str(alert.get("operation") or "")
        dept_id = department_for_agent(aid, op, ai_cfg)
        private = (
            str(alert.get("user_id") or "") != scope.user_id
            and _is_personal_data_operation(op)
        )
        attention_items.append(
            OfficeAttentionItem(
                id=f"alert:{alert.get('alert_id', '')}",
                kind="watchdog_alert",
                department_id=dept_id,
                agent_id=aid,
                run_id="" if private else str(alert.get("run_id") or ""),
                title=str(alert.get("kind") or "watchdog_alert"),
                summary="Private run alert" if private else str(alert.get("summary") or ""),
                created_at=float(alert.get("created_at") or now),
                can_act=(not private) and (scope.role in {"editor", "admin", "owner"}),
            )
        )

    for prop in proposals:
        attention_items.append(
            OfficeAttentionItem(
                id=f"proposal:{prop.get('id', '')}",
                kind="retention_proposal",
                department_id="direction",
                agent_id=str(prop.get("id") or ""),
                run_id=str(prop.get("run_id") or ""),
                title=str(prop.get("name") or "Specialist retention proposal"),
                summary=str(prop.get("rationale") or ""),
                created_at=now,
                can_act=scope.role in {"admin", "owner"},
            )
        )

    for chain in chains:
        if chain.get("status") == "awaiting_confirmation":
            attention_items.append(
                OfficeAttentionItem(
                    id=f"chain:{chain.get('chain_id', '')}",
                    kind="workflow_chain",
                    department_id="direction",
                    title=str(chain.get("name") or "Workflow chain"),
                    summary="Workflow awaiting confirmation",
                    created_at=float(chain.get("updated_at") or now),
                    can_act=scope.role in {"editor", "admin", "owner"},
                )
            )

    departments_summary: list[OfficeDepartmentSummary] = []
    total_working = 0
    total_waiting = 0
    total_blocked = 0
    total_cost_usd = 0.0
    total_api_equiv_usd = 0.0

    for dept in org.departments:
        ordered_ids = list(dict.fromkeys([dept.director_id, *dept.member_ids]))
        slots_by_agent = {slot.agent_id: slot for slot in dept.desk_slots if slot.agent_id}
        free_slots = [slot for slot in dept.desk_slots if not slot.agent_id]
        dept_agents: list[OfficeAgentState] = []

        for idx, agent_id in enumerate(ordered_ids):
            profile = profiles_by_id.get(agent_id)
            builtin_template = builtin_map.get(agent_id)
            is_configured = profile is not None
            enabled = bool(profile.get("enabled", True)) if is_configured else False
            suspended = bool(profile.get("plugin_suspended", False)) if is_configured else (builtin_template is not None)
            name = (
                str(profile.get("name") or agent_id)
                if is_configured
                else str((builtin_template or {}).get("name") or agent_id)
            )
            provider = str((profile or {}).get("provider") or "")
            model = str((profile or {}).get("model") or "")

            run_entry = latest_run_by_agent.get(agent_id)
            owner_id = run_entry[0] if run_entry else ""
            latest_run = run_entry[1] if run_entry else None
            if latest_run and latest_run.provider:
                provider = latest_run.provider
            if latest_run and latest_run.model:
                model = latest_run.model

            pending_count = len(confirmations_by_agent.get(agent_id, []))
            alert_count = len(alerts_by_agent.get(agent_id, []))
            status = _derive_agent_status(
                enabled=enabled,
                suspended=suspended,
                pending_confirmations=pending_count,
                open_alerts=alert_count,
                latest_run=latest_run,
                now=now,
            )

            # Enforce workspace privacy for other users' runs and PERSONAL_DATA ops.
            private_to_owner = False
            summary_text = ""
            current_op = latest_run.operation if latest_run else ""
            if latest_run is not None:
                is_other_user = owner_id != scope.user_id
                touches_personal = _is_personal_data_operation(latest_run.operation)
                if is_other_user and (touches_personal or scope.role not in {"admin", "owner"}):
                    private_to_owner = True
                    current_op = "private"
                    summary_text = "Working on a private task" if status in {"working", "waiting_user"} else ""
                else:
                    summary_text = (latest_run.error or latest_run.operation or "")[:160]

            slot = slots_by_agent.get(agent_id)
            if slot is None and free_slots:
                slot = free_slots.pop(0)
            if slot is None:
                # Generate deterministic non-overlapping overflow coordinates on the room floor.
                overflow_index = max(0, idx - len(dept.desk_slots))
                col = overflow_index % 3
                row = overflow_index // 3
                slot = OfficeDeskSlot(
                    slot_id=f"{dept.id}-extra-{overflow_index + 1}",
                    role="worker",
                    x=min(82.0, 24.0 + col * 26.0),
                    y=min(78.0, 44.0 + row * 16.0),
                    agent_id=agent_id,
                    label=name,
                )
            role = "director" if agent_id == dept.director_id else (slot.role if slot else "worker")

            dept_agents.append(
                OfficeAgentState(
                    agent_id=agent_id,
                    name=name,
                    department_id=dept.id,
                    role=role,
                    is_director=(agent_id == dept.director_id),
                    status=status,
                    provider=provider,
                    model=model,
                    enabled=enabled,
                    suspended=suspended,
                    current_run_id="" if private_to_owner else (latest_run.run_id if latest_run else ""),
                    current_operation=current_op,
                    summary=summary_text,
                    owner_user_id=owner_id,
                    private_to_owner=private_to_owner,
                    pending_confirmations=pending_count,
                    open_alerts=alert_count,
                    updated_at=latest_run.updated_at if latest_run else None,
                    slot=slot,
                )
            )

        active_count = sum(1 for a in dept_agents if a.status == "working")
        waiting_count = sum(1 for a in dept_agents if a.status == "waiting_user")
        blocked_count = sum(1 for a in dept_agents if a.status in {"blocked", "error"})
        total_working += active_count
        total_waiting += waiting_count
        total_blocked += blocked_count

        dept_usage = usage_by_dept.get(dept.id, {})
        dept_cost = float(dept_usage.get("cost_usd") or 0.0)
        dept_api_equiv = float(dept_usage.get("api_equivalent_cost_usd") or dept_cost)
        dept_calls = int(dept_usage.get("calls") or 0)
        total_cost_usd += dept_cost
        total_api_equiv_usd += dept_api_equiv

        departments_summary.append(
            OfficeDepartmentSummary(
                department=dept,
                agents=dept_agents,
                active_count=active_count,
                waiting_count=waiting_count,
                blocked_count=blocked_count,
                monthly_cost_usd=round(dept_cost, 6),
                monthly_api_equivalent_usd=round(dept_api_equiv, 6),
                monthly_calls=dept_calls,
            )
        )

    fingerprint_payload = json.dumps(
        {
            "departments": [
                [
                    (a.agent_id, a.status, a.current_run_id, a.pending_confirmations, a.open_alerts, a.provider, a.model)
                    for a in d.agents
                ]
                for d in departments_summary
            ],
            "attention": [(item.id, item.kind) for item in attention_items],
            "reports_to": sorted(org.reports_to.items()),
            "chains": len(chains),
            "cost": round(total_cost_usd, 4),
        },
        sort_keys=True,
    )
    revision = hashlib.sha256(fingerprint_payload.encode("utf-8")).hexdigest()[:16]

    try:
        from backend.services.ai_usage_dashboard import currency_context

        currency = currency_context()
    except Exception:
        currency = {"code": "EUR", "symbol": "€", "usd_rate": 1.0}

    return OfficeSnapshot(
        workspace_id=scope.workspace_id,
        vault_path=scope.vault_path,
        viewer_role=scope.role,
        generated_at=now,
        revision=revision,
        departments=departments_summary,
        reports_to=org.reports_to,
        node_positions={k: v.model_dump() for k, v in org.node_positions.items()},
        attention_items=attention_items,
        active_chains=len(chains),
        total_working=total_working,
        total_waiting=total_waiting,
        total_blocked=total_blocked,
        monthly_cost_usd=round(total_cost_usd, 6),
        monthly_api_equivalent_usd=round(total_api_equiv_usd, 6),
        currency=currency,
    )


async def office_event_stream(
    scope: ExecutionScope,
    *,
    heartbeat_seconds: float = 15.0,
    check_interval_seconds: float = 1.5,
    max_events: int | None = None,
) -> AsyncIterator[str]:
    """Yield NDJSON push events whenever Workspace office state changes."""
    event = asyncio.Event()
    token = _register_listener(scope.workspace_id, event)
    sequence = 0
    emitted = 0
    last_revision = ""
    last_emit = time.monotonic()

    try:
        snapshot = await asyncio.to_thread(build_office_snapshot, scope)
        last_revision = snapshot.revision
        sequence += 1
        emitted += 1
        yield json.dumps(
            {
                "type": "office_snapshot",
                "sequence": sequence,
                "timestamp": time.time(),
                "snapshot": snapshot.model_dump(mode="json"),
            },
            ensure_ascii=False,
        ) + "\n"
        if max_events is not None and emitted >= max_events:
            return

        while True:
            event.clear()
            try:
                await asyncio.wait_for(event.wait(), timeout=check_interval_seconds)
            except asyncio.TimeoutError:
                pass

            snapshot = await asyncio.to_thread(build_office_snapshot, scope)
            now_mono = time.monotonic()
            if snapshot.revision != last_revision:
                last_revision = snapshot.revision
                last_emit = now_mono
                sequence += 1
                emitted += 1
                yield json.dumps(
                    {
                        "type": "office_update",
                        "sequence": sequence,
                        "timestamp": time.time(),
                        "snapshot": snapshot.model_dump(mode="json"),
                    },
                    ensure_ascii=False,
                ) + "\n"
            elif (now_mono - last_emit) >= heartbeat_seconds:
                last_emit = now_mono
                sequence += 1
                emitted += 1
                yield json.dumps(
                    {
                        "type": "heartbeat",
                        "sequence": sequence,
                        "timestamp": time.time(),
                        "revision": last_revision,
                    },
                    ensure_ascii=False,
                ) + "\n"
            if max_events is not None and emitted >= max_events:
                return
    finally:
        _unregister_listener(scope.workspace_id, token)
