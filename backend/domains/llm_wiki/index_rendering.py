"""Typed rendering for managed LLM Wiki resource and dimension indexes."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Protocol

from backend.domains.llm_wiki.brain_fields import role_value
from backend.domains.llm_wiki.field_catalogs import EDITORIAL_LABELS, catalog_value
from backend.domains.llm_wiki.reading_section_index import (
    Section, indexed_readings, numbered_links, render_sections, section_ids,
)
from backend.domains.vault.registry.records import RecordReader, is_record
from backend.domains.vault.links.titles import reference_title
from backend.services.field_resolver import get_meta_value
from backend.services.plugin_fields import role_property
from backend.utils.open_values import get_value, iterable_values


class UpsertManagedPage(Protocol):
    def __call__(
        self,
        brain_table_id: str,
        title: str,
        role: str,
        managed_key: str,
        content: str,
        extra_metadata: dict[str, object] | None = None,
        selector: dict[str, object] | None = None,
    ) -> dict[str, object]: ...


@dataclass(frozen=True)
class RenderingDependencies:
    """Late-bound compatibility seams used while rendering index pages."""

    metadata: Callable[[object], RecordReader]
    note_kind: Callable[[object], str]
    page_wikilink: Callable[[object], str]
    sortable_integer: Callable[[object], int]
    title: Callable[[object], str]
    table: Callable[[str], dict[str, object] | None]
    set_visible_note_type: Callable[
        [dict[str, object], dict[str, object], dict[str, dict[str, object]], str],
        None,
    ]
    upsert_managed_page: UpsertManagedPage
    wikilink: Callable[[object, object], str]
    index_prefix: Callable[[dict[str, object]], str]
    system_title: Callable[[str, dict[str, object]], str]
    role_resource_index: str
    role_dimension_index: str
    role_general_index: str
    resolve_title: Callable[[str], str] = lambda _identifier: ""
    source_sections: Callable[[str, str, str, set[str]], dict[str, Section]] = lambda *_: {}
    published_citations: Callable[[str, str, dict[str, str]], dict[str, Mapping[str, object]]] = lambda *_: {}


def upsert_resource_index(
    brain_table_id: str,
    source_table_id: str,
    resource_id: str,
    readings: list[object],
    source_config: dict[str, object],
    config: dict[str, object],
    props_by_id: dict[str, dict[str, object]],
    *,
    dependencies: RenderingDependencies,
) -> dict[str, object]:
    """Render and persist one ordered resource index."""
    table: dict[str, object] = {"properties": list(props_by_id.values())}
    def belongs(page: object) -> bool:
        meta = dependencies.metadata(page)
        return (not meta.get("llm_wiki_stale")
                and meta.get("llm_wiki_source_table_id") in (None, "", source_table_id)
                and meta.get("llm_wiki_resource_id") in (None, "", resource_id))

    ordered = sorted(
        (page for page in readings if belongs(page)),
        key=lambda page: _reading_order(page, dependencies, table, config),
    )
    resource_title = next(
        (
            str(dependencies.metadata(page).get("llm_wiki_resource_title") or "")
            for page in ordered
            if dependencies.metadata(page).get("llm_wiki_resource_title")
        ),
        resource_id,
    )
    lines = numbered_links(dependencies.page_wikilink(page) for page in ordered)
    metadata = _resource_metadata(
        source_table_id,
        resource_id,
        resource_title,
        ordered,
        source_config,
        config,
        props_by_id,
        dependencies,
    )
    grouped = _grouped_reading_content(
        source_table_id, resource_id, ordered, table, config, dependencies
    )
    return dependencies.upsert_managed_page(
        brain_table_id,
        f"{dependencies.index_prefix(config)} · {resource_title}",
        dependencies.role_resource_index,
        f"resource:{source_table_id}:{resource_id}",
        grouped or "\n".join(lines).strip(),
        metadata,
        selector={
            "llm_wiki_source_table_id": source_table_id,
            "llm_wiki_resource_id": resource_id,
        },
    )


def _grouped_reading_content(
    source_table: str, resource: str, ordered: list[object], table: RecordReader,
    config: dict[str, object], deps: RenderingDependencies,
) -> str | None:
    section_prop = next((p for p in iterable_values(table.get("properties") or ())
                         if isinstance(p, dict) and get_value(p.get("config") or {}, "source_sections")), None)
    choice = role_property(table, "llm-wiki", "editorial_selection")
    primary = role_property(table, "llm-wiki", "editorial_primary")
    choice_id = str((choice or {}).get("id") or "")
    primary_id = str((primary or {}).get("id") or "")
    metadata = [deps.metadata(row) for row in ordered]
    if not section_prop and not choice_id and not any(meta.get("llm_wiki_review_status") == "pending" for meta in metadata):
        return None

    wanted = {key for meta in metadata for key in section_ids(meta)}
    sections = (deps.source_sections(str(section_prop.get("relation_database_id") or ""), source_table, resource, wanted)
                if section_prop and wanted else {})
    note_segments = {str(meta.get("llm_wiki_key")): str(meta.get("llm_wiki_segment_id") or "")
                     for meta in metadata if meta.get("llm_wiki_key")}
    citations = deps.published_citations(source_table, resource, note_segments) if note_segments else {}
    states = ("principal", "support", "review")
    aliases = {label.casefold(): state for labels in EDITORIAL_LABELS.values() for label, state in zip(labels, states)}
    aliases.update({catalog_value(choice, state).casefold(): state for state in states})
    aliases.update({state: state for state in states})

    def page_id(row: object, meta: RecordReader) -> str:
        identifier = row.get("id") if is_record(row) else getattr(row, "id", None)
        return str(identifier or meta.get("id") or "")

    identifiers = {page_id(page, meta) for page, meta in zip(ordered, metadata)}

    def editorial(row: object, meta: RecordReader) -> tuple[str, bool, str, bool]:
        identifier = page_id(row, meta)
        raw_choice = get_meta_value(meta, table, choice_id) if choice_id else None
        state = aliases.get(_value_label(raw_choice).strip().casefold())
        parent = ""
        if state in {"support", "review"} and primary_id:
            targets = _as_values(get_meta_value(meta, table, primary_id))
            if len(targets) == 1:
                raw_target = str(get_value(targets[0], "id") if isinstance(targets[0], dict) else targets[0]).strip()
                if raw_target.startswith("[[") and raw_target.endswith("]]"):
                    refs = {part.strip() for part in raw_target[2:-2].split("|")} & identifiers
                    parent = next(iter(refs)) if len(refs) == 1 else ""
                else:
                    parent = raw_target
        return identifier, state in {"principal", "review"}, parent, state == "review" or meta.get("llm_wiki_review_status") == "pending"

    rows = indexed_readings(ordered, deps.metadata, deps.page_wikilink,
                            lambda meta: deps.sortable_integer(role_value(meta, table, config, "position")),
                            citations, editorial)
    locale = str(config.get("ui_locale") or "en").split("-", 1)[0].lower()
    return render_sections(rows, sections, source_table, resource, locale)


def rebuild_dimension_indexes(
    brain_table_id: str,
    prop: dict[str, object],
    readings: list[object],
    permanents: list[object],
    config: dict[str, object],
    *,
    dependencies: RenderingDependencies,
    only_keys: set[str] | None = None,
) -> list[dict[str, object]]:
    """Render one managed page for each value of a configured dimension."""
    field_name = str(prop.get("name") or prop.get("id") or "")
    field_id = str(prop.get("id") or "")
    grouped = _group_dimension_pages(
        field_name,
        readings,
        permanents,
        dependencies,
        prop,
    )
    if only_keys is not None:
        grouped = {key: item for key, item in grouped.items() if key in only_keys}
    output: list[dict[str, object]] = []
    ordered_groups = sorted(
        grouped.items(),
        key=lambda pair: reference_title(pair[1]["value"], dependencies.resolve_title).casefold(),
    )
    for value_key, item in ordered_groups:
        label = reference_title(item["value"], dependencies.resolve_title)
        content = _dimension_content(
            item, dependencies, dependencies.table(brain_table_id) or {}, config
        )
        metadata = {field_name: item["value"]}
        props_by_id = _properties_by_id(dependencies.table(brain_table_id) or {})
        dependencies.set_visible_note_type(
            metadata,
            config,
            props_by_id,
            "index",
        )
        output.append(
            dependencies.upsert_managed_page(
                brain_table_id,
                (f"{dependencies.index_prefix(config)} · {field_name}: {label}"),
                dependencies.role_dimension_index,
                f"dimension:{field_id}:{value_key}",
                content,
                metadata,
                selector={
                    "llm_wiki_dimension_field_id": field_id,
                    "llm_wiki_dimension_value_key": value_key,
                },
            )
        )
    return output


def rebuild_general_index(
    brain_table_id: str,
    resource_pages: list[dict[str, object]],
    dimension_pages: list[dict[str, object]],
    config: dict[str, object],
    *,
    dependencies: RenderingDependencies,
) -> None:
    """Render the top-level managed index linking all derived indexes."""
    lines = ["## Field indexes", ""]
    if dimension_pages:
        lines.extend(numbered_links(
            dependencies.wikilink(page['id'], page['title'])
            for page in sorted(
                dimension_pages,
                key=lambda page: str(page["title"]).casefold(),
            )
        ))
    else:
        lines.append("_No indexed fields yet._")
    lines.extend(["", "## Processed resources", ""])
    if resource_pages:
        lines.extend(numbered_links(
            dependencies.wikilink(page['id'], page['title'])
            for page in sorted(
                resource_pages,
                key=lambda page: str(page["title"]).casefold(),
            )
        ))
    else:
        lines.append("_No processed resources yet._")
    dependencies.upsert_managed_page(
        brain_table_id,
        dependencies.system_title(dependencies.role_general_index, config),
        dependencies.role_general_index,
        "general",
        "\n".join(lines).strip(),
    )


def _resource_metadata(
    source_table_id: str,
    resource_id: str,
    resource_title: str,
    readings: list[object],
    source_config: dict[str, object],
    config: dict[str, object],
    props_by_id: dict[str, dict[str, object]],
    dependencies: RenderingDependencies,
) -> dict[str, object]:
    metadata: dict[str, object] = {
        "llm_wiki_source_table_id": source_table_id,
        "llm_wiki_resource_id": resource_id,
        "llm_wiki_resource_title": resource_title,
    }
    raw_field_ids = config.get("index_field_ids") or []
    field_ids = raw_field_ids if isinstance(raw_field_ids, list) else []
    for raw_field_id in field_ids:
        prop = props_by_id.get(str(raw_field_id))
        if not prop:
            continue
        name = str(prop.get("name") or "")
        value = next(
            (
                get_meta_value(
                    dependencies.metadata(page),
                    {"properties": list(props_by_id.values())},
                    str(raw_field_id),
                )
                for page in readings
                if get_meta_value(
                    dependencies.metadata(page),
                    {"properties": list(props_by_id.values())},
                    str(raw_field_id),
                )
            ),
            None,
        )
        if value not in (None, "", [], {}):
            metadata[name] = value
    relation_prop = props_by_id.get(str(source_config.get("relation_property_id") or ""))
    if relation_prop:
        metadata[str(relation_prop.get("name"))] = [f"[[{resource_title}|{resource_id}]]"]
    dependencies.set_visible_note_type(
        metadata,
        config,
        props_by_id,
        "index",
    )
    return metadata


def dimension_keys(metadata: RecordReader, prop: RecordReader) -> set[str]:
    """Stable grouping keys shared by the full and incremental index paths."""
    value = get_meta_value(metadata, {"properties": [prop]}, str(prop.get("id") or ""))
    return {_value_key(item) for item in _as_values(value)}


def _group_dimension_pages(
    field_name: str,
    readings: list[object],
    permanents: list[object],
    dependencies: RenderingDependencies,
    prop: dict[str, object] | None = None,
) -> dict[str, dict[str, object]]:
    grouped: dict[str, dict[str, object]] = {}
    for page in [*readings, *permanents]:
        value = (
            get_meta_value(dependencies.metadata(page), {"properties": [prop]}, str(prop.get("id")))
            if prop
            else dependencies.metadata(page).get(field_name)
        )
        for raw_value in _as_values(value):
            value_key = _value_key(raw_value)
            item = grouped.setdefault(
                value_key,
                {"value": raw_value, "readings": [], "permanents": []},
            )
            bucket = (
                item["readings"]
                if dependencies.note_kind(page) == "lectura"
                else item["permanents"]
            )
            if isinstance(bucket, list):
                bucket.append(page)
    return grouped


def _dimension_content(
    item: dict[str, object],
    dependencies: RenderingDependencies,
    table: RecordReader | None = None,
    config: RecordReader | None = None,
) -> str:
    readings = item.get("readings")
    permanents = item.get("permanents")
    reading_pages = readings if isinstance(readings, list) else []
    permanent_pages = permanents if isinstance(permanents, list) else []
    lines = ["## Reading notes", ""]
    groups: dict[str, list[object]] = {}
    for page in reading_pages:
        resource = str(dependencies.metadata(page).get("llm_wiki_resource_title") or "No resource")
        groups.setdefault(resource, []).append(page)
    if not groups:
        lines.append("_No reading notes._")
    for resource, pages in sorted(groups.items(), key=lambda pair: pair[0].casefold()):
        lines.extend([f"### {resource}", ""])
        ordered = sorted(
            pages,
            key=lambda candidate: _dimension_reading_order(
                candidate,
                dependencies,
                table,
                config,
            ),
        )
        lines.extend(numbered_links(dependencies.page_wikilink(page) for page in ordered))
        lines.append("")
    lines.extend(["## Manual permanent notes", ""])
    if permanent_pages:
        lines.extend(numbered_links(
            dependencies.page_wikilink(page)
            for page in sorted(
                permanent_pages,
                key=lambda page: dependencies.title(page).casefold(),
            )
        ))
    else:
        lines.append("_No manual permanent notes._")
    return "\n".join(lines).strip()


def _reading_order(
    page: object,
    dependencies: RenderingDependencies,
    table: RecordReader | None = None,
    config: RecordReader | None = None,
) -> tuple[int, int, str]:
    metadata = dependencies.metadata(page)
    return (
        dependencies.sortable_integer(metadata.get("llm_wiki_origin_order")),
        dependencies.sortable_integer(role_value(metadata, table or {}, config or {}, "position")),
        dependencies.title(page).casefold(),
    )


def _dimension_reading_order(
    page: object,
    dependencies: RenderingDependencies,
    table: RecordReader | None = None,
    config: RecordReader | None = None,
) -> tuple[int, int]:
    metadata = dependencies.metadata(page)
    return (
        dependencies.sortable_integer(metadata.get("llm_wiki_origin_order")),
        dependencies.sortable_integer(role_value(metadata, table or {}, config or {}, "position")),
    )


def _properties_by_id(table: dict[str, object]) -> dict[str, dict[str, object]]:
    raw_properties = table.get("properties") or []
    return {
        str(prop.get("id") or ""): dict(prop)
        for prop in iterable_values(raw_properties)
        if isinstance(prop, dict)
    }


def _as_values(value: object) -> list[object]:
    if value in (None, "", [], {}):
        return []
    return value if isinstance(value, list) else [value]


def _value_label(value: object) -> str:
    if isinstance(value, dict):
        return str(value.get("name") or value.get("title") or value.get("id") or "")
    raw = str(value or "").strip()
    if raw.startswith("[[") and raw.endswith("]]"):
        return raw[2:-2].split("|", 1)[0].strip()
    return raw


def _value_key(value: object) -> str:
    import hashlib
    import json

    return hashlib.sha256(
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            default=str,
        ).encode("utf-8")
    ).hexdigest()[:16]


__all__ = [
    "RenderingDependencies",
    "rebuild_dimension_indexes",
    "rebuild_general_index",
    "upsert_resource_index",
]
