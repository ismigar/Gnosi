"""Combine bounded, independently validated passage audits without losing edits."""
from __future__ import annotations

from backend.domains.llm_wiki.chunking import record, records
from backend.domains.llm_wiki.reading_batch_recovery import PassageReviewIssue


def merge_audit_answers(answers: list[dict[str, object]], batches: list[list[str]]) -> dict[str, object]:
    first = answers[0]
    changes: list[dict[str, object]] = []
    resolutions: dict[str, object] = {}
    assessments = []
    for answer, batch in zip(answers, batches, strict=True):
        if answer["unresolved_issues"]:
            raise PassageReviewIssue("A bounded source check still has unresolved issues")
        local = record(answer["finding_resolutions"])
        for index in range(len(batch)):
            resolutions[f"issue_{len(resolutions) + 1}"] = local[f"issue_{index + 1}"]
        assessments.append(str(answer["assessment"]))
        for change in records(answer["changes"]):
            if any(row["position"] == change["position"] and row["replacement"] == change["replacement"]
                   for row in changes):
                continue
            if any(row["position"] == change["position"] for row in changes):
                # Includes competing additions at position zero: they may
                # express the same new claim or omit different qualifications.
                raise PassageReviewIssue("The bounded source checks proposed incompatible corrections")
            changes.append(change)
    return {**first, "assessment": " ".join(dict.fromkeys(assessments)),
            "changes": changes, "finding_resolutions": resolutions}
