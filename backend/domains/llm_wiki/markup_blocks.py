"""Ordered, non-overlapping reading blocks for HTML and EPUB."""
from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from backend.domains.llm_wiki.markup_inline import preserve_inline
from backend.domains.llm_wiki.source_structure import HeadingContext

_HEADINGS = {f"h{n}" for n in range(1, 7)}
_BLOCKS = _HEADINGS | {
    "address", "article", "aside", "blockquote", "caption", "dd", "details", "div", "dl", "dt",
    "figcaption", "figure", "footer", "header", "li", "main", "ol", "p", "pre", "section", "summary",
    "table", "ul", "image-alt",
}


def _table(node: Any, number: int) -> Iterator[tuple[str, dict[str, object]]]:
    """Keep row delimiters and explicit cell coordinates without repeating the header as prose."""
    if node.caption:
        yield node.caption.get_text(" ", strip=True), {"block": "caption", "table": number}
    spans: dict[int, int] = {}
    for index, row in enumerate(node.find_all("tr"), 1):
        if row.find_parent("table") is not node:
            continue
        column = 1
        values = []
        cells = []
        for cell in row.find_all(["td", "th"], recursive=False):
            while spans.get(column, 0) >= index:
                column += 1
            width = _span(cell.get("colspan"))
            height = _span(cell.get("rowspan"))
            values.append(cell.get_text(" ", strip=True))
            cells.append({"column": column, "header": cell.name == "th", "colspan": width, "rowspan": height})
            if height > 1:
                for pos in range(column, column + width):
                    spans[pos] = index + height - 1
            column += width
        if any(values):
            yield " | ".join(values), {"block": "table", "table": number, "row": index, "cells": cells}


def _span(value: Any) -> int:
    return max(1, min(1000, int(value))) if isinstance(value, str) and value.isdecimal() and len(value) <= 5 else 1


def blocks(soup: Any, structure: HeadingContext, **location: object) -> list[dict[str, object]]:
    from bs4.element import Comment, NavigableString, Tag

    for element in soup.find_all(["head", "script", "style", "noscript", "nav", "template"]):
        element.decompose()
    preserve_inline(soup)
    table = 0

    def walk(node: Tag, kind: str = "") -> Iterator[tuple[str, dict[str, object]]]:
        nonlocal table
        pending: list[str] = []
        marker: dict[str, object] = {"block": kind} if kind else {}
        for child in node.children:
            if isinstance(child, Comment):
                continue
            if isinstance(child, NavigableString):
                pending.append(str(child))
            elif isinstance(child, Tag):
                if child.name not in _BLOCKS:
                    if child.find(list(_BLOCKS)) is None:
                        pending.append(child.get_text())
                    else:
                        yield "".join(pending), marker
                        pending.clear()
                        yield from walk(child, kind)
                    continue
                yield "".join(pending), marker
                pending.clear()
                if child.name in _HEADINGS:
                    heading = child.get_text(" ", strip=True)
                    if heading:
                        structure.push(int(child.name[1]), heading)
                elif child.name == "image-alt":
                    yield child.get_text(), {"block": "image-alt", "image": child.get("position")}
                elif child.name == "table":
                    table += 1
                    yield from _table(child, table)
                else:
                    yield from walk(child, child.name if child.name in {"dt", "dd", "figcaption"} else kind)
        yield "".join(pending), marker

    return _segments(walk(soup.body or soup), structure, location)


def _segments(rows: Iterator[tuple[str, dict[str, object]]], structure: HeadingContext,
              location: dict[str, object]) -> list[dict[str, object]]:
    segments: list[dict[str, object]] = []
    for value, marker in rows:
        text = " ".join(value.split())
        if text:
            if any(flag in text for flag in ("[MathML]", "[SVG]", "[Image ", "�")):
                marker = {**marker, "requires_visual_review": True}
            segments.append({"text": text, "locator": {**location, **structure.locator(),
                                                       "paragraph": len(segments) + 1, **marker}})
    return segments
