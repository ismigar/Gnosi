"""Read saved editorial fields for one resource, without hydrating note bodies."""
from __future__ import annotations

from collections.abc import Callable, Iterable
from functools import lru_cache
from typing import Literal, TypedDict

from backend.domains.llm_wiki.brain_fields import fonts_ids
from backend.domains.llm_wiki.field_catalogs import catalog_value
from backend.domains.vault.pages.foundation_values import PageMetadata
from backend.domains.vault.registry.state import RegistryData
from backend.domains.llm_wiki.editorial_subitems import project_parent, single_target
from backend.services.field_resolver import get_meta_value
from backend.services.plugin_fields import role_property
from backend.utils.open_values import integer_value, iterable_values


class EditorialRow(TypedDict):
    id: str
    title: str
    kind: Literal['principal', 'support', 'review', 'unselected']
    parent: str
    section: str
    page: int
    position: int
    origin: int


def editorial_rows(
    candidates: Iterable[tuple[str, str, PageMetadata]],
    table: RegistryData, source: str, resource: str,
    merge: Callable[[PageMetadata, str], PageMetadata],
    title_for: Callable[[str], str],
) -> list[EditorialRow]:
    selection = role_property(table, "llm-wiki", "editorial_selection")
    if not selection:
        return []
    roles = {role: role_property(table, "llm-wiki", role) for role in (
        "editorial_primary", "page", "position",
    )}
    rows: list[EditorialRow] = []
    portable_schema = {key: value for key, value in table.items() if isinstance(key, str)}
    for identifier, title, raw in candidates:
        # Match the portable source relation before reading synchronized state.
        if resource not in fonts_ids(raw, portable_schema):
            continue
        meta = merge(raw, identifier)
        if (not meta.get("llm_wiki_managed") or meta.get("llm_wiki_stale") or meta.get("llm_wiki_role")
                or meta.get("llm_wiki_source_table_id") != source or meta.get("llm_wiki_resource_id") != resource):
            continue
        value = get_meta_value(meta, table, str(selection["id"]))
        kind: Literal["principal", "support", "review", "unselected"] = "unselected"
        if meta.get("llm_wiki_review_status") == "pending" or value == catalog_value(selection, "review"):
            kind = "review"
        elif value == catalog_value(selection, "principal"):
            kind = "principal"
        elif value == catalog_value(selection, "support"):
            kind = "support"
        parent = get_meta_value(meta, table, str((roles["editorial_primary"] or {}).get("id") or ""))
        target = parent[0] if isinstance(parent, list) and parent else parent
        section = str(meta.get("llm_wiki_section_id") or "")
        page = get_meta_value(meta, table, str((roles["page"] or {}).get("id") or ""))
        pos = get_meta_value(meta, table, str((roles["position"] or {}).get("id") or ""))
        rows.append({"id": identifier, "title": title, "kind": kind,
                     "parent": str(target or "").strip("[]").rsplit("|", 1)[-1],
                     "section": title_for(section) if section else "", "origin": integer_value(meta.get("llm_wiki_origin_order") or 0),
                     "page": integer_value(page or 0), "position": integer_value(pos or 0)})
    return sorted(rows, key=lambda row: (row["origin"], not row["page"], row["page"], row["position"], row["id"]))


def load_editorial_rows(resource: str, source: str) -> list[EditorialRow]:
    from backend.api import vault_routes
    from backend.services import llm_wiki_config, llm_wiki_storage

    brain = str(llm_wiki_config.load_config().get("brain_table_id") or "")
    manifest = llm_wiki_storage.load_manifest(source, resource)
    if not brain or manifest.get("resource_id") != resource or manifest.get("source_table_id") != source:
        return []
    table = vault_routes._table_by_id(brain) or {}  # noqa: SLF001

    @lru_cache(maxsize=256)
    def section_title(identifier: str) -> str:
        # Source-section paths are in synchronized metadata; do not read Markdown.
        info = llm_wiki_storage.index_page_metadata({"id": identifier})
        return str(info.get("llm_wiki_section_path") or "")

    return editorial_rows(
        ((p.id, p.title, p.metadata) for p in vault_routes._get_pages_for_table(brain)),  # noqa: SLF001
        table, source, resource,
        lambda meta, identifier: llm_wiki_storage.index_page_metadata({"id": identifier, "metadata": meta}),
        section_title,
    )


def index_source_context(index_id: str) -> dict[str, object]:
    from backend.api import vault_routes
    from backend.services import llm_wiki_config, llm_wiki_storage
    from backend.utils.metadata_io import MetadataUnavailable

    empty: dict[str, object] = {"resource_id": None, "source_table_id": None}
    brain = str(llm_wiki_config.load_config().get("brain_table_id") or "")
    if not brain or not index_id:
        return empty
    index = next((p for p in vault_routes._get_pages_for_table(brain) if p.id == index_id), None)  # noqa: SLF001
    if index is None:
        return empty
    try:
        meta = llm_wiki_storage.index_page_metadata(index)
    except MetadataUnavailable:
        return empty
    source, resource = meta.get("llm_wiki_source_table_id"), meta.get("llm_wiki_resource_id")
    if meta.get("llm_wiki_role") != "resource-index" or not isinstance(source, str) or not isinstance(resource, str):
        return empty
    return {"resource_id": resource, "source_table_id": source}

