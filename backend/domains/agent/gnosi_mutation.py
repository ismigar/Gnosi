"""Cross-process page mutation lock."""

from __future__ import annotations

from copy import deepcopy
import hashlib
import tempfile
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict

from backend.services.agent_reliability import mark, read_once_more, stop_after_write
from backend.domains.agent.gnosi_support import (
    ActionConflictError,
    _file_revision,
    _parse,
    _write_page,
)

_PAGE_LOCKS_GUARD = threading.Lock()


_PAGE_LOCKS: Dict[str, threading.RLock] = {}


@contextmanager
def _page_lock(path: Path) -> Iterator[None]:
    """Serialize one canonical page path across threads and worker processes."""
    key = str(path.resolve())
    lock_stripe = hashlib.sha256(key.encode("utf-8")).hexdigest()[:2]
    with _PAGE_LOCKS_GUARD:
        thread_lock = _PAGE_LOCKS.setdefault(lock_stripe, threading.RLock())
    from backend.domains.agent.turn_guards import check_destination
    from backend.services.agent_steps import active
    from backend.platform.files.availability import MetadataUnavailable
    bounded = active() is not None
    if not thread_lock.acquire(timeout=0.25 if bounded else -1):
        raise MetadataUnavailable(path=path, reason="unavailable")
    try:
        lock_path = Path(tempfile.gettempdir()) / f"gnosi-page-lock-{lock_stripe}.lock"
        with lock_path.open("a+b") as lock_file:
            fcntl_module: Any = None
            try:
                import fcntl as fcntl_module

                flags = fcntl_module.LOCK_EX | (fcntl_module.LOCK_NB if bounded else 0)
                fcntl_module.flock(lock_file.fileno(), flags)
            except BlockingIOError as exc:
                raise MetadataUnavailable(path=path, reason="unavailable") from exc
            except ImportError:
                pass
            try:
                check_destination(path)
                yield
            finally:
                if fcntl_module is not None:
                    fcntl_module.flock(lock_file.fileno(), fcntl_module.LOCK_UN)
    finally:
        thread_lock.release()


def same_value(left: Any, right: Any) -> bool:
    """Booleans, integers and floats must remain distinct, including nested values."""
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return len(left) == len(right) and all(k in right and same_value(v, right[k]) for k, v in left.items())
    if isinstance(left, (tuple, list)):
        return len(left) == len(right) and all(same_value(a, b) for a, b in zip(left, right, strict=True))
    return bool(left == right)


def storage_fields(metadata: dict[str, Any], fields: dict[str, Any]) -> dict[str, Any]:
    """Resolve each field with the writer's current schema before merging a patch."""
    from backend.api import vault_routes  # noqa: F401 - initialise the canonical writer
    from backend.domains.vault.pages.foundation import _PAGE_MARKDOWN_WRITER_DEPENDENCIES as writer
    from backend.domains.vault.registry.state import RegistryData
    from typing import cast
    table_id = writer.get_table_id(cast(RegistryData, metadata))
    table = writer.table_by_id(table_id) if table_id else None
    if not table:
        return fields
    resolved: dict[str, Any] = {}
    for key, value in fields.items():
        name, normalized = next(iter(writer.to_storage_names({key: value}, table).items()))
        if not isinstance(name, str) or (key != name and name in {"id", "table_id", "database_table_id"}):
            raise ActionConflictError("Invalid property name.")
        if name in resolved and not same_value(normalized, resolved[name]):
            raise ActionConflictError("Conflicting values for the same property.")
        resolved[name] = normalized
    return resolved


def _checked_read(path: Path) -> tuple[dict[str, Any], str]:
    from backend.domains.agent.page_format import intact_header
    from backend.utils.metadata_io import read_metadata_text
    if not intact_header(read_once_more(lambda: read_metadata_text(path, encoding="utf-8"))):
        raise ActionConflictError("Cannot safely edit malformed metadata.")
    return read_once_more(lambda: _parse(path))


def _verified_save(path: Path, metadata: dict[str, Any], body: str) -> None:
    expected = deepcopy(storage_fields(metadata, metadata))
    try:
        _write_page(path, metadata, body)
        saved, after = _checked_read(path)
        matches = after == body.replace("\r\n", "\n").replace("\r", "\n").lstrip()
        if matches and all(k in saved and same_value(saved[k], v) for k, v in expected.items()):
            mark("write_verified")
            return
    except Exception:
        stop_after_write()
    stop_after_write()


def _mutate_page(
    path: Path,
    mutator: Callable[[Dict[str, Any], str], tuple[Dict[str, Any], str]],
) -> Dict[str, Any]:
    """Read, mutate, version, and write a page as one serialized operation."""
    with _page_lock(path):
        expected_revision = read_once_more(lambda: _file_revision(path))
        metadata, body = _checked_read(path)
        original = deepcopy(metadata)
        canonical = storage_fields(metadata, metadata)
        next_metadata, next_body = mutator(deepcopy(canonical), body)
        if read_once_more(lambda: _file_revision(path)) != expected_revision or not same_value(_checked_read(path), (original, body)):
            raise ActionConflictError(
                "The page changed while the agent was preparing the update.",
            )
        if original.get("id") != next_metadata.get("id"):
            raise ActionConflictError("Cannot change the page identity.")
        if not same_value(canonical, next_metadata) or body != next_body:
            _verified_save(path, next_metadata, next_body)
        return next_metadata
