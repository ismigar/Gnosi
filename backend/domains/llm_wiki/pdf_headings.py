"""Typographic heading hierarchy detection for PDFs without granular bookmarks."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from backend.domains.llm_wiki.source_structure import HeadingContext

_BOLD_TOKENS = ("bold", "black", "heavy", "demi", "semibold")
_BULLET_PREFIXES = ("- ", "• ", "– ", "— ", "* ", "· ")
_NUMBERED_HEADING_RE = re.compile(r"^(?:\d+(?:\.\d+)*\.?|cap[ií]tulo|chapter|parte|part|secci[oó]n|section)\b", re.IGNORECASE)


@dataclass(frozen=True)
class _TextLine:
    text: str
    size: float
    bold: bool


def _normalize_heading(text: str) -> str:
    return " ".join(str(text or "").split()).casefold()


def _is_bold_font(font_dict: object) -> bool:
    if not isinstance(font_dict, dict):
        return False
    base_font = str(font_dict.get("/BaseFont") or "").lower()
    return any(token in base_font for token in _BOLD_TOKENS)


def _effective_size(cm: object, tm: object, font_size: object) -> float:
    try:
        size = abs(float(font_size))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0.0
    if size <= 0:
        return 0.0
    scale = 1.0
    for matrix in (tm, cm):
        if isinstance(matrix, (list, tuple)) and len(matrix) >= 4:
            try:
                factor = abs(float(matrix[3]))
            except (TypeError, ValueError):
                factor = 1.0
            if factor > 0.01:
                scale *= factor
    return round(size * scale, 1)


def _extract_page_lines(page: object) -> list[_TextLine]:
    extract_text = getattr(page, "extract_text", None)
    if not callable(extract_text):
        return []
    lines: list[_TextLine] = []
    parts: list[str] = []
    size_weights: Counter[float] = Counter()
    bold_chars = 0
    total_chars = 0
    last_y: float | None = None

    def flush() -> None:
        nonlocal bold_chars, total_chars
        text = " ".join("".join(parts).split()).strip()
        if text and size_weights:
            dominant_size = size_weights.most_common(1)[0][0]
            lines.append(_TextLine(text=text, size=dominant_size, bold=bold_chars > total_chars / 2))
        parts.clear()
        size_weights.clear()
        bold_chars = 0
        total_chars = 0

    def visitor(text: str, cm: object, tm: object, font_dict: object, font_size: object) -> None:
        nonlocal bold_chars, total_chars, last_y
        if not text:
            return
        y_pos: float | None = None
        if isinstance(tm, (list, tuple)) and len(tm) >= 6:
            try:
                y_pos = float(tm[5])
            except (TypeError, ValueError):
                y_pos = None
        size = _effective_size(cm, tm, font_size)
        if y_pos is not None and last_y is not None and abs(y_pos - last_y) > max(3.0, size * 0.45):
            flush()
        last_y = y_pos
        bold = _is_bold_font(font_dict)
        for index, chunk in enumerate(text.splitlines()):
            if index > 0:
                flush()
            clean = chunk.strip()
            if not clean:
                continue
            parts.append(chunk)
            weight = len(clean)
            if size > 0:
                size_weights[size] += weight
            total_chars += weight
            if bold:
                bold_chars += weight

    try:
        extract_text(visitor_text=visitor)
    except TypeError:
        return []
    flush()
    return lines


def _is_heading_candidate(line: _TextLine, body_size: float) -> bool:
    text = line.text
    if not (4 <= len(text) <= 140) or not any(ch.isalpha() for ch in text):
        return False
    if text.startswith(_BULLET_PREFIXES) or text.endswith((",", ";")):
        return False
    if text.endswith(".") and not (len(text) <= 60 and _NUMBERED_HEADING_RE.match(text)):
        return False
    if line.size >= body_size * 1.18:
        return True
    if line.size >= body_size * 1.05 and line.bold:
        return True
    return line.bold and len(text) <= 90 and not text.endswith(":") and line.size >= body_size * 0.98


def detect_pdf_typographic_headings(reader: object) -> dict[int, dict[str, int]]:
    """Return {page_number: {normalized_heading: level}} for typographically elevated headings."""
    pages = getattr(reader, "pages", None)
    if not isinstance(pages, (list, tuple)) and not hasattr(pages, "__iter__"):
        return {}
    page_lines: dict[int, list[_TextLine]] = {}
    size_counts: Counter[float] = Counter()
    line_page_counts: Counter[str] = Counter()
    for page_number, page in enumerate(pages, start=1):  # type: ignore[arg-type]
        lines = _extract_page_lines(page)
        page_lines[page_number] = lines
        seen_on_page: set[str] = set()
        for line in lines:
            if line.size > 0:
                size_counts[round(line.size * 2) / 2] += len(line.text)
            normalized = _normalize_heading(line.text)
            if normalized and normalized not in seen_on_page:
                seen_on_page.add(normalized)
                line_page_counts[normalized] += 1
    if not size_counts:
        return {}
    body_size = size_counts.most_common(1)[0][0]
    repeated = {text for text, count in line_page_counts.items() if len(page_lines) >= 4 and count >= 3}
    raw_matches: dict[int, list[tuple[str, float, bool]]] = {}
    tiers: set[tuple[float, bool]] = set()
    for page_number, lines in page_lines.items():
        for line in lines:
            normalized = _normalize_heading(line.text)
            if normalized in repeated or not _is_heading_candidate(line, body_size):
                continue
            tier = (round(line.size * 2) / 2, line.bold)
            tiers.add(tier)
            raw_matches.setdefault(page_number, []).append((normalized, tier[0], tier[1]))
    if not tiers:
        return {}
    ordered_tiers = sorted(tiers, key=lambda item: (item[0], item[1]), reverse=True)
    tier_level = {tier: min(index + 1, 4) for index, tier in enumerate(ordered_tiers)}
    return {
        page_number: {normalized: tier_level[(size, bold)] for normalized, size, bold in entries}
        for page_number, entries in raw_matches.items()
    }


def _extract_heading_span(paragraph: str, heading_key: str) -> str:
    clean = " ".join(paragraph.split()).strip()
    lower = clean.casefold()
    pos = lower.find(heading_key)
    if pos < 0:
        return heading_key
    return clean[pos : pos + len(heading_key)].strip()


def apply_pdf_heading(
    structure: HeadingContext,
    paragraph: str,
    page_headings: dict[str, int],
    *,
    base_depth: int,
    base_title: str,
) -> bool:
    """Push a detected typographic heading onto the active HeadingContext if matched."""
    if not page_headings:
        return False
    normalized = _normalize_heading(paragraph)
    level = page_headings.get(normalized)
    title = " ".join(paragraph.split()).strip()
    if level is None:
        padded = f" {normalized} "
        for heading_key, candidate_level in page_headings.items():
            if len(heading_key) >= 6 and f" {heading_key} " in padded:
                level = candidate_level
                title = _extract_heading_span(paragraph, heading_key)
                break
    if level is None:
        return False
    if base_title and _normalize_heading(base_title) == _normalize_heading(title):
        return False
    structure.push(base_depth + level, title)
    return True


def merge_pdf_section(base_section: dict[str, object], sub_structure: HeadingContext) -> dict[str, object]:
    """Combine native PDF outline bookmarks with nested typographic subheadings."""
    if not sub_structure.stack:
        return base_section
    sub_locator = sub_structure.locator()
    base_path = base_section.get("section_path")
    if isinstance(base_path, list) and base_path:
        sub_path = sub_locator.get("section_path")
        combined = [*base_path, *(sub_path if isinstance(sub_path, list) else [])]
        return {"section": sub_locator.get("section", ""), "section_path": combined}
    return sub_locator

