"""Short-lived, process-local cache of aggregate group counts for PDF quotes only."""
from __future__ import annotations

from collections import Counter, OrderedDict
from collections.abc import Callable
import hashlib
from pathlib import Path
from threading import Lock
from time import monotonic
from typing import Any, TYPE_CHECKING

from backend.domains.llm_wiki.contextual_reading import ContextualReader, fingerprint

if TYPE_CHECKING:
    from backend.services.reading_review_forecast import Group

_counts: OrderedDict[str, tuple[float, int, Counter[Group]]] = OrderedDict()
_lock = Lock()


def _key(reader: ContextualReader, reviewer: Any, saved: dict[str, Any], planned: int) -> str:
    scope = getattr(getattr(reviewer, "snapshot", None), "scope", None)
    if not scope:
        return ""
    files = []
    for origin in reader.origins:
        if origin.get("kind") != "pdf":
            continue
        path, digest = origin.get("_annotation_pdf_path"), origin.get("_annotation_pdf_sha256")
        if not path or not digest:
            return ""
        try:
            pdf = Path(str(path))
            stat = pdf.stat()
            with pdf.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                    return ""
            files.append((str(pdf), digest, stat.st_ino, stat.st_mtime_ns, stat.st_ctime_ns))
        except OSError:
            return ""
    if not files:
        return ""
    return fingerprint([scope.user_id, scope.workspace_id, str(scope.vault_path), files, reader.chunks,
                        reader.language, reader.budget, getattr(reader.dependencies, "identity", ""), reviewer.identity, planned, saved])


def forecast_groups(reader: ContextualReader, reviewer: Any, saved: dict[str, Any], planned: int,
                    compute: Callable[[], tuple[int, Counter[Group]]]) -> tuple[int, Counter[Group]]:
    # Never reuse prices, balances, validation results or the actual review.
    key = _key(reader, reviewer, saved, planned)
    if not key:
        return compute()
    with _lock:
        item = _counts.get(key)
        if item and monotonic() - item[0] < 300:
            _counts.move_to_end(key)
            return item[1], item[2].copy()
    total, groups = compute()
    if key == _key(reader, reviewer, saved, planned):
        with _lock:
            _counts[key] = monotonic(), total, groups.copy()
            _counts.move_to_end(key)
            if len(_counts) > 16:
                _counts.popitem(last=False)
    return total, groups
