"""Bounded evidence that already indexed book identities match coordinated reads."""
from __future__ import annotations

from collections import OrderedDict
from hashlib import sha256
from itertools import product
from pathlib import Path
from threading import Lock
from typing import NamedTuple

from backend.platform.files.availability import MetadataUnavailable
from backend.platform.files.coordinated import is_cloud_placeholder
from backend.services.page_sidecar import sidecar_path_for, vault_root_for
from backend.utils.metadata_io import AllocatedFileStamp, NativeStampBatch, allocated_vault_file_stamp


_lock = Lock()
_verified: OrderedDict[bytes, None] = OrderedDict()


def fingerprint(root: Path, path: Path, page_id: str, schema: bytes, identity: str,
                batch: NativeStampBatch | None = None) -> bytes | None:
    """Never cache provider bytes. Bind the public projection to both exact sources."""
    if not page_id or Path(page_id).name != page_id or not path.is_absolute():
        return None
    try:
        source = batch.stamp(path) if batch is not None else allocated_vault_file_stamp(path, root=root)
        if source is None or vault_root_for(path) != root:
            return None
        try:
            side = sidecar_path_for(root, page_id)
            flags = batch.stamp(side) if batch is not None else allocated_vault_file_stamp(side, root=root)
            if flags is None:
                return None
        except FileNotFoundError:
            flags = None
    except (OSError, ValueError, MetadataUnavailable):
        return None
    return sha256(repr((root, page_id, source, flags, schema, identity)).encode()).digest()


def verified(key: bytes | None) -> bool:
    with _lock:
        return key is not None and key in _verified


def remember(key: bytes) -> None:
    with _lock:
        _verified[key] = None
        if len(_verified) > 16384:
            _verified.popitem(last=False)


def load(path: Path, *, restore: bool = True) -> set[bytes]:
    """Restore only opaque comparisons. Every use still rechecks the live revisions."""
    from backend.utils.metadata_io import read_metadata_text

    try:
        if not path.is_file() or path.stat().st_size > 16384 * 65:
            return set()
        keys = {bytes.fromhex(line) for line in read_metadata_text(path).splitlines() if len(line) == 64}
    except (OSError, ValueError, MetadataUnavailable):
        return set()
    if restore:
        for key in keys:
            remember(key)
    return keys


def save(path: Path, keys: set[bytes]) -> None:
    from backend.utils.safe_io import safe_write_text

    if keys and len(keys) <= 16384:
        safe_write_text(path, "".join(key.hex() + "\n" for key in sorted(keys)))


class ContentEvidence(NamedTuple):
    exact: bytes
    # Stable keys omit generation only for the indicated file(s).
    exclusions: dict[tuple[bool, bool], bytes]
    evicted: tuple[bool, bool]
    legacy: tuple[bytes, ...]

    def excludes(self, known: set[bytes]) -> bool:
        key = self.exclusions.get(self.evicted)
        return key is not None and (key in known or any(k in known for k in self.legacy))


def _versions(stamp: AllocatedFileStamp | None, cold: bool) -> list[AllocatedFileStamp | None]:
    # Migrate bounded recent V2 entries, which include the Darwin write
    # generation even for residency-only transitions. A miss requires a read.
    if not cold or stamp is None:
        return [stamp]
    *fields, generation = stamp.revision
    return [stamp._replace(revision=(*fields, generation - offset))
            for offset in range(min(generation, 8))]


def _onedrive(path: Path) -> bool:
    return any(parent.name.startswith("OneDrive-") and parent.parent.name == "CloudStorage"
               and parent.parent.parent.name == "Library" for parent in path.parents)


def content_evidence(root: Path, path: Path, page_id: str, schema: bytes, identity: str,
                     batch: NativeStampBatch) -> ContentEvidence | None:
    """Bind the indexed projection to both native generations, regardless of residency."""
    if not page_id or page_id in {".", ".."} or Path(page_id).name != page_id:
        return None
    try:
        if vault_root_for(path) != root:
            return None
        note = batch.content_stamp(path)
        if note is None:
            return None
        try:
            side = batch.content_stamp(sidecar_path_for(root, page_id))
            if side is None:
                return None
        except FileNotFoundError:
            side = None
    except (OSError, ValueError, MetadataUnavailable):
        return None

    def digest(version: str, source: object, auxiliary: object) -> bytes:
        return sha256(repr((version, root, page_id, source, auxiliary, schema, identity)).encode()).digest()

    exact = digest("content-v2", note, side)
    if not _onedrive(path) or path.suffix.lower() != ".md":
        return ContentEvidence(exact, {}, (False, False), ())
    try:
        evicted = (is_cloud_placeholder(path, path.lstat()),
                   side is not None and is_cloud_placeholder(side.path, side.path.lstat()))
    except OSError:
        return None
    # For negative comparisons only. Bind both files' path, device, inode,
    # mode, size and nanosecond mtime. Local leaves still require generation.
    stable_note = note._replace(revision=note.revision[:-1])
    stable_side = side._replace(revision=side.revision[:-1]) if side else None
    tag = "onedrive-exclusion-v1"
    exclusions = {(True, False): digest(tag, stable_note, side)}
    if side:
        exclusions[(False, True)] = digest(tag, note, stable_side)
        exclusions[(True, True)] = digest(tag, stable_note, stable_side)
    legacy: tuple[bytes, ...] = ()
    if any(evicted):
        legacy = tuple(digest("content-v2", n, s) for n, s in product(
            _versions(note, evicted[0]), _versions(side, evicted[1])))
    return ContentEvidence(exact, exclusions, evicted, legacy)


_index_lock = Lock()


class IdentityIndex:
    """Local, vault-scoped set of previously checked book projections. No source bytes."""

    def __init__(self, root: Path) -> None:
        from backend.config.data_dir import resolve_data_dir

        digest = sha256(str(root).encode()).hexdigest()[:16]
        self.path = resolve_data_dir() / "cache" / f"book-identities-v2-{digest}.txt"
        self.known = load(self.path, restore=False)
        self.additions: set[bytes] = set()

    def add(self, key: bytes) -> None:
        with _index_lock:
            self.additions.add(key)

    def commit(self) -> None:
        if not self.additions:
            return
        import logging

        with _index_lock:
            try:
                keys = load(self.path, restore=False) | self.additions
                save(self.path, keys if len(keys) <= 16384 else self.additions)
            except (OSError, ValueError, MetadataUnavailable):
                logging.getLogger(__name__).debug("Deferred local book index", exc_info=True)
