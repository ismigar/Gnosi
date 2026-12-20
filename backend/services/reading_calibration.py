"""Use scoped, completed book receipts to advance the pilot or add controls."""
from __future__ import annotations

import json
import math
import sqlite3
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from backend.domains.llm_wiki.contextual_reading import fingerprint

Row = dict[str, Any]


def profile(engine: Any, scope: Any) -> str:
    reader = engine.reader
    segments = [s for c in reader.chunks for s in c["segments"]]
    drafts = sum(len(plan["notes"]) for plan in engine.state["plans"].values())
    density = drafts / max(len(segments), 1)
    noisy = any("\ufffd" in s["text"] for s in segments)
    visual = sorted({tag for pages in reader.pdf_visual_pages.values() for tags in pages.values() for tag in tags})
    return fingerprint([1, scope.user_id, scope.workspace_id, str(scope.vault_path),
                        engine.state.get("overview_route"), sorted({c.get("kind", "") for c in reader.chunks}),
                        reader.language, reader.granularity, density > 1, density > 3, noisy, visual,
                        engine.deps.execution_revision, engine.deps.reviewer.identity])


def economic_sample(row: Mapping[str, object]) -> bool:
    return (row.get("reviewed") is True and row.get("quality_status") == "validated"
            and row.get("review_completed") is not False and not any(row.get(k) for k in ("warnings", "error", "pending_notes", "pending_passages",
                                             "omitted_notes", "published_with_warnings")))


def history(folder: Path, job: Row, key: str) -> list[Row]:
    seen = {(job["source_table_id"], job["resource_id"])}
    results = []
    for path in sorted(folder.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:256]:
        try:
            row = json.loads(path.read_text(encoding="utf-8"))
            book = row["source_table_id"], row["resource_id"]
            sample = row.get("reading_calibration")
            if (book in seen or row.get("phase") != "done" or row.get("error")
                    or row.get("job_id") != path.stem or not isinstance(sample, dict) or sample.get("profile") != key):
                continue
            seen.add(book)
            if economic_sample(row):
                results.append(sample)
            elif sample.get("risk"):
                results.append({"risk": True, "loss": None})
            if len(results) >= 12:
                break
        except (ValueError, KeyError, TypeError, OSError):
            continue
    return results


def prepare(engine: Any) -> None:
    from backend.services.agent_execution_scope import current_scope
    from backend.services.llm_wiki_storage import local_root
    state = engine.state
    if not state.get("calibrated_reading") or "calibration" in state or not engine.reader.job_id:
        return
    try:
        scope = current_scope()
        folder = local_root() / "jobs"
        path = folder / (engine.reader.job_id + ".json")
        if path.parent != folder:
            return
        job = json.loads(path.read_text(encoding="utf-8"))
        if job["job_id"] != engine.reader.job_id:
            return
        key = profile(engine, scope)
        samples = history(folder, job, key)
    except (OSError, RuntimeError, TypeError, ValueError, KeyError, AttributeError):
        return
    state["calibration"] = {"profile": key, "books": len(samples)}
    if len(samples) >= 3:
        known = [s for s in samples if type(s.get("loss")) is bool and s.get("final")]
        if len(known) >= 3 and sum(s["loss"] for s in known) * 3 >= 2 * len(known):
            state.setdefault("consolidation_economics", {}).setdefault("next", 3)
        if sum(s.get("risk") is True for s in samples) >= 2:
            state["risk_expanded"] = True
    engine.save()


def receipt(state: Row) -> Row:
    if not state.get("completed") or not state.get("calibration"):
        return {}
    strata = state.get("audit_strata", [])
    checked = sum(s["checked"] for s in strata)
    defects = sum(s["defects"] for s in strata)
    severe = sum(s["severe"] for s in strata)
    sample = state.get("consolidation_economics", {})
    return {"reading_calibration": dict(state["calibration"], checked=checked, defects=defects, severe=severe,
                                        risk=bool(severe or (checked and defects * 10 >= checked)), loss=None,
                                        attempts=sample.get("attempts", 0), merged=sample.get("merged", 0))}


def finalized(sample: Row, metrics: Row, published: int | None) -> Row:
    """Use only settled lineage costs. Avoided work is still a counterfactual estimate."""
    outcomes = metrics["outcomes"]
    changes = outcomes["audit_changes"]
    additions = outcomes["audit_additions"]
    result = dict(sample, final=True, published=published, audit_changes=changes, omissions=additions,
                  risk=bool(sample["risk"] or additions or (changes and changes * 10 >= sample["checked"])),
                  loss=None, settled_usd=None, estimated_net_usd=None, usd_per_published=None)
    usage = metrics["usage"]
    if not usage or any(g["unsettled"] or g["phase"] == "unknown" for g in usage):
        return result
    paid = [g for g in usage if g["phase"] == "consolidate"]
    attempts = sample["attempts"]
    if sum(g["calls"] for g in paid) < attempts:
        return result
    cost = metrics["settled_usd"]
    result.update(settled_usd=cost, usd_per_published=cost / published if published else None)
    if not attempts or not published:
        return result
    net = metrics["estimated_net_savings_usd"]
    if not sample["merged"]:
        net = -sum(g["settled_usd"] for g in paid)
    if net is not None and math.isfinite(net):
        result.update(loss=net < 0, estimated_net_usd=net)
    return result


def publication(job_id: str, report: Mapping[str, object]) -> Row:
    """Attach the compact result atomically with the normal completion update."""
    from backend.services import llm_wiki_storage, reading_book_metrics as metrics
    from backend.services.agent_execution_scope import current_scope
    if not report.get("review_completed"):
        return {}
    try:
        scope = current_scope()
        folder = llm_wiki_storage.local_root() / "jobs"
        path = folder / (job_id + ".json")
        if path.parent != folder:
            return {}
        job = json.loads(path.read_text(encoding="utf-8"))
        sample = job.get("reading_calibration")
        if job["job_id"] != job_id or not sample:
            return {}
        keys = report.get("managed_keys")
        published = len(set(keys)) if isinstance(keys, list) else None
        stats = metrics.report(path, Path(metrics.resolve_data_dir(create=False)),
                               scope=(scope.user_id, scope.workspace_id, str(scope.vault_path)))
        result = finalized(sample, stats, published)
        if not economic_sample(report):
            result.update(loss=None, estimated_net_usd=None, usd_per_published=None)
        return {"reading_calibration": result}
    except (OSError, sqlite3.Error, RuntimeError, TypeError, ValueError, KeyError, AttributeError):
        return {}  # Optional metrics cannot block a publication or turn unknown costs into gains.
