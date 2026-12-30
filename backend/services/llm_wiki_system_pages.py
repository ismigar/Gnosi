"""Initialize and recover managed Brain pages when the table catalogue lags behind disk."""

from __future__ import annotations

from pathlib import Path

from backend.platform.files.availability import MetadataUnavailable
from backend.services import llm_wiki_storage
from backend.utils.open_values import iterable_values


def ensure_system_pages(brain_table_id: object, config: dict[str, object]) -> dict[str, str]:
    from backend.services import llm_wiki_indices as indexes

    indexes.migrate_managed_frontmatter(brain_table_id)
    brain_table = indexes._table(brain_table_id) or {}
    props_by_id = {
        str(prop.get("id") or ""): prop
        for prop in iterable_values(brain_table.get("properties") or [])
        if isinstance(prop, dict) and prop.get("id")
    }
    index_metadata: dict[str, object] = {}
    system_metadata: dict[str, object] = {}
    indexes._set_visible_note_type(index_metadata, config, props_by_id, "index")
    indexes._set_visible_note_type(system_metadata, config, props_by_id, "system")
    schema_content = indexes._schema_content(config)
    general = indexes._upsert_managed_page(
        brain_table_id,
        indexes._system_title(indexes.ROLE_GENERAL_INDEX, config),
        indexes.ROLE_GENERAL_INDEX,
        "general",
        "_There are no resource or field indexes yet._",
        index_metadata,
        initialize_only=True,
    )
    schema = indexes._upsert_managed_page(
        brain_table_id,
        indexes._system_title(indexes.ROLE_SCHEMA, config),
        indexes.ROLE_SCHEMA,
        "schema",
        schema_content,
        system_metadata,
    )
    log_page = indexes._upsert_managed_page(
        brain_table_id,
        indexes._system_title(indexes.ROLE_LOG, config),
        indexes.ROLE_LOG,
        "log",
        "_The log is empty._",
        system_metadata,
        initialize_only=True,
    )
    return {
        indexes.ROLE_GENERAL_INDEX: str(general["id"]),
        indexes.ROLE_SCHEMA: str(schema["id"]),
        indexes.ROLE_LOG: str(log_page["id"]),
    }


def recover_managed_page(
    directory: Path, table_id: object, key: str, role: str, selector: dict[str, object] | None, known: set[Path],
) -> object:
    """Check unindexed files before creating a page against a stale registry."""
    from backend.services import llm_wiki_indices as indexes

    snapshot = indexes._INDEX_PAGES.get()
    if not directory.exists():
        return None
    for path in directory.iterdir():
        if path in known or path.suffix.lower() != ".md" or path.is_symlink() or not path.is_file():
            continue
        meta, body = indexes._read_page(path)
        if meta.get("table_id") != table_id or not meta.get("id"):
            continue
        row = {"path": path, "id": meta["id"], "metadata": meta}
        state = llm_wiki_storage.index_page_metadata(row)
        if state.get("llm_wiki_role") == role and all(
            state.get(k) == v for k, v in (selector or {}).items()
        ):
            row["metadata"] = state
            if snapshot is not None:
                snapshot.append(row)
            return row
        if indexes.MANAGED_START.format(key=key) in body and indexes.MANAGED_END.format(key=key) in body:
            # Missing or conflicting sidecar. Never adopt ambiguous user content.
            raise MetadataUnavailable(path=path)
    return None
