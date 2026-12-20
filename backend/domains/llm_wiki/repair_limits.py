"""Preserve unresolved work after two failed source-bound repair attempts."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from backend.domains.llm_wiki.contextual_reading import ContextualReader, fingerprint


class UnsupportedSentence(ValueError):
    """The actual claim check failed, not a transport or budget interruption."""


def bounded_sentence(worker: ContextualReader, revision: str, prompt: dict[str, object],
                     request: Callable[[], dict[str, object]]) -> dict[str, object]:
    identity = fingerprint([revision, worker.title, worker.language,
                            [o.get("content_hash") for o in worker.origins], prompt])
    key = "unsupported-" + identity[:32]
    deps = worker.dependencies
    attempts = 0
    for job in worker.checkpoint_jobs:
        saved = deps.load_checkpoint(job, key)
        if isinstance(saved, dict) and saved.get("identity") == identity:
            attempts = max(attempts, int(saved["attempts"]))
    if attempts >= 2:
        if worker.job_id:
            deps.save_checkpoint(worker.job_id, key, dict(identity=identity, attempts=attempts))
        raise UnsupportedSentence("Unresolved synthesis claim. Repeated correction requires new evidence.")
    try:
        return request()
    except Exception as error:
        cause: BaseException | None = error
        seen: set[int] = set()
        while cause is not None and not isinstance(cause, UnsupportedSentence) and id(cause) not in seen:
            seen.add(id(cause))
            cause = cause.__cause__
        if not isinstance(cause, UnsupportedSentence):
            raise
        if worker.job_id:
            deps.save_checkpoint(worker.job_id, key, dict(identity=identity, attempts=attempts + 1))
        raise


def repeated_issue(prior: dict[str, Any], issue: dict[str, Any], binding: str) -> None:
    issue["repair_binding"] = binding
    same = prior.get("repair_binding") == binding
    issue["unchanged_failures"] = 1 + (int(prior.get("unchanged_failures", 0)) if same else 0)
