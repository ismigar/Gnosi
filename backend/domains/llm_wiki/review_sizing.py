"""Plan complete review groups without dropping originals or citation anchors."""
from __future__ import annotations

from backend.domains.llm_wiki.chunking import encoded, record, records


def response_group_size(entries: list[dict[str, object]]) -> int:
    """Estimate a full rewrite per note plus review findings and reasoning."""
    if len(entries) < 2:
        return len(entries)
    size, cost = 1, 960
    for index, entry in enumerate(entries, 1):
        cost += rewrite_cost(entry)
        if cost <= review_output_limit(index):
            size = index
        elif cost > 16384:
            break
    return size


def review_output_limit(count: int) -> int:
    if count == 1:
        return 8192
    return 4096 if 2 <= count <= 4 else 8192 if 5 <= count <= 10 else 16384


def rewrite_cost(entry: dict[str, object]) -> int:
    note = record(entry.get("note"))
    quotes = note.get("quotes")
    links = len(records(note.get("citations"))) + (len(quotes) if isinstance(quotes, list) else 0)
    issues = entry.get("validation_issues")
    observations = entry.get("prior_observations")
    # UTF-8 bytes are conservative for long multilingual bodies. Keep the
    # complete payload; this forecast only decides where to break the batch.
    cost = 160 + len(encoded(note).encode()) // 3 + 48 * links
    cost += sum(100 * len(v) for v in (issues, observations) if isinstance(v, list))
    return cost
