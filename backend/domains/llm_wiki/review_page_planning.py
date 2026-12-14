"""Plan page-aligned verification and complete, bounded original evidence."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
import re
from typing import Any

from backend.domains.llm_wiki.chunking import encoded, record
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
                   count: Callable[[str], int], limit: int, rank: Callable[..., list[dict[str, object]]]) -> list[dict[str, object]]:
    present = {segment_source_key(s) for target in targets for s in target[4]}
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
    # Reserve at least half the normal retrieval window for lexical matches.
    selected: list[dict[str, object]] = []
    for group in groups.values():
        if count(encoded([*selected, *group])) <= limit // 2:
            selected.extend(group)
    available = [s for s in candidates if s not in selected]
    remaining = limit - count(encoded(selected)) if selected else limit
    matches = rank(available, encoded(entries), count, remaining)
    return [*selected, *matches]
