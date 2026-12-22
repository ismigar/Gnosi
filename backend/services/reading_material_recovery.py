"""Offline material recovery for a reviewed edition. No provider or publication path."""
from __future__ import annotations

from copy import deepcopy
import re
from typing import Any, Callable

from backend.domains.llm_wiki.reading_identity import canonical_hash

Row = dict[str, Any]


def _place(edits: list[Row], unit: Row, pages: dict[int, str]) -> list[Row]:
    """Prefer a reviewed replacement, then the least crowded related note."""
    text = unit["text"].strip()
    if (not text or not unit["citations"] or any(t in text for t in ("\0", "://", "[[", "]]", "<", ">", "[ids:"))
            or re.search(r"^\s*[\[(][\d, ]+[\])]", text)):
        raise ValueError("Invalid material or evidence")
    for cite in unit["citations"]:
        page, quote = cite["page"], cite["quote"]
        if (type(page) is not int or page not in pages or not quote.strip()
                or pages[page].count(quote) != 1):
            raise ValueError("Ambiguous source")
    options = unit["positions"]
    if not options or any(type(i) is not int or not 0 <= i < len(edits) for i in options):
        raise ValueError("Invalid destination")
    before = unit.get("replace", "")
    if before and (not before.strip() or len(options) != 1):
        raise ValueError("Ambiguous replacement")
    choices = []
    for pos in options:
        edit = edits[pos]
        body = edit["body_md"]
        if before and (before not in body or body.find(before) != body.rfind(before)):
            raise ValueError("Stale replacement")
        proposed = body.replace(before, text, 1) if before else body.rstrip() + " " + text
        if len(proposed) > 1250 or proposed == body:
            continue
        citations = list(edit["citations"])
        for cite in unit["citations"]:
            if cite not in citations:
                citations.append(cite)
        shared = len({c["page"] for c in edit["citations"]} & {c["page"] for c in unit["citations"]})
        choices.append(dict(pos=pos, shared=shared, body=proposed, citations=citations))
    return sorted(choices, key=lambda a: (-a["shared"], len(a["body"]), a["pos"]))


def _insert(edits: list[Row], choice: Row) -> None:
    edits[choice["pos"]].update(body_md=choice["body"], citations=deepcopy(choice["citations"]),
                                reason="Source-bound material recovery")


def recover(edition: Row, origin: Row, plan: Row, validate: Callable[[Row], Row],
            screen: Callable[[Row], str]) -> Row:
    """Select reviewed variants. The full edition and retention gates always have veto power."""
    if canonical_hash(edition) != plan["before"] or canonical_hash(origin) != edition["origin_hash"]:
        raise ValueError("Stale edition")
    pages = {s["locator"]["page"]: s["text"] for s in origin["segments"]}
    if len(pages) != len(origin["segments"]):
        raise ValueError("Ambiguous pages")
    trial, draft = deepcopy(edition), deepcopy(edition)
    seen: set[str] = set()
    attempted = []
    spans: dict[int, list[tuple[int, int]]] = {}
    for unit in plan["units"]:
        ids = unit["ideas"]
        if unit.get("replace"):
            pos, = unit["positions"]
            if type(pos) is not int or not 0 <= pos < len(edition["edits"]):
                raise ValueError("Invalid replacement position")
            source, old = edition["edits"][pos]["body_md"], unit["replace"]
            start = source.find(old)
            end = start + len(old)
            if (start < 0 or source.find(old, start + 1) >= 0
                    or any(start < b and a < end for a, b in spans.setdefault(pos, []))):
                raise ValueError("Replacement is not unique in the original")
            spans[pos].append((start, end))
        if (not ids or not all(isinstance(i, str) and i.strip() for i in ids)
                or len(set(ids)) != len(ids) or seen.intersection(ids)):
            raise ValueError("Repeated or missing idea")
        seen.update(ids)
        attempt = dict(ideas=ids, status="length")
        attempted.append(attempt)
        placed = False
        for variant in [unit, *unit.get("alternatives", [])]:
            if (variant["ideas"] != ids or variant["positions"] != unit["positions"]
                    or variant.get("replace") != unit.get("replace")):
                raise ValueError("Displaced alternative")
            if not placed:
                choices = _place(draft["edits"], variant, pages)
                if choices:
                    _insert(draft["edits"], choices[0])
                    attempt["draft_position"] = choices[0]["pos"]
                    placed = True
            if attempt["status"] == "candidate":
                if placed:
                    break
                continue
            for choice in _place(trial["edits"], variant, pages):
                pos = choice["pos"]
                candidate = deepcopy(trial["edits"])
                _insert(candidate, choice)
                veto = screen(deepcopy(candidate[pos]))
                if not isinstance(veto, str) or veto in {"candidate", "validated"}:
                    raise ValueError("Missing validation")
                if veto:
                    attempt["status"] = veto
                    continue
                trial["edits"] = candidate
                attempt.update(status="candidate", position=pos, addition=variant["text"].strip())
                break
    if seen != set(plan["required"]) or len(seen) != len(plan["required"]):
        raise ValueError("Incomplete coverage plan")

    for row in attempted:
        if row["status"] == "candidate" and row["addition"] not in trial["edits"][row["position"]]["body_md"]:
            raise ValueError("Lost material")

    def check(value: Row) -> Row:
        checks = validate(deepcopy(value))
        if (checks["edition_hash"] != canonical_hash(value) or checks["automatic_approval"] is not False
                or not isinstance(checks["issues"], list) or not isinstance(checks["lost"], list)):
            raise ValueError("Unbound validation")
        return checks

    checks = check(trial)
    rejected = {}
    if checks["issues"] or checks["lost"]:
        # Retry complete notes in isolation, always checking the cumulative edition.
        original = deepcopy(edition)
        checks = check(original)
        if checks["issues"] or checks["lost"]:
            raise ValueError("Invalid baseline")
        for pos, edit in enumerate(trial["edits"]):
            if edit == original["edits"][pos]:
                continue
            candidate = deepcopy(original)
            candidate["edits"][pos] = edit
            test = check(candidate)
            if test["issues"] or test["lost"]:
                rejected[pos] = dict(issues=test["issues"], lost=test["lost"])
            else:
                original, checks = candidate, test
        trial = original
    for row in attempted:
        if row["status"] == "candidate":
            row["status"] = "rejected" if row["position"] in rejected else "validated"
    return dict(edition=trial, attempts=attempted, rejected=rejected,
                validation=checks, draft=draft, automatic_approval=False)
