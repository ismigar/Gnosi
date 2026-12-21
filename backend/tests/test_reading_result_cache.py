"""Cross-run source phases reuse only current, authorized, validated outputs."""
from copy import deepcopy
import asyncio
import json

import pytest

from backend.services import agent_execution as execution, agent_execution_store as store
from backend.services.agent_cancellation import AgentTurnCancelled
from backend.services.agent_execution_models import AgentOperation
from backend.services.agent_execution_scope import current_scope, execution_scope
from backend.services.reading_result_cache import result_key
from backend.tests.test_agent_execution import install_workflow, runtime as runtime


def request(snapshot, **changes):
    values = dict(skill_id=snapshot.skill_ids[0], operation="knowledge.process-source.phase", input="All originals and caveats.",
                  output_schema={"type": "object", "required": ["answer"]}, resume_requires_parent=True)
    return AgentOperation(**(values | changes))


def test_validated_phase_reused_in_new_job_with_zero_new_model_calls(runtime, monkeypatch):
    scope, snapshot = runtime
    calls = install_workflow(monkeypatch, ['{"answer":"Faithful interpretation."}'])
    checked = []
    def validate(text):
        checked.append(text)
        return text
    with execution_scope(scope):
        first_job = execution.create_job_run(snapshot, "first-book-job", "knowledge.process-source")
        first = execution.run_sync(request(snapshot), snapshot=first_job, output_validator=validate)
        second_job = execution.create_job_run(snapshot, "second-book-job", "knowledge.process-source")
        second = execution.run_sync(request(snapshot), snapshot=second_job, output_validator=validate)
    assert len(calls) == 1 and len(checked) == 2
    assert first.result == second.result and first.run_id != second.run_id
    assert second.parent_run_id == "second-book-job"
    assert second.status == "completed" and second.model_calls == second.input_tokens == second.output_tokens == 0


def test_pdf_checks_can_wait_for_the_source_on_fresh_and_reused_readings(runtime, monkeypatch):
    scope, snapshot = runtime
    calls = install_workflow(monkeypatch, ['{"answer":"An exact citation."}'])
    checked = []

    def check_pdf(text):
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            checked.append(current_scope())
            return text
        pytest.fail("A coordinated PDF snapshot cannot wait on the event loop")

    phase = request(snapshot)
    with execution_scope(scope):
        original = execution.create_job_run(snapshot, "original-book", "knowledge.process-source")
        resumed = execution.create_job_run(snapshot, "resumed-book", "knowledge.process-source")
        fresh = execution.run_sync(phase, snapshot=original, output_validator=check_pdf)
        checkpoint = execution.run_sync(phase, snapshot=original, output_validator=check_pdf)
        cached = execution.run_sync(phase, snapshot=resumed, output_validator=check_pdf)
    assert checkpoint.run_id == fresh.run_id != cached.run_id
    assert len(calls) == 1 and cached.model_calls == 0 and checked == [scope] * 3


@pytest.mark.parametrize("source", ["fresh", "checkpoint", "result-cache"])
def test_book_cancellation_during_an_invalid_citation_prevents_acceptance_and_retry(runtime, monkeypatch, source):
    scope, snapshot = runtime
    calls = install_workflow(monkeypatch, ['{"answer":"A quotation."}'])
    phase = request(snapshot)

    def check_pdf(_):
        execution.cancel_run("reading")
        raise ValueError("The quotation cannot be found in the original PDF")

    with execution_scope(scope):
        active = execution.create_job_run(snapshot, "reading", "knowledge.process-source")
        if source != "fresh":
            previous = (execution.create_job_run(snapshot, "earlier-reading", "knowledge.process-source")
                        if source == "result-cache" else active)
            execution.run_sync(phase, snapshot=previous)
        with pytest.raises(AgentTurnCancelled):
            execution.run_sync(phase, snapshot=active, output_validator=check_pdf)
    assert len(calls) == 1 and store.cancelled(scope, "reading")


@pytest.mark.parametrize("change", ["user", "vault", "workspace", "role", "model", "reasoning", "instructions", "policy", "originals", "schema"])
def test_result_identity_invalidates_each_scope_configuration_and_content_boundary(runtime, change):
    scope, snapshot = runtime
    original = result_key(request(snapshot), snapshot)
    changed = deepcopy(snapshot)
    req = request(snapshot)
    if change in {"user", "vault", "workspace", "role"}:
        field = {"user": "user_id", "vault": "vault_path", "workspace": "workspace_id", "role": "role"}[change]
        changed.scope = scope.model_copy(update={field: "editor" if change == "role" else "different"})
    elif change in {"model", "reasoning"}:
        changed.profile["model" if change == "model" else "reasoning_effort"] = "different"
    elif change == "instructions":
        changed.instructions = ["Changed reading policy"]
    elif change == "policy":
        changed.behavior_resources = {"system/data-boundary.md": "Changed"}
    elif change == "originals":
        req.input += " Another source."
    else:
        req.output_schema = {"type": "object", "required": ["different"]}
    assert result_key(req, changed) != original


