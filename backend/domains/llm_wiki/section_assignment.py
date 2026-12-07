"""Single, source-scoped section relations and their derived filter ancestry."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from backend.domains.vault.pages import patch_helpers, save_helpers
from backend.domains.vault.pages.foundation_values import PageMetadata


def section_property(table: Mapping[object, object]) -> PageMetadata | None:
    raw = table.get("properties")
    return next((prop for prop in raw if isinstance(prop, dict)
                 and isinstance(prop.get("config"), dict) and prop["config"].get("source_sections")),
                None) if isinstance(raw, list) else None


def _section_ids(raw: object) -> list[str]:
    values = raw if isinstance(raw, list) else [raw] if raw else []
    ids = []
    for value in values:
        if not isinstance(value, str):
            raise ValueError("A source section must be a section identifier")
        match = re.fullmatch(r"\[\[(?:[^|]*\|)?([^\]]+)\]\]", value.strip())
        identifier = match[1] if match else value.strip()
        if identifier:
            ids.append(identifier)
    if len(ids) > 1:
        raise ValueError("A reading note can have only one source section")
    return ids


def normalize_assignment(metadata: PageMetadata, prop: Mapping[object, object],
                         rows: Sequence[Mapping[object, object]], *, existing_section_id: str = "") -> None:
    field = str(prop.get("name") or "")
    ids = _section_ids(metadata.get(field))
    ancestors: list[str] = []
    if ids:
        row = next((row for row in rows if row.get("id") == ids[0]), None)
        if (row is None or (row.get("llm_wiki_section_stale") and ids[0] != existing_section_id)
                or not metadata.get("llm_wiki_resource_id")
                or not metadata.get("llm_wiki_source_table_id")
                or row.get("llm_wiki_resource_id") != metadata.get("llm_wiki_resource_id")
                or row.get("llm_wiki_source_table_id") != metadata.get("llm_wiki_source_table_id")):
            raise ValueError("The section must belong to this note's source")
        raw_ancestors = row.get("llm_wiki_section_ancestor_ids")
        ancestors = [str(value) for value in raw_ancestors] if isinstance(raw_ancestors, list) else []
    metadata[field] = ids
    metadata["llm_wiki_section_field"] = field
    metadata["llm_wiki_section_id"] = ids[0] if ids else ""
    metadata["llm_wiki_section_ancestor_ids"] = ancestors


def validate_source_section_metadata(metadata: PageMetadata, table: Mapping[object, object]) -> None:
    """Validate editor writes using stored source identity and current section rows."""
    prop = section_property(table)
    if prop is None:
        return
    from backend.domains.llm_wiki import legacy_ports
    from backend.services import llm_wiki_storage

    state = llm_wiki_storage.load_page_state(str(metadata.get("id") or ""), metadata)
    for key in ("llm_wiki_resource_id", "llm_wiki_source_table_id"):
        if state.get(key):
            metadata[key] = state[key]
    if not metadata.get("llm_wiki_resource_id") and not metadata.get(str(prop.get("name"))):
        return
    rows = [llm_wiki_storage.page_metadata(page)
            for page in legacy_ports.table_pages(str(prop.get("relation_database_id") or ""))]
    normalize_assignment(metadata, prop, rows,
                         existing_section_id=str(state.get("llm_wiki_section_id") or ""))


SectionValidator = Callable[[PageMetadata, PageMetadata | None, Path | None], None]


def prepare_save_metadata(
    metadata: PageMetadata, path: Path | None,
    dependencies: save_helpers.SaveHelperDependencies, validate: SectionValidator,
) -> tuple[PageMetadata, PageMetadata | None]:
    """Compose complete-save normalization with source-scoped provenance checks."""
    prepared, table = save_helpers.prepare_save_metadata(metadata, path, dependencies)
    validate(prepared, table, path)
    return prepared, table


_SECTION_PROVENANCE_KEYS = (
    "llm_wiki_resource_id",
    "llm_wiki_source_table_id",
    "llm_wiki_section_field",
    "llm_wiki_section_id",
    "llm_wiki_section_ancestor_ids",
)


def _keep_existing_section(prepared: PageMetadata, previous: PageMetadata,
                           table: PageMetadata | None,
                           dependencies: patch_helpers.PatchHelperDependencies) -> bool:
    # previous is the actual page read under the write lock, never the request.
    if table is None or dependencies.get_table_id(previous) != table.get("id"):
        return False
    prop = section_property(table)
    if prop is None or not previous.get("id") or prepared.get("id") != previous.get("id"):
        return False
    field = str(prop.get("name") or "")
    stored, _ = dependencies.to_storage_names(dict(previous), table)
    try:
        existing = _section_ids(stored.get(field))
        unchanged = bool(existing) and existing == _section_ids(prepared.get(field))
    except ValueError:
        return False  # The normal validator owns the error and its HTTP status.
    if not unchanged:
        return False
    prepared[field] = stored[field]
    # Keep stored provenance; don't accept it from the editor's metadata echo.
    # A missing inline key leaves the managed sidecar's value untouched.
    for key in _SECTION_PROVENANCE_KEYS:
        prepared.pop(key, None)
        if key in previous:
            prepared[key] = previous[key]
    return True


def prepare_patch_metadata(
    metadata: PageMetadata, path: Path,
    dependencies: patch_helpers.PatchHelperDependencies, validate: SectionValidator,
    previous: PageMetadata | None = None,
) -> tuple[PageMetadata, PageMetadata | None]:
    """With a trusted snapshot, only validate changes to the stored binding."""
    prepared, table = patch_helpers.prepare_patch_metadata(metadata, path, dependencies)
    if previous is None:
        validate(prepared, table, path)
    elif not _keep_existing_section(prepared, previous, table, dependencies):
        validate(prepared, table, None)
    return prepared, table
