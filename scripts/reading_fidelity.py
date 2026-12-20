"""Offline regression comparison for the synthetic English reading corpus.

Run python -m scripts.reading_fidelity --source to get the input origin. Use
--reference for the literal positive control. Compare two exported plans with
python -m scripts.reading_fidelity baseline.json candidate.json. Supply the
settled cost as the optional top-level settled_usd field beside notes or plan.
Use the same corpus and language for both runs. Exit 1 flags a quality loss or
unrecognized prose for review. The controls measure these specific claims only.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re
from typing import Any

from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.origins import finalize_origin

FIXTURE = Path(__file__).resolve().parents[1] / "backend/tests/fixtures/reading_fidelity.json"
Row = dict[str, Any]


def corpus() -> tuple[Row, list[Row]]:
    cases = json.loads(FIXTURE.read_text(encoding="utf-8"))
    pages = [page for case in cases for page in case["pages"]]
    origin = finalize_origin({"kind": "text", "label": "Reading fidelity v1", "input_order": 0,
                              "segments": [{"text": page, "locator": {"page": i}} for i, page in enumerate(pages, 1)]})
    segments = iter(records(origin["segments"]))
    for case in cases:
        case["sources"] = [next(segments) for _ in case["pages"]]
    return origin, cases


def reference() -> Row:
    _, cases = corpus()
    return {"notes": [{"title": case["id"], "body_md": " ".join(case["pages"]),
                       "source_segment_id": case["sources"][0]["id"],
                       "citations": [{"segment_id": s["id"], "quote": s["text"]} for s in case["sources"]]}
                      for case in cases]}


def _key(text: str) -> str:
    return " ".join(text.casefold().split()).rstrip(".")


def _literal(citation: Row, sources: dict[str, Row]) -> bool:
    source = sources.get(citation.get("segment_id", ""))
    quote = citation.get("quote")
    return bool(source and isinstance(quote, str) and quote.strip() and quote in source["text"]
                and citation.get("source_locator", source["locator"]) == source["locator"])


def _cost(data: Row) -> float | None:
    cost = data.get("settled_usd")
    if cost is not None and (type(cost) not in (int, float) or not math.isfinite(cost) or cost < 0):
        raise ValueError("Invalid settled_usd")
    return cost


def evaluate(data: Row) -> Row:
    """Match complete sentences and their evidence together, never keywords alone."""
    origin, cases = corpus()
    notes = data.get("plan", data)["notes"]
    if not isinstance(notes, list):
        raise ValueError("Expected a list of notes")
    sources = {s["id"]: s for case in cases for s in case["sources"]}
    accepted = {_key(text): case for case in cases for text in [" ".join(case["pages"]), *case["paraphrases"]]}
    negatives = {_key(text): case["id"] for case in cases for text in case["errors"]}
    recovered: set[str] = set()
    errors: set[str] = set()
    unsupported: set[str] = set()
    unknown: list[int] = []
    exact = total = pending = 0
    for number, note in enumerate(notes, 1):
        quotes = note["citations"]
        body = note["body_md"]
        if not isinstance(quotes, list) or not isinstance(body, str) or not body.strip():
            raise ValueError("Expected citations and a nonempty note body")
        valid = [c for c in quotes if _literal(c, sources)]
        total += len(quotes)
        exact += len(valid)
        if note.get("review_status") == "pending":
            pending += 1
            continue
        evidence = {(c["segment_id"], c["quote"]) for c in valid}
        for sentence in re.split(r"(?<=\.)\s+", body.strip()):
            key = _key(sentence)
            if key in negatives:
                errors.add(negatives[key])
            elif key in accepted:
                case = accepted[key]
                if all((s["id"], s["text"]) in evidence for s in case["sources"]):
                    recovered.add(case["id"])
                else:
                    unsupported.add(case["id"])
            else:
                unknown.append(number)
    recovered.difference_update(errors)
    cost = _cost(data)
    return {
        "corpus": origin["content_hash"], "ideas": len(cases), "recovered": sorted(recovered),
        "omissions": sorted({c["id"] for c in cases} - recovered - errors - unsupported),
        "errors": sorted(errors), "attribution_errors": int("attribution" in errors),
        "insufficient_evidence": sorted(unsupported), "needs_review": sorted(set(unknown)), "pending": pending,
        "exact_quotes": exact, "total_quotes": total, "quote_fidelity": exact / total if total else None,
        "settled_usd": cost, "usd_per_correct_idea": cost / len(recovered) if cost is not None and recovered else None,
    }


def compare(baseline: Row, candidate: Row) -> Row:
    before, after = evaluate(baseline), evaluate(candidate)
    lost = sorted(set(before["recovered"]) - set(after["recovered"]))
    passed = (len(after["recovered"]) == after["ideas"] and after["quote_fidelity"] == 1
              and not any(after[k] for k in ("errors", "insufficient_evidence", "needs_review", "pending")))
    gained = sorted(set(after["recovered"]) - set(before["recovered"]))
    delta = None
    if before["settled_usd"] is not None and after["settled_usd"] is not None:
        delta = after["settled_usd"] - before["settled_usd"]
    return {"baseline": before, "candidate": after, "lost_ideas": lost, "quality_passed": passed,
            "gained_ideas": gained, "cost_delta_usd": delta,
            "net_saving_usd": -delta if passed and delta is not None else None,
            "marginal_usd_per_gained_idea": delta / len(gained) if passed and gained and delta is not None else None}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--source", action="store_true")
    mode.add_argument("--reference", action="store_true")
    parser.add_argument("plans", nargs="*", type=Path)
    args = parser.parse_args()
    if args.source or args.reference:
        if args.plans:
            parser.error("Choose either export or comparison")
        result = corpus()[0] if args.source else reference()
    else:
        if len(args.plans) != 2:
            parser.error("Provide baseline and candidate JSON files")
        try:
            result = compare(*(json.loads(path.read_text(encoding="utf-8")) for path in args.plans))
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            parser.error(f"Cannot evaluate the supplied reading plans ({type(exc).__name__})")
    print(json.dumps(result, indent=2, allow_nan=False))
    return int(not result.get("quality_passed", True))


if __name__ == "__main__":
    raise SystemExit(main())
