"""Read the latest published locations for a resource's grouped index."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from backend.domains.llm_wiki.origins import origin_id
from backend.domains.llm_wiki.reading_section_index import Section
from backend.domains.vault.registry.records import is_record
from backend.platform.files.availability import MetadataUnavailable
from backend.services import llm_wiki_storage as storage
from backend.utils.open_values import get_value, integer_value, iterable_values


def _published_checkpoint(table: str, resource: str) -> tuple[dict[str, Any], dict[str, Any]]:
    try:
        manifest = storage.load_manifest(table, resource)
        job_id = str(manifest.get("last_job_id") or "")
        checkpoint = storage.load_checkpoint(job_id, "reduced-plan") if job_id else None
    except MetadataUnavailable:
        return {}, {}
    if manifest.get("resource_id") != resource or manifest.get("source_table_id") != table:
        return {}, {}
    return manifest, dict(checkpoint) if isinstance(checkpoint, dict) else {}


def _page_number(value: object) -> int:
    return value if type(value) is int and value > 0 else 0


def _primary_citation(note: dict[str, Any], snapshots: set[str]) -> dict[str, object] | None:
    primary = str(note.get("source_segment_id") or "")
    cites = [c for c in iterable_values(note.get("citations") or ()) if isinstance(c, dict)]
    for cite in sorted(cites, key=lambda value: value.get("segment_id") != primary):
        snapshot = str(cite.get("snapshot_id") or "")
        locator = cite.get("locator")
        if snapshot not in snapshots or not is_record(locator):
            continue
        page = _page_number(locator.get("page"))
        segment, origin = cite.get("segment_id"), cite.get("origin_id")
        if page > 0 and segment and origin:
            return dict(page=page, snapshot=snapshot, segment=segment, origin=origin)
    return None


def published_citations(
    table: str, resource: str, note_segments: Mapping[str, str],
) -> dict[str, Mapping[str, object]]:
    manifest, checkpoint = _published_checkpoint(table, resource)
    origins = [row for row in iterable_values(manifest.get("origins") or ())
               if is_record(row) and row.get("kind") == "pdf" and row.get("snapshot_id")]
    snapshots = {str(row["snapshot_id"]) for row in origins}
    raw_plan = checkpoint.get("plan")
    raw_notes = raw_plan.get("notes") if is_record(raw_plan) else None
    result: dict[str, Mapping[str, object]] = {}
    for note in iterable_values(raw_notes or ()):
        if not isinstance(note, dict):
            continue
        key = str(note.get("managed_key") or "")
        if key in note_segments and (citation := _primary_citation(note, snapshots)):
            result[key] = citation
    missing = {key: seg for key, seg in note_segments.items() if key not in result and seg}
    for descriptor in origins:
        if not missing:
            break
        snapshot_id = str(descriptor["snapshot_id"])
        try:
            snapshot = storage.load_source_snapshot(table, resource, snapshot_id)
        except MetadataUnavailable:
            continue
        if not snapshot or snapshot.get("content_hash") != descriptor.get("content_hash"):
            continue
        positions = {
            str(row.get("id")): _page_number(get_value(row.get("locator") or {}, "page"))
            for row in iterable_values(snapshot.get("segments") or ()) if is_record(row) and row.get("id")
        }
        for key, segment in list(missing.items()):
            if (page := positions.get(segment, 0)) > 0:
                result[key] = dict(page=page, snapshot=snapshot_id, segment=segment,
                                   origin=origin_id(snapshot))
                del missing[key]
    return result


def section_rows(table: str, resource: str, pages: list[object], wanted: set[str]) -> dict[str, Section]:
    result: dict[str, Section] = {}
    for page in pages:
        key = str(page.get("id") if is_record(page) else getattr(page, "id", ""))
        if key not in wanted:
            continue
        try:
            meta = storage.index_page_metadata(page)
        except MetadataUnavailable:
            continue
        if (meta.get("llm_wiki_source_table_id") != table or meta.get("llm_wiki_resource_id") != resource
                or meta.get("llm_wiki_section_stale")):
            continue
        label = str(meta.get("llm_wiki_section_path") or "").split(" › ")[-1]
        if label:
            result[key] = Section(key, label, tuple(integer_value(value) for value in
                                                   iterable_values(meta.get("llm_wiki_section_order") or ())))
    return result
