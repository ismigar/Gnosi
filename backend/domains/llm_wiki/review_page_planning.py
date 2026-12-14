"""Plan page-aligned verification and complete, bounded original evidence."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
import re
from typing import Any

from backend.domains.llm_wiki.chunking import encoded, record, records
from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key

_PAGE = re.compile(r"\b(?:pp?|pàg(?:ina)?s?|pág(?:ina)?s?|pages?)\.?\s+(\d{1,5})\b", re.I)
_STOPS = (".", "?", "!", "…", "»", "”", '"')


def scanned_prose(text: str, images: list[tuple[str, int, int]], width: float, height: float) -> bool:
    """A full-page scan with a substantial, regular prose layer. Never an OCR guarantee."""
    if len(images) != 1 or min(width, height) <= 0:
        return False
    _, w, h = images[0]
    if min(w, h) < 480 or abs((w / h) / (width / height) - 1) > .06:
        return False
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return (len(lines) >= 12 and len(text) >= 700 and text.count(" ") >= 90
            and not re.search(r"[\ufffd\ufffe\x00=∑∫√|]|\d{3}\s+\d{3}|\S[ \t]{4,}\S", text)
            and sum(c.isalpha() for c in text) > .71 * len(text)
            and sum(len(line) >= 36 for line in lines) >= .7 * len(lines))


def page_boundary(start: int, end: int, pages: dict[int, tuple[str, int]]) -> int:
    """Avoid separating the first note of the following page from its siblings."""
    if start not in pages or end not in pages or pages.get(end - 1) != pages[end]:
        return end
    cut = end - 1
    while cut > start and pages.get(cut - 1) == pages[end]:
        cut -= 1
    return cut if cut > start else end


def anticipated_pages(primaries: list[dict[str, object]]) -> set[tuple[str, int]]:
    targets: set[tuple[str, int]] = set()
    for primary in primaries:
        label = str(primary.get("origin_label") or "")
        page = record(primary.get("locator")).get("page")
        if type(page) is not int or page < 1:
            continue
        text = str(primary.get("text", "")).strip()
        targets.update((label, int(match)) for match in _PAGE.findall(text)[:3])
        if text and not text.endswith(_STOPS):
            targets.add((label, page + 1))
        if text[:1].islower():
            targets.add((label, page - 1))
    return targets


def review_sources(chunks: list[dict[str, object]], originals: list[dict[str, object]],
                   targets: list[Any], entries: list[dict[str, object]],
                   count: Callable[[str], int], limit: int, rank: Callable[..., list[dict[str, object]]], *,
                   disputed: bool = False) -> list[dict[str, object]]:
    present = {segment_source_key(s) for target in targets for s in target[4]}
    nearby = neighbouring_pages(chunks, targets[0], count, limit * 3 // 4) if disputed and len(targets) == 1 else []
    present.update(segment_source_key(s) for s in nearby)
    wanted = anticipated_pages([target[3] for target in targets])
    owners: dict[str, set[str]] = defaultdict(set)
    for chunk in chunks:
        owners[str(chunk.get("origin_label") or "")].add(str(chunk.get("origin_id")))
    candidates = [s for s in originals if segment_source_key(s) not in present]
    groups: dict[tuple[str, int], list[dict[str, object]]] = defaultdict(list)
    for segment in candidates:
        label = str(segment.get("origin_label") or "")
        page = record(segment.get("locator")).get("page")
        if type(page) is int and (label, page) in wanted and len(owners[label]) == 1:
            groups[label, page].append(segment)
    # A disputed singleton can reserve three quarters for surrounding originals.
    selected = list(nearby)
    for group in groups.values():
        if count(encoded([*selected, *group])) <= limit // 2:
            selected.extend(group)
    available = [s for s in candidates if s not in selected]
    remaining = limit - count(encoded(selected)) if selected else limit
    matches = rank(available, encoded(entries), count, remaining)
    return [*selected, *matches]


def neighbouring_pages(chunks: list[dict[str, object]], target: Any,
                       count: Callable[[str], int], limit: int) -> list[dict[str, object]]:
    """Prioritize complete page groups on a disputed PDF note, even across a table."""
    chunk, primary = chunks[target[0]], target[3]
    label, origin = chunk.get("origin_label"), chunk.get("origin_id")
    page = record(primary.get("locator")).get("page")
    if (chunk.get("kind") != "pdf" or not origin or not label or type(page) is not int or page < 1
            or any(c.get("origin_label") == label and c.get("origin_id") != origin for c in chunks)):
        return []
    present = {segment_source_key(s) for s in target[4]}
    pages: dict[int, list[dict[str, object]]] = defaultdict(list)
    for part in chunks:
        if part.get("origin_id") != origin or part.get("origin_label") != label or part.get("kind") != "pdf":
            continue
        for segment in records(part.get("segments")):
            number = record(segment.get("locator")).get("page")
            if type(number) is not int or not max(1, page - 1) <= number <= page + 3:
                continue
            original = {**segment, "origin_label": label}
            key = segment_source_key(original)
            if key not in present:
                pages[number].append(original)
                present.add(key)
    selected: list[dict[str, object]] = []
    # First protect intact boundary paragraphs. An entire page with heading
    # metadata may exceed the conservative serialized-byte counter.
    for number in (page + 1, page + 2, page - 1, page + 3):
        if group := pages.get(number):
            edge = group[-1] if number < page else group[0]
            if count(encoded([*selected, edge])) <= limit:
                selected.append(edge)
    for number in (page + 1, page - 1, page, page + 2, page + 3):
        group = [s for s in pages.get(number, []) if s not in selected]
        if group and count(encoded([*selected, *group])) <= limit:
            selected.extend(group)
    return [s for n in sorted(pages) for s in pages[n] if s in selected]
