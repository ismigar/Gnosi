"""Optimistic concurrency tokens for a page and its persisted metadata."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path

from backend.domains.vault.registry.state import RegistryData
from backend.platform.files.coordinated import batch_snapshots
from backend.services.page_sidecar import split_metadata
from backend.utils.metadata_io import read_vault_bytes


def page_revision(raw: bytes, metadata: RegistryData) -> str:
    """Fingerprint saved bytes and internal flags without filesystem timestamps."""
    _, sidecar = split_metadata(metadata)
    # Match the JSON representation used by the sidecar, including key coercion.
    flags = json.loads(json.dumps(sidecar, default=str))
    canonical_flags = json.dumps(flags, sort_keys=True, ensure_ascii=False).encode("utf-8")
    page_digest = hashlib.sha256(raw).digest()
    return f"sha256-{hashlib.sha256(page_digest + canonical_flags).hexdigest()}"


def read_page_revision(
    path: Path,
    parse: Callable[[str, Path], tuple[RegistryData, str]],
    *,
    root: Path | None,
) -> tuple[RegistryData, str, str, str]:
    """Bind the returned text and token to the same coordinated file read."""
    # Detail and PATCH read a record and its sidecar under separate grants.
    token = batch_snapshots.set(batch_snapshots.get() or (root is not None and "BD" in path.parts))
    try:
        raw = read_vault_bytes(path, root=root)
        text = raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        metadata, body = parse(text, path)
        return metadata, body, text, page_revision(raw, metadata)
    finally:
        batch_snapshots.reset(token)
