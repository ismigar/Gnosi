"""Offline, vault-wide book accounting. Never emits prompts, paths or model replies."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
from typing import Any

from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.services.reading_book_metrics import _phase
from backend.services.reading_budget import _book_key
from backend.services.reading_outcomes import operation

Row = dict[str, Any]
PHASES = {"verify", "overview", "interpret", "source-audit", "source-audit-batch", "source-repair",
          "source-assessment", "source-synthesis", "source-visual-repair", "source-language",
          "agent-actions", "consolidate", "source-visual", "source-review"}


def _amount(raw: Any) -> Decimal:
    value = Decimal(str(raw))
    if not value.is_finite() or value < 0:
        raise ValueError("Invalid book amount")
    return value


def _add(group: Row, settled: Decimal | None, reserve: Any, source: str) -> None:
    group["calls"] += 1
    if settled is None:
        group["open"] += 1
        group["reserved"] += _amount(reserve)
    else:
        group["posted"] += settled
        group[source if source in ("reported", "estimated") else "unclassified"] += settled


def _book(db: sqlite3.Connection, key: str, jobs: dict[str, Row], vault: str) -> Row:
    linked = {r[0] for r in db.execute("SELECT budget_id FROM reading_budget_books WHERE book_key=?", (key,))}
    unlinked = sum(j.get("budget_id") not in linked for j in jobs.values())
    total: Row = Counter()
    phases: dict[str, Row] = {}
    attempts: dict[str, Row] = {}
    seen: set[str] = set()
    calls: set[str] = set()
    runs: set[str] = set()
    rows = db.execute("""
        SELECT r.call_id,r.reported_usd,r.reserved_usd,u.cost_source,u.status,u.run_id,
               u.provider,u.model_id,a.request,
               CASE WHEN json_valid(a.payload) THEN json_extract(a.payload,'$.parent_run_id') END,
               a.vault_path
        FROM reading_budget_books b JOIN reading_reservations r USING(budget_id)
        LEFT JOIN usage_calls u ON u.id=r.call_id
        LEFT JOIN runs.agent_runs a ON a.run_id=u.run_id AND a.user_id=u.user_id AND a.workspace_id=u.workspace_id
        WHERE b.book_key=? ORDER BY u.created,u.rowid
    """, (key,))
    for call, raw, reserve, source, status, run, provider, model, request, parent, owner in rows:
        if call in calls or (owner is not None and owner != vault):
            raise ValueError("Ambiguous call attribution")
        calls.add(call)
        paid = _amount(raw) if raw is not None else None
        _add(total, paid, reserve, source)
        bound = owner == vault and parent in jobs
        if bound:
            _add(attempts.setdefault(parent, Counter()), paid, reserve, source)
        else:
            _add(attempts.setdefault("", Counter()), paid, reserve, source)
        phase = "unknown"
        if bound and isinstance(request, str):
            try:
                phase = _phase(request)[0]
            except AttributeError:
                pass
            if phase not in PHASES:
                phase = "unknown"
            digest = canonical_hash([model, provider, operation(request, run)])
            if digest in seen:
                total["repeat_calls"] += 1
                total["repeat_posted"] += paid or Decimal(0)
            seen.add(digest)
            if run in runs:
                total["extra_calls_in_run"] += 1
                total["extra_posted_in_run"] += paid or Decimal(0)
            runs.add(run)
        if status in {"failed", "error", "cancelled", "canceled"}:
            total["failed"] += 1
            total["failed_posted"] += paid or Decimal(0)
        _add(phases.setdefault(phase, Counter()), paid, reserve, source)
    quotes = []
    for jid, job in jobs.items():
        quoted = (job.get("reading_plan") or {}).get("quoted_usd")
        if quoted is not None:
            row = attempts.get(jid, Counter())
            quotes.append(dict(job=jid, state=job["phase"], quote=_amount(quoted), **row))
    return dict(unlinked_jobs=unlinked, linked_budgets=len(linked),
                incomplete=bool(unlinked or not linked or total["open"] or "" in attempts),
                total=total, phases=phases, jobs=Counter(j["phase"] for j in jobs.values()),
                quotes=quotes, unmatched=attempts.pop("", {}), attempts=attempts)


def audit(data: Path, vault: Path, folder: Path) -> dict[str, Row]:
    """Group by physical book, including prior budgets once, without summing job snapshots."""
    books: dict[str, dict[str, Row]] = {}
    for path in sorted(folder.glob("*.json")):
        job = json.loads(path.read_text(encoding="utf-8"))
        if job["job_id"] != path.stem or not job["resource_id"] or not job["source_table_id"]:
            raise ValueError("Invalid job identity")
        key = _book_key(vault, job["source_table_id"], job["resource_id"])
        books.setdefault(key, {})[path.stem] = job
    if not books:
        raise ValueError("No jobs found")
    with closing(sqlite3.connect((data.resolve() / "llm_usage.sqlite").as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("ATTACH DATABASE ? AS runs", ((data.resolve() / "agent_runs.sqlite").as_uri() + "?mode=ro",))
        db.execute("BEGIN")
        return {key: _book(db, key, jobs, str(vault.resolve())) for key, jobs in books.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("data", "vault", "jobs"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.data, args.vault, args.jobs), default=str, indent=2))


if __name__ == "__main__":
    main()
