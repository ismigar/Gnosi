"""Combine page bookmarks, printed numbering and visual heading evidence."""

from __future__ import annotations

from backend.domains.llm_wiki.pdf_headings import apply_pdf_heading, merge_pdf_section
from backend.domains.llm_wiki.pdf_numbering import Heading, Number, heading_label, numbered_headings
from backend.domains.llm_wiki.source_structure import HeadingContext, section_path

Record = dict[str, object]


class _Outline:
    def __init__(self) -> None:
        self.native: Record = {}
        self.labels: set[str] = set()
        self.numbers: list[Number] = []
        self.tiers: list[int | None] = []
        self.printed = HeadingContext(prefix="pdf-number:")
        self.visual = HeadingContext(prefix="pdf-typo:")

    def bookmark(self, native: Record) -> None:
        self.native = native
        self.labels = {heading_label(str(node["title"])) for node in section_path(native)}
        self.numbers.clear()
        self.tiers.clear()
        self.printed.stack.clear()
        self.visual.stack.clear()

    def numbered(self, heading: Heading, typography: dict[str, int]) -> None:
        self.visual.stack.clear()
        if heading_label(heading.title) in self.labels:
            return
        number = heading.number
        # A skipped level may only descend from an observed prefix. A preceding
        # sibling from another branch is never a substitute for a missing parent.
        while self.numbers:
            parent = self.numbers[-1]
            if len(parent) < len(number) and number[: len(parent)] == parent:
                break
            self._pop()
        self.tiers.append(typography.get(" ".join(heading.title.split()).casefold()))
        self.numbers.append(number)
        self.printed.push(len(number), heading.title)

    def _pop(self) -> None:
        self.numbers.pop()
        self.tiers.pop()
        self.printed.stack.pop()

    def locator(self, text: str, typography: dict[str, int]) -> Record:
        base = merge_pdf_section(self.native, self.printed)
        if typography:
            matched = apply_pdf_heading(
                self.visual,
                text,
                {
                    key: level
                    for key, level in typography.items()
                    if heading_label(key) not in self.labels
                },
                base_depth=0,
                base_title=str(base.get("section") or ""),
            )
            if matched:
                # A peer visual heading exits the corresponding numbered
                # subtree, including descendants with no typography.
                level = self.visual.stack[-1][0]
                depth = next((i for i, tier in enumerate(self.tiers)
                              if tier is not None and level <= tier), len(self.tiers))
                while len(self.numbers) > depth:
                    self._pop()
                base = merge_pdf_section(self.native, self.printed)
        return merge_pdf_section(base, self.visual)


def recover_pdf_hierarchy(
    segments: list[Record],
    bookmarks: dict[int, Record],
    typography: dict[int, dict[str, int]],
    *,
    first_lines: list[str] | None = None,
) -> None:
    """Enrich locators in place, keeping paragraph order, text and evidence IDs intact."""
    texts = [str(segment["text"]) for segment in segments]
    contents, headings = numbered_headings(texts, first_lines or texts)
    outline = _Outline()
    upcoming = iter(sorted(bookmarks))
    next_page = next(upcoming, None)
    for index, segment in enumerate(segments):
        locator = segment["locator"]
        if not isinstance(locator, dict) or not isinstance(page := locator.get("page"), int):
            continue
        while next_page is not None and next_page <= page:
            outline.bookmark(bookmarks[next_page])
            next_page = next(upcoming, None)
        visual = typography.get(page, {})
        if index in headings:
            for heading in headings[index]:
                outline.numbered(heading, visual)
            visual = {}
        elif index in contents:
            visual = {}
        locator.update(outline.locator(texts[index], visual))
