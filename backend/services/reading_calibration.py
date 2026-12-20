"""Use scoped, completed book receipts to advance the pilot or add controls."""
from __future__ import annotations

import json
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


def history(folder: Path, job: Row, key: str) -> list[Row]:
    seen = {(job["source_table_id"], job["resource_id"])}
    results = []
    for path in sorted(folder.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:256]:
        try:
            row = json.loads(path.read_text(encoding="utf-8"))
            book = row["source_table_id"], row["resource_id"]
            sample = row.get("reading_calibration")
            if (book in seen or row.get("phase") != "done" or row.get("error") or row.get("pending_passages")
                    or row.get("job_id") != path.stem or not isinstance(sample, dict) or sample.get("profile") != key):
                continue
            seen.add(book)
            results.append(sample)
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
        if sum(s.get("loss") is True for s in samples) * 3 >= 2 * len(samples):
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
    net = sample.get("pilot_net_usd")
    loss = net < 0 if net is not None else bool(sample.get("stopped") and not sample.get("merged"))
    return {"reading_calibration": dict(state["calibration"], checked=checked, defects=defects, severe=severe,
                                        risk=bool(severe or (checked and defects * 10 >= checked)), loss=loss)}
