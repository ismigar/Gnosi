"""Read-only cost projections. Never grant, reserve or settle money here."""
from __future__ import annotations

import json
from typing import Any

from backend.domains.llm_wiki.reading_quality import REVIEW_QUALITY_VERSION


def coverage(state: dict[str, Any]) -> dict[str, int]:
    total = sum(len(plan.get("notes", [])) for plan in state.get("plans", {}).values())
    ranges = state.get("reviewed_ranges", {})
    accepted: set[int] = set()
    if state.get("review_quality_version") == REVIEW_QUALITY_VERSION and len(ranges) == len(state.get("reviewed_groups", {})):
        for start, size in ranges.items():
            first = int(start)
            if first >= 0 and 0 < size <= total - first:
                accepted.update(range(first, first + size))
    return {"review_total": total, "review_done": len(accepted)}


def baseline(estimate: dict[str, Any]) -> dict[str, Any]:
    if estimate.get("cost_usd") is None:
        return {}
    budget = estimate.get("budget") or {}
    return {"quoted_usd": estimate["cost_usd"], "before_usd": budget.get("spent_usd", 0),
            "calls": estimate.get("planned_calls", 0), "chunks": estimate.get("saved_chunks", 0),
            "audits": estimate.get("_audits", 0), "audit_passages": estimate.get("_audit_passages", 0),
            "synthesis": estimate.get("_synthesis", 0), "reviewed": estimate.get("_reviewed", 0), "phases": estimate.get("phase_calls", {}),
            "currency": estimate.get("display_currency")}


def model_usage(identifier: str) -> list[dict[str, Any]]:
    from backend.services import reading_budget as budget
    with budget.ledger.connect() as db:
        row = db.execute("SELECT book_key FROM reading_budget_books WHERE budget_id=?", (identifier,)).fetchone()
        members = {identifier}
        if row:
            members.update(budget._members(db, row[0]))
        rows = db.execute("""SELECT COALESCE(u.model_id,''), COUNT(*), SUM(CAST(r.reported_usd AS REAL))
            FROM reading_reservations r LEFT JOIN usage_calls u ON u.id=r.call_id
            WHERE r.budget_id IN (SELECT value FROM json_each(?)) AND r.reported_usd IS NOT NULL
            GROUP BY u.model_id ORDER BY 3 DESC""", (json.dumps(sorted(members)),))
        return [{"model": name, "calls": calls, "cost_usd": cost} for name, calls, cost in rows]


def _progress(job: dict[str, Any], plan: dict[str, Any]) -> float:
    phases = plan.get("phases") or {}
    if not phases or not plan.get("calls"):
        return min(0.99, max(0, job.get("progress") or 0) / 100)
    chunks = max(0, (job.get("chunks_done") or 0) - plan["chunks"])
    total = max(0, (job.get("chunks_total") or 0) - plan["chunks"])
    read = min(1.0, chunks / total) if total else 0.0
    verified = max(0, (job.get("review_done") or 0) - plan["reviewed"])
    drafts = max(1, (job.get("review_total") or 0) - plan["reviewed"])
    completed = read * (phases.get("overview", 0) + phases.get("interpretation", 0))
    if verified:
        completed += phases.get("joint_map", 0) + phases.get("review", 0) * min(1.0, verified / drafts)
    if job.get("review_total") and job.get("review_done") == job["review_total"]:
        audits = max(0, job.get("reading_audits", 0) - plan.get("audits", 0))
        # A grouped call can validate many passages. Compare passage receipts
        # to planned passages before weighting by calls, excluding synthesis.
        passages = plan.get("audit_passages", 0)
        if passages:
            audit_calls = max(0, phases.get("independent_review", 0) - plan.get("synthesis", 0))
            completed += audit_calls * min(1.0, audits / passages)
    # Keep the final synthesis outstanding until completion.
    return min(0.99, completed / plan["calls"])


def forecast(job: dict[str, Any], budget: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any]:
    spent = budget["spent_usd"]
    held = budget.get("reserved_usd", 0)
    if job.get("phase") == "done":
        return {"forecast_total_usd": spent, "forecast_remaining_usd": 0.0}
    if not plan:
        return {}
    current = max(0, spent - plan["before_usd"])
    ratio = _progress(job, plan)
    quote = plan["quoted_usd"]
    # Blend observed unit cost with the quote. An early expensive call must
    # not be extrapolated to the whole book on a tiny sample.
    weight = min(1.0, 4 * ratio)
    expected = quote * (1 - weight) + (current / ratio * weight if ratio else 0)
    remaining = max(held, expected * (1 - ratio))
    total = spent + remaining
    return {"forecast_total_usd": total, "forecast_remaining_usd": remaining,
            "forecast_warning": remaining > budget["remaining_usd"] + held + 0.005
            or total > plan["before_usd"] + quote * 1.15 + 0.005}


def enrich(job: dict[str, Any]) -> dict[str, Any]:
    from backend.services import llm_wiki_storage
    from backend.services.ai_usage_dashboard import currency_context

    budget = job.get("budget")
    if not budget or not budget.get("id") or "spent_usd" not in budget:
        return job
    if not job.get("running") and job.get("job_id") and "review_total" not in job:
        saved = llm_wiki_storage.load_checkpoint(job["job_id"], "semantic-state")
        if isinstance(saved, dict):
            job.update(coverage(saved))
    plan = job.pop("reading_plan", None) or {}
    job["reading_cost"] = {"models": model_usage(budget["id"]),
                           "currency": plan.get("currency") or currency_context(),
                           **forecast(job, budget, plan)}
    return job
