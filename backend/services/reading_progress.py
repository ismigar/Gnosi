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
    result = {"review_total": total, "review_done": len(accepted)}
    # The consolidation simulation has already routed the actual drafts.
    # Expose only aggregate window counts, never notes or evidence.
    after = state.get("consolidation_economics", {}).get("after")
    if state.get("pre_review_consolidated") and after and not accepted:
        result["initial_reader_windows"] = after["reader"]
        if "specialist" in after:
            result["initial_specialist_windows"] = after["specialist"]
    return result


def route_forecast(engine: Any) -> None:
    from collections import Counter
    from backend.services.consolidation_cost import _windows
    if not engine.reader.job_id or engine.state.get("reviewed_groups") or not hasattr(engine.deps.reviewer, "identity"):
        return
    try:
        counts = _windows(engine, engine.state["plans"], Counter())
    except (ValueError, KeyError, TypeError, AttributeError, RuntimeError):
        return  # Keep the preflight forecast when routing needs fresh evidence.
    engine.deps.update_job(engine.reader.job_id, initial_reader_windows=counts["reader"],
                           initial_specialist_windows=counts["specialist"])


def baseline(estimate: dict[str, Any]) -> dict[str, Any]:
    if estimate.get("cost_usd") is None:
        return {}
    budget = estimate.get("budget") or {}
    return {"draft_source": estimate.get("_draft_source"), "review_provider": estimate.get("review_provider"), "review_model": estimate.get("review_model"),
            "window_rates": estimate.get("_window_rates"),
            "reader_frame_usd": estimate.get("_reader_frame_usd"),
            "joint_usd": estimate.get("_joint_cost") or 0, "joint_calls": estimate.get("_joint_calls", 0),
            "audit_usd": estimate.get("_audit_cost") or 0, "quoted_usd": estimate["cost_usd"], "before_usd": budget.get("spent_usd", 0),
            "calls": estimate.get("planned_calls", 0), "chunks": estimate.get("saved_chunks", 0),
            "audits": estimate.get("_audits", 0), "audit_passages": estimate.get("_audit_passages", 0),
            "synthesis": estimate.get("_synthesis", 0), "reviewed": estimate.get("_reviewed", 0), "phases": estimate.get("phase_calls", {}),
            "currency": estimate.get("display_currency")}


def model_usage(identifier: str) -> list[dict[str, Any]]:
    from backend.services import ai_usage_ledger as ledger
    from backend.services import reading_budget as budget
    with ledger.connect() as db:
        row = db.execute("SELECT book_key FROM reading_budget_books WHERE budget_id=?", (identifier,)).fetchone()
        members = {identifier}
        if row:
            members.update(budget._members(db, row[0]))
        rows = db.execute("""SELECT COALESCE(u.model_id,''), COUNT(*), SUM(CAST(r.reported_usd AS REAL))
            FROM reading_reservations r LEFT JOIN usage_calls u ON u.id=r.call_id
            WHERE r.budget_id IN (SELECT value FROM json_each(?)) AND r.reported_usd IS NOT NULL
            GROUP BY u.model_id ORDER BY 3 DESC""", (json.dumps(sorted(members)),))
        return [{"model": name, "calls": calls, "cost_usd": cost} for name, calls, cost in rows]


def _concept_editor_fraction(job: dict[str, Any]) -> float:
    """Progress through Phase 2 + Phase 3 (48% -> 90%) for the concept reading engine."""
    progress = float(job.get("progress") or 0)
    if progress <= 48.0:
        return 0.0
    return min(1.0, max(0.0, (progress - 48.0) / 42.0))


