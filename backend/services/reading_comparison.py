"""Offline preparation of paired reading trials. No provider or vault access."""
from __future__ import annotations

import argparse
from decimal import Decimal
import hashlib
from html import escape
import json
from pathlib import Path
import re
from typing import Any

from backend.domains.llm_wiki.documents import extract_html
from backend.domains.llm_wiki.origins import finalize_origin
from backend.domains.llm_wiki.reading_identity import canonical_hash

Row = dict[str, Any]


def _pages(book: Row, seen: set[str]) -> Row:
    pages = book["pages"]
    code = book["code"]
    if not re.fullmatch(r"L[0-9]{2}", code) or not pages or not book["expected"]:
        raise ValueError("Invalid book")
    segments = []
    for key in sorted(pages, key=int):
        if str(int(key)) != key or int(key) < 1 or not isinstance(pages[key], str) or not pages[key].strip():
            raise ValueError("Invalid source page")
        segments.append({"text": pages[key], "locator": {"page": int(key)}})
    for check in book["expected"]:
        if (check["status"] not in ("approved", "validated_by_codex") or check["id"] in seen
                or not check["id"] or not check["anchor"].strip() or not check["idea"].strip()
                or check["anchor"] not in pages.get(str(check["page"]), "")):
            raise ValueError("Incomplete, unbound or repeated reference")
        seen.add(check["id"])
    # The answer key, filenames and editorial decisions never enter the source.
    return finalize_origin(dict(kind="pdf", label="Book", input_order=0, segments=segments))


def _short(lines: list[tuple[str, str]]) -> Row:
    markup = "".join(f"<h1>Tema {title}</h1><p>{escape(text)}</p>" for title, text in lines)
    segments = extract_html(markup)
    if len(segments) != len(lines):
        raise ValueError("Pilot lost a section")
    return finalize_origin(dict(kind="html", label="Book", input_order=0, segments=segments))


def prepare(raw: bytes, digest: str) -> tuple[list[Row], dict[str, Row]]:
    """Bind the schedule to the exact reviewed bank. Keep each reread in its own arm."""
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Reference bank changed")
    bank = json.loads(raw)
    sources: dict[str, Row] = {}
    seen: set[str] = set()
    schedule = []

    def pair(code: str, origin: Row, *, changed: bool = False) -> None:
        if code in sources:
            raise ValueError("Repeated book")
        order = "AB" if len(sources) % 2 == 0 else "BA"
        sources[code] = origin
        for arm in order:
            schedule.append(dict(run=f"{arm}-{code}", arm=arm, source=code, digest=canonical_hash(origin),
                                 parent=f"{arm}-short" if changed else None, pilot=False))

    if not bank["books"]:
        raise ValueError("Missing books")
    for book in bank["books"]:
        pair(book["code"], _pages(book, seen))
    pilot = bank["pilot"]
    if not isinstance(pilot, list) or len(pilot) != 25 or any(not isinstance(x, str) or not x.strip() for x in pilot):
        raise ValueError("Expected 24 passages and one insertion")
    lines = [(str(i), text) for i, text in enumerate(pilot[:-1])]
    extra = [("Extra", pilot[-1])]
    pair("short", _short(lines))
    schedule.append(dict(run="B-pilot", arm="B", source="short", digest=canonical_hash(sources["short"]),
                         parent=None, pilot=True))
    pair("first", _short(extra + lines), changed=True)
    pair("last", _short(lines + extra), changed=True)
    return schedule, sources


def check_balance(balance: Row, *, budget_id: str, cap: Decimal, planned: Decimal) -> None:
    """Preflight only. The reader must still reserve every request in the same budget session."""
    limit, spent, held, remaining = (Decimal(str(balance[k])) for k in (
        "limit_usd", "spent_usd", "reserved_usd", "remaining_usd"))
    if (not budget_id or balance["id"] != budget_id
            or any(not x.is_finite() or x < 0 for x in (limit, spent, held, remaining, cap, planned))
            or limit > cap or held or planned <= 0 or planned > min(remaining, limit - spent)):
        raise ValueError("Comparison budget unavailable")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bank", type=Path)
    parser.add_argument("sha256")
    args = parser.parse_args()
    schedule, _ = prepare(args.bank.read_bytes(), args.sha256)
    print(json.dumps(dict(bank=args.sha256, schedule=schedule), indent=2))


if __name__ == "__main__":
    main()
