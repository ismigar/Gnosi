"""Escalate from the measured error rate within a chapter and passage type."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.contextual_reading import fingerprint
from backend.domains.llm_wiki.review_selection import passage_key
from backend.domains.llm_wiki.source_structure import section_path

Row = dict[str, Any]


def _windows(chunks: list[Row]) -> dict[tuple[object, str], int]:
    """Stable local neighbourhoods for sources without native chapter boundaries."""
    counts: dict[str, int] = defaultdict(int)
    windows = {}
    for chunk in chunks:
        owner = str(chunk.get("origin_id", ""))
        for source in records(chunk.get("segments")):
            if not section_path(source.get("locator")):
                windows[chunk.get("id"), passage_key(source)] = counts[owner] // 24
                counts[owner] += 1
    return windows


def _group(chunk: Row, source: Row, written: bool, windows: dict[tuple[object, str], int]) -> tuple[str, str]:
    chapter = section_path(source.get("locator"))[:1]
    if not chapter and windows:
        chapter = [{"window": windows.get((chunk.get("id"), passage_key(source)))}]
    kind = "omitted" if not written else "numeric" if any(c.isdigit() for c in str(source.get("text"))) else "prose"
    return fingerprint([chunk.get("origin_id"), chapter]), kind


def expand(state: Row, reviewed: list[tuple[Row, Row]], cases: list[Any], accepted: Row,
           controls: set[str], chunks: list[Row] | None = None) -> bool:
    windows = _windows(chunks or [c for c, _ in reviewed]) if state.get("precise_review") else {}
    stats: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0, 0])
    done = set()
    changed = False
    for case in cases:
        key = passage_key(case.primary)
        done.add(key)
        result = accepted.get(case.occurrence)
        changes = records(result[0].get("changes")) if result else []
        defect = not result or bool(changes or result[1])
        if defect and key in controls and not state.get("risk_expanded"):
            state["risk_expanded"] = changed = True
        counters = stats[_group(case.chunk, case.primary, bool(case.drafts), windows)]
        counters[0] += 1
        counters[1] += int(defect)
        counters[2] += int(not result or any(c.get("position") == 0 for c in changes))
    if not state.get("reading_efficiency"):
        return changed
    state["audit_strata"] = [dict(chapter=chapter, kind=kind, checked=n, defects=d, severe=s)
                             for (chapter, kind), (n, d, s) in stats.items()]
    candidates: dict[tuple[str, str], list[str]] = defaultdict(list)
    for chunk, plan in reviewed:
        written = {n["source_segment_id"] for n in records(plan.get("notes"))}
        for source in records(chunk.get("segments")):
            key = passage_key(source)
            if key not in done:
                candidates[_group(chunk, source, source["id"] in written, windows)].append(key)
    extra = set(state.get("adaptive_passages", []))
    previous = len(extra)
    severe = {group[1] for group, (_, _, count) in stats.items() if count}
    for group, keys in candidates.items():
        checked, defects, critical = stats.get(group, [0, 0, 0])
        if critical or (defects >= 2 and defects * 4 >= checked):
            extra.update(keys)
        elif group[1] in severe or defects:
            # One additional control per 12 similar passages. Keep the sample
            # fixed across restarts rather than drawing a new one on each run.
            ranked = sorted(keys, key=lambda k: fingerprint(["stratum", k]))
            need = max(1, (len(keys) + 11) // 12) - sum(k in extra for k in keys)
            if need > 0 and not state.get("adaptive_sampled", {}).get(str(group)):
                extra.update(ranked[:need])
                state.setdefault("adaptive_sampled", {})[str(group)] = True
    state["adaptive_passages"] = sorted(extra)
    return changed or len(extra) > previous
