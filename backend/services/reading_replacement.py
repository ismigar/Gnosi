"""Confirm the same physical notes at estimate, dispatch, publication and retirement."""
from __future__ import annotations

import hashlib
from collections.abc import Callable
from backend.utils.open_values import iterable_values
from pathlib import Path

from backend.domains.llm_wiki.reading_identity import canonical_hash

Signature = tuple[str, Path, str]


def note_revision(identifier: str, path: Path) -> str:
    from backend.services.llm_wiki_storage import page_state_path

    if not path.is_file():
        return ""
    content = hashlib.sha256(path.read_bytes()).hexdigest()
    try:
        fields = hashlib.sha256(page_state_path(identifier).read_bytes()).hexdigest()
    except FileNotFoundError:
        fields = None
    return canonical_hash([content, fields])


class Replacement:
    def __init__(self, resource: str, brain: str) -> None:
        self.resource = resource
        self.brain = brain
        self.confirmed = self._snapshot()
        self.excluded_ids = {key for key, _, _ in self.confirmed}
        self.revision = canonical_hash(sorted((key, str(path), rev) for key, path, rev in self.confirmed))

    def _snapshot(self) -> set[Signature]:
        from backend.services.llm_wiki_actions import linked_brain_notes

        return {(key, path, note_revision(key, path)) for key, path in linked_brain_notes(self.resource, self.brain)}

    def __call__(self) -> None:
        if self.confirmed != self._snapshot() or any(not rev for _, _, rev in self.confirmed):
            raise RuntimeError("reading_estimate_changed")

    def retire(self) -> None:
        from backend.services.llm_wiki_actions import trash_linked_brain_notes

        if not self.confirmed.issubset(self._snapshot()):
            raise RuntimeError("reading_estimate_changed")
        trashed = trash_linked_brain_notes(self.resource, self.brain, confirmed=self.confirmed)
        if set(trashed) != self.excluded_ids:
            raise RuntimeError("reading_estimate_changed")


class ProtectedOriginals:
    """A resume inherits write exclusions, never permission to trash more pages."""

    def __init__(self, excluded: list[str]) -> None:
        self.excluded_ids = set(excluded)

    def __call__(self) -> None:
        pass


def protect(hook: Callable[[], None] | None, previous: dict[str, object], job: str,
            resume: str) -> Callable[[], None] | None:
    from backend.services import llm_wiki_storage

    original = previous.get("replacement_originals")
    if hook is None and resume and isinstance(original, list) and original:
        hook = ProtectedOriginals(original)
    if isinstance(hook, (Replacement, ProtectedOriginals)) and hook.excluded_ids:
        llm_wiki_storage.update_job(job, replacement_originals=sorted(hook.excluded_ids))
    return hook


def _ready(report: dict[str, object]) -> bool:
    return (report.get("quality_status") == "validated" and report.get("reviewed") is True
            and report.get("review_completed") is True
            and not any(report.get(k) for k in ("warnings", "pending_notes", "pending_passages",
                                                "omitted_notes", "published_with_warnings", "error")))


def _published(target: Replacement, report: dict[str, object]) -> set[Signature]:
    """Require one readable, validated, freshly created managed page per planned key."""
    from backend.services import llm_wiki_storage, llm_wiki
    ids, keys = report.get("created_ids"), report.get("managed_keys")
    if not isinstance(ids, list) or not isinstance(keys, list) or not keys or len(ids) != len(keys):
        return set()
    if len(set(ids)) != len(ids) or set(ids) & target.excluded_ids or len(set(keys)) != len(keys):
        return set()
    found = {row for row in target._snapshot() if row[0] in ids}
    if len(found) != len(ids) or {row[0] for row in found} != set(ids):
        return set()
    matched = set()
    for identifier, path, revision in found:
        state = llm_wiki_storage.load_page_state(identifier)
        key = state.get("llm_wiki_key")
        if (not revision or state.get("llm_wiki_resource_id") != target.resource
                or state.get("llm_wiki_review_status") != "validated" or state.get("llm_wiki_stale")):
            return set()
        body = path.read_text(encoding="utf-8").partition(llm_wiki._MANAGED_NOTE_START.format(key=key))[2]
        content, end, _ = body.partition(llm_wiki._MANAGED_NOTE_END.format(key=key))
        if not content.strip() or not end:
            return set()
        matched.add(key)
    return found if matched == set(keys) else set()


def index_and_retire(hook: Callable[[], None] | None, check_write: Callable[[], None],
                     brain: str, config: dict[str, object], source: str, resource: str,
                     title: str, report: dict[str, object]) -> dict[str, object]:
    from backend.services import llm_wiki_index_jobs

    prepared = _published(hook, report) if isinstance(hook, Replacement) and _ready(report) else set()
    index = llm_wiki_index_jobs.index_publication(brain, config, source, resource, title, report)
    if not isinstance(hook, (Replacement, ProtectedOriginals)) or not hook.excluded_ids:
        return index
    if (isinstance(hook, Replacement) and prepared and _ready(report)
            and index.get("pending_notes") == index.get("pending_indexes") == 0
            and index.get("resource_indexes") == 1 and _published(hook, report) == prepared):
        check_write()
        hook.retire()
        # The first index still included the originals. Refresh after their retirement.
        return llm_wiki_index_jobs.refresh_published_resource(brain, config, source, resource, report)
    report["warnings"] = [*iterable_values(report.get("warnings") or []),
                          "Replacement incomplete. Existing notes were retained for review."]
    if report.get("quality_status") == "validated":
        report.update(reviewed=False, quality_status="editorial_review")
    return index
