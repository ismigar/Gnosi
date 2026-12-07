"""Durable, cloud-aware maintenance of the indexes affected by a publication."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from threading import RLock
from typing import cast
from uuid import uuid4

from backend.config.logger_config import get_logger
from backend.domains.llm_wiki import index_rendering as llm_wiki_index_rendering
from backend.domains.llm_wiki import search_index as llm_wiki_search_index
from backend.domains.vault.pages.foundation_values import PageMetadata
from backend.domains.vault.registry.records import is_record
from backend.platform.files.availability import MetadataUnavailable
from backend.services import llm_wiki_config, llm_wiki_indices as indexes, llm_wiki_storage
from backend.utils.open_values import get_value, integer_value, iterable_values
from backend.utils.safe_io import safe_write_json

logger = get_logger(__name__)
_QUEUE_LOCK = RLock()

def _queued_refreshes() -> Path:
    return llm_wiki_storage.local_root() / "index-pending.json"


def _load_refreshes(path: Path) -> dict[str, dict[str, object]]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(value, dict) or not all(isinstance(item, dict) for item in value.values()):
        raise ValueError("Invalid pending Brain index refreshes")
    return value


def _ids(value: object) -> set[str]:
    return {item for item in value if isinstance(item, str) and item} if isinstance(value, (list, tuple, set)) else set()


def _merge_group_keys(target: dict[str, set[str]], raw: object) -> None:
    if isinstance(raw, dict):
        for key, values in raw.items():
            target.setdefault(str(key), set()).update(_ids(values))


def refresh_published_resource(
    brain_table_id: str, config: dict[str, object], source_table_id: str, resource_id: str,
    report: dict[str, object],
) -> dict[str, object]:
    """Durably queue the published delta, then apply what is already readable."""
    path = _queued_refreshes()
    key = json.dumps([brain_table_id, source_table_id, resource_id])
    with _QUEUE_LOCK:
        queue = _load_refreshes(path)
        old = queue.get(key, {})
        groups: dict[str, set[str]] = {}
        _merge_group_keys(groups, old.get("prior_groups"))
        _merge_group_keys(groups, report.get("index_prior_groups"))
        resource_ids = _ids(report.get("index_resource_ids")) | _ids(old.get("resource_ids"))
        changed = _ids(report.get("index_changed_ids", report.get("created_ids"))) | _ids(old.get("changed"))
        entry: dict[str, object] = {
            "brain_table_id": brain_table_id, "source_table_id": source_table_id, "resource_id": resource_id,
            "generation": uuid4().hex,
            "changed": sorted(changed), "resource_ids": sorted(resource_ids | changed),
            "prior_groups": {field: sorted(keys) for field, keys in groups.items()},
        }
        queue[key] = entry
        safe_write_json(path, queue, ensure_ascii=False)
    # A full maintenance scan may spend minutes in OneDrive. Publication
    # already wrote its notes; leave this delta queued rather than waiting.
    if not indexes._INDEX_LOCK.acquire(blocking=False):
        return _deferred_scope(entry)
    try:
        return _run_pending_refresh(path, key, entry, config, allow_cloud=False)
    finally:
        indexes._INDEX_LOCK.release()


def index_publication(
    brain_table_id: str, config: dict[str, object], source_table_id: str, resource_id: str,
    resource_title: str, report: dict[str, object],
) -> dict[str, object]:
    result = refresh_published_resource(brain_table_id, config, source_table_id, resource_id, report)
    if result["pending_notes"] or result["pending_indexes"]:
        locale = str(config.get("ui_locale") or "en").split("-", 1)[0].lower()
        notice = {
            "ca": "Les notes s’han publicat. Part de l’índex queda pendent: quan els fitxers siguin disponibles, fes servir Eines del Cervell → Revisar Cervell.",
            "es": "Las notas se han publicado. Parte del índice está pendiente: cuando los archivos estén disponibles, usa Herramientas del Cerebro → Revisar Cerebro.",
            "fr": "Les notes sont publiées. Une partie de l’index reste en attente : lorsque les fichiers seront disponibles, lancez la révision du Cerveau.",
            "en": "The notes are published. Part of the index is pending. When the files are available, use Brain tools → Review Brain.",
        }
        report["warnings"] = [notice.get(locale, notice["en"]), *iterable_values(report.get("warnings") or [])]
    if indexes._INDEX_LOCK.acquire(blocking=False):
        try:
            _write_publication_log(brain_table_id, source_table_id, resource_id, resource_title, report)
        finally:
            indexes._INDEX_LOCK.release()
    return result


def _write_publication_log(
    brain_table_id: str, source_table_id: str, resource_id: str, resource_title: str,
    report: dict[str, object],
) -> None:
    # The auxiliary log must never force a full vault migration or downgrade
    # a completed publication when its file is unavailable.
    pages, unknown = _index_snapshot(brain_table_id)
    pages_token = indexes._INDEX_PAGES.set(pages)
    local_token = indexes._INDEX_LOCAL.set(True)
    unknown_token = indexes._INDEX_UNKNOWN.set(bool(unknown))
    try:
        indexes.append_log(brain_table_id, resource_title=resource_title, resource_id=resource_id,
                   source_table_id=source_table_id, report=report)
    except MetadataUnavailable:
        logger.info("Brain publication log unavailable for resource %s", resource_id)
    finally:
        indexes._INDEX_UNKNOWN.reset(unknown_token)
        indexes._INDEX_LOCAL.reset(local_token)
        indexes._INDEX_PAGES.reset(pages_token)


def retry_pending_indexes(brain_table_id: str, config: dict[str, object]) -> dict[str, object] | None:
    """Retry saved index work without re-reading or publishing any source."""
    with indexes._INDEX_LOCK:
        path = _queued_refreshes()
        with _QUEUE_LOCK:
            queue = _load_refreshes(path)
        keys = [key for key, entry in queue.items() if entry.get("brain_table_id") == brain_table_id]
        if not keys:
            return None
        return _summarize_refreshes([
            _run_pending_refresh(path, key, queue[key], config, allow_cloud=True) for key in keys
        ])


def _summarize_refreshes(reports: list[dict[str, object]]) -> dict[str, object]:
    return {
        "incremental": True,
        **{key: sum(integer_value(report.get(key) or 0) for report in reports)
           for key in ("resource_indexes", "dimension_indexes", "search_cache_notes", "pending_notes", "pending_indexes")},
    }


def _deferred_scope(entry: dict[str, object]) -> dict[str, object]:
    return {"incremental": True, "resource_indexes": 0, "dimension_indexes": 0,
            "search_cache_notes": 0, "pending_notes": len(_ids(entry.get("changed"))), "pending_indexes": 1}


def _run_pending_refresh(
    path: Path, key: str, entry: dict[str, object], config: dict[str, object], *, allow_cloud: bool,
) -> dict[str, object]:
    with _QUEUE_LOCK:
        current = _load_refreshes(path).get(key)
        if current != entry:
            return _deferred_scope(current or entry)
    try:
        report, pending_ids = _refresh_index_scope(config, entry, allow_cloud=allow_cloud)
    except MetadataUnavailable:
        return _deferred_scope(entry)
    with _QUEUE_LOCK:
        queue = _load_refreshes(path)
        # Another publication may have enlarged the same scope while this
        # refresh was running. Never acknowledge or erase its newer delta.
        if queue.get(key) == entry:
            if pending_ids or report["pending_indexes"]:
                queue[key] = {**entry, "changed": sorted(pending_ids)}
            else:
                queue.pop(key, None)
            safe_write_json(path, queue, ensure_ascii=False)
    return report


def _index_snapshot(brain_table_id: str, hydrate_ids: set[str] | None = None) -> tuple[list[object], dict[str, PageMetadata]]:
    known: list[object] = []
    unknown: dict[str, PageMetadata] = {}
    for page in indexes._brain_pages(brain_table_id):
        identifier = indexes._page_id(page)
        if not identifier:
            continue
        raw = (get_value(page, "metadata") if is_record(page) else getattr(page, "metadata", None)) or {}
        try:
            meta = llm_wiki_storage.index_page_metadata(page)
        except MetadataUnavailable:
            if hydrate_ids and identifier in hydrate_ids:
                try:
                    meta = indexes._meta(page)
                except MetadataUnavailable:
                    unknown[identifier] = dict(raw) if is_record(raw) else {}
                    continue
            else:
                unknown[identifier] = dict(raw) if is_record(raw) else {}
                continue
        known.append({"id": identifier, "path": indexes._path(page),
                      "title": indexes._title(page) or meta.get("title"), "metadata": meta})
    return known, unknown


def _replace_index_entry(entries: list[dict[str, object]], written: dict[str, object]) -> None:
    entries[:] = [item for item in entries if item["id"] != written["id"]]
    entries.append(written)


def _refresh_dimensions(
    brain: str, groups: dict[str, set[str]], props: dict[str, dict[str, object]],
    readings: list[object], permanents: list[object], config: dict[str, object],
    deps: llm_wiki_index_rendering.RenderingDependencies, unknown: dict[str, PageMetadata],
    dimension_links: list[dict[str, object]], *, membership_incomplete: bool,
) -> tuple[int, int]:
    dimension_count = pending = 0
    # Use the complete known membership of each affected value, never just
    # this book's notes. Preserve old links if membership is uncertain.
    for field, keys in groups.items():
        if not (prop := props.get(field)):
            continue
        uncertain = {
            key for value in unknown.values()
            for key in llm_wiki_index_rendering.dimension_keys(value, prop)
        }
        for value_key in keys:
            if value_key in uncertain or membership_incomplete:
                pending += 1
                continue
            try:
                written_items = llm_wiki_index_rendering.rebuild_dimension_indexes(
                    brain, prop, readings, permanents, config, dependencies=deps, only_keys={value_key},
                )
                if not written_items:
                    selector: dict[str, object] = {
                        "llm_wiki_dimension_field_id": field, "llm_wiki_dimension_value_key": value_key,
                    }
                    old = indexes._find_managed_page(brain, indexes.ROLE_DIMENSION_INDEX, selector=selector)
                    if old:
                        written_items = [indexes._upsert_managed_page(
                            brain, indexes._title(old), indexes.ROLE_DIMENSION_INDEX, f"dimension:{field}:{value_key}",
                            "—", selector=selector,
                        )]
                for written in written_items:
                    _replace_index_entry(dimension_links, written)
                dimension_count += len(written_items)
            except MetadataUnavailable:
                pending += 1
    return dimension_count, pending


def _refresh_index_scope(
    config: dict[str, object], entry: dict[str, object], *, allow_cloud: bool,
) -> tuple[dict[str, object], set[str]]:
    brain = str(entry["brain_table_id"])
    source, resource = str(entry["source_table_id"]), str(entry["resource_id"])
    changed = _ids(entry.get("changed"))
    resource_ids = _ids(entry.get("resource_ids"))
    pages, unknown = _index_snapshot(brain, (changed | resource_ids) if allow_cloud else None)

    def meta(page: object) -> PageMetadata:
        return cast(PageMetadata, get_value(page, "metadata") or {})

    def kind(page: object) -> str:
        return llm_wiki_config.metadata_note_type(meta(page))

    deps = replace(indexes._index_rendering_dependencies(), metadata=meta, note_kind=kind)
    by_id = {indexes._page_id(page): page for page in pages}
    resource_pages = [page for page in pages if meta(page).get("llm_wiki_role") == indexes.ROLE_RESOURCE_INDEX]
    dimension_pages = [page for page in pages if meta(page).get("llm_wiki_role") == indexes.ROLE_DIMENSION_INDEX]
    readings = [page for page in pages if kind(page) == "lectura" and not meta(page).get("llm_wiki_stale")]
    permanents = [page for page in pages if kind(page) == "permanent"]
    related = [page for page in readings if (
        str(meta(page).get("llm_wiki_resource_id") or "") == resource
        and str(meta(page).get("llm_wiki_source_table_id") or "") == source
    )]
    # If a just-written row has not reached the registry yet, don't overwrite
    # a complete resource index with a shorter list.
    missing_resource = resource_ids - by_id.keys()
    uncertain_indexes = any(
        llm_wiki_config.metadata_note_type(value) not in {"lectura", "permanent"}
        for value in unknown.values()
    )
    uncertain_membership = any(not llm_wiki_config.metadata_note_type(value) for value in unknown.values())
    table = indexes._table(brain) or {}
    props = {str(prop["id"]): prop for prop in iterable_values(table.get("properties") or [])
             if isinstance(prop, dict) and prop.get("id")}
    source_config = next((item for item in iterable_values(config.get("source_tables") or [])
                          if isinstance(item, dict) and item.get("table_id") == source), {})
    groups: dict[str, set[str]] = {}
    _merge_group_keys(groups, entry.get("prior_groups"))
    for field in iterable_values(config.get("index_field_ids") or []):
        if prop := props.get(str(field)):
            groups.setdefault(str(field), set()).update(
                key for page in related for key in llm_wiki_index_rendering.dimension_keys(meta(page), prop)
            )

    pages_token = indexes._INDEX_PAGES.set(pages)
    local_token = indexes._INDEX_LOCAL.set(not allow_cloud)
    unknown_token = indexes._INDEX_UNKNOWN.set(uncertain_indexes)
    pending = 0
    resource_count = 0
    blocked_ids = changed - by_id.keys()
    try:
        records = []
        for identifier in sorted(changed & by_id.keys()):
            page = by_id[identifier]
            try:
                path = indexes._path(page)
                if path is None or not path.is_file():
                    raise MetadataUnavailable(path=path)
                _, body = indexes._read_page(path)
            except MetadataUnavailable:
                blocked_ids.add(identifier)
                continue
            records.append(llm_wiki_search_index.search_record(
                identifier, indexes._title(page), kind(page), meta(page), body, indexes.search_vector,
            ))
        search_count = llm_wiki_search_index.apply_search_delta(
            brain, records, dependencies=indexes._search_dependencies(), path_for_index=indexes._fts_path, logger=logger,
        )

        def index_entry(page: object) -> dict[str, object]:
            return {"id": indexes._page_id(page), "title": indexes._title(page)}

        resource_links = [index_entry(page) for page in resource_pages]
        dimension_links = [index_entry(page) for page in dimension_pages]
        if missing_resource:
            pending += 1
        elif related or any(meta(page).get("llm_wiki_resource_id") == resource and
                            meta(page).get("llm_wiki_source_table_id") == source for page in resource_pages):
            try:
                written = llm_wiki_index_rendering.upsert_resource_index(
                    brain, source, resource, related, source_config, config, props, dependencies=deps,
                )
                _replace_index_entry(resource_links, written)
                resource_count = 1
            except MetadataUnavailable:
                pending += 1

        dimension_count, pending_dimensions = _refresh_dimensions(
            brain, groups, props, readings, permanents, config, deps, unknown, dimension_links,
            membership_incomplete=bool(missing_resource) or uncertain_membership,
        )
        pending += pending_dimensions
        if uncertain_indexes:
            pending += 1
        else:
            try:
                llm_wiki_index_rendering.rebuild_general_index(
                    brain, resource_links, dimension_links, config, dependencies=deps,
                )
            except MetadataUnavailable:
                pending += 1
        if blocked_ids:
            indexes.mark_search_index_stale(brain)
        return {
            "incremental": True, "resource_indexes": resource_count, "dimension_indexes": dimension_count,
            "search_cache_notes": search_count, "pending_notes": len(blocked_ids), "pending_indexes": pending,
        }, blocked_ids
    finally:
        indexes._INDEX_UNKNOWN.reset(unknown_token)
        indexes._INDEX_LOCAL.reset(local_token)
        indexes._INDEX_PAGES.reset(pages_token)
