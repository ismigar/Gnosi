"""Confirm the same physical notes at estimate, dispatch, publication and retirement."""
from __future__ import annotations

import hashlib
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
