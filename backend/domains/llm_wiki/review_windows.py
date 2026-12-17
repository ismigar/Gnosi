"""Review limits for persisted ranges, page layouts and partial retries."""
from typing import Any


def layout_range_end(start: int, stop: int, pages: dict[int, tuple[str, int]]) -> int:
    first = pages.get(start)
    allowed: set[int] = set()
    for pos in range(start, stop):
        current = pages.get(pos)
        if current == first:
            continue
        if current is None or first is None or current[0] != first[0]:
            return pos
        allowed.add(current[1])
        if len(allowed) >= 4:
            return pos
    return stop


def review_capacity(state: dict[str, Any], offset: int, count: int) -> int:
    """Bound retries to the failed interval, including across a restart."""
    limits = state.get("review_range_limits", {})
    cap: int = min(count - offset, state.get("review_size_limit", count))
    boundaries = state.get("review_boundaries", {})
    if boundaries:
        cap = min(cap, boundaries.get(str(offset), cap))
        cap = next((i for i in range(1, cap) if str(offset + i) in boundaries), cap)
    local = limits.get(str(offset))
    if local is not None:
        cap = min(cap, local)
    if not limits:
        return cap
    for position in range(offset + 1, offset + cap):
        if limits.get(str(position)) != local:
            return position - offset
    return cap


def localize_legacy_limit(state: dict[str, Any], count: int) -> None:
    """Old PDF runs could apply a single difficult note's limit to the entire book."""
    if (state.get("review_size_limit") != 1 or not state.get("pdf_review_revisions")
            or not any(size > 1 for size in state.get("reviewed_ranges", {}).values())):
        return
    # Retain the previous grouping for unfinished findings and evidence rounds.
    # An old rejected parent can overlap several already accepted children.
    limits = state.setdefault("review_range_limits", {})
    for field in ("pending_review_groups", "evidence_round_findings"):
        for item in state.get(field, {}).values():
            start = item["offset"]
            for position in range(max(0, start), min(count, start + item["size"])):
                limits[str(position)] = 1
    del state["review_size_limit"]