def _choices(schema: RegistryData, metadata: PageMetadata) -> tuple[object, str] | None:
    state = role_property(schema, "llm-wiki", "editorial_selection")
    related = role_property(schema, "llm-wiki", "editorial_primary")
    if not state or not related:
        return None
    outcome = get_meta_value(metadata, schema, str(state["id"]))
    target = single_target(get_meta_value(metadata, schema, str(related["id"])))
    return outcome, target


def reconcile_manual_parent(metadata: PageMetadata, previous: PageMetadata, schema: RegistryData | None) -> None:
    """A manual change to the editorial fields uses the same native parent projection."""
    if not schema:
        return
    before, after = _choices(schema, previous), _choices(schema, metadata)
    if after is None or before == after:
        return
    from backend.services import llm_wiki_storage
    from backend.utils.metadata_io import MetadataUnavailable

    child = str(metadata.get("id") or previous.get("id") or "")
    old = llm_wiki_storage.merge_page_metadata(previous, child)
    resource, source = old.get("llm_wiki_resource_id"), old.get("llm_wiki_source_table_id")
    if not child or not resource or not source or not old.get("llm_wiki_managed") or old.get("llm_wiki_stale"):
        return
    state = role_property(schema, "llm-wiki", "editorial_selection")
    target = after[1] if after[0] == catalog_value(state, "support") else ""
    if target:
        from backend.api import vault_routes as vr
        from fastapi import HTTPException

        active = {page.id: page for page in vr._get_pages_for_table(str(metadata.get("table_id") or ""))}  # noqa: SLF001
        seen = {child}
        cursor = target
        while cursor:
            if cursor in seen or len(seen) > 128 or cursor not in active:
                raise HTTPException(status_code=409, detail="editorial_parent_not_available")
            seen.add(cursor)
            try:
                candidate = llm_wiki_storage.index_page_metadata(active[cursor])
            except MetadataUnavailable as exc:
                raise HTTPException(status_code=409, detail="editorial_parent_not_available") from exc
            if (not candidate.get("llm_wiki_managed") or candidate.get("llm_wiki_stale")
                    or candidate.get("llm_wiki_resource_id") != resource or candidate.get("llm_wiki_source_table_id") != source):
                raise HTTPException(status_code=409, detail="editorial_parent_not_available")
            if cursor == target:
                choice = _choices(schema, candidate)
                if choice is None or choice[0] not in {catalog_value(state, "principal"), catalog_value(state, "review")}:
                    raise HTTPException(status_code=409, detail="editorial_parent_not_available")
            cursor = str(candidate.get("parent_id") or "")
    project_parent(metadata, old, target, child)


def refresh_if_choices_changed(page_id: str, old: PageMetadata, new: PageMetadata) -> None:
    """Refresh only this index after a manual metadata edit, never re-read the source."""
    from backend.api import vault_routes
    from backend.services import llm_wiki_config, llm_wiki_index_jobs, llm_wiki_storage

    brain = str(new.get("table_id") or "")
    config = llm_wiki_config.load_config()
    if not brain or brain != config.get("brain_table_id"):
        return
    schema = vault_routes._table_by_id(brain) or {}  # noqa: SLF001
    if _choices(schema, old) == _choices(schema, new):
        return
    state = llm_wiki_storage.merge_page_metadata(new, page_id)
    resource, source = state.get("llm_wiki_resource_id"), state.get("llm_wiki_source_table_id")
    if state.get("llm_wiki_managed") and not state.get("llm_wiki_stale") and isinstance(resource, str) and isinstance(source, str):
        llm_wiki_index_jobs.refresh_published_resource(brain, config, source, resource, {"index_changed_ids": [page_id]})


def _validate_editorial_edges(choices: list[dict[str, str]], by_id: dict[str, dict[str, str]]) -> None:
    from backend.services.llm_wiki_actions import LlmWikiActionError

    # Validate all edges before changing anything. A complementary idea may
    # refer to a principal awaiting validation but never to another child.
    for note in choices:
        relation = note.get("primary_id") or ""
        if ((note["kind"] == "support" and (not relation or relation == note["id"] or relation not in by_id
                                            or by_id[relation]["kind"] not in {"principal", "review"}))
                or (note["kind"] != "support" and relation)):
            raise LlmWikiActionError(422, "editorial_layout_invalid_parent")


def _validate_native_ancestry(by_id: dict[str, dict[str, str]], native_ancestry: dict[str, str]) -> None:
    from backend.services.llm_wiki_actions import LlmWikiActionError

    for ident, note in by_id.items():
        if note["kind"] != "support":
            continue
        seen = {ident}
        cursor = native_ancestry[ident]
        while cursor:
            if cursor in seen or cursor not in native_ancestry:
                raise LlmWikiActionError(409, "editorial_layout_keeps_existing_native_parent")
            seen.add(cursor)
            cursor = native_ancestry[cursor]


