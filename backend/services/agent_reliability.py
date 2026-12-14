"""Per-turn diagnostics. No prompt, arguments, file names, or response text in storage."""
from __future__ import annotations

import errno
import hashlib
import json
from collections import Counter
from collections.abc import Callable, Iterable
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, TypeVar

from backend.platform.files.availability import MetadataUnavailable
from backend.services.agent_steps import Turn

T = TypeVar("T")
DIMENSIONS = ("provider", "model", "available", "used", "context", "size", "permissions", "configuration")
LEVELS = {"viewer": 0, "editor": 1, "admin": 2, "owner": 3}


@dataclass
class Diagnostics:
    flags: set[str] = field(default_factory=set)
    tools: set[str] = field(default_factory=set)
    fingerprints: dict[str, str] = field(default_factory=dict)
    stage: str = "setup"
    stopped: bool = False
    auto_attempted: bool = False
    loop: bool = False
    history: list[tuple[str, str]] = field(default_factory=list, repr=False)
    turn: Turn | None = None


current: ContextVar[Diagnostics | None] = ContextVar("agent_diagnostics", default=None)


def mark(flag: str) -> None:
    trace = current.get()
    if trace is not None:
        trace.flags.add(flag)


def transient_read(error: Exception) -> bool:
    import sqlite3
    if isinstance(error, MetadataUnavailable):
        return error.retryable and error.reason not in {"permission", "no_space"}
    if isinstance(getattr(error, "orig", None), sqlite3.OperationalError):
        error = getattr(error, "orig")
    if isinstance(error, sqlite3.OperationalError):
        return (getattr(error, "sqlite_errorcode", 0) & 255) in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)
    return isinstance(error, OSError) and not isinstance(error, PermissionError) and error.errno in (
        errno.EAGAIN, errno.EBUSY, errno.EINTR, errno.ETIMEDOUT, errno.ESTALE)


def _can_read(trace: Diagnostics) -> bool:
    from backend.domains.agent.policy import _turn_is_cancelled
    return bool(trace.turn and not trace.stopped and not _turn_is_cancelled({"cancel_token": trace.turn.cancel}))


def local_read(read: Callable[[], T]) -> T:
    """One delayed continuation per chat turn, limited to pure local reads."""
    import time
    trace = current.get()
    try:
        return read()
    except Exception as error:
        if not trace or trace.auto_attempted or not transient_read(error) or not _can_read(trace):
            raise
        trace.auto_attempted = True
        trace.flags.add("retry")
        time.sleep(0.15)
        if not _can_read(trace):
            raise
    value = read()
    trace.flags.add("recovered")
    return value


def read_once_more(read: Callable[[], T]) -> T:
    """First retry immediately, then allow the chat's bounded local recovery."""
    try:
        return read()
    except Exception as error:
        trace = current.get()
        if not transient_read(error) or (trace and trace.turn and not _can_read(trace)):
            raise
    mark("retry")
    result = local_read(read)
    mark("recovered")
    return result


class UnverifiedWrite(RuntimeError):
    """Stop the turn on an uncertain commit instead of proposing a second write."""


def stop_after_write() -> None:
    trace = current.get()
    if trace is not None:
        trace.stopped = True
        trace.flags.add("save")
    raise UnverifiedWrite("agent_save_unverified")


def _digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()[:20]