def test_force_refresh_bypasses_reuse_and_refreshes_future_result(runtime, monkeypatch):
    scope, snapshot = runtime
    calls = install_workflow(monkeypatch, ['{"answer":"first"}', '{"answer":"fresh"}'])
    with execution_scope(scope):
        execution.run_sync(request(snapshot), snapshot=snapshot)
        fresh = execution.run_sync(request(snapshot, options={"reading_result_cache": False}), snapshot=snapshot)
        reused = execution.run_sync(request(snapshot), snapshot=snapshot)
    assert len(calls) == 2 and fresh.result == reused.result
    assert json.loads(reused.result) == {"answer": "fresh"}


@pytest.mark.parametrize("field", ["user_id", "workspace_id", "vault_path"])
def test_storage_lookup_enforces_scope_even_with_a_known_cache_key(runtime, monkeypatch, field):
    from backend.services.reading_result_cache import lookup
    scope, snapshot = runtime
    install_workflow(monkeypatch, ['{"answer":"private"}'])
    req = request(snapshot)
    with execution_scope(scope):
        execution.run_sync(req, snapshot=snapshot)
    other = snapshot.model_copy(update={"scope": scope.model_copy(update={field: "unrelated"})})
    assert lookup(req, other, result_key(req, snapshot), "test", "fake") is None


def test_only_completed_non_cancelled_same_model_reading_results_are_reused(runtime, monkeypatch):
    from backend.services.reading_result_cache import lookup
    scope, snapshot = runtime
    install_workflow(monkeypatch, ['{"answer":"faithful"}'])
    req = request(snapshot)
    with execution_scope(scope):
        first = execution.run_sync(req, snapshot=snapshot)
    key = result_key(req, snapshot)
    assert lookup(req, snapshot, key, "other", "fake") is None
    assert lookup(req, snapshot, key, "test", "other-model") is None
    assert not result_key(req.model_copy(update={"operation": "writing"}), snapshot)
    assert not result_key(req.model_copy(update={"tool_mode": "read"}), snapshot)
    with store.connect() as db:
        db.execute("UPDATE agent_runs SET cancelled=1 WHERE run_id=?", (first.run_id,))
    assert lookup(req, snapshot, key, "test", "fake") is None


def test_reuse_revalidates_output_and_permissions_before_returning(runtime, monkeypatch):
    scope, snapshot = runtime
    calls = install_workflow(monkeypatch, ['{"answer":"first"}', '{"answer":"corrected"}'])
    with execution_scope(scope):
        first = execution.run_sync(request(snapshot), snapshot=snapshot)
        with store.connect() as db:
            damaged = first.model_copy(update={"result": '{"wrong":"schema"}'})
            db.execute("UPDATE agent_runs SET payload=? WHERE run_id=?", (damaged.model_dump_json(), first.run_id))
        corrected = execution.run_sync(request(snapshot), snapshot=snapshot)
        assert json.loads(corrected.result)["answer"] == "corrected"
        def revoked(_):
            raise PermissionError("revoked")
        monkeypatch.setattr(execution, "revalidate_scope", revoked)
        with pytest.raises(PermissionError, match="revoked"):
            execution.run_sync(request(snapshot), snapshot=snapshot)
    assert len(calls) == 2


def test_legacy_malformed_record_does_not_break_cache_index_or_reading(runtime, monkeypatch):
    scope, snapshot = runtime
    calls = install_workflow(monkeypatch, ['{"answer":"valid"}'])
    with store.connect() as db:
        db.execute("INSERT INTO agent_runs VALUES (?,?,?,?,?,?,?,?)",
                   ("legacy", scope.user_id, scope.workspace_id, scope.vault_path, "invalid", "{bad", "{}", 0))
        db.execute("DROP INDEX agent_runs_reading_result_cache")
    with execution_scope(scope):
        first = execution.run_sync(request(snapshot), snapshot=snapshot)
        cached = execution.run_sync(request(snapshot), snapshot=snapshot)
    assert first.result == cached.result and len(calls) == 1


