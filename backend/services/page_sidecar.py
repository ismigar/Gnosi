"""Sidecar I/O for internal page metadata.

See `docs/dev_memory/directives/sidecar_internal_metadata.md` for the full
design. In short: internal rule_engine flags (`*_manual`) and template flags
(`is_template`, `is_default_template`) must NOT appear in the `.md`
frontmatter. They are persisted at:

    <vault>/.gnosi/page_meta/<page_id>.json

The user opens the `.md` in any editor and only sees semantic metadata.
"""

from __future__ import annotations

from backend.utils.metadata_io import MetadataUnavailable, ensure_metadata_local, read_vault_text

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Optional

from backend.config.logger_config import get_logger
from backend.domains.vault.registry.records import is_record
from backend.domains.vault.registry.state import RegistryData
from backend.utils.safe_io import safe_write_json

log = get_logger(__name__)

# Static keys that always go to the sidecar.
SIDECAR_STATIC_KEYS = frozenset({"is_template", "is_default_template"})

# Subfolder inside `.gnosi/` for the sidecars.
SIDECAR_SUBDIR = "page_meta"
Metadata = RegistryData


def is_sidecar_key(key: object) -> bool:
    """Indicates whether a metadata key is internal and must go to the sidecar."""
    if not isinstance(key, str):
        return False
    if key in SIDECAR_STATIC_KEYS:
        return True
    # All *_manual are rule_engine flags and must not live in the .md.
    return key.endswith("_manual")


def split_metadata(metadata: object) -> tuple[Metadata, Metadata]:
    """Splits the dict into (frontmatter_meta, sidecar_meta).

    The frontmatter contains everything semantic for the user; the sidecar
    only the internal flags. The original dict is not modified.

    """
    if not is_record(metadata):
        return {}, {}
    fm: Metadata = {}
    sc: Metadata = {}
    for k, v in metadata.items():
        if is_sidecar_key(k):
            sc[k] = v
        else:
            fm[k] = v
    return fm, sc


@lru_cache(maxsize=512)
def _find_vault_root(start: Path) -> Optional[Path]:
    """Walking up from `start`, returns the first ancestor that contains `.gnosi/`.

    Cached because it's called from every `parse_frontmatter`; there are
    typically few vaults per process and the search is cheap, but doing it
    3000+ times in a scan does show up. The cache keys on the ancestor (a
    Path), not the file; that's enough.

    """
    try:
        current = start.resolve() if start else None
    except OSError:
        current = start
    # Never treat $HOME as a vault root: `~/.gnosi` is the app's home config
    # fallback, so a page whose vault has no `.gnosi/` yet (a freshly created or
    # restored vault) would otherwise walk up to HOME and misroute its sidecars
    # into `~/.gnosi/page_meta/`.
    try:
        home = Path(os.environ.get("HOME_HOST_PATH") or Path.home()).resolve()
    except MetadataUnavailable:
        raise
    except Exception:
        home = None
    while current and current != current.parent:
        if home is not None and current == home:
            break
        if (current / ".gnosi").is_dir():
            return current
        current = current.parent
    return None


def clear_vault_root_cache() -> None:
    """Drop the `_find_vault_root` cache (call on vault create/switch so a newly
    scaffolded `.gnosi/` is picked up without a restart)."""
    _find_vault_root.cache_clear()


def vault_root_for(file_path: Optional[Path]) -> Optional[Path]:
    """Public version. The lru cache lives on `_find_vault_root` per parent."""
    if not file_path:
        return None
    return _find_vault_root(Path(file_path).parent)


def sidecar_path_for(vault_root: Path, page_id: str) -> Path:
    """Sidecar location for a given page_id within a vault."""
    return Path(vault_root) / ".gnosi" / SIDECAR_SUBDIR / f"{page_id}.json"


def read_sidecar(vault_root: Path, page_id: str) -> Metadata:
    """Reads the sidecar JSON. Returns `{}` if it doesn't exist or is corrupt."""
    if not vault_root or not page_id:
        return {}
    path = sidecar_path_for(vault_root, page_id)
    if not path.exists():
        return {}
    try:
        data: object = json.loads(read_vault_text(path, root=vault_root))
        if is_record(data):
            return data
        log.warning(f"Sidecar at {path} is not a dictionary; ignoring it")
        return {}
    except (OSError, json.JSONDecodeError) as e:
        log.warning(f"Could not read sidecar {path}: {e}")
        return {}


def write_sidecar(vault_root: Path, page_id: str, sidecar_meta: Metadata) -> bool:
    """Write or delete the sidecar, reporting whether the change reached disk."""
    if not vault_root or not page_id:
        return False
    path = sidecar_path_for(vault_root, page_id)
    ensure_metadata_local(path)
    try:
        if sidecar_meta:
            safe_write_json(path, sidecar_meta, ensure_ascii=False, indent=2)
        else:
            path.unlink(missing_ok=True)
    except OSError as error:
        log.warning("Could not update sidecar %s: %s", path, error)
        return False
    return True


def delete_sidecar(vault_root: Path, page_id: str) -> None:
    """Removes a page's sidecar (e.g. when deleting the page)."""
    if not vault_root or not page_id:
        return
    path = sidecar_path_for(vault_root, page_id)
    if path.exists():
        try:
            path.unlink()
        except OSError as e:
            log.warning(f"Could not delete sidecar {path}: {e}")


def apply_sidecar_to(metadata: object, file_path: Optional[Path]) -> Metadata:
    """Given metadata just parsed from the frontmatter, merges in the
    corresponding sidecar if the vault root can be derived and the page has an id.

    ALWAYS returns a dict (possibly the same as the input if nothing was
    merged). Does not modify the input in place.

    """
    if not is_record(metadata) or not metadata:
        return metadata if is_record(metadata) else {}
    page_id = metadata.get("id")
    if not page_id:
        return metadata
    vault_root = vault_root_for(file_path)
    if not vault_root:
        return metadata
    sidecar = read_sidecar(vault_root, str(page_id))
    if not sidecar:
        return metadata
    merged = dict(metadata)
    # The sidecar wins for its own keys (it is the source of truth for
    # internal flags; if the .md still has legacy ones, the sidecar reflects
    # the correct state).
    for k, v in sidecar.items():
        merged[k] = v
    return merged


def persist_page_sidecar(metadata: object, file_path: Path | None) -> tuple[Metadata, Metadata]:
    """Return portable frontmatter and the internal flags actually stored."""
    frontmatter, flags = split_metadata(metadata)
    page_id = metadata.get("id") if is_record(metadata) else None
    vault_root = vault_root_for(file_path) if file_path else None
    if not page_id or not vault_root:
        # Legacy pages without a resolvable sidecar retain their flags inline.
        return (dict(metadata) if is_record(metadata) else {}), flags
    page_id = str(page_id)
    if not write_sidecar(vault_root, page_id, flags):
        flags = read_sidecar(vault_root, page_id)
    return frontmatter, flags


def persist_sidecar_from(metadata: object, file_path: Path | None) -> Metadata:
    """Persist internal flags and return the portable frontmatter."""
    return persist_page_sidecar(metadata, file_path)[0]
