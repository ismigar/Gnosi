"""Reuse validated, immutable reading phases within their authenticated scope."""
from __future__ import annotations

import hashlib
import json
from collections.abc import Awaitable, Callable

import jsonschema

from backend.services.agent_execution_models import AgentExecutionSnapshot, AgentOperation, AgentRun

CACHE_VERSION = 1


def result_key(request: AgentOperation, snapshot: AgentExecutionSnapshot, providers: object = None) -> str:
    if request.operation != "knowledge.process-source.phase" or request.tool_mode != "none":
        return ""
    material = request.model_dump(exclude={"parent_run_id", "origin", "timeout_seconds", "resume_requires_parent"})
    material["options"].pop("reading_result_cache", None)
    frozen = snapshot.model_dump(exclude={"scope", "parent_run_id", "origin"})
    # revision digests effective instructions, resources, skills and profile.
    # Older snapshots can still depend on the live catalog.
    if (snapshot.revision and snapshot.behavior_resources and request.skill_id in snapshot.skill_instructions
            and set(snapshot.skill_ids) <= snapshot.skill_versions.keys()):
        frozen.pop("catalog_revision")
    identity = [CACHE_VERSION, snapshot.scope.model_dump(), frozen, providers or {}, material]
    return hashlib.sha256(json.dumps(identity, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def lookup(request: AgentOperation, snapshot: AgentExecutionSnapshot, key: str,
           provider: str, model: str) -> AgentRun | None:
    """Read only completed phases; callers revalidate permissions and the output."""
    if not key or request.options.get("reading_result_cache", True) is not True:
        return None
    from backend.services import agent_execution_store as store
    scope = snapshot.scope
    with store.connect() as db:
        row = db.execute("""SELECT payload FROM agent_runs
            WHERE user_id=? AND workspace_id=? AND vault_path=? AND cancelled=0
            AND CASE WHEN json_valid(request) THEN json_extract(request,'$.reading_result_cache_key') END=?
            AND json_extract(CASE WHEN json_valid(payload) THEN payload ELSE '{}' END,'$.status')='completed'
            AND json_extract(CASE WHEN json_valid(payload) THEN payload ELSE '{}' END,'$.provider')=?
            AND json_extract(CASE WHEN json_valid(payload) THEN payload ELSE '{}' END,'$.model')=?
            ORDER BY rowid DESC LIMIT 1""", (scope.user_id, scope.workspace_id, scope.vault_path,
                                          key, provider, model)).fetchone()
    try:
        return AgentRun.model_validate_json(row[0]) if row else None
    except ValueError:
        return None


async def reuse(request: AgentOperation, snapshot: AgentExecutionSnapshot, key: str, provider: str, model: str,
                row: AgentRun, validate: Callable[[str], Awaitable[str]], require_active: Callable[[], Awaitable[None]]) -> AgentRun | None:
    cached = lookup(request, snapshot, key, provider, model)
    if cached is None:
        return None
    try:
        restored = await validate(cached.result)
    except (ValueError, jsonschema.ValidationError):
        return None
    finally:
        await require_active()
    from backend.services import agent_execution_store as store
    from backend.services.agent_execution_trace import record
    record("reading.result_cache.reused", {"source_run_id": cached.run_id})
    return store.update(snapshot.scope, row.run_id, status="completed", check_cancellation=True, result=restored)
