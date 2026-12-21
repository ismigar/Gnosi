"""Read-only preflight for the remaining paired trials. Never dispatch jobs.

Keep the review sidecar separate from the blind sources returned by prepare().
The caller supplies reviewed disambiguations, not automatically selected hits.
"""
from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
import hashlib
import json
from pathlib import Path
from typing import Any

from backend.services.llm_wiki_pdf_annotations import _find_quote_position
from backend.services.reading_comparison import prepare
from backend.services.reading_offline_trial import _context

Row = dict[str, Any]


def _verify_book(book: Row, pdf: Path, overrides: Mapping[str, str]) -> Row:
    with pdf.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != book["sha"]:
            raise ValueError("Original PDF changed")
    pages = {int(k): text for k, text in book["pages"].items()}
    checks = []
    for check in book["expected"]:
        key, page = check["id"], check["page"]
        anchor = overrides.get(key, check["anchor"])
        if check["anchor"] not in anchor or pages[page].count(anchor) != 1:
            raise ValueError(f"Missing or ambiguous reference: {key}")
        position = _find_quote_position(pdf, page, anchor)
        if not position or position["page_index"] != page - 1 or not position["rects"]:
            raise ValueError(f"Unlocatable reference: {key}")
        checks.append(dict(id=key, page=page, anchor=anchor, position=position,
                           visual=check.get("check") == "visual"))
    return dict(sha=book["sha"], references=checks, context_only=_context(pdf, pages))


def _stage(rows: list[Row], forecasts: Mapping[str, Row]) -> Row:
    total = Decimal(0)
    calls = 0
    for row in rows:
        quote = forecasts[row["run"]]
        amount = Decimal(str(quote["cost_usd"]))
        count = quote["planned_calls"]
        if (quote["priced"] is not True or not amount.is_finite() or amount <= 0
                or type(count) is not int or count < 1):
            raise ValueError("Unpriced trial")
        total += amount
        calls += count
    return dict(schedule=rows, forecast_usd=str(total), forecast_calls=calls)


def preflight(raw: bytes, digest: str, plan: Row, originals: Mapping[str, Path],
              forecasts: Mapping[str, Row], overrides: Mapping[str, str], *,
              retired: set[str], initial: set[str], holdouts: set[str]) -> tuple[Row, dict[str, Row]]:
    """Partition PDF pairs without changing arm order. Keep HTML dependencies intact."""
    schedule, sources = prepare(raw, digest)
    if plan != dict(bank=digest, schedule=schedule):
        raise ValueError("Schedule changed")
    books = json.loads(raw)["books"]
    codes = {b["code"] for b in books}
    if (retired | initial | holdouts) - codes or retired & initial or (retired | initial) & holdouts:
        raise ValueError("Invalid trial groups")
    if set(overrides) - {e["id"] for b in books for e in b["expected"]}:
        raise ValueError("Unknown disambiguation")
    checks = {b["code"]: _verify_book(b, originals[b["code"]], overrides) for b in books}
    remaining = [row for row in schedule if row["source"] not in retired]
    first = [row for row in remaining if row["source"] in initial]
    later = [row for row in remaining if row["source"] in codes - initial - holdouts]
    later.extend(row for row in remaining if row["source"] in holdouts)
    html = [row for row in remaining if row["source"] not in codes]
    stages = {name: _stage(rows, forecasts) for name, rows in (("3.2", first), ("3.3", later), ("3.4", html))}
    report = dict(bank=digest, stages=stages, checks=checks, holdouts=sorted(holdouts),
                  retired=sorted(retired), dispatch=False)
    return report, {code: source for code, source in sources.items() if code not in retired}
