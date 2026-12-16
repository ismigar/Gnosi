"""Scoped, settled book usage. Keep only numeric observations in memory."""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
import json
import math
from pathlib import Path
import sqlite3
from typing import Any, Literal

Alert = Literal["evidence", "cost"]


@dataclass(frozen=True)
class Observation:
    phase: str
    size: int
    inputs: int
    outputs: int
    cost: float
    visual: bool = False
    followup: bool = False


def _parse(raw: str, inputs: int, outputs: int, amount: str) -> Observation | None:
    try:
        request = json.loads(raw)
        if request.get("operation") != "knowledge.process-source.phase":
            return None
        payload = json.loads(request["input"])
        phase = payload.get("phase")
        cost = float(amount)
        if not math.isfinite(cost) or cost < 0:
            return None
        if phase == "verify" and isinstance(payload.get("notes"), list) and payload["notes"]:
            return Observation(phase, len(payload["notes"]), inputs, outputs, cost,
                               bool(payload.get("visual_pages")), bool(payload.get("provisional_review")))
        if payload.get("facsimile") or payload.get("visual_pages"):
            return None
        if phase == "source-audit-batch" and isinstance(payload.get("passages"), dict) and payload["passages"]:
            kind = "audit" if "originals" in payload else "correction"
            return Observation(kind, len(payload["passages"]), inputs, outputs, cost)
        if phase == "source-audit" and payload.get("original") and "drafts" in payload:
            return Observation("single", 1, inputs, outputs, cost)
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
    return None


def observations(scope: Any, budget_id: str, provider: str, model: str, *, limit: int = 512) -> list[Observation]:
    from backend.config.data_dir import resolve_data_dir
    if not scope or not budget_id or not provider or not model:
        return []
    root = Path(resolve_data_dir(create=False))
    result = []
    try:
        with closing(sqlite3.connect((root / "llm_usage.sqlite").as_uri() + "?mode=ro", uri=True, timeout=.2)) as db:
            rows = db.execute("""SELECT u.run_id, u.input_tokens, u.output_tokens, r.reported_usd
                FROM reading_reservations r JOIN usage_calls u ON r.call_id=u.id
                WHERE r.budget_id=? AND u.user_id=? AND u.workspace_id=? AND u.provider=? AND u.model_id=?
                AND u.status='completed' AND r.reported_usd IS NOT NULL AND u.input_tokens>0 AND u.output_tokens>0
                ORDER BY u.created DESC, u.id DESC LIMIT ?""",
                (budget_id, scope.user_id, scope.workspace_id, provider, model, limit)).fetchall()
        with closing(sqlite3.connect((root / "agent_runs.sqlite").as_uri() + "?mode=ro", uri=True, timeout=.2)) as runs:
            for run_id, inputs, outputs, amount in rows:
                row = runs.execute("""SELECT request FROM agent_runs WHERE run_id=? AND user_id=?
                    AND workspace_id=? AND vault_path=?""", (run_id, scope.user_id, scope.workspace_id, str(scope.vault_path))).fetchone()
                if row and (item := _parse(row[0], inputs, outputs, amount)):
                    result.append(item)
    except sqlite3.Error:
        return []
    return result


def anomaly(rows: list[Observation]) -> Alert | None:
    """Newest first. Never compare a singleton with a batch or visual with plain."""
    if len(rows) < 5 or rows[0].phase != "verify":
        return None
    if sum(r.phase == "verify" and r.followup for r in rows[:5]) >= 3:
        return "evidence"
    latest = rows[0]
    similar = [r.cost / r.size for r in rows if r.phase == "verify" and r.visual == latest.visual
               and (r.size == 1) == (latest.size == 1) and r.followup == latest.followup]
    if len(similar) >= 15:
        recent, prior = sum(similar[:5]) / 5, sum(similar[5:15]) / 10
        if recent > 2 * prior and recent - prior >= .01:
            return "cost"
    return None


def live_alert(plan: dict[str, Any], budget_id: str) -> Alert | None:
    from backend.services.agent_execution_scope import current_scope
    try:
        scope = current_scope()
    except RuntimeError:
        return None
    return anomaly(observations(scope, budget_id, plan.get("review_provider", ""), plan.get("review_model", ""), limit=48))