def _progress(job: dict[str, Any], plan: dict[str, Any]) -> float:
    phases = plan.get("phases") or {}
    if not phases or not plan.get("calls"):
        return min(0.99, max(0, job.get("progress") or 0) / 100)
    is_concept = job.get("reading_engine") == "concept"
    chunks = max(0, (job.get("chunks_done") or 0) - plan["chunks"])
    if is_concept and phases.get("interpretation"):
        total = max(1, int(phases["interpretation"]))
    else:
        total = max(0, (job.get("chunks_total") or 0) - plan["chunks"])
    read = min(1.0, chunks / total) if total else 0.0
    verified = max(0, (job.get("review_done") or 0) - plan["reviewed"])
    drafts = max(1, (job.get("review_total") or 0) - plan["reviewed"])
    # Weight a pending specialist phase by its own price. Many inexpensive
    # extraction calls must not consume the forecast for an untouched audit.
    audit = phases.get("independent_review", 0)
    joint = plan.get("joint_calls", 0)
    quoted = plan.get("quoted_usd", 0)
    joint_price, audit_price = plan.get("joint_usd", 0), plan.get("audit_usd", 0)
    weighted = bool(quoted and (joint_price or audit_price))
    unit = max(0, quoted - joint_price - audit_price) / max(1, plan["calls"] - joint - audit) if weighted else 1.0
    completed = read * (phases.get("overview", 0) + phases.get("interpretation", 0)) * unit
    if is_concept:
        editor_frac = _concept_editor_fraction(job)
        if editor_frac > 0:
            editor_total = (joint_price + audit_price) if weighted else max(0, plan["calls"] - phases.get("interpretation", 0))
            completed += editor_total * editor_frac
    elif verified:
        reviews = (phases.get("review", 0) - joint) * unit + (joint_price if weighted else joint)
        completed += phases.get("joint_map", 0) * unit + reviews * min(1.0, verified / drafts)
    if not is_concept and job.get("review_total") and job.get("review_done") == job["review_total"]:
        audits = max(0, job.get("reading_audits", 0) - plan.get("audits", 0))
        # A grouped call can validate many passages. Compare passage receipts
        # to planned passages before weighting by calls, excluding synthesis.
        passages = plan.get("audit_passages", 0)
        if passages:
            audit_calls = max(0, phases.get("independent_review", 0) - plan.get("synthesis", 0))
            completed += audit_calls * min(1.0, audits / passages) * (audit_price / max(1, audit) if weighted else 1.0)
    # Keep the final synthesis outstanding until completion.
    return min(0.99, float(completed / (quoted if weighted else plan["calls"])))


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
    # The first receipt only retires its share of a phase. Cheap upstream
    # work must not discount the remaining specialist windows or synthesis.
    if job.get("reading_engine") == "concept":
        editor_remaining = max(0.0, 1.0 - _concept_editor_fraction(job))
        outstanding = (plan.get("joint_usd", 0) + plan.get("audit_usd", 0)) * editor_remaining
    else:
        verified = max(0, (job.get("review_done") or 0) - plan.get("reviewed", 0))
        drafts = max(1, (job.get("review_total") or 0) - plan.get("reviewed", 0))
        reader_windows = job.get("initial_reader_windows", 0) if not plan.get("reviewed") else 0
        frames = reader_windows * (plan.get("reader_frame_usd") or 0)
        joint = plan.get("joint_usd", 0)
        if not plan.get("reviewed") and plan.get("joint_calls") and "initial_specialist_windows" in job:
            joint *= job["initial_specialist_windows"] / plan["joint_calls"]
        outstanding = (joint + frames) * max(0.0, 1 - verified / drafts)
        audited = max(0, (job.get("reading_audits") or 0) - plan.get("audits", 0))
        passages = plan.get("audit_passages", 0)
        calls = (plan.get("phases") or {}).get("independent_review", 0)
        progress = min(1.0, audited / passages) if passages else 0.0
        work = max(0, calls - plan.get("synthesis", 0)) / max(1, calls)
        outstanding += plan.get("audit_usd", 0) * (1 - progress * work)
    remaining = max(held, outstanding, expected * (1 - ratio))
    total = spent + remaining
    return {"forecast_total_usd": total, "forecast_remaining_usd": remaining,
            "forecast_warning": remaining > budget["remaining_usd"] + held + 1e-12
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
    from backend.services.reading_cost_observations import live_alert
    alert = live_alert(plan, budget["id"]) if job.get("running") else None
    projection = forecast(job, budget, plan)
    # Parallel requests already in flight may have settled since the refusal.
    paused = job.pop("paused_forecast_usd", None)
    if paused is not None:
        total = max(paused, budget["spent_usd"] + budget.get("reserved_usd", 0))
        projection = {"forecast_total_usd": total, "forecast_remaining_usd": total - budget["spent_usd"],
                      "forecast_warning": True}
    job["reading_cost"] = {"review_alert": alert, "models": model_usage(budget["id"]),
                           "currency": plan.get("currency") or currency_context(),
                           **projection}
    return job
