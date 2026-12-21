"""Offline reading report. Run python -m backend.services.reading_book_metrics JOB.json.

Counts refer to the selected reading and its resumes. Estimated net saving assumes
the change in planned review windows at quoted prices (legacy reports use average draft cost).
It prorates downstream audits and repairs by additional selected passages and is never used to change a spending limit.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import json
import math
from pathlib import Path
import sqlite3
from typing import Any

from backend.config.data_dir import resolve_data_dir as resolve_data_dir

from backend.services.consolidation_cost import downstream_cost, marginal
from backend.services.reading_outcomes import operation, outcomes, unchanged

Row = dict[str, Any]


def _read(path: Path) -> Row:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Invalid reading data")
    return value


def _siblings(path: Path, job: Row) -> list[Row]:
    jobs = []
    for other in path.parent.glob("*.json"):
        try:
            item = _read(other)
        except (ValueError, OSError):
            continue
        if (item.get("job_id") == other.stem and item.get("source_table_id") == job["source_table_id"]
                and item.get("resource_id") == job["resource_id"]
                and item.get("started_at", 0) <= job["started_at"]):
            jobs.append(item)
    return sorted(jobs, key=lambda x: x.get("started_at", 0), reverse=True)


def _lineage(path: Path) -> tuple[list[Row], Row]:
    job = _read(path)
    if path.stem != job["job_id"]:
        raise ValueError("Invalid job file")
    jobs = [job]
    if job.get("resume_lineage"):
        jobs += [other for other in _siblings(path, job) if other["job_id"] != job["job_id"]
                 and other.get("resume_lineage") == job["resume_lineage"]]
    for item in jobs:
        checkpoint = path.parent.parent / "checkpoints" / item["job_id"] / "semantic-state.json"
        if checkpoint.is_file():
            return jobs, _read(checkpoint)
    return jobs, {}


def _counts(state: Row, job: Row) -> Row:
    history = state.get("consolidation_history", {})
    extracted = sum(len(history.get(key, {}).get("original", plan)["notes"]) for key, plan in state["plans"].items())
    duplicates = sum(state.get("duplicate_counts", {}).values())
    changes = [item["decision"] for item in history.values()]
    return {
        "extracted": extracted + duplicates,
        **({"exact_duplicates": duplicates} if duplicates else {}),
        "merged_away": sum(len(merge["absorb"]) for change in changes for merge in change["merge"]),
        "dropped": sum(len(change["drop"]) for change in changes),
        "proposed_drops": sum(len(item.get("proposal", {}).get("drop", [])) for item in history.values()),
        "published": job.get("pages_touched") if job.get("phase") == "done" else None,
        "recoverable_chunks": sorted(history),
    }


def _phase(request: str) -> tuple[str, int]:
    try:
        payload = json.loads(json.loads(request)["input"])
        phase = payload["phase"]
        if isinstance(phase, str):
            notes = payload.get("notes")
            return phase, len(notes) if isinstance(notes, list) and not payload.get("provisional_review") else 0
    except (ValueError, KeyError, TypeError):
        pass
    return "unknown", 0


def _usage(root: Path, jobs: list[Row], scope: tuple[str, ...] | None) -> list[Row]:
    from backend.domains.llm_wiki.reading_identity import canonical_hash
    seen: set[str] = set()
    totals: dict[tuple[str, str, str], Row] = {}
    with closing(sqlite3.connect((root.resolve() / "llm_usage.sqlite").as_uri() + "?mode=ro", uri=True, timeout=.2)) as db:
        db.execute("ATTACH DATABASE ? AS runs", ((root.resolve() / "agent_runs.sqlite").as_uri() + "?mode=ro",))
        db.execute("BEGIN")
        owner = db.execute("SELECT user_id,workspace_id,vault_path FROM runs.agent_runs WHERE run_id=?",
                           (jobs[0]["job_id"],)).fetchone()
        if not owner or (scope and owner != scope):
            raise ValueError("Reading scope unavailable")
        # A book budget can span unrelated jobs. First ensure every
        # reservation can be assigned uniquely, then apply the scope and
        # lineage filters. Never infer ownership from a budget alone.
        budgets = json.dumps([j["budget_id"] for j in jobs])
        parents = json.dumps([j["job_id"] for j in jobs])
        ambiguous = db.execute("""
            SELECT 1 FROM reading_reservations r
            LEFT JOIN usage_calls u ON u.id=r.call_id
            LEFT JOIN runs.agent_runs a ON a.run_id=u.run_id AND a.user_id=u.user_id AND a.workspace_id=u.workspace_id
            WHERE r.budget_id IN (SELECT value FROM json_each(?))
            GROUP BY r.call_id HAVING COUNT(*) != 1 OR COUNT(a.run_id) != 1
              OR COUNT(a.vault_path) != 1
              OR COUNT(CASE WHEN json_valid(a.payload) THEN json_extract(a.payload,'$.parent_run_id') END) != 1
              OR MAX(CASE WHEN json_valid(a.payload) THEN
                json_extract(a.payload,'$.parent_run_id') IN (SELECT value FROM json_each(?))
                AND (a.user_id IS NOT ? OR a.workspace_id IS NOT ? OR a.vault_path IS NOT ?) END)
            LIMIT 1
        """, (budgets, parents, *owner)).fetchone()
        if ambiguous:
            return []
        rows = db.execute("""
            SELECT a.request, u.provider, u.model_id, u.input_tokens, u.cached_tokens, r.reported_usd, u.status,
                   CASE WHEN u.rowid = MAX(u.rowid) OVER (PARTITION BY u.run_id)
                        THEN json_extract(a.payload, '$.result') END, u.run_id
            FROM reading_reservations r JOIN usage_calls u ON u.id=r.call_id
            JOIN runs.agent_runs a ON a.run_id=u.run_id AND a.user_id=u.user_id AND a.workspace_id=u.workspace_id
            WHERE r.budget_id IN (SELECT value FROM json_each(?))
            AND a.user_id=? AND a.workspace_id=? AND a.vault_path=? AND json_valid(a.payload)
            AND json_extract(a.payload,'$.parent_run_id') IN (SELECT value FROM json_each(?))
            ORDER BY u.rowid
        """, (budgets, *owner, parents))
        for request, provider, model, inputs, cached, amount, status, result, run in rows:
            phase, size = _phase(request)
            group = totals.setdefault((phase, provider, model), dict(
                phase=phase, provider=provider, model=model, calls=0, unsettled=0, settled_usd=0.0,
                measured_inputs=0, cache_reads=0, review_notes=0, initial_reviews=0, initial_review_usd=0.0,
                failed_calls=0, failed_usd=0.0, repeated_calls=0, repeated_usd=0.0,
                unchanged_calls=0, classified_calls=0, unchanged_usd=0.0))
            group["calls"] += 1
            request_id = canonical_hash([provider, model, operation(request, run)])
            repeated = request_id in seen
            seen.add(request_id)
            failed = status in {"failed", "error", "cancelled", "canceled"}
            clean = unchanged(result, phase) if status == "completed" else None
            group["failed_calls"] += int(failed)
            group["repeated_calls"] += int(repeated)
            group["classified_calls"] += int(clean is not None)
            group["unchanged_calls"] += int(clean is True)
            if type(inputs) is int and type(cached) is int and 0 <= cached <= inputs:
                group["measured_inputs"] += inputs
                group["cache_reads"] += cached
            if amount is None or not math.isfinite(float(amount)) or float(amount) < 0:
                group["unsettled"] += 1
                continue
            group["settled_usd"] += float(amount)
            group["failed_usd"] += float(amount) * failed
            group["repeated_usd"] += float(amount) * repeated
            group["unchanged_usd"] += float(amount) * (clean is True)
            if phase == "verify" and size and status == "completed":
                group["review_notes"] += size
                group["initial_reviews"] += 1
                group["initial_review_usd"] += float(amount)
    for group in totals.values():
        group["cache_read_ratio"] = group["cache_reads"] / group["measured_inputs"] if group["measured_inputs"] else None
    return list(totals.values())


def report(path: Path, data_dir: Path, *, scope: tuple[str, ...] | None = None) -> Row:
    jobs, state = _lineage(path)
    counts = _counts(state, jobs[0]) if "plans" in state else None
    try:
        usage = _usage(data_dir, jobs, scope)
    except (sqlite3.Error, KeyError, ValueError):
        if scope is not None:
            raise
        usage = []
    if not usage:
        return dict(notes=counts, outcomes=outcomes(state, usage), usage_complete=False, usd_per_validated_note=None, usage=[], estimated_net_savings_usd=None, settled_usd=None, cache_read_ratio=None)
    consolidations = [g for g in usage if g["phase"] == "consolidate"]
    downstream = downstream_cost(usage, state.get("consolidation_economics", {}))
    net = None
    reviewed = sum(g["review_notes"] for g in usage)
    if (counts and counts["recoverable_chunks"] and reviewed and consolidations and downstream is not None
            and not any(g["unsettled"] or g["phase"] == "unknown" for g in usage)):
        unit = sum(g["initial_review_usd"] for g in usage) / reviewed
        sample = state.get("consolidation_economics", {})
        avoided = (marginal(sample, jobs[-1].get("reading_plan") or {}) if sample.get("batch_pricing")
                   else (counts["merged_away"] + counts["dropped"]) * unit)
        if avoided is not None:
            net = avoided - downstream - sum(g["settled_usd"] for g in consolidations)
    measured = sum(g["measured_inputs"] for g in usage)
    complete = not any(g["unsettled"] for g in usage)
    published = (counts or {}).get("published")
    total = sum(g["settled_usd"] for g in usage) if complete else None
    validated = (jobs[0].get("quality_status") == "validated" and jobs[0].get("reviewed") is True
                 and not jobs[0].get("published_with_warnings"))
    return dict(notes=counts, outcomes=outcomes(state, usage), usage_complete=complete, usage=usage, estimated_extra_audits_and_repairs_usd=downstream, estimated_net_savings_usd=net,
                settled_usd=total, usd_per_validated_note=total / published if (
                    validated and total is not None and isinstance(published, int) and published > 0) else None,
                cache_read_ratio=sum(g["cache_reads"] for g in usage) / measured if measured else None)


def consolidation_worthwhile(engine: Any) -> bool:
    """Skip only on a measured loss for this book, granularity and model pair."""
    if not getattr(engine.reader, "job_id", "") or engine.state.get("consolidation_history"):
        return True
    from backend.services import llm_wiki_storage
    from backend.services.agent_execution_scope import current_scope
    try:
        scope = current_scope()
        folder = llm_wiki_storage.local_root() / "jobs"
        path = folder / f"{engine.reader.job_id}.json"
        job = _read(path)
        def models(item: Row) -> tuple[Any, ...]:
            runtime = item.get("execution") or {}
            return tuple(role.get(field) for role in (runtime, runtime.get("reviewer") or {})
                         for field in ("provider", "model"))
        pair = models(job)
        if not all(pair):
            return True
        from backend.services.reading_calibration import economic_sample
        for other in _siblings(path, job):
            if not economic_sample(other):
                continue
            if (other.get("phase") != "done" or other.get("granularity") != engine.reader.granularity
                    or models(other) != pair):
                continue
            result = report(folder / (other["job_id"] + ".json"), Path(resolve_data_dir(create=False)),
                            scope=(scope.user_id, scope.workspace_id, str(scope.vault_path)))
            estimate = result["estimated_net_savings_usd"]
            if estimate is not None and len(result["notes"]["recoverable_chunks"]) >= 5 and sum(
                    g["initial_reviews"] for g in result["usage"]) >= 5:
                return bool(estimate >= 0)
            break
    except (sqlite3.Error, RuntimeError, OSError, ValueError, TypeError, KeyError, AttributeError):
        return True
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job", type=Path, help="Local reading jobs/JOB.json file")
    parser.add_argument("--data-dir", type=Path, help="Directory containing the local usage and agent ledgers")
    parser.add_argument("--original", help="Export the original plan for this chunk to stdout, including private text")
    args = parser.parse_args()
    try:
        if args.original is not None:
            result = _lineage(args.job)[1]["consolidation_history"][args.original]["original"]
        else:
            result = report(args.job, args.data_dir or Path(resolve_data_dir(create=False)))
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except (sqlite3.Error, OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        parser.error(f"Cannot read the selected checkpoint or ledger ({type(error).__name__})")


if __name__ == "__main__":
    main()