def test_failed_reading_phase_can_resume_with_internal_cache_metadata(runtime, monkeypatch):
    scope, snapshot = runtime
    calls = install_workflow(monkeypatch, ['invalid JSON', '{"answer":"resumed"}'])
    req = request(snapshot, resume_requires_parent=False, max_model_calls=1)
    with execution_scope(scope):
        with pytest.raises(ValueError):
            execution.run_sync(req, snapshot=snapshot)
        failed = store.list_runs(scope)[0]
        assert failed.status == "failed" and failed.resumable
        resumed = asyncio.run(execution.resume_run(failed.run_id))
        assert json.loads(resumed.result) == {"answer": "resumed"}
        assert store.read(scope, failed.run_id).status == "resumed"
    assert len(calls) == 2


def test_changed_provider_endpoint_executes_the_new_effective_model(runtime, monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace
    from langchain_core.messages import AIMessage
    from backend.domains.agent import workflow_setup
    scope, snapshot = runtime
    snapshot.profile.update(provider="local", model="same-label")
    ai = {"agents": [snapshot.profile], "providers": {"local": {"base_url": "http://endpoint-a.invalid/v1"}}}
    monkeypatch.setattr("backend.config.app_config.load_params", lambda **kwargs: SimpleNamespace(ai=ai, paths={}))
    monkeypatch.setattr(workflow_setup, "load_registry", lambda: {})
    routes, calls = [], []
    def model(**kwargs):
        routes.append(kwargs["base_url"])
        return SimpleNamespace(base_url=kwargs["base_url"])
    dependencies = SimpleNamespace(resolve_provider_api_key=lambda *args: "fake", get_llm=model,
                                   provider_fallbacks=lambda *args, **kwargs: [])
    class Application:
        def __init__(self, endpoint): self.endpoint = endpoint
        def compile(self): return self
        async def astream(self, inputs, **kwargs):
            calls.append(self.endpoint)
            yield {"operation": {"messages": [AIMessage(content=json.dumps({"answer": self.endpoint}))]}}
    async def workflow(*args, **kwargs):
        profile = await workflow_setup.prepare_profile(mcp_client=None, agent_id=snapshot.agent_id,
            active_skill_ids=snapshot.skill_ids, vault_path=Path(scope.vault_path), prepared_ai_cfg=kwargs["prepared_ai_cfg"],
            prepared_agent_data=kwargs["prepared_agent_data"], runtime_capabilities=kwargs["runtime_capabilities"], dependencies=dependencies)
        selected, _ = workflow_setup.resolve_model(profile, llm_mode="agent_default", llm_provider=None,
            llm_model=None, user_message=kwargs["user_message"], timeout=kwargs["timeout"], dependencies=dependencies)
        return Application(selected.llm.base_url), {"provider": selected.provider_name, "model": selected.model_name}
    monkeypatch.setattr("backend.agent.factory.create_agent_workflow", workflow)
    with execution_scope(scope):
        first = execution.run_sync(request(snapshot), snapshot=execution.create_job_run(snapshot, "route-a", "knowledge.process-source"))
        ai["providers"]["local"]["base_url"] = "http://endpoint-b.invalid/v1"
        second = execution.run_sync(request(snapshot), snapshot=execution.create_job_run(snapshot, "route-b", "knowledge.process-source"))
    assert routes == calls == ["http://endpoint-a.invalid/v1", "http://endpoint-b.invalid/v1"]
    assert json.loads(first.result)["answer"] != json.loads(second.result)["answer"]


def test_trace_input_retention_keeps_only_opaque_result_identity_for_reuse(runtime, monkeypatch):
    from backend.services.agent_execution_trace import _discard_finished_input
    scope, snapshot = runtime
    calls = install_workflow(monkeypatch, ['{"answer":"same validated content"}'])
    with execution_scope(scope):
        first = execution.run_sync(request(snapshot), snapshot=snapshot)
        with store.connect() as db:
            _discard_finished_input(db, first.run_id, first.model_dump())
            kept = json.loads(db.execute("SELECT request FROM agent_runs WHERE run_id=?", (first.run_id,)).fetchone()[0])
        assert "input" not in kept and "reading_result_cache_key" in kept
        second = execution.run_sync(request(snapshot), snapshot=snapshot)
    assert first.result == second.result and len(calls) == 1


def test_unrelated_catalog_revision_only_ignored_for_pinned_snapshot(runtime):
    _, snapshot = runtime
    req = request(snapshot)
    frozen = snapshot.model_copy(update=dict(skill_versions={s: "one" for s in snapshot.skill_ids},
                                             skill_instructions={req.skill_id: "read"}, behavior_resources={"rule": "one"}))
    key = result_key(req, frozen)
    assert key == result_key(req, frozen.model_copy(update=dict(catalog_revision="new")))
    assert key != result_key(req, frozen.model_copy(update=dict(behavior_resources={"rule": "two"})))
    assert key != result_key(req, frozen.model_copy(update=dict(instructions=["different"])))
