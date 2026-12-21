"""Estimate marginal audit costs per selected passage. Never modify spending limits."""
from __future__ import annotations

from collections import Counter
import math
from pathlib import Path
import sqlite3
from typing import Any

from backend.domains.llm_wiki.review_selection import selected_passages

Row = dict[str, Any]
DOWNSTREAM = {"source-audit", "source-audit-batch", "source-repair", "source-assessment", "source-disposition"}


def downstream_cost(usage: list[Row], sample: Row) -> float | None:
    total = sum(g["settled_usd"] for g in usage if g["phase"] in DOWNSTREAM)
    if not total:
        return 0.0
    if not sample.get("selected"):
        return None
    return float(total * sample["extra"] / sample["selected"])


def _windows(engine: Any, plans: Row, mix: Counter[str]) -> Row:
    from backend.services.reading_review_forecast import _known
    total, groups = _known(engine.reader, {**engine.state, "plans": plans}, engine.deps.reviewer.identity, allow_ocr=False, mix=mix)
    specialist = sum(groups.values())
    return {"reader": total - specialist, "specialist": specialist}


def _weighted(mix: list[Row], rates: Row) -> float | None:
    before, after = mix
    total = 0.0
    for category in sorted(before.keys() | after.keys()):
        delta = before.get(category, 0) - after.get(category, 0)
        if not delta:
            continue
        rate = rates.get(category)
        if not isinstance(rate, (int, float)) or not math.isfinite(rate) or rate < 0:
            return None
        total += delta * rate
    return total if math.isfinite(total) else None


def marginal(sample: Row, plan: Row) -> float | None:
    before, after = sample.get("before"), sample.get("after")
    if not before or not after:
        return None
    if plan.get("window_rates") and sample.get("mix"):
        return _weighted(sample["mix"], plan["window_rates"])
    ordinary = before["reader"] - after["reader"]
    specialist = before["specialist"] - after["specialist"]
    rate = plan.get("reader_frame_usd")
    joint = plan.get("joint_usd")
    calls = plan.get("joint_calls")
    if ordinary and rate is None or specialist and (not calls or joint is None):
        return None
    estimate = ordinary * (rate or 0) + specialist * (joint or 0) / (calls or 1)
    return float(estimate) if math.isfinite(estimate) else None


def _simulate(engine: Any, originals: Row, sample: Row) -> None:
    if not getattr(engine.reader, "job_id", "") or not hasattr(engine.deps.reviewer, "identity"):
        return
    from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge
    sample.update(batch_pricing=True, before=None, after=None, mix=None)
    before: Counter[str] = Counter()
    after: Counter[str] = Counter()
    try:
        sample.update(before=_windows(engine, originals, before), after=_windows(engine, engine.state["plans"], after),
                      mix=[dict(before), dict(after)])
    except (ValueError, KeyError, TypeError, AttributeError, OSError, ReadingInputTooLarge):
        # A non-priceable draft still receives its normal mandatory review.
        return


def _forecast(engine: Any, sample: Row) -> float | None:
    from backend.services import llm_wiki_storage, reading_book_metrics as metrics
    from backend.services.agent_execution_scope import current_scope
    if not getattr(engine.reader, "job_id", ""):
        return None
    try:
        scope = current_scope()
        path = llm_wiki_storage.local_root() / "jobs" / f"{engine.reader.job_id}.json"
        jobs, _ = metrics._lineage(path)
        plan = jobs[-1]["reading_plan"]
        usage = metrics._usage(Path(metrics.resolve_data_dir(create=False)), jobs,
                               (scope.user_id, scope.workspace_id, str(scope.vault_path)))
        paid = [g for g in usage if g["phase"] == "consolidate"]
        if sum(g["calls"] for g in paid) < sample["attempts"] or any(g["unsettled"] for g in paid):
            return None
        avoided = marginal(sample, plan)
        if not sample.get("batch_pricing"):  # Legacy checkpoint without a routable reviewer.
            avoided = plan["joint_usd"] * sample["merged"] / sample["drafts"]
        audit = plan["audit_usd"] / plan["audit_passages"] if sample["extra"] else 0
        if avoided is None or (sample["extra"] and audit <= 0):
            return None
        net = avoided - sum(g["settled_usd"] for g in paid) - audit * sample["extra"]
        return net if math.isfinite(net) else None
    except (sqlite3.Error, RuntimeError, OSError, ValueError, TypeError, KeyError, AttributeError, ZeroDivisionError):
        return None


def assess(engine: Any, *, final: bool = False) -> bool:
    """Check at 5, 10, 20… attempts. A failed optional decision also consumed a call."""
    state = engine.state
    history = state["consolidation_history"]
    sample = state.setdefault("consolidation_economics", {})
    attempts = len(history) + len(state.get("invalid_consolidations", []))
    if sample.get("stopped"):
        return False
    if not attempts and not final and bool(getattr(engine.reader, "job_id", "")) and hasattr(engine.deps.reviewer, "identity"):
        from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge
        try:
            before = _windows(engine, state["plans"], Counter())
        except (ValueError, KeyError, TypeError, AttributeError, OSError, ReadingInputTooLarge):
            pass  # An unpriced pilot is still strictly bounded.
        else:
            # At least one window survives a merge. With no specialist
            # windows to avoid, extra audits can only reduce the return.
            if not before["specialist"] and before["reader"] <= 1:
                sample.update(stopped=True, before=before, after=before, batch_pricing=True)
                return False
    if attempts < sample.get("next", 5) and not final:
        return True
    chunks, mode = engine.reader.chunks, engine.reader.granularity
    originals = {k: history.get(k, {}).get("original", p) for k, p in state["plans"].items()}
    baseline = selected_passages(chunks, dict(state, plans=originals, consolidation_history={}), mode)
    selected = selected_passages(chunks, state, mode)
    merged = sum(len(m["absorb"]) for item in history.values() for m in item["decision"]["merge"])
    sample.update(attempts=attempts, merged=merged, selected=len(selected), extra=max(0, len(selected) - len(baseline)),
                  drafts=sum(len(p["notes"]) for p in originals.values()))
    if merged:
        _simulate(engine, originals, sample)
    if final:
        return True
    net = _forecast(engine, sample) if merged else None
    sample.update(next=attempts * 2, pilot_net_usd=net, stopped=not merged or net is None or net <= 0)
    engine.save()
    return not sample["stopped"]