def model_attempt(model: Any, prompt: Any, snapshot: Any) -> None:
    trace = current.get()
    if trace is None:
        return
    if trace.stopped:
        raise UnverifiedWrite("agent_save_unverified")
    if trace.loop:
        from langgraph.errors import GraphRecursionError
        raise GraphRecursionError("agent_loop_exhausted")
    trace.stage = "model"
    profile = snapshot.profile if snapshot is not None else {}
    name = getattr(model, "model_name", "") or getattr(model, "model", "") or profile.get("model")
    if isinstance(name, str) and name:
        trace.fingerprints["model"] = _digest(name)
    if profile.get("provider"):
        trace.fingerprints["provider"] = _digest(profile["provider"])
    if isinstance(prompt, list):
        lengths = [len(c) for m in prompt if isinstance((c := getattr(m, "content", None)), str)]
        trace.fingerprints["size"] = _digest([len(prompt), sum(lengths) // 256])


def _access(trace: Diagnostics, selected: dict[str, Any], required: str, role: str) -> None:
    tools = [t for t in selected.get("tools") or [] if isinstance(t, dict)]
    if not required:
        return
    matches = [t for t in tools if t.get("name") == required]
    if not matches and selected.get("mode") != "team":
        trace.flags.add("unavailable")
    for tool in matches:
        if LEVELS.get(role, -1) < LEVELS.get(str(tool.get("minimum_role") or "viewer"), 4):
            trace.flags.add("permission")
        if (tool.get("health") or {}).get("status") in {"quarantined", "unavailable", "disconnected"}:
            trace.flags.add("unavailable")


def preflight(state: Any, request: Any, role: str, agent: str) -> Diagnostics:
    selected = state.llm_selection or {}
    refs = selected.get("context_refs") or []
    tools = [t for t in selected.get("tools") or [] if isinstance(t, dict)]
    trace = Diagnostics(stage="routing")
    trace.fingerprints = {
        "profile": _digest(request.profile_id or agent),
        "provider": _digest(selected.get("provider")),
        "model": _digest(selected.get("model")),
        "available": _digest(sorted(str(t.get("name")) for t in tools)),
        "permissions": _digest([role, sorted(selected.get("turn_grant_tool_names") or []),
                                sorted((str(t.get("name")), str(t.get("minimum_role"))) for t in tools)]),
        "configuration": _digest([selected.get("mode"), selected.get("catalog_revision"),
                                  sorted(selected.get("active_skill_ids") or []), selected.get("context_window_tokens")]),
        "context": _digest(sorted(str(r.get("type")) for r in refs if isinstance(r, dict))),
        "size": _digest([len(request.message) // 256, len(refs), len(request.attachments or [])]),
    }
    _access(trace, selected, str(state.turn_plan.get("required_tool") or ""), role)
    if selected.get("missing_scope") or (state.turn_plan.get("interpretation") or {}).get("clarification_required"):
        trace.flags.add("scope")
    if selected.get("reused_procedure"):
        trace.flags.add("reused")
    if any(isinstance(c, dict) and (c.get("connected") is False or c.get("status") in
           {"offline", "unavailable", "disconnected", "error"}) for c in selected.get("connector_health") or []):
        trace.flags.add("connector")
    return trace


def snapshot(state: Any) -> dict[str, Any]:
    trace = state.diagnostics
    stage = "tools" if state.active_tool_names else trace.stage
    if not state.stream_failed:
        stage = "verification" if state.quality_verification.get("status") in ("limited", "failed") else "done"
    if trace.stopped:
        stage = "verification"
    elif trace.flags.intersection({"permission", "scope", "unavailable"}) and not state.model_calls and not state.tool_calls_count:
        stage = "routing"
    return {**trace.fingerprints, "stage": stage, "used": _digest(sorted(trace.tools | state.used_tool_names)),
            "flags": sorted(trace.flags)}


def _outcome(row: Any, flags: set[str]) -> str:
    if row["signal"] == "error" or "save" in flags or row["verification_status"] == "failed":
        return "error"
    if row["verification_status"] == "limited" or row["error_code"]:
        return "limited"
    if row["verification_status"] in ("passed", "checked"):
        return "ok"
    return "unknown"


def _counts(outcomes: list[str]) -> dict[str, int]:
    return {"ok": outcomes.count("ok"), "total": len(outcomes) - outcomes.count("unknown"),
            "limited": outcomes.count("limited"), "unknown": outcomes.count("unknown"),
            "errors": outcomes.count("error")}


def _reason(row: Any, flags: set[str]) -> str:
    for marker in ("save", "scope", "permission", "unavailable", "tool"):
        if marker in flags:
            return marker
    code = str(row["error_code"] or "")
    if "timeout" in code:
        return "timeout"
    if "context" in code:
        return "scope"
    if "revoked" in code:
        return "permission"
    if "metadata" in code:
        return "file"
    if row["signal"] == "error":
        return "other"
    return "verification"


def _alerts(groups: dict[tuple[str, str], list[bool]]) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []
    for (dimension, label), values in groups.items():
        if len(values) < 20:
            continue
        recent, prior = sum(values[-10:]), sum(values[-20:-10])
        if recent >= 3 and recent - prior >= 2:
            alerts.append({"dimension": dimension, "label": label, "recent": recent, "prior": prior})
    return sorted(alerts, key=lambda a: a["prior"] - a["recent"])[:8]


def report(rows: Iterable[Any]) -> dict[str, Any]:
    """Compare only earlier observed successes for the same profile and operation."""
    previous: dict[tuple[str, ...], dict[str, Any]] = {}
    causes: Counter[str] = Counter()
    flags_count: Counter[str] = Counter()
    incidents: list[dict[str, Any]] = []
    outcomes: list[str] = []
    groups: dict[tuple[str, str], list[bool]] = {}
    for row in reversed(list(rows)):
        if row["signal"] not in {"turn", "error"}:
            continue
        data = json.loads(row["diagnostics_json"])
        flags = set(data.get("flags", []))
        flags_count.update(flags)
        outcome = _outcome(row, flags)
        outcomes.append(outcome)
        if outcome != "unknown":
            names = json.loads(row["tool_names_json"] or "[]") if "tool_names_json" in row.keys() else []
            dimensions = [("model", str(data.get("model") or "")[:10]), ("family", row["output_strategy"])]
            dimensions.extend(("tool", name) for name in set(names))
            for dimension, label in dimensions:
                if label:
                    groups.setdefault((dimension, label), []).append(outcome != "ok")
        key = (row["agent_hash"], data.get("profile"), row["output_strategy"], row["required_tool"], row["mode"])
        if outcome == "ok" and data.get("profile"):
            previous[key] = data
        if outcome not in ("limited", "error"):
            continue
        reason = _reason(row, flags)
        causes[reason] += 1
        prior = previous.get(key)
        changed = [k for k in DIMENSIONS if prior and k in data and k in prior and prior[k] != data[k]]
        incidents.append({"when": int(row["updated_at"]), "reason": reason, "phase": data.get("stage", "unknown"),
                          "operation": row["output_strategy"], "compared": bool(prior), "changed": changed,
                          "code": row["error_code"] or ""})
    return {"alerts": _alerts(groups), "current": _counts(outcomes[-50:]), "previous": _counts(outcomes[-100:-50]),
            "causes": dict(causes.most_common()), "recent": incidents[-8:][::-1],
            "recovered": flags_count["recovered"], "reused": flags_count["reused"],
            "disconnected": flags_count["connector"], "verified_writes": flags_count["write_verified"]}


def save_warning(lang: str) -> str:
    return {"ca": "No he pogut comprovar el canvi desat. Revisa la pàgina abans de repetir-lo.",
            "es": "No he podido verificar el cambio guardado. Revisa la página antes de repetirlo.",
            "fr": "Je n’ai pas pu vérifier la modification. Consultez la page avant de la répéter."}.get(
                lang, "I could not verify the saved change. Check the page before retrying.")


def preflight_reply(state: Any) -> str:
    """Only block known single-tool operations. Coordinators can have other routes."""
    if state.llm_selection.get("mode") not in {"routine", "page_format"}:
        return ""
    from backend.domains.agent.routes.chat_error_messages import failure_message
    flags = state.diagnostics.flags
    lang = state.turn_plan.get("language") or "en"
    if "scope" in flags:
        message = {"ca": "Adjunta una sola font del tipus demanat per continuar.",
                   "es": "Adjunta una sola fuente del tipo solicitado para continuar.",
                   "fr": "Joignez une seule source du type demandé pour continuer."}.get(
                       lang, "Attach exactly one source of the requested type to continue.")
    elif flags.intersection({"permission", "unavailable"}):
        message = failure_message(lang, "permission")
    else:
        return ""
    state.quality_verification = {"status": "limited", "limitations": sorted(flags & {"scope", "permission", "unavailable"})}
    return message


def setup_failure(request: Any, workspace: Any, agent: str, vault: str, trace: str, error: Exception) -> None:
    """Best-effort signal even when a failure prevents the graph from starting."""
    from backend.services.agent_quality_telemetry import record_quality_signal
    from backend.domains.agent.routine_checks import family
    try:
        record_quality_signal(
            {"user_id": workspace.user_id, "workspace_id": workspace.workspace_id, "vault_scope": vault},
            agent_id=agent, session_id=request.session_id, turn_id=request.turn_id or trace,
            signal="error", error_code="metadata_unavailable" if isinstance(error, MetadataUnavailable) else "setup_failed",
            output_strategy="routine_" + family(request.message, {}),
            diagnostics={"profile": _digest(request.profile_id or agent), "stage": "setup"})
    except Exception:
        return
