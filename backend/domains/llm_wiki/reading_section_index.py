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
    id: str = ""
    is_primary: bool = False
    parent_id: str = ""
    pending: bool = False


_EMPTY = {
    "ca": "Sense apartat", "en": "No section", "es": "Sin apartado", "fr": "Sans section",
}


_PENDING = {
    "ca": "pendent de validació", "en": "pending validation",
    "es": "pendiente de validación", "fr": "en attente de validation",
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
    entries = list(readings)
    primaries = {row.id for row in entries if row.id and row.is_primary and not row.parent_id}
    paths: dict[tuple[Section, ...], list[Reading]] = defaultdict(list)
    children: dict[str, list[Reading]] = defaultdict(list)
    have_pages = any(_page(row) for row in entries)
    for reading in entries:
        if reading.parent_id in primaries and reading.parent_id != reading.id:
            children[reading.parent_id].append(reading)
            continue
        ids = reading.section_ids if all(key in sections for key in reading.section_ids) else ()
        path = significant_sections([sections[key] for key in ids])
        paths[path].append(reading)
    have_outline = any(paths)
    if not have_outline and not have_pages and not children and not any(row.pending for row in entries):
        return None  # Unstructured resources retain the flat position index.

    def order(row: Reading) -> tuple[bool, int, int]:
        page = _page(row)
        return not page, page, row.position

    def link(row: Reading) -> str:
        value = _reading_link(row, source_table, resource)
        if row.pending:
            value += f" ({_PENDING.get(locale, _PENDING['en'])})"
        return value

    lines: list[str] = []
    previous: tuple[Section, ...] = ()
    for path in sorted(paths, key=lambda group: (not group, tuple((s.order, s.id) for s in group))):
        if not path and (have_outline or have_pages):
            lines += [f"## {_EMPTY.get(locale, _EMPTY['en'])}", ""]
        for depth, section in enumerate(path):
            if previous[:depth + 1] != path[:depth + 1]:
                lines += [f"{'#' * min(depth + 2, 6)} {_heading(section.title)}", ""]
        for number, row in enumerate(sorted(paths[path], key=order), start=1):
            prefix = f"{number}. "
            lines.append(f"{prefix}{link(row)}")
            indent = " " * len(prefix)
            lines.extend(f"{indent}- {link(child)}" for child in sorted(children.get(row.id, ()), key=order))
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
    editorial: Callable[[object, RecordReader], tuple[str, bool, str, bool]] = lambda _row, _meta: ("", False, "", False),
) -> list[Reading]:
    rows: list[Reading] = []
    for row in pages:
        meta = metadata(row)
        identifier, primary, parent, pending = editorial(row, meta)
        rows.append(Reading(link(row), section_ids(meta), position(meta),
                            citations.get(str(meta.get("llm_wiki_key") or "")),
                            identifier, primary, parent, pending))
    return rows