async def apply_reviewed_layout(resource: str, source: str, choices: list[dict[str, str]],
                                context: object) -> dict[str, int]:
    """Apply a complete previously reviewed layout without extraction or model calls."""
    import asyncio
    from backend.api import vault_routes as vr
    from backend.domains.vault.knowledge.schema_service import ensure_brain_fields_for_layout
    from backend.services import llm_wiki_config, llm_wiki_storage
    from backend.services.llm_wiki_actions import LlmWikiActionError
    from backend.services.llm_wiki_editorial_retry import _patch_editorial_page, _unchanged_publication
    from backend.services.llm_wiki_index_jobs import refresh_published_resource
    from backend.services.workspace_service import WorkspaceContext

    if not isinstance(context, WorkspaceContext):
        raise LlmWikiActionError(403, "editorial_layout_workspace_required")
    # These are coordinated File Provider reads on macOS, even for cached files.
    config = await asyncio.to_thread(llm_wiki_config.load_config)
    brain = str(config.get("brain_table_id") or "")
    manifest = await asyncio.to_thread(llm_wiki_storage.load_manifest, source, resource)
    job = str(manifest.get("last_job_id") or "")
    keys = {str(key) for key in iterable_values(manifest.get("managed_keys") or ())}
    if (not brain or not job or not keys or manifest.get("resource_id") != resource
            or manifest.get("source_table_id") != source
            or not await asyncio.to_thread(_unchanged_publication, job, source, resource)):
        raise LlmWikiActionError(409, "editorial_layout_publication_not_available")
    by_id = {row["id"]: row for row in choices}
    if len(choices) != len(by_id) or len(by_id) != len(keys):
        raise LlmWikiActionError(409, "editorial_layout_requires_exact_active_notes")
    _validate_editorial_edges(choices, by_id)
    await asyncio.to_thread(ensure_brain_fields_for_layout, brain, str(config.get("ui_locale") or "en"))
    schema = await asyncio.to_thread(vr._table_by_id, brain) or {}  # noqa: SLF001
    status = role_property(schema, "llm-wiki", "editorial_selection")
    related = role_property(schema, "llm-wiki", "editorial_primary")
    if not status or not related:
        raise LlmWikiActionError(409, "editorial_layout_fields_not_available")
    sid, rid = str(status["id"]), str(related["id"])
    patch_list: list[tuple[str, str, dict[str, object]]] = []
    managed_key: dict[str, str] = {}
    seen_keys: set[str] = set()
    native_ancestry: dict[str, str] = {}
    for ident, note in sorted(by_id.items(), key=lambda item: item[1]["kind"] == "support"):
        path, raw, _, _, etag = await asyncio.to_thread(vr._find_and_read_patch_page, ident, note["etag"], False)  # noqa: SLF001
        if not path or raw is None or not etag or etag != note["etag"]:
            raise LlmWikiActionError(409, "editorial_layout_note_changed")
        previous = await asyncio.to_thread(llm_wiki_storage.merge_page_metadata, raw, ident)
        key = str(previous.get("llm_wiki_key") or "")
        if (previous.get("llm_wiki_stale") or not previous.get("llm_wiki_managed") or previous.get("table_id") != brain
                or previous.get("llm_wiki_resource_id") != resource or previous.get("llm_wiki_source_table_id") != source
                or key not in keys or key in seen_keys):
            raise LlmWikiActionError(409, "editorial_layout_note_changed")
        managed_key[ident] = key
        seen_keys.add(key)
        target = note.get("primary_id") or ""
        label = catalog_value(status, note["kind"])
        current, current_related = get_meta_value(previous, schema, sid), get_meta_value(previous, schema, rid)
        if current not in (None, "", label) or single_target(current_related) not in ("", target):
            raise LlmWikiActionError(409, "editorial_layout_keeps_existing_manual_choices")
        patch: dict[object, object] = {sid: label, rid: [target] if target else []}
        project_parent(patch, previous, target, ident)
        native_ancestry[ident] = str(patch.get("parent_id", previous.get("parent_id")) or "")
        if target and patch.get("parent_id") != target and previous.get("parent_id") != target:
            raise LlmWikiActionError(409, "editorial_layout_keeps_existing_native_parent")
        if current != label or single_target(current_related) != target or any(
                k in patch and previous.get(k) != patch[k] for k in ("parent_id", "llm_wiki_editorial_parent_id")):
            patch_list.append((ident, etag, {str(k): v for k, v in patch.items()}))
    _validate_native_ancestry(by_id, native_ancestry)
    for ident, etag, changes in patch_list:
        if not await asyncio.to_thread(_unchanged_publication, job, source, resource):
            raise LlmWikiActionError(409, "editorial_layout_publication_changed")
        await _patch_editorial_page(ident, etag, changes, context, (brain, source, resource, managed_key[ident]))
    refreshed = await asyncio.to_thread(refresh_published_resource, brain, config, source, resource,
                                        {"index_changed_ids": list(by_id)})
    return {"updated": len(patch_list), "total": len(by_id),
            "pending_indexes": int(str(refreshed.get("pending_indexes") or 0))}
