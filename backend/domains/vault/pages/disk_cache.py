"""Validate derived page-index data before it is published to shared state."""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import TypeGuard

from backend.services.library_paths import is_library_path
from backend.domains.vault.pages.index_entries import PageCacheEntry, newer_index_entry
from backend.utils.metadata_io import MetadataUnavailable, read_metadata_text


def coverage_path(cache: Path) -> Path:
    return cache.with_suffix(".coverage.json")


def full_coverage_record(vault_key: str, raw: str) -> dict[str, str]:
    return {"vault": vault_key, "sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest()}


def has_full_coverage(cache: Path, vault_key: str, raw: str) -> bool:
    try:
        record: object = json.loads(read_metadata_text(coverage_path(cache)))
    except (OSError, ValueError, MetadataUnavailable):
        return False
    return record == full_coverage_record(vault_key, raw)


def _is_entry(value: object) -> TypeGuard[PageCacheEntry]:
    return isinstance(value, dict) and all(isinstance(key, str) for key in value)


def _is_document(value: object) -> TypeGuard[dict[str, PageCacheEntry]]:
    return isinstance(value, dict) and all(
        isinstance(key, str) and _is_entry(entry) for key, entry in value.items()
    )


def confirmed_trash_ids(vault: Path) -> frozenset[str]:
    """Recover durable soft deletes without scanning or hydrating live notes."""
    ids: set[str] = set()
    try:
        with os.scandir(vault / ".trash") as entries:
            for entry in entries:
                try:
                    path = Path(entry.path)
                    if (entry.is_dir(follow_symlinks=False) and (path / "_trash.json").is_file()
                            and (path / "page.md").is_file()):
                        ids.add(entry.name)
                except OSError:
                    continue
    except OSError:
        pass
    return frozenset(ids)


def prepare_page_index(
    document: object, make_path: Callable[[str], Path] = Path, *,
    trashed_ids: frozenset[str] = frozenset(), vault: Path | None = None,
) -> tuple[dict[str, PageCacheEntry], dict[object, str], list[Path]]:
    """Retain open entries and raw IDs; reject an unusable derived envelope.

    No source file or shared state is modified. In particular, a truthy
    unhashable ID must fail here, before an initialized cache can be replaced.
    Unknown fields and falsy IDs retain their existing cache behavior.
    """
    if not _is_document(document):
        raise ValueError("Invalid page-index cache: expected path-to-entry objects")
    if trashed_ids:
        document = {path: entry for path, entry in document.items()
                    if not (isinstance(page_id := entry.get("id"), str) and page_id in trashed_ids)}
    if vault is not None:
        # Old snapshots included attachments, sometimes with a pending flag or
        # the same id as a note. Discard them before stat and deduplication.
        excluded_paths: set[str] = set()
        for raw_path, entry in document.items():
            alias_path = Path(raw_path)
            if is_library_path(vault, alias_path):
                excluded_paths.add(raw_path)
                continue
            if entry.get("id") != alias_path.stem or not alias_path.is_relative_to(vault):
                continue
            try:
                # Metadata only: a temporarily unavailable file is not a deletion.
                alias_path.stat()
            except FileNotFoundError:
                excluded_paths.add(raw_path)
            except OSError:
                continue
        if excluded_paths:
            document = {path: entry for path, entry in document.items() if path not in excluded_paths}
    id_map: dict[object, str] = {}
    files_ordered: list[Path] = []
    for path, entry in document.items():
        files_ordered.append(make_path(path))
        page_id = entry.get("id")
        if page_id and newer_index_entry(entry, document.get(id_map.get(page_id, ""))):
            id_map[page_id] = path
    return document, id_map, files_ordered
