"""Stable reading identities: preserve source order, ignore mapping insertion order."""
from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from collections.abc import Callable
from typing import Any


def canonical_hash(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def identity_parts(revision: str, chunks: list[dict[str, object]], dimensions: list[dict[str, object]],
                   index: list[dict[str, object]], *, granularity: str = "balanced") -> dict[str, str]:
    parts = {'execution': canonical_hash(revision), 'sources': canonical_hash(chunks),
             'classification': canonical_hash(dimensions),
             'knowledge': canonical_hash(sorted(index, key=canonical_hash))}
    if granularity and granularity != "balanced":
        parts['granularity'] = canonical_hash(granularity)
    return parts


def reading_identity(revision: str, chunks: list[dict[str, object]], dimensions: list[dict[str, object]],
                     index: list[dict[str, object]], *, granularity: str = "balanced") -> str:
    return canonical_hash(identity_parts(revision, chunks, dimensions, index, granularity=granularity))


def resume_semantic_state(saved: object, identity: str, parts: dict[str, str],
                          context: str, legacy_revision: Callable[[], str] | None = None) -> dict[str, Any] | None:
    """Resume source-grounded work across changes to navigation candidates."""
    if not isinstance(saved, dict) or saved.get("engine") != 2 or saved.get("reading_context") != context:
        return None
    if saved.get("identity") == identity:
        return deepcopy(saved)
    previous = saved.get("identity_parts")
    if not isinstance(previous, dict) or any(
        not parts.get(key) or previous.get(key) != parts[key] for key in ("sources", "classification")
    ) or previous.get("granularity") != parts.get("granularity"):
        return None
    if previous.get("execution") != parts.get("execution"):
        revision = legacy_revision() if legacy_revision else ""
        if not revision or previous.get("execution") != canonical_hash(revision):
            return None
    restored = deepcopy(saved)
    restored.update(identity=identity, identity_parts=parts, completed=False)
    return restored


def map_identity(revision: str, title: str, language: str, material: Any) -> str:
    # Source maps do not use the knowledge index or classification properties.
    # Changing those cannot invalidate a complete source-only map.
    return canonical_hash([1, revision, title, language, material])


def job_identity(reader_identity: str, review_revision: str = "") -> str:
    return canonical_hash([reader_identity, review_revision]) if review_revision else reader_identity


def plan_revisions(
    execution_revision: str, title: str, language: str,
    source_dimensions: dict[str, object], ai_dimensions: list[dict[str, object]],
    index: list[dict[str, object]], chunks: list[dict[str, object]],
    origins: list[dict[str, object]], review_revision: str, *, semantic: bool, granularity: str = "balanced",
) -> tuple[str, str]:
    from backend.domains.llm_wiki.contextual_reading import fingerprint
    from backend.domains.llm_wiki.source_structure import document_key

    context = [execution_revision, title, language, source_dimensions, ai_dimensions]
    if granularity != "balanced":
        context.append({"granularity": granularity})
    sources = [chunks, [document_key(origin) for origin in origins]]
    previous = job_identity(fingerprint([*context, index, *sources]), review_revision)
    current = job_identity(fingerprint([*context, *sources]), review_revision) if semantic else previous
    return current, previous
