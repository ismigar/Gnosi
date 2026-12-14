"""Bind undo to an existing Vault snapshot and resume only verified deterministic steps."""
from __future__ import annotations

import hashlib
from pathlib import Path
import re
from typing import Any

from backend.services.agent_steps import Turn, active, get, load, put, transaction
from backend.domains.agent.gnosi_support import _file_revision, _sidecar_snapshot, _vault


def _sidecar(path: Path, page: str) -> str:
    raw = _sidecar_snapshot(path, page).get("sidecar_original")
    return hashlib.sha256(raw or b"").hexdigest()


def remember(path: Path, page: str, original: bytes, old_sidecar: bytes | None, committed: str) -> None:
    turn = active()
    if not turn or turn.operation in ("numbered_bold", "resume"):
        return
    before = hashlib.sha256(original).hexdigest()
    from backend.domains.vault.pages.revision import page_revision
    from backend.utils.metadata_io import read_vault_bytes
    from backend.api.vault_routes import parse_frontmatter
    raw = read_vault_bytes(path, root=_vault())
    metadata, _ = parse_frontmatter(raw.decode("utf-8"), path)
    after = hashlib.sha256(raw).hexdigest()
    if before == after or page_revision(raw, metadata) != committed:
        return
    receipt = {"kind": "edit", "trace": turn.trace, "page": page, "before": before, "after": after,
               "sidecar": hashlib.sha256(old_sidecar or b"").hexdigest()}
    with transaction() as db:
        from backend.domains.agent.recovery import progress
        progress(db, turn, "edit")
        prior = get(db, turn.scope.chat, "edit")
        if prior.get("trace") == turn.trace:
            if prior.get("page") == page and prior.get("after") == before and prior.get("kind") == "edit":
                receipt.update(before=prior["before"], sidecar=prior["sidecar"])
            else:
                receipt = {"kind": "multiple", "trace": turn.trace}
        put(db, turn.scope.chat, "edit", receipt)


def _history(page: str) -> Path:
    if not re.fullmatch(r"[\w-]{1,128}", page):
        raise ValueError("Invalid history identity")
    root = _vault()
    directory = root / ".history" / page
    if directory.resolve() != directory:
        raise ValueError("History directory changed")
    return directory


def restore_request(path: Path, page: str) -> dict[str, str] | None:
    """No client-supplied timestamp or prior body. Recheck both digests on approval."""
    turn = active()
    if not turn or turn.operation != "undo" or turn.target != page:
        return None
    item = load(turn.scope.chat, "edit")
    if item.get("kind") != "edit" or item.get("page") != page:
        return None
    if path.is_symlink() or not path.resolve().is_relative_to(_vault()):
        return None
    if _file_revision(path) != item["after"] or _sidecar(path, page) != item["sidecar"]:
        return None
    for version in sorted(_history(page).glob("*.md"), reverse=True)[:100]:
        if not version.is_symlink() and re.fullmatch(r"\d{8}_\d{6}", version.stem) and _file_revision(version) == item["before"]:
            return {"page_id": page, "timestamp": version.stem, "current_revision": item["after"],
                    "version_revision": item["before"], "agent_sidecar": item["sidecar"]}
    return None


def verify_approval(path: Path, arguments: dict[str, Any]) -> None:
    page = str(arguments["page_id"])
    version = _history(page) / (str(arguments["timestamp"]) + ".md")
    if (path.is_symlink() or not path.resolve().is_relative_to(_vault()) or version.is_symlink()
            or version.resolve().parent != _history(page) or _sidecar(path, page) != arguments["agent_sidecar"]):
        raise ValueError("The page changed after preview.")


def apply_undo(path: Path, arguments: dict[str, Any]) -> str:
    """Revalidate the exact approved bytes after snapshotting, within the agent page lock."""
    from backend.domains.agent.gnosi_mutation import _page_lock
    from backend.domains.agent.gnosi_support import _require_file_revision, _parse
    from backend.domains.vault.history.repository import HistoryRepository
    from backend.utils.metadata_io import read_metadata_bytes
    from backend.utils.safe_io import safe_write_bytes
    from backend.api.vault_routes import register_page_in_index

    page = str(arguments["page_id"])
    with _page_lock(path):
        verify_approval(path, arguments)
        version = _history(page) / (str(arguments["timestamp"]) + ".md")
        data = read_metadata_bytes(version)
        if hashlib.sha256(data).hexdigest() != arguments["version_revision"] or _parse(path)[0].get("id") != page:
            raise ValueError("The approved version changed.")
        _require_file_revision(path, arguments["current_revision"], "The current page")
        HistoryRepository(_vault()).create_file_version(page, path, force=True)
        verify_approval(path, arguments)
        _require_file_revision(path, arguments["current_revision"], "The current page")
        safe_write_bytes(path, data)
        _require_file_revision(path, arguments["version_revision"], "The restored page")
        register_page_in_index(path)
        meta, _ = _parse(path)
        return str(meta.get("table_id") or meta.get("database_table_id") or "")


def _start(turn: Turn, path: Path, page: str, operation: str) -> dict[str, Any] | None:
    from backend.domains.agent.page_format import _read, transform
    meta, body, _, revision = _read(path)
    if turn.target != page or turn.operation != operation or meta.get("id") != page:
        return None
    if operation == "resume":
        item = load(turn.scope.chat, "edit")
        if item.get("page") != page or item.get("kind") != "sequence" or item.get("revision") != revision:
            return None
        return item
    for step in ("numbered", "bold_headings"):
        body, count = transform(body, step)
        if not count:
            return None
    return {"kind": "sequence", "page": page, "trace": turn.trace, "revision": revision, "step": 0,
            "before": _file_revision(path), "sidecar": _sidecar(path, page)}


def sequence(path: Path, page: str, operation: str) -> dict[str, Any]:
    from backend.domains.agent.gnosi_mutation import _page_lock
    from backend.domains.agent.page_format import _read, _write_page, _commit_locked
    from backend.services.agent_cancellation import is_cancelled
    turn = active()
    if not turn:
        return {"error": "scope"}
    with _page_lock(path):
        item = _start(turn, path, page, operation)
        if not item:
            return {"error": "conflict" if operation == "resume" else "empty"}
        with transaction() as db:
            put(db, turn.scope.chat, "edit", item)
        for i, step in enumerate(("numbered", "bold_headings")):
            if i < item["step"]:
                continue
            if is_cancelled(turn.cancel) or _read(path)[3] != item["revision"]:
                return {"error": "conflict"}
            result = _commit_locked(path, page, step, _read, _write_page, item["revision"])
            if not result.get("verified"):
                return result
            item.update(revision=result["revision"], step=i + 1)
            with transaction() as db:
                if get(db, turn.scope.chat, "edit").get("trace") != item["trace"]:
                    return {"error": "conflict"}
                put(db, turn.scope.chat, "edit", item)
        from backend.utils.metadata_io import read_vault_bytes
        from backend.domains.vault.pages.revision import page_revision
        from backend.api.vault_routes import parse_frontmatter
        raw = read_vault_bytes(path, root=_vault())
        metadata, _ = parse_frontmatter(raw.decode("utf-8"), path)
        if page_revision(raw, metadata) != item["revision"]:
            return {"error": "conflict"}
        item.update(kind="edit", after=hashlib.sha256(raw).hexdigest())
        with transaction() as db:
            if get(db, turn.scope.chat, "edit").get("trace") != item["trace"]:
                return {"error": "conflict"}
            put(db, turn.scope.chat, "edit", item)
        return {"verified": True, "id": page, "operation": operation,
                "status": "updated" if item["before"] != item["after"] else "unchanged"}
