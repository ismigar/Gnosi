"""Render resource reading notes by their persisted source-section relationships."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
import re
from urllib.parse import urlencode

from backend.domains.vault.registry.records import RecordReader
from backend.utils.open_values import integer_value


@dataclass(frozen=True)
class Section:
    id: str
    title: str
    order: tuple[int, ...] = ()


@dataclass(frozen=True)
class Reading:
    link: str
    section_ids: tuple[str, ...]
    position: int
    citation: Mapping[str, object] | None = None


_EMPTY = {
    "ca": "Sense apartat", "en": "No section", "es": "Sin apartado", "fr": "Sans section",
}


def _heading(title: str) -> str:
    return re.sub(r"([\\`*_{}\[\]<>|~#])", r"\\\1", " ".join(title.split()))


def _is_repeated_title(parent: str, child: str) -> bool:
    def words(title: str) -> list[str]:
        return re.findall(r"[^\W_]+", title.casefold())
    left, right = words(parent), words(child)
    return bool(right and (left[:len(right)] == right or left[-len(right):] == right))


def significant_sections(path: Sequence[Section]) -> tuple[Section, ...]:
    """Suppress typographic repeats/fragments already carried by an outline title."""
    chosen: list[Section] = []
    for section in path:
        if not chosen or not _is_repeated_title(chosen[-1].title, section.title):
            chosen.append(section)
    return tuple(chosen)


def _page(reading: Reading) -> int:
    return integer_value((reading.citation or {}).get("page") or 0)


def numbered_links(links: Iterable[str]) -> list[str]:
    return [f"{number}. {link}" for number, link in enumerate(links, start=1)]


def _reading_link(reading: Reading, source_table: str, resource: str) -> str:
    page = _page(reading)
    if not page or not reading.citation:
        return reading.link
    citation = reading.citation
    if not all(citation.get(key) for key in ("snapshot", "segment", "origin")):
        return f"{reading.link} · p. {page}"
    query = urlencode({
        "table": source_table, "res": resource, "page": page,
        **{key: str(citation[key]) for key in ("snapshot", "segment", "origin")},
    })
    return f"{reading.link} · [p. {page}](gnosi-cite:?{query})"


def render_sections(
    readings: Iterable[Reading],
    sections: Mapping[str, Section],
    source_table: str,
    resource: str,
    locale: str,
) -> str | None:
    paths: dict[tuple[Section, ...], list[Reading]] = defaultdict(list)
    have_pages = False
    for reading in readings:
        have_pages = have_pages or bool(_page(reading))
        ids = reading.section_ids if all(key in sections for key in reading.section_ids) else ()
        path = significant_sections([sections[key] for key in ids])
        paths[path].append(reading)
    if not any(paths) and not have_pages:
        return None  # Unstructured resources retain the flat position index.
    lines: list[str] = []
    previous: tuple[Section, ...] = ()
    for path in sorted(paths, key=lambda group: (not group, tuple((s.order, s.id) for s in group))):
        if not path:
            lines += [f"## {_EMPTY.get(locale, _EMPTY['en'])}", ""]
        for depth, section in enumerate(path):
            if previous[:depth + 1] != path[:depth + 1]:
                lines += [f"{'#' * min(depth + 2, 6)} {_heading(section.title)}", ""]
        ordered = sorted(paths[path], key=lambda row: (not _page(row), _page(row), row.position))
        lines.extend(numbered_links(_reading_link(row, source_table, resource) for row in ordered))
        lines.append("")
        previous = path
    return "\n".join(lines).strip()


def section_ids(meta: RecordReader) -> tuple[str, ...]:
    ancestors = meta.get("llm_wiki_section_ancestor_ids")
    leaf = meta.get("llm_wiki_section_id")
    ids = tuple(a for a in ancestors if isinstance(a, str) and a) if isinstance(ancestors, list) else ()
    return (*ids, leaf) if isinstance(leaf, str) and leaf else ()


def indexed_readings(
    pages: Iterable[object],
    metadata: Callable[[object], RecordReader],
    link: Callable[[object], str],
    position: Callable[[RecordReader], int],
    citations: Mapping[str, Mapping[str, object]],
) -> list[Reading]:
    rows: list[Reading] = []
    for row in pages:
        meta = metadata(row)
        rows.append(Reading(link(row), section_ids(meta), position(meta),
                            citations.get(str(meta.get("llm_wiki_key") or ""))))
    return rows
