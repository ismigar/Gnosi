"""Offline regression comparison for the synthetic English reading corpus.

Run python -m scripts.reading_fidelity --source to get the input origin. Use
--reference for the literal positive control. Compare two exported plans with
python -m scripts.reading_fidelity baseline.json candidate.json. Supply the
settled cost as the optional top-level settled_usd field beside notes or plan.
Use the same corpus and language for both runs. Exit 1 flags a quality loss or
unrecognized prose for review. The controls measure these specific claims only.
Add --library to export or compare the Catalan six-genre suite. OCR cases are
synthetic transcriptions and do not test physical page recognition.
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


def corpus(library: bool = False) -> tuple[Row, list[Row]]:
    cases = json.loads(FIXTURE.read_text(encoding="utf-8"))
    if library:
        rows = json.loads(FIXTURE.with_name("reading_library.json").read_text(encoding="utf-8"))
        cases = [dict(genre=g, id=k, pages=[text], paraphrases=[paraphrase], errors=[error])
                 for g, k, text, paraphrase, error in rows]
    pages = [page for case in cases for page in case["pages"]]
    origin = finalize_origin({"kind": "text", "label": "Reading library v1" if library else "Reading fidelity v1", "input_order": 0,
                              "segments": [{"text": page, "locator": {"page": i}} for i, page in enumerate(pages, 1)]})
    segments = iter(records(origin["segments"]))
    for case in cases:
        case["sources"] = [next(segments) for _ in case["pages"]]
    return origin, cases


def reference(library: bool = False) -> Row:
    _, cases = corpus(library)
    return {"completed": True, "reviewed": True, "usage_complete": True, "settled": True,
            "coverage": {"completed": True}, "provider": "fixture", "tariff": "fixture", "profile": "fixture",
            "model": "fixture", "language": "reference", "cache": "cold", "granularity": "balanced",
            "resume": False, "source_hash": corpus(library)[0]["content_hash"],
            "notes": [{"title": case["id"], "body_md": " ".join(case["pages"]),
                       "source_segment_id": case["sources"][0]["id"],
                       "citations": [{"segment_id": s["id"], "quote": s["text"]} for s in case["sources"]]}
                      for case in cases]}


def _key(text: str) -> str:
    # Numeric statements may contain case-sensitive measurement prefixes.
    normalized = text if any(c.isnumeric() for c in text) else text.casefold()
    return " ".join(normalized.split()).rstrip(".")


def _literal(citation: Row, sources: dict[str, Row]) -> bool:
    source = sources.get(citation.get("segment_id", ""))
    quote = citation.get("quote")
    return bool(source and isinstance(quote, str) and quote.strip() and quote in source["text"]
                and all(citation.get(k, source["locator"]) == source["locator"] for k in ("locator", "source_locator")))


def _cost(data: Row) -> float | None:
    cost = data.get("settled_usd")
    if cost is not None and (type(cost) not in (int, float) or not math.isfinite(cost) or cost < 0):
        raise ValueError("Invalid settled_usd")
    return cost


def _metadata(data: Row, accepted: Row, negatives: Row) -> Row:
    """Compare visible components by supported ideas, including the managed thesis."""
    from backend.domains.llm_wiki.resource_thesis import OPEN, CLOSE, extract
    contents: dict[str, set[str]] = {}
    unknown, errors = set(), set()
    for row in [data, data.get("plan", {})]:
        if row.get("source_limitations"):
            unknown.add("source_limitations")
        fields = {k: row[k] for k in ("summary", "thesis") if k in row}
        summary = fields.get("summary")
        if isinstance(summary, str) and (OPEN in summary or CLOSE in summary):
            lines = extract(summary)
            if not lines:
                errors.add("thesis")
            else:
                fields["summary"] = summary.partition(OPEN)[0]
                fields["resource-thesis"] = "\n".join(lines)
        for field, value in fields.items():
            name = "thesis" if field == "resource-thesis" else field
            ids = contents.setdefault(name, set())
            if not isinstance(value, str) or not value.strip():
                errors.add(name)
                continue
            for sentence in re.split(r"(?<=[.!?])\s+|\n+", value.strip()):
                key = _key(sentence)
                if key in accepted:
                    ids.add(accepted[key]["id"])
                elif key in negatives:
                    errors.add(name)
                else:
                    unknown.add(name)
    return {"metadata_ideas": {k: sorted(v) for k, v in contents.items()},
            "metadata_review": sorted(unknown), "metadata_errors": sorted(errors)}


def _judge(note: Row, valid: list[Row], accepted: Row, negatives: Row) -> tuple[list[str], set[str], set[str], bool]:
    """Track recovered body text separately from the validity of the whole note."""
    evidence = {(c["segment_id"], c["quote"]) for c in valid}
    found: list[str] = []
    errors: set[str] = set()
    unsupported: set[str] = set()
    unknown = bool(note.get("source_limitations"))
    for sentence in re.split(r"(?<=\.)\s+", note["body_md"].strip()):
        key = _key(sentence)
        if key in negatives:
            errors.add(negatives[key])
        elif key in accepted:
            case = accepted[key]
            title = note.get("title")
            titles = [case["id"], *case["pages"], *case["paraphrases"], " ".join(case["pages"])]
            if not isinstance(title, str) or _key(title) not in {_key(t) for t in titles}:
                unknown = True
            if (note.get("source_segment_id") == case["sources"][0]["id"]
                    and all((s["id"], s["text"]) in evidence for s in case["sources"])):
                found.append(case["id"])
            else:
                unsupported.add(case["id"])
        else:
            unknown = True
    return found, errors, unsupported, unknown


def _eligible(data: Row) -> bool:
    for row in (data, data.get("plan", {})):
        coverage = row.get("coverage")
        if isinstance(coverage, dict) and coverage.get("completed") is not True:
            return False
        if any(row.get(k) for k in ("pending_review_titles", "unsettled", "warnings", "pending_notes", "pending_passages", "omitted_notes",
                                   "published_with_warnings", "reserved_usd", "error", "operator_published")):
            return False
        if row.get("quality_status", "validated") != "validated":
            return False
        if any(row.get(k, True) is not True for k in ("completed", "reviewed", "usage_complete", "settled", "review_completed")):
            return False
    return True


def _comparable(a: Row, b: Row, digest: str) -> bool:
    x, y = ({**row.get("plan", {}), **row} for row in (a, b))
    experiment = x.get("experiment_variable")
    if experiment != y.get("experiment_variable") or experiment not in (None, "model"):
        return False
    for row in (x, y):
        if not isinstance(row.get("coverage"), dict) or row["coverage"].get("completed") is not True:
            return False
        if row.get("settled") is not True or not all(row.get(k) for k in ("provider", "tariff", "profile")):
            return False
        if row.get("source_hash") != digest or not all(row.get(k) is True for k in ("completed", "reviewed", "usage_complete")):
            return False
        if type(row.get("resume")) is not bool or not all(row.get(k) for k in ("model", "language", "granularity", "cache")):
            return False
    return all(x.get(k) == y.get(k) for k in ("model", "provider", "review_model", "language", "granularity",
                                              "cache", "resume", "tariff", "profile") if k != experiment)


def evaluate(data: Row, library: bool = False) -> Row:
    """Match complete sentences and their evidence together, never keywords alone."""
    origin, cases = corpus(library)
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
    exact = total = pending = duplicates = 0
    metadata = _metadata(data, accepted, negatives)
    validated: set[str] = set()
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
        found, wrong, insufficient, unclear = _judge(note, valid, accepted, negatives)
        errors.update(wrong)
        unsupported.update(insufficient)
        if unclear:
            unknown.append(number)
        if not (unclear or wrong or insufficient) and len(valid) == len(quotes):
            validated.update(found)
        for idea in found:
            duplicates += int(idea in recovered)
            recovered.add(idea)
    validated.difference_update(errors)
    recovered.difference_update(errors)
    cost = _cost(data)
    complete = (_eligible(data) and len(validated) == len(cases) and exact == total
                and not (unknown or pending or errors or unsupported or metadata["metadata_errors"] or metadata["metadata_review"]))
    return {
        **metadata, "book_validated": complete, "validated": sorted(validated),
        "validated_genres": genre_scores(cases, validated, errors),
        "duplicates": duplicates, "genres": genre_scores(cases, recovered, errors),
        "corpus": origin["content_hash"], "ideas": len(cases), "recovered": sorted(recovered),
        "omissions": sorted({c["id"] for c in cases} - recovered - errors - unsupported),
        "errors": sorted(errors), "attribution_errors": len(errors & {"attribution", "atribucio"}),
        "insufficient_evidence": sorted(unsupported), "needs_review": sorted(set(unknown)), "pending": pending,
        "exact_quotes": exact, "total_quotes": total, "quote_fidelity": exact / total if total else None,
        "settled_usd": cost,
        "usd_per_recovered_idea": cost / len(recovered) if cost is not None and recovered else None,
        "usd_per_correct_idea": cost / len(validated) if cost is not None and validated else None,
    }


def genre_scores(cases: list[Row], recovered: set[str], errors: set[str]) -> Row:
    genres = sorted({c["genre"] for c in cases if "genre" in c})
    result = {}
    for genre in genres:
        ids = {c["id"] for c in cases if c.get("genre") == genre}
        result[genre] = dict(ideas=len(ids), correct=len(ids & recovered), errors=len(ids & errors))
    return result


def compare(baseline: Row, candidate: Row, *, library: bool = False) -> Row:
    before, after = evaluate(baseline, library), evaluate(candidate, library)
    lost = sorted(set(before["validated"]) - set(after["validated"]))
    missing = {field: sorted(set(ids) - set(after["metadata_ideas"].get(field, [])))
               for field, ids in before["metadata_ideas"].items()
               if field not in after["metadata_ideas"] or not set(ids) <= set(after["metadata_ideas"][field])}
    comparable = not (before["metadata_review"] or before["metadata_errors"])
    if missing:
        after["book_validated"] = False
    passed = comparable and after["book_validated"] and after["duplicates"] <= before["duplicates"]
    gained = sorted(set(after["validated"]) - set(before["validated"]))
    delta = None
    if before["settled_usd"] is not None and after["settled_usd"] is not None:
        delta = after["settled_usd"] - before["settled_usd"]
    matched = _comparable(baseline, candidate, before["corpus"]) and _eligible(baseline) and _eligible(candidate)
    if not matched:
        delta = None
    return {"cost_comparable": matched and delta is not None, "missing_metadata": missing, "baseline": before, "candidate": after, "lost_ideas": lost, "quality_passed": passed,
            "gained_ideas": gained, "cost_delta_usd": delta,
            "net_saving_usd": -delta if passed and before["book_validated"] and delta is not None else None,
            "marginal_usd_per_gained_idea": delta / len(gained) if passed and gained and delta is not None else None}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--source", action="store_true")
    mode.add_argument("--reference", action="store_true")
    parser.add_argument("plans", nargs="*", type=Path)
    args = parser.parse_args()
    if args.source or args.reference:
        if args.plans:
            parser.error("Choose either export or comparison")
        result = corpus(args.library)[0] if args.source else reference(args.library)
    else:
        if len(args.plans) != 2:
            parser.error("Provide baseline and candidate JSON files")
        try:
            result = compare(*(json.loads(path.read_text(encoding="utf-8")) for path in args.plans), library=args.library)
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            parser.error(f"Cannot evaluate the supplied reading plans ({type(exc).__name__})")
    print(json.dumps(result, indent=2, allow_nan=False))
    return int(not result.get("quality_passed", True))


if __name__ == "__main__":
    raise SystemExit(main())
