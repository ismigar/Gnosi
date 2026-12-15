"""Soft reading units within a printed heading. Never modify evidence locators."""
from __future__ import annotations

import re
from itertools import groupby
from typing import Any

from backend.domains.llm_wiki.chunking import encoded, records
from backend.domains.llm_wiki.reading_hierarchy import Chunk, route

_LABEL = re.compile(r"^([^\n.!?;:—–]{3,76}?)(?:\s+|\.\s*)[—–]\s+(\S)")
_RULE = (" Read each implicit_subsection range of one-based primary passages together under its printed "
         "parent. Labels are navigation hints only. Verify against the text, connect examples to the rule "
         "across boundaries and keep independent criteria separate.")


def _index(chunks: list[Chunk]) -> dict[tuple[object, int], tuple[int, str]]:
    result = {}
    unit = 0
    for parent, group in groupby(chunks, route):
        if len(parent) < 2:
            continue
        passages = [(c["id"], i, str(s["text"]).strip()) for c in group
                    for i, s in enumerate(records(c["segments"]))]
        labels = {j: m[1].strip() for j, (_, _, text) in enumerate(passages)
                  if (m := _LABEL.match(text)) and m[1][0].isupper() and m[2].isupper()
                  and len(m[1].split()) <= 10}
        if len(set(labels.values())) < 3:
            continue
        title = ""
        for j, (chunk, index, _) in enumerate(passages):
            if j in labels:
                title = labels[j]
                unit += 1
            if title:
                result[chunk, index] = (unit, title)
    return result


def orient_units(engine: Any, selected: list[Chunk], payload: dict[str, Any], spare: int) -> None:
    if spare <= 0:
        return
    if not hasattr(engine, "_implicit_sections"):
        engine._implicit_sections = _index(engine.reader.chunks)
    positions = [engine._implicit_sections.get((c["id"], i))
                 for c in selected for i, _ in enumerate(records(c["segments"]))]
    ranges = []
    first = 1
    for entry, grouped in groupby(positions):
        last = first + len(list(grouped)) - 1
        if entry:
            ranges.append([first, last, entry[1]])
        first = last + 1
    if ranges and engine.deps.count_tokens(encoded({"implicit_subsection": ranges}) + _RULE) <= spare:
        payload["implicit_subsection"] = ranges
        payload["instruction"] += _RULE
