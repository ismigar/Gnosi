"""Keep related objections together without sharing verdicts or evidence."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from backend.domains.llm_wiki.audit_groups import ReviewPassage
from backend.domains.llm_wiki.semantic_context import terms


def ordered(cases: list[ReviewPassage], state: dict[str, Any], size: int) -> list[ReviewPassage]:
    if not state.get("calibrated_reading") or size < 2:
        return cases
    pending = state["pending_audits"]
    topics = {}
    index: dict[str, list[int]] = defaultdict(list)
    for i, case in enumerate(cases):
        if case.occurrence not in pending:
            continue
        words = terms(" ".join(str(n.get("title", "")) for n in case.drafts))
        words.update(terms(str(case.primary.get("text", ""))[:1200]))
        topics[i] = words
        for word in words:
            index[word].append(i)
    # Common vocabulary should not dominate the grouping. Resolve ties in source order.
    remaining = set(topics)
    result: list[ReviewPassage] = []
    for i, words in topics.items():
        if i not in remaining:
            continue
        scores: dict[int, float] = defaultdict(float)
        for word in sorted(words):
            matches = index[word]
            if 1 < len(matches) <= min(64, max(2, len(topics) // 2)):
                for j in matches:
                    if j in remaining and j != i:
                        scores[j] += 1 / len(matches)
        group = [i, *sorted(scores, key=lambda j: (-scores[j], j))[:size - 1]]
        remaining.difference_update(group)
        result.extend(cases[j] for j in group)
    return result
