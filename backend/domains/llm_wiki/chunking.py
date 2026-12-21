"""Structure-aware, bounded primary chunks with separately labelled neighbours."""

from __future__ import annotations

import json
import re
from collections.abc import Callable

from backend.domains.vault.registry.records import is_record
from backend.utils.open_values import integer_value


# Bound generation work independently of a model's input context capacity.
# Every source passage still participates; larger documents produce more
# durable plans instead of one unbounded response per chapter.
MAX_READING_CHUNK_TOKENS = 8_192


def reading_chunk_budget(input_budget: int) -> int:
    return min(MAX_READING_CHUNK_TOKENS, input_budget // 5)


def record(value: object) -> dict[str, object]:
    return {str(key): item for key, item in value.items()} if is_record(value) else {}


def records(value: object) -> list[dict[str, object]]:
    return [record(item) for item in value if is_record(item)] if isinstance(value, list) else []


def encoded(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


class _OversizeLocator(RuntimeError):
    """The full locator and one character cannot fit this window."""


def split_segment(
    segment: dict[str, object], budget: int, count: Callable[[str], int]
) -> list[dict[str, object]]:
    text = str(segment.get("text") or "")
    if count(encoded(segment)) <= budget:
        return [segment]
    parts: list[dict[str, object]] = []
    start = 0
    offset = integer_value(record(segment.get("locator")).get("char_start") or 0)
    while start < len(text):
        low, high = start + 1, len(text)

        def part(end: int) -> dict[str, object]:
            return {
                **segment,
                "text": text[start:end],
                "locator": {
                    **record(segment.get("locator")),
                    "char_start": offset + start,
                    "char_end": offset + end,
                },
            }

        if count(encoded(part(low))) > budget:
            raise _OversizeLocator("A source locator exceeds the reading context budget")
        while low < high:
            mid = (low + high + 1) // 2
            if count(encoded(part(mid))) <= budget:
                low = mid
            else:
                high = mid - 1
        end = low
        if end < len(text):
            # Prefer sentence/line boundaries, then word boundaries, before a hard cut.
            window = text[start:end]
            boundaries = [match.end() for match in re.finditer(r"[.!?]\s+|\n+", window)]
            if not boundaries:
                boundaries = [match.end() for match in re.finditer(r"\s+", window)]
            if boundaries and boundaries[-1] >= len(window) // 2:
                end = start + boundaries[-1]
        parts.append(part(end))
        start = end
    return parts


def _section(segment: dict[str, object]) -> str:
    locator = record(segment.get("locator"))
    path = records(locator.get("section_path"))
    if path:
        # A title can recur in different parts of a document.
        return "/".join(str(node.get("key")) for node in path)
    return str(locator.get("section") or locator.get("chapter") or "")


def section_material(segments: list[dict[str, object]]) -> tuple[dict[str, object], list[dict[str, object]]]:
    """Factor an identical deep heading path out of consecutive transport records."""
    if len(segments) < 2:
        return {}, segments
    path = record(segments[0].get("locator")).get("section_path")
    if not isinstance(path, list) or len(path) < 2 or any(
        record(s.get("locator")).get("section_path") != path for s in segments[1:]
    ):
        return {}, segments
    return {"section_path": path}, [
        {**s, "locator": {k: v for k, v in record(s.get("locator")).items() if k != "section_path"}}
        for s in segments
    ]


def _delivery(segments: list[dict[str, object]]) -> str:
    shared, items = section_material(segments)
    return encoded({**shared, "segments": items} if shared else items)


def _previews(neighbours: list[dict[str, object]], index: int, limit: int,
              count: Callable[[str], int]) -> list[dict[str, object]]:
    previews = []
    for i, segment in enumerate(neighbours):
        # A long ancestry may alone exceed the optional preview. Its
        # primary still carries the original, complete locator and text.
        try:
            previews.append(split_segment(segment, limit, count)[-1 if i == 0 and index else 0])
        except _OversizeLocator:
            continue
    return previews


def reading_chunks(
    origins: list[dict[str, object]], *, budget: int, count: Callable[[str], int]
) -> list[dict[str, object]]:
    chunks: list[dict[str, object]] = []
    for origin in origins:
        local: list[dict[str, object]] = []
        current: list[dict[str, object]] = []
        current_encoded: list[str] = []

        def flush() -> None:
            nonlocal current, current_encoded
            if current:
                local.append(
                    {
                        "id": f"chunk-{len(chunks) + len(local) + 1}",
                        "origin_id": origin["origin_id"],
                        **({"visual_revision": [s.get("page_revision") or origin["_annotation_pdf_sha256"]
                                                  for s in current]} if origin.get("_annotation_pdf_sha256") else {}),
                        "origin_label": origin.get("label", ""),
                        "kind": origin.get("kind", ""),
                        "section": str(record(current[0].get("locator")).get("section")
                                       or record(current[0].get("locator")).get("chapter") or ""),
                        "segments": current,
                    }
                )
                current = []
                current_encoded = []

        for raw in records(origin.get("segments")):
            for segment in split_segment(raw, max(256, budget - 512), count):
                seg_encoded = encoded(segment)
                if current and (
                    _section(segment) != _section(current[-1])
                    or count(_delivery(current + [segment])) > budget - 256
                    # The preflight validates full locators before quote binding.
                    or count("[" + ",".join((*current_encoded, seg_encoded)) + "]") > 2 * budget
                ):
                    flush()
                current.append(segment)
                current_encoded.append(seg_encoded)
        flush()
        for index, chunk in enumerate(local):
            neighbours = []
            if index:
                neighbours.append(records(local[index - 1]["segments"])[-1])
            if index + 1 < len(local):
                neighbours.append(records(local[index + 1]["segments"])[0])
            # Full original ids/locators are retained even for bounded previews.
            chunk["context_segments"] = _previews(neighbours, index, max(256, budget // 4), count)
        chunks.extend(local)
    return chunks
