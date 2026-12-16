"""Describe pending checks using only the matching saved reading and source."""
from typing import Any

from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.review_selection import passage_occurrence


def pending_passages(saved: dict[str, Any], chunks: list[dict[str, object]],
                     outstanding: set[str]) -> list[dict[str, object]]:
    """Match by occurrence, since several sources can have the same page number."""
    pending: dict[str, dict[str, Any]] = {key: {} for key in outstanding}
    for group in (saved.get("pending_review_groups") or {}).values():
        for key, locator in (group.get("passages") or {}).items():
            pending[key] = {"locator": locator, "reason": group.get("reason")}
    pending.update(saved.get("pending_audits") or {})
    if not pending:
        return []
    result: list[dict[str, object]] = []
    for number, chunk in enumerate(chunks, 1):
        for segment in records(chunk.get("segments")):
            item = pending.pop(passage_occurrence(chunk, segment), None)
            if item is not None:
                result.append(_detail(item, segment, number))
    result.extend(_detail(item, {}, None) for item in pending.values())
    return result


def _detail(item: dict[str, Any], segment: dict[str, object], number: int | None) -> dict[str, object]:
    location = segment.get("locator") or item.get("locator") or {}
    text = str(segment.get("text") or "").strip()
    detail: dict[str, object] = {
        "fragment": str(number or item.get("chunk_id") or ""),
        "excerpt": text[:320] + ("…" if len(text) > 320 else ""),
        "reason": str(item.get("reason") or " ".join(item.get("audit_findings") or [])).strip(),
    }
    if isinstance(location, dict):
        for field in ("page", "paragraph", "section"):
            if isinstance(location.get(field), (str, int)):
                detail[field] = str(location[field])
    return detail
