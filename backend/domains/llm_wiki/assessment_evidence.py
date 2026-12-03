"""Preserve source-bound findings and complete decisions, including interrupted provider responses."""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

from backend.domains.llm_wiki.audit_findings import ReportedAuditIssues, issue_texts
from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.contextual_reading import fingerprint
from backend.domains.llm_wiki.truncated_corrections import _DECODER, _Fields, _plain, _prefix


class AssessmentObjections(ReportedAuditIssues):
    def __init__(self, findings: dict[str, dict[str, Any]]) -> None:
        super().__init__(list(findings))
        self.anchors = findings


def names_coverage(issue: str) -> bool:
    return bool(re.search(r"\b(?:coverage|cobertura|couverture)\b|\breason for omission\b", issue, re.I))


def require_corrections(answer: dict[str, Any], targets: list[dict[str, Any]], positions: list[int | None],
                        coverage: dict[str, Any]) -> None:
    prefix = "The separate assessment requires a correction: "
    issues: dict[str, dict[str, Any]] = {}
    for item in issue_texts(answer.get("unresolved_issues")):
        issues[prefix + item] = ({"coverage": True, "target": coverage} if names_coverage(item) else
                                 {"whole": True, "notes": targets, "coverage_reason": coverage["body"]})
    for row in records(answer.get("decisions")):
        if row.get("status") != "unresolved":
            continue
        number = row.get("note")
        anchor: dict[str, Any] = {}
        scope = ""
        if type(number) is int and 0 <= number <= max(1, len(targets)):
            target = targets[number - 1] if number and targets else coverage
            note = positions[number - 1] if number and positions else None
            cite = row.get("citation")
            citations = target["citations"]
            citation = citations[cite - 1] if type(cite) is int and 0 < cite <= len(citations) else None
            anchor = {"target": target, "coverage": not (number and targets), "original_note": note,
                      "citation": citation, "excerpt": row.get("reading_excerpt")}
            scope = "coverage: " if anchor["coverage"] else f"note_{note}: " if note else f"proposal {fingerprint(target)[:12]}: "
        for reason in issue_texts(row.get("reason")):
            issues[scope + prefix + reason] = anchor
    if issues:
        raise AssessmentObjections(issues)


def check_anchor(finding: str, numbers: set[int], targets: list[dict[str, Any]], coverage: dict[str, Any],
                 anchor: dict[str, Any]) -> bool:
    if anchor.get("whole"):
        return numbers == set(range(len(targets) + 1))
    if anchor.get("coverage") or names_coverage(finding):
        if 0 not in numbers:
            return False
    if not anchor:
        return True
    previous = anchor["target"]
    if anchor["coverage"]:
        return previous != coverage
    if previous in targets:
        return False
    if anchor.get("original_note"):
        return True  # The named retained/reconstructed note is checked separately.
    matching = {i for i, current in enumerate(targets, 1)
                if previous.get("title") == current.get("title") or anchor.get("citation") in current["citations"]}
    return bool(matching & numbers) if matching else 0 in numbers


def _json_text(text: str) -> str:
    text = text.lstrip()
    if text.startswith("```"):
        _, _, text = text.partition("\n")
    return text.lstrip()


def closed_assessment(text: str) -> dict[str, Any] | None:
    raw = _json_text(text).removesuffix("```").strip()
    if not raw:
        return None
    # Both field values may already be closed when delivery loses only the final brace.
    try:
        answer = _plain(_DECODER.decode(raw + "}" if raw.endswith("]") else raw))
    except (ValueError, RecursionError):
        return None
    return answer if isinstance(answer, dict) and set(answer) == {"decisions", "unresolved_issues"} else None


def partial_assessment(text: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Only complete, unambiguous rows can earn credit. Every explicit objection is retained."""
    raw = _json_text(text)
    parsed = _prefix(raw)
    if not isinstance(parsed, _Fields):
        return {}, []
    issues = [v for group in parsed.values_for("unresolved_issues") for v in issue_texts(group)]
    rows = []
    for group in parsed.values_for("decisions"):
        if isinstance(group, list):
            for row in group:
                if isinstance(row, _Fields) and "unresolved" in row.values_for("status"):
                    for reason in row.values_for("reason"):
                        rows.append({**dict(row), "status": "unresolved", "reason": reason})
    closed = closed_assessment(raw)
    complete = records(closed["decisions"]) if closed and closed["unresolved_issues"] == [] else _closed_rows(raw)
    return {"unresolved_issues": issues, "decisions": rows}, complete


def _closed_rows(raw: str) -> list[dict[str, Any]]:
    # Credit a prefix only if global objections are already declared empty, and
    # a real delimiter closes each decision before the interrupted remainder.
    match = re.match(r'^\{\s*"unresolved_issues"\s*:\s*\[\s*\]\s*,\s*"decisions"\s*:\s*\[\s*', raw)
    if not match:
        return []
    remaining = raw[match.end():]
    rows = []
    while remaining:
        try:
            row, end = _DECODER.raw_decode(remaining)
            if not isinstance(row, _Fields):
                return []
            value = _plain(row)
        except (ValueError, RecursionError):
            break
        tail = remaining[end:].lstrip()
        if tail.startswith("]"):
            rows.append(value)
            break
        if not tail.startswith(","):
            break
        rows.append(value)
        remaining = tail[1:].lstrip()
    return rows


def observe_assessment(text: str, envelope: dict[str, Any], validate: Callable[[dict[str, object]], None] | None = None) -> None:
    # Observe before schema validation on every attempt, including the final one.
    from backend.domains.llm_wiki.reading_batch_recovery import IncompleteReadingBatch, PassageReviewIssue

    answer, _ = partial_assessment(text)
    require_corrections(answer, envelope["proposed_notes"], envelope["original_note_positions"],
                        {"body": envelope["coverage"], "citations": envelope["coverage_citations"]})

    if validate:
        try:
            full = json.loads(_json_text(text).removesuffix("```").strip())
        except json.JSONDecodeError as error:
            raw = _json_text(text).rstrip()
            if raw.startswith("{") and (error.msg.startswith("Unterminated string") or error.pos >= len(raw) - 1):
                raise IncompleteReadingBatch(text) from error
            return
        if isinstance(full, dict):
            try:
                validate(full)
            except (AssessmentObjections, IncompleteReadingBatch):
                raise
            except PassageReviewIssue:
                pass  # The governed format-repair path can still repair a single invalid decision.


def incomplete_text(error: Exception) -> str:
    text = getattr(error, "text", "")
    if text:
        return str(text)
    choices = getattr(getattr(error, "completion", None), "choices", [])
    return "".join(str(choice.message.content or "") for choice in choices)
