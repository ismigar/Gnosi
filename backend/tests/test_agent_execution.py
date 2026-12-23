"""Conformance tests for principal operations without provider calls or user data."""
import asyncio
import json
from dataclasses import dataclass
from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage

from backend.services import agent_execution as execution
from backend.services import agent_execution_store as store
from backend.services.agent_execution_models import AgentExecutionSnapshot, AgentOperation, ExecutionScope
from backend.services.agent_execution_scope import execution_scope
from backend.services.principal_agent_migration import migrate


@pytest.fixture
def runtime(monkeypatch, tmp_path):
    scope = ExecutionScope(user_id="alice", workspace_id="team", vault_path=str(tmp_path), role="owner")
    snapshot = AgentExecutionSnapshot(scope=scope, agent_id="personal", profile={"id": "personal", "managed_by": "builtin:ai-platform", "enabled": True,
        "provider": "test", "model": "fake"}, skill_ids=["core.gnosi-operation-writing"], instructions=["Use the assigned procedure"], catalog_revision="1", revision="v1")
    monkeypatch.setattr(store, "resolve_data_dir", lambda **kwargs: tmp_path)
    monkeypatch.setattr(execution, "revalidate_scope", lambda scope: None)
    monkeypatch.setattr(execution, "revalidate_scope_async", lambda scope: asyncio.to_thread(execution.revalidate_scope, scope))
    from backend.config import app_config
    monkeypatch.setattr(app_config, "load_params", lambda **kwargs: SimpleNamespace(ai={"agents": [snapshot.profile]}, paths={}))
    from backend.services import agent_skill_catalog
    @dataclass
    class Runtime:
        active_skill_ids: tuple = tuple(snapshot.skill_ids)
        instructions: tuple = tuple(snapshot.instructions)
        catalog_revision: str = "1"
    monkeypatch.setattr(agent_skill_catalog, "resolve_agent_runtime", lambda *args, **kwargs: Runtime())
    return scope, snapshot


def test_migration_preserves_personal_brain_and_disabled_features():
    params = {"ai": {"active_agent_id": "mine", "agents": [{"id": "mine", "name": "Brain", "skill_ids": ["user.existing"]}, {"id": "llm-wiki", "managed_by": "llm-wiki", "persona": "Knowledge only", "model": "model"}]}}
    migrated, changed = migrate(params, {"ai-platform"})
    assert changed
    assert params["ai"]["agents"][1]["id"] == "llm-wiki"
    personal = migrated["ai"]["agents"][0]
    assert personal["name"] == "Brain"
    assert "core.gnosi-operation-reader" not in personal["skill_ids"]
    assert migrated["ai"]["retired_profiles"]["llm-wiki"]["persona"] == "Knowledge only"
    assert migrate(migrated, {"ai-platform"}) == (migrated, False)


@pytest.mark.parametrize('operation,effort,retry,expected', [
    ('knowledge.process-source.phase', None, False, 'low'),
    ('knowledge.process-source.phase', None, True, 'low'),
    ('knowledge.process-source.phase', 'max', False, None),
    ('knowledge.process-source.phase', 'low', False, None),
    ('podcast.coverage.plan', None, False, 'off_if_optional'),
    ('podcast.coverage.briefs', None, False, 'off_if_optional'),
    ('podcast.coverage.briefs', None, True, 'off_if_optional'),
    ('podcast.coverage.briefs', 'high', False, None),
    ('podcast.coverage.write', None, True, 'off_if_optional'),
    ('podcast.coverage.digest', None, False, 'off_if_optional'),
    ('podcast.coverage.audit', None, False, 'off_if_optional'),
    ('podcast.coverage.plan', 'max', False, None),
    ('podcast.coverage.write', 'high', False, None),
    ('podcast.coverage.digest', 'low', True, None),
    ('team.plan', None, False, 'one_step_lower'),
    ('team.replan', None, False, None),
    ('team.plan', None, True, None),
    ('team.replan', None, True, None),
    ('team.plan', 'max', False, None),
    ('team.plan', 'low', True, None),
    ('team.synthesis', None, False, None),
    ('team.repair', None, False, None),
    ('writing', None, False, None),
    ('other.operation', None, False, None),
])
@pytest.mark.parametrize('economical', [True, False])
def test_phase_scoped_default_reasoning_preserves_explicit_choices(monkeypatch, runtime, operation, effort, retry, expected, economical):
    _, snapshot = runtime
    if effort:
        snapshot.profile['reasoning_effort'] = effort
    captured = {}
    async def workflow(*args, **kwargs):
        captured.update(kwargs)
        return SimpleNamespace(compile=lambda: 'compiled'), {}
    monkeypatch.setattr('backend.agent.factory.create_agent_workflow', workflow)
    request = AgentOperation(skill_id=snapshot.skill_ids[0], operation=operation, input='source', options={'economical_planning': economical})
    asyncio.run(execution._operation_application(request, snapshot, {}, None, validation_retry=retry))
    if operation == 'team.plan' and not economical:
        expected = None
    assert captured['operation_default_reasoning_effort'] == expected
    assert snapshot.profile.get('reasoning_effort') == effort
    assert captured['prepared_agent_data'] is snapshot.profile


def test_migration_replaces_managed_principal_without_global_knowledge_instructions():
    params = {"ai": {"active_agent_id": "llm-wiki", "agents": [{"id": "llm-wiki", "managed_by": "llm-wiki", "persona": "Knowledge only", "provider": "local", "model": "m"}]}}
    migrated, _ = migrate(params, {"llm-wiki"})
    ai = migrated["ai"]
    assert ai["active_agent_id"] == "principal"
    assert ai["agents"][0]["persona"] == ""
    assert ai["agents"][0]["model"] == "m"
    assert ai["knowledge_legacy_instructions"] == "Knowledge only"


def install_workflow(monkeypatch, answers, *, podcast_word_contract=False):
    from backend.agent import factory
    calls = []
    class Application:
        async def astream(self, inputs, **kwargs):
            calls.append(inputs)
            answer = answers[len(calls)-1]
            yield {"operation": {"messages": [answer if isinstance(answer, AIMessage) else AIMessage(content=answer)]}}
        def compile(self):
            return self
    async def create(*args, **kwargs):
        assert kwargs["operation_mode"]
        instructions = kwargs["runtime_capabilities"].instructions
        if podcast_word_contract:
            assert instructions[0] == 'Use the assigned procedure' and len(instructions) == 2
            assert instructions[1].startswith('Application-owned podcast word contract:')
            assert 'shared episode budget' in instructions[1]
        else:
            assert instructions == ("Use the assigned procedure",)
        return Application(), {"model": "fake", "provider": "test"}
    monkeypatch.setattr(factory, "create_agent_workflow", create)
    return calls


def test_structured_repair_once_and_scope_isolation(runtime, monkeypatch):
    scope, snapshot = runtime
    calls = install_workflow(monkeypatch, ['bad json', '{"answer": "ok"}'])
    request = AgentOperation(skill_id=snapshot.skill_ids[0], operation="writing", input="input", output_schema={"type": "object", "required": ["answer"]})
    with execution_scope(scope):
        result = asyncio.run(execution.execute_operation(request, snapshot=snapshot))
    assert result.status == "completed"
    assert len(calls) == 2
    assert store.read(scope, result.run_id).model == "fake"
    with pytest.raises(LookupError):
        store.read(scope.model_copy(update={"user_id": "bob"}), result.run_id)
    with pytest.raises(LookupError):
        store.cancel(scope.model_copy(update={"vault_path": "/other"}), result.run_id)


@pytest.mark.parametrize("operation", ["team.plan", "team.replan"])
@pytest.mark.parametrize("provider", ["openrouter", "local"])
@pytest.mark.parametrize("answers,effort,expected_efforts,completed", [
    (['{"agent_id":"worker"}'], None, ['one_step_lower'], True),
    (['bad JSON', '{"agent_id":"worker"}'], None, ['one_step_lower', None], True),
    (['{"agent_id":"wrong"}', '{"agent_id":"worker"}'], None, ['one_step_lower', None], True),
    (['{"agent_id":"wrong"}', '{"agent_id":"wrong"}'], None, ['one_step_lower', None], False),
    (['{"agent_id":"wrong"}', '{"agent_id":"worker"}'], 'high', [None], True),
])
def test_planning_validation_fallback_keeps_contract_and_two_call_limit(
    runtime, monkeypatch, operation, provider, answers, effort, expected_efforts, completed,
):
    from backend.agent import factory
    scope, snapshot = runtime
    if effort:
        snapshot.profile['reasoning_effort'] = effort
    calls = install_workflow(monkeypatch, answers)
    original_factory = factory.create_agent_workflow
    configurations = []
    async def capture(*args, **kwargs):
        configurations.append(kwargs)
        application, selection = await original_factory(*args, **kwargs)
        return application, {**selection, 'provider': provider}
    monkeypatch.setattr(factory, 'create_agent_workflow', capture)
    schema = {'type': 'object', 'required': ['agent_id']}
    request = AgentOperation(skill_id=snapshot.skill_ids[0], operation=operation,
        input='Route this request', output_schema=schema, max_model_calls=2, options={'economical_planning': True})
    def validate(text):
        if json.loads(text)['agent_id'] != 'worker':
            raise ValueError('agent_team_operation_executor_mismatch')
        return text
    with execution_scope(scope):
        if completed:
            result = asyncio.run(execution.execute_operation(request, snapshot=snapshot, output_validator=validate))
            assert result.status == 'completed' and json.loads(result.result)['agent_id'] == 'worker'
        else:
            with pytest.raises(ValueError, match='agent_team_operation_executor_mismatch'):
                asyncio.run(execution.execute_operation(request, snapshot=snapshot, output_validator=validate))
            assert store.list_runs(scope)[0].status == 'failed'
    assert len(calls) == len(answers)
    if operation == 'team.replan':
        expected_efforts = [None] * len(expected_efforts)
    assert [c['operation_default_reasoning_effort'] for c in configurations] == (expected_efforts if provider == 'openrouter' else expected_efforts[:1])
    assert all(c['output_schema'] == schema and c['prepared_agent_data'] is snapshot.profile
               and c['timeout'] == request.timeout_seconds and not c['operation_read_tools']
               for c in configurations)
    assert snapshot.profile.get('reasoning_effort') == effort


@pytest.mark.parametrize("invalid", [
    {"text": "Estat: pendent"}, {"text": "z" * 21}, {"text": "Post", "recipient": "someone"},
])
def test_generation_wrapper_repairs_invalid_post_before_returning(runtime, monkeypatch, invalid):
    from functools import partial
    from backend.services.social_compose import compose_output_schema, validate_compose_output
    scope, snapshot = runtime
    calls = install_workflow(monkeypatch, [json.dumps(invalid), '{"text":"Post #QA"}'])
    monkeypatch.setattr(execution, "prepare_snapshot", lambda _skill: snapshot)
    with execution_scope(scope):
        result = execution.generate_result_for("writing", "source", output_schema=compose_output_schema(20),
                                              output_validator=partial(validate_compose_output, char_limit=20))
    assert result.status == "completed" and json.loads(result.result) == {"text": "Post #QA"}
    assert len(calls) == 2


def test_generation_wrapper_does_not_return_metadata_after_failed_repair(runtime, monkeypatch):
    from functools import partial
    from backend.services.social_compose import compose_output_schema, validate_compose_output
    scope, snapshot = runtime
    calls = install_workflow(monkeypatch, ['{"text":"Status: draft"}', '{"text":"Estat: pendent"}'])
    monkeypatch.setattr(execution, "prepare_snapshot", lambda _skill: snapshot)
    with execution_scope(scope), pytest.raises(ValueError, match="publishable text"):
        execution.generate_for("writing", "source", output_schema=compose_output_schema(20),
                               output_validator=partial(validate_compose_output, char_limit=20))
    assert len(calls) == 2 and store.list_runs(scope)[0].status == "failed"


def test_invalid_result_fails_after_one_repair(runtime, monkeypatch):
    scope, snapshot = runtime
    calls = install_workflow(monkeypatch, ['bad', 'bad'])
    with execution_scope(scope), pytest.raises(ValueError):
        asyncio.run(execution.execute_operation(AgentOperation(skill_id=snapshot.skill_ids[0], operation="writing", input="", output_schema={"type": "object"}), snapshot=snapshot))
    assert len(calls) == 2
    row = store.list_runs(scope)[0]
    assert row.status == "failed"
    assert not row.result


def test_structured_operation_extracts_text_from_responses_content_blocks(runtime, monkeypatch):
    scope, snapshot = runtime
    calls = install_workflow(monkeypatch, [[
        {"type": "reasoning", "summary": [{"type": "summary_text", "text": "private reasoning"}]},
        {"type": "text", "text": '{"answer":"ok"}'},
    ]])
    request = AgentOperation(
        skill_id=snapshot.skill_ids[0], operation="writing", input="input",
        output_schema={"type": "object", "required": ["answer"]},
    )
    with execution_scope(scope):
        result = asyncio.run(execution.execute_operation(request, snapshot=snapshot))
    assert json.loads(result.result) == {"answer": "ok"}
    assert len(calls) == 1
    assert "private reasoning" not in result.result


def test_operation_call_allowance_stays_finite_with_the_existing_default():
    values = {"skill_id": "reader", "operation": "reading", "input": "source"}
    assert AgentOperation(**values).max_model_calls == 2
    with pytest.raises(ValueError):
        AgentOperation(**values, max_model_calls=4)


def test_chat_stream_preserves_execution_context_across_events(runtime, monkeypatch):
    from backend.services.agent_stream_protocol import protocolize_stream
    from backend.agent import model_router

    monkeypatch.setattr(model_router, "budget_status", lambda: {"over_cap": False})

    scope, snapshot = runtime
    source_tasks = []

    class Application:
        async def astream(self, inputs, **kwargs):
            for text in ("first", "second"):
                source_tasks.append(asyncio.current_task())
                assert execution.current_scope() == scope
                assert execution._snapshot.get() == snapshot.model_copy(update={"origin": "chat"})
                execution.before_model_call()
                yield {"brain": {"messages": [AIMessage(content=text)]}}

    async def source():
        async for event in execution.stream_workflow(
            Application(), {"trace_id": "context-stream"}, config={},
            origin="chat", snapshot=snapshot, max_calls=2,
        ):
            yield json.dumps({"type": "message", "content": event["brain"]["messages"][0].content})
        yield json.dumps({"type": "done"})

    async def collect():
        return [json.loads(item) async for item in protocolize_stream(
            source(), stream_id="context-stream", trace_id="context-stream",
        )]

    with execution_scope(scope):
        events = asyncio.run(collect())
        assert execution._run.get() == ""
        assert execution._snapshot.get() is None
    assert [event["type"] for event in events] == ["stream_open", "message", "message", "done"]
    assert len(set(source_tasks)) == 1
    row = store.read(scope, "context-stream")
    assert row.status == "completed"
    assert row.model_calls == 2
    assert row.result == "second"


@pytest.mark.parametrize("valid_patch", [True, False])
@pytest.mark.parametrize("syntax_repair_first", [False, True])
def test_reference_patch_uses_same_executor_and_revalidates_complete_result(runtime, monkeypatch, valid_patch, syntax_repair_first):
    from backend.agent import factory
    from backend.domains.llm_wiki.reading_contracts import validate_notes
    from backend.domains.llm_wiki.reading_repairs import build_reading_repair
    from backend.tests.test_llm_wiki_reading_repairs import repair_fixture
    scope, snapshot = runtime
    action, passages, _, patch = repair_fixture()
    if not valid_patch:
        patch["patches"][1]["value"][0]["quote"] = "Invented"
    answers = [json.dumps(action), json.dumps(patch)]
    if syntax_repair_first:
        answers.insert(0, '{"action": "save_plan", "arguments": {"reason": "An unescaped "quote"."}}')
    calls = install_workflow(monkeypatch, answers)
    create = factory.create_agent_workflow
    configurations = []
    async def capture(*args, **kwargs):
        configurations.append(kwargs)
        return await create(*args, **kwargs)
    monkeypatch.setattr(factory, "create_agent_workflow", capture)
    def validate(text):
        validate_notes(json.loads(text)["arguments"]["plan"], passages, passages)
        return text
    request = AgentOperation(skill_id=snapshot.skill_ids[0], operation="writing", input="All original context",
                             output_schema={"type": "object"}, max_model_calls=len(answers))
    with execution_scope(scope):
        work = execution.execute_operation(request, snapshot=snapshot, output_validator=validate,
            output_repair=lambda text, error: build_reading_repair(request.input, text, error))
        if valid_patch:
            result = asyncio.run(work)
            assert result.status == "completed"
            assert json.loads(result.result)["arguments"]["plan"]["notes"][1] == action["arguments"]["plan"]["notes"][1]
            assert json.loads(result.result)["action"] == "save_plan"
        else:
            with pytest.raises(ValueError, match="literal|exact substrings"):
                asyncio.run(work)
            assert store.list_runs(scope)[0].status == "failed"
            assert not store.list_runs(scope)[0].result
    assert len(calls) == len(answers)
    assert all(call["team_help_allowed"] is False for call in calls[1:])
    assert configurations[0]["prepared_agent_data"] == configurations[1]["prepared_agent_data"]
    assert configurations[0]["output_schema"] == request.output_schema
    assert "patches" in configurations[1]["output_schema"]["properties"]
    assert "All original context" in calls[-1]["messages"][0].content


@pytest.mark.parametrize("second_patch_valid", [True, False])
def test_invalid_reference_patch_retries_without_rewriting_notes(runtime, monkeypatch, second_patch_valid):
    from copy import deepcopy
    import jsonschema
    from backend.domains.llm_wiki.reading_contracts import validate_notes
    from backend.domains.llm_wiki.reading_repairs import build_reading_repair
    from backend.tests.test_llm_wiki_reading_repairs import repair_fixture
    scope, snapshot = runtime
    action, passages, _, valid = repair_fixture()
    invalid = deepcopy(valid)
    invalid["patches"][1]["value"] = [{"segment_id": "p1", "reason": "unused"}]
    answers = [action, invalid, valid if second_patch_valid else invalid]
    calls = install_workflow(monkeypatch, [json.dumps(answer) for answer in answers])
    def validate(text):
        validate_notes(json.loads(text)["arguments"]["plan"], passages, passages)
        return text
    request = AgentOperation(skill_id=snapshot.skill_ids[0], operation="knowledge.process-source.phase",
                             input="Original passages and global memory", output_schema={"type": "object"}, max_model_calls=3)
    with execution_scope(scope):
        work = execution.execute_operation(request, snapshot=snapshot, output_validator=validate,
            output_repair=lambda text, error: build_reading_repair(request.input, text, error))
        if second_patch_valid:
            result = asyncio.run(work)
            repaired = json.loads(result.result)["arguments"]["plan"]
            assert repaired["notes"][0]["body_md"] == action["arguments"]["plan"]["notes"][0]["body_md"]
            assert repaired["notes"][1] == action["arguments"]["plan"]["notes"][1]
            assert repaired["coverage"] == action["arguments"]["plan"]["coverage"]
            assert result.status == "completed"
        else:
            with pytest.raises(jsonschema.ValidationError):
                asyncio.run(work)
            assert store.list_runs(scope)[0].status == "failed"
            assert not store.list_runs(scope)[0].result
    assert len(calls) == 3
    assert "Original passages and global memory" in calls[-1]["messages"][0].content
    assert "not a rewritten reading action" in calls[-1]["messages"][-1].content


@pytest.mark.parametrize('memory_fault', [False, True])
def test_syntax_then_classification_and_citations_fit_the_same_three_calls(runtime, monkeypatch, memory_fault):
    from backend.tests.test_llm_wiki_dimension_repairs import fixture, patch_for
    from backend.services.llm_wiki_reading_runtime import ReadingRuntime
    scope, snapshot = runtime
    from backend.domains.llm_wiki.reading_skill import SKILL_ID
    from backend.services.agent_skill_catalog import resolve_agent_runtime
    from dataclasses import replace
    resolved = resolve_agent_runtime({})
    snapshot.skill_ids.append(SKILL_ID)
    monkeypatch.setattr('backend.services.agent_skill_catalog.resolve_agent_runtime', lambda *args, **kwargs:
        replace(resolved, active_skill_ids=tuple(snapshot.skill_ids)))
    action, prompt, validate, state = fixture()
    from backend.domains.llm_wiki.reading_dimension_repairs import build_dimension_repair
    repair = build_dimension_repair(prompt, json.dumps(action), validate)
    patch = patch_for(repair)
    if memory_fault:
        from backend.tests.test_reading_memory_repairs import memory_fixture
        action, repair, patch, validate, state = memory_fixture(misplaced=True)
        prompt = json.loads(repair.input)['original_request']
    calls = install_workflow(monkeypatch, ['{"action":', json.dumps(action), json.dumps(patch)])
    reader = ReadingRuntime(snapshot.agent_id, 'test', 'fake', '', 1_000_000, snapshot)
    with execution_scope(scope):
        text, model = reader.generate_structured(prompt, validate, 900)
    restored = json.loads(text)
    validate(restored)
    assert len(calls) == 3 and model == 'fake'
    last_request = json.loads(calls[-1]['messages'][0].content)
    combined = json.loads(last_request['input'])
    assert combined['classification_fields'] and combined['reference_repair']
    assert bool(combined['memory_repair']) == memory_fault
    assert state['plans'] == {}  # Validation and repair do not commit progress.
    for entry in restored['arguments']['plans']:
        assert entry['plan']['notes'][0]['dimensions']['area'] == ['Ethics']
        assert entry['plan']['notes'][0]['body_md'] == 'Complete and unchanged idea.'


def test_partial_repair_keeps_the_original_deadline(runtime, monkeypatch):
    from backend.agent import factory
    from backend.domains.llm_wiki.reading_contracts import validate_notes
    from backend.domains.llm_wiki.reading_repairs import build_reading_repair
    from backend.tests.test_llm_wiki_reading_repairs import repair_fixture
    scope, snapshot = runtime
    action, passages, _, patch = repair_fixture()
    calls = []
    clock = SimpleNamespace(now=0.0)
    timeout_budgets = []
    monkeypatch.setattr(execution, "time", SimpleNamespace(time=execution.time.time, monotonic=lambda: clock.now))
    def timeout(remaining):
        timeout_budgets.append(remaining)
        return asyncio.timeout(remaining)
    monkeypatch.setattr(execution, "asyncio", SimpleNamespace(
        timeout=timeout, CancelledError=asyncio.CancelledError, to_thread=asyncio.to_thread,
    ))
    class Application:
        async def astream(self, inputs, **kwargs):
            calls.append(inputs)
            if len(calls) == 1:
                # Charge model time without making fixture/validation CPU consume
                # the repair's budget on a loaded CI host. Cancellation stays real.
                clock.now += 0.6
            else:
                await asyncio.sleep(0.6)
            answer = action if len(calls) == 1 else patch
            yield {"operation": {"messages": [AIMessage(content=json.dumps(answer))]}}
        def compile(self):
            return self
    async def create(*args, **kwargs):
        return Application(), {"model": "fake", "provider": "test"}
    monkeypatch.setattr(factory, "create_agent_workflow", create)
    def validate(text):
        validate_notes(json.loads(text)["arguments"]["plan"], passages, passages)
        return text
    request = AgentOperation(skill_id=snapshot.skill_ids[0], operation="writing", input="Original context",
                             timeout_seconds=1, output_schema={"type": "object"}, max_model_calls=3)
    with execution_scope(scope), pytest.raises(TimeoutError):
        asyncio.run(execution.execute_operation(request, snapshot=snapshot, output_validator=validate,
            output_repair=lambda text, error: build_reading_repair(request.input, text, error)))
    assert len(calls) == 2
    assert timeout_budgets[0] == 1
    assert max(timeout_budgets[1:]) == pytest.approx(0.4)
    assert store.list_runs(scope)[0].status == "failed"
    assert not store.list_runs(scope)[0].result


@pytest.mark.parametrize("fault", ["unknown_chunk", "coverage", "citation", "early_finish"])
@pytest.mark.parametrize("repair_succeeds", [True, False])
def test_reader_repairs_invalid_actions_with_original_evidence_before_checkpoint(runtime, monkeypatch, fault, repair_succeeds):
    from copy import deepcopy
    from backend.tests.test_llm_wiki_contextual_reading import setup_reader, note_answer
    scope, snapshot = runtime
    reader, _, checkpoints = setup_reader()
    reader.dependencies.agent_directed = True
    reader.dependencies.max_action_steps = 4
    valid = [{"action": "save_plan", "arguments": {"chunk_id": chunk["id"],
             "plan": note_answer({"primary_segments": chunk["segments"]})}} for chunk in reader.chunks]
    valid.append({"action": "finish", "arguments": {"summary": "Complete"}})
    invalid = deepcopy(valid[0])
    if fault == "unknown_chunk":
        invalid = {"action": "read", "arguments": {"chunk_id": "invented"}}
    elif fault == "coverage":
        invalid["arguments"]["plan"]["coverage"] = []
    elif fault == "citation":
        invalid["arguments"]["plan"]["notes"][0]["citations"][0]["quote"] = "invented quotation"
    else:
        invalid = valid[-1]
    responses = [invalid, *valid] if repair_succeeds else [invalid, invalid]
    calls = install_workflow(monkeypatch, [json.dumps(answer) for answer in responses])

    def generate(prompt, validate, timeout):
        def checked(text):
            validate(json.loads(text))
            return text
        with execution_scope(scope):
            result = asyncio.run(execution.execute_operation(AgentOperation(
                skill_id=snapshot.skill_ids[0], operation="knowledge.process-source.phase",
                input=prompt, output_schema=json.loads(prompt)["output_schema"], timeout_seconds=timeout,
            ), snapshot=snapshot, output_validator=checked))
        return result.result, result.model

    reader.dependencies.generate_structured = generate
    if repair_succeeds:
        result, _ = reader.run()
        assert len(result["notes"]) == 2
        assert checkpoints[("current", "action-0")]["answer"] == valid[0]
    else:
        with pytest.raises(ValueError):
            reader.run()
        assert len(calls) == 2
        assert ("current", "action-0") not in checkpoints
        assert not checkpoints[("current", "agent-state")]["plans"]
        assert checkpoints[("current", "agent-state")]["step"] == 0
    assert calls[0]["messages"][0].content == calls[1]["messages"][0].content
    assert json.loads(calls[1]["messages"][1].content) == invalid
    assert "validation_error" in calls[1]["messages"][-1].content
    original = json.loads(json.loads(calls[0]["messages"][0].content)["input"])
    assert original["last_result"]["delivery"] == "complete"


@pytest.mark.parametrize("fenced", [False, True])
def test_redundant_root_closer_preserves_every_note_without_model_repair(runtime, monkeypatch, fenced):
    scope, snapshot = runtime
    plan = {"action": "save_plan", "arguments": {"plan": {"notes": [
        {"title": f"Note {i}", "body_md": "Quoted braces stay intact: } ] { " * 35}
        for i in range(68)
    ]}}}
    response = json.dumps(plan) + "}"
    if fenced:
        response = "```json\n" + response + "\n```"
    calls = install_workflow(monkeypatch, [response])
    with execution_scope(scope):
        result = asyncio.run(execution.execute_operation(AgentOperation(
            skill_id=snapshot.skill_ids[0], operation="writing", input="source",
            output_schema={"type": "object", "required": ["action", "arguments"]},
        ), snapshot=snapshot))
    assert result.status == "completed"
    assert json.loads(result.result) == plan
    assert len(calls) == 1


@pytest.mark.parametrize("text", [
    '{"answer": 1}{"answer": 2}', '{"answer": 1} trailing text',
    '{"answer": 1} } {"answer": 2}', '{"answer": 1}}}',
    '{"answer": 1}]', '{"answer": {"nested": 1}', '42}',
    '```json\n{"answer": 1}\n``` trailing text',
    '```json\n{"answer": 1}\n```\n{"answer": 2}',
    '```json\n{"answer": 1}',
])
def test_root_closer_recovery_rejects_additional_content_and_incomplete_json(text):
    with pytest.raises(json.JSONDecodeError):
        execution._validate_output(text, {"type": "object"})


def test_root_closer_recovery_keeps_schema_and_domain_validation(runtime, monkeypatch):
    scope, snapshot = runtime
    calls = install_workflow(monkeypatch, ['{"answer": "bad"}}', '{"answer": "ok"}'])
    validated = []
    def validate(text):
        answer = json.loads(text)
        validated.append(answer)
        if answer["answer"] != "ok":
            raise ValueError("answer must be ok")
        return text
    with execution_scope(scope):
        result = asyncio.run(execution.execute_operation(AgentOperation(
            skill_id=snapshot.skill_ids[0], operation="writing", input="source",
            output_schema={"type": "object", "required": ["answer"]},
        ), snapshot=snapshot, output_validator=validate))
    assert json.loads(result.result) == {"answer": "ok"}
    assert validated == [{"answer": "bad"}, {"answer": "ok"}]
    assert len(calls) == 2


def test_root_closer_recovery_still_rejects_schema_violations():
    with pytest.raises(execution.jsonschema.ValidationError):
        execution._validate_output('{"unexpected": 1}}', {"type": "object", "required": ["answer"]})


def test_array_closer_recovery_preserves_values_and_unstructured_output():
    assert json.loads(execution._validate_output('[{"a": "}]"}, 2]]', {"type": "array"})) == [{"a": "}]"}, 2]
    assert execution._validate_output('Example: {a}}', None) == 'Example: {a}}'


def test_scope_and_skill_mismatch_rejected_before_model(runtime, monkeypatch):
    scope, snapshot = runtime
    calls = install_workflow(monkeypatch, [])
    with execution_scope(scope), pytest.raises(PermissionError):
        asyncio.run(execution.execute_operation(AgentOperation(skill_id="user.unassigned", operation="writing", input=""), snapshot=snapshot))
    assert not calls
    assert not store.list_runs(scope)


def test_real_operation_graph_uses_policy_and_complete_instructions(runtime, monkeypatch):
    from langchain_core.language_models.fake_chat_models import FakeListChatModel
    from backend.domains.agent.operation_graph import operation_workflow
    from backend.agent import model_router
    from backend.agent import factory
    scope, snapshot = runtime
    monkeypatch.setattr(model_router, "budget_status", lambda: {"over_cap": False})
    async def create(*args, **kwargs):
        return operation_workflow(FakeListChatModel(responses=['{"answer":"yes"}']), "Complete procedure", 16000), {"provider":"fake", "model":"fake"}
    monkeypatch.setattr(factory, "create_agent_workflow", create)
    with execution_scope(scope):
        row = asyncio.run(execution.execute_operation(AgentOperation(skill_id=snapshot.skill_ids[0], operation="writing", input="test", output_schema={"type":"object","required":["answer"]}), snapshot=snapshot))
    assert row.status == "completed"
    assert row.model_calls == 1


def test_chat_and_operation_wait_for_cloud_scope_checks(runtime, monkeypatch):
    scope, snapshot = runtime
    checked = []

    def check_scope(actual):
        # A coordinated vault read must be able to wait for its native snapshot.
        with pytest.raises(RuntimeError, match="no running event loop"):
            asyncio.get_running_loop()
        assert actual == execution.current_scope() == scope
        checked.append(execution._run.get())

    class Chat:
        async def astream(self, inputs, **kwargs):
            yield {"brain": {"messages": [AIMessage(content="Hola!")]}}

    async def run():
        with execution_scope(scope):
            events = [event async for event in execution.stream_workflow(
                Chat(), {"trace_id": "cloud-greeting"}, config={}, origin="chat", snapshot=snapshot,
            )]
            result = await execution.execute_operation(AgentOperation(
                skill_id=snapshot.skill_ids[0], operation="writing", input="Hola",
            ), snapshot=snapshot)
            assert events and result.status == "completed"
            assert "" in checked and result.run_id in checked

    monkeypatch.setattr(execution, "revalidate_scope", check_scope)
    install_workflow(monkeypatch, ["Hola!"])
    asyncio.run(run())


@pytest.mark.parametrize("cancel_parent", [False, True])
def test_cancellation_committed_before_result_prevents_publication(runtime, monkeypatch, cancel_parent):
    from backend.services.agent_cancellation import AgentTurnCancelled

    scope, snapshot = runtime
    install_workflow(monkeypatch, ["result"])
    save = store.update

    def cancel_before_save(scope, run_id, **changes):
        if changes.get("status") == "completed":
            store.cancel(scope, "parent" if cancel_parent else run_id)
        return save(scope, run_id, **changes)

    monkeypatch.setattr(store, "update", cancel_before_save)
    with execution_scope(scope):
        child = execution.create_job_run(snapshot, "parent", "test")
        request = AgentOperation(skill_id=snapshot.skill_ids[0], operation="writing", input="test")
        with pytest.raises(AgentTurnCancelled):
            asyncio.run(execution.execute_operation(request, snapshot=child))
    completed = [r for r in store.list_runs(scope) if r.parent_run_id == "parent"]
    assert len(completed) == 1 and completed[0].status == "cancelled" and not completed[0].result


def test_revoked_permission_prevents_all_model_calls(runtime, monkeypatch):
    scope, snapshot = runtime
    calls = install_workflow(monkeypatch, [])
    def revoked(_scope):
        raise PermissionError("revoked")
    monkeypatch.setattr(execution, "revalidate_scope", revoked)
    with execution_scope(scope), pytest.raises(PermissionError):
        asyncio.run(execution.execute_operation(AgentOperation(skill_id=snapshot.skill_ids[0], operation="writing", input="test"), snapshot=snapshot))
    assert not calls


def test_cancelled_parent_blocks_phase_before_transport(runtime, monkeypatch):
    from backend.services.agent_cancellation import AgentTurnCancelled
    from backend.agent import model_router
    scope, snapshot = runtime
    monkeypatch.setattr(model_router, "budget_status", lambda: {"over_cap": False})
    with execution_scope(scope):
        parent = execution.create_job_run(snapshot, "batch", "reader.analysis")
        store.cancel(scope, "batch")
        token = execution._run.set("batch")
        try:
            with pytest.raises(AgentTurnCancelled):
                execution.before_model_call()
        finally:
            execution._run.reset(token)
    assert parent.parent_run_id == "batch"
    assert store.read(scope, "batch").model_calls == 0


def test_interrupted_run_can_resume_once_with_frozen_instructions(runtime, monkeypatch):
    import json
    scope, snapshot = runtime
    install_workflow(monkeypatch, ["old", "retried"])
    with execution_scope(scope):
        first = execution.run_sync(AgentOperation(skill_id=snapshot.skill_ids[0], operation="writing", input="input"), snapshot=snapshot)
        store.update(scope, first.run_id, status="running")
        with store.connect() as db:
            request = json.loads(db.execute("SELECT request FROM agent_runs WHERE run_id=?", (first.run_id,)).fetchone()[0])
            request["_worker_pid"] = 2147483647
            db.execute("UPDATE agent_runs SET request=? WHERE run_id=?", (json.dumps(request), first.run_id))
        assert store.read(scope, first.run_id).status == "interrupted"
        retry = asyncio.run(execution.resume_run(first.run_id))
        assert retry.result == "retried"
        assert retry.parent_run_id == first.run_id
        assert retry.execution_revision == snapshot.revision
        with pytest.raises(ValueError, match="not_resumable"):
            asyncio.run(execution.resume_run(first.run_id))
    assert len(store.list_runs(scope)) == 2


def test_semantic_phase_and_engines_cannot_resume_as_plain_text(runtime):
    import time
    from backend.services.agent_execution_models import AgentRun
    scope, snapshot = runtime
    for identifier, request in [("semantic", {"resume_requires_parent": True}), ("engine", {"mode": "specialized"})]:
        store.create(AgentRun(run_id=identifier, agent_id=snapshot.agent_id, skill_id=snapshot.skill_ids[0], operation=identifier, origin="worker", status="failed", created_at=time.time(), updated_at=time.time()), scope, request, snapshot.model_dump())
        with pytest.raises(ValueError, match="original_entrypoint"):
            store.resume_data(scope, identifier)
        assert store.read(scope, identifier).status == "failed"


def test_resume_claim_is_atomic_and_rejects_changed_role(runtime):
    scope, snapshot = runtime
    with execution_scope(scope):
        execution.create_job_run(snapshot, "batch", "reader.analysis")
        store.update(scope, "batch", status="failed")
        with pytest.raises(PermissionError):
            store.resume_data(scope.model_copy(update={"role":"editor"}), "batch")
        store.resume_data(scope, "batch")
        with pytest.raises(ValueError, match="not_resumable"):
            store.resume_data(scope, "batch")


@pytest.mark.parametrize('operation,validated,allowed', [
    ('podcast', False, True), ('podcast', True, False), ('reader.analysis', False, False)])
def test_completed_podcast_can_resume_only_to_revalidate_a_legacy_unchecked_script(
    runtime, operation, validated, allowed,
):
    scope, snapshot = runtime
    snapshot = snapshot.model_copy(update={'behavior_resources': {'test': 'frozen procedure'}})
    with execution_scope(scope):
        execution.create_job_run(snapshot, 'legacy', operation)
        store.update(scope, 'legacy', status='completed', result='old.mp3')
        from backend.services.podcast_brief_review import policy_revision
        report = {'version': 4, 'review': {'mode': 'brief', 'final_narration_validated': validated,
                                         'policy_revision': policy_revision()},
                  'sections': [{'narration': 'Completed original script.'}]}
        store.work_checkpoint(scope, 'legacy', 'podcast-coverage-report', report)
        if allowed:
            request, saved = store.resume_data(scope, 'legacy')
            assert request['operation'] == 'podcast' and saved == snapshot.model_dump()
            assert store.read(scope, 'legacy').status == 'resuming'
            assert store.work_checkpoint(scope, 'legacy', 'podcast-coverage-report') == report
            with pytest.raises(ValueError, match='not_resumable'):
                store.resume_data(scope, 'legacy')
        else:
            with pytest.raises(ValueError, match='not_resumable'):
                store.resume_data(scope, 'legacy')
            assert store.read(scope, 'legacy').status == 'completed'


def test_completed_podcast_approval_under_old_policy_requires_revalidation(runtime):
    scope, snapshot = runtime
    snapshot = snapshot.model_copy(update={'behavior_resources': {'test': 'frozen procedure'}})
    with execution_scope(scope):
        execution.create_job_run(snapshot, 'old-policy', 'podcast')
        store.update(scope, 'old-policy', status='completed')
        store.work_checkpoint(scope, 'old-policy', 'podcast-coverage-report', {
            'review': {'mode': 'brief', 'final_narration_validated': True, 'policy_revision': 'obsolete'}})
        store.resume_data(scope, 'old-policy')
        assert store.read(scope, 'old-policy').status == 'resuming'


def test_failed_model_never_calls_legacy_provider(runtime, monkeypatch):
    from backend.agent import factory
    scope, snapshot = runtime
    async def unavailable(*args, **kwargs):
        return None, {}
    monkeypatch.setattr(factory, "create_agent_workflow", unavailable)
    with execution_scope(scope), pytest.raises(RuntimeError, match="model_unavailable"):
        execution.run_sync(AgentOperation(skill_id=snapshot.skill_ids[0], operation="writing", input="input"), snapshot=snapshot)
    assert store.list_runs(scope)[0].status == "failed"


def test_durable_phase_checkpoint_prevents_duplicate_model_execution(runtime, monkeypatch):
    scope, snapshot = runtime
    calls = install_workflow(monkeypatch, ['first', 'second'])
    request = AgentOperation(skill_id=snapshot.skill_ids[0], operation="writing", input="phase")
    with execution_scope(scope):
        frozen = execution.create_job_run(snapshot, "durable", "notebook.analysis")
        first = execution.run_sync(request, snapshot=frozen)
        retry = execution.run_sync(request, snapshot=frozen)
        assert first.run_id == retry.run_id
        changed = execution.run_sync(request.model_copy(update={"input":"different evidence"}), snapshot=frozen)
        assert changed.run_id != first.run_id
    assert len(calls) == 2


def test_format_repair_is_charged_to_parent_budget(runtime, monkeypatch):
    from backend.agent import model_router, factory
    from langchain_core.language_models.fake_chat_models import FakeListChatModel
    from backend.domains.agent.operation_graph import operation_workflow
    scope, snapshot = runtime
    monkeypatch.setattr(model_router, "budget_status", lambda: {"over_cap":False})
    async def create(*args, **kwargs):
        return operation_workflow(FakeListChatModel(responses=['invalid', '{}']), "procedure", 16000), {}
    monkeypatch.setattr(factory, "create_agent_workflow", create)
    with execution_scope(scope):
        frozen = execution.create_job_run(snapshot, "capped", "reader.analysis", max_calls=1)
        with pytest.raises(RuntimeError, match="job_call_budget"):
            execution.run_sync(AgentOperation(skill_id=snapshot.skill_ids[0], operation="writing", input="phase", output_schema={"type":"object"}), snapshot=frozen)
    assert store.read(scope, "capped").model_calls == 1


def test_migration_backup_and_scoped_companion_survive_repetition(monkeypatch, tmp_path):
    import yaml
    from backend.services import principal_agent_migration, builtin_plugins
    from backend.config import app_config
    from backend.api import vault_routes as configuration_routes
    from backend.services.user_skill_store import UserSkillStore
    path = tmp_path / 'params.yaml'
    original = {"ai":{"active_agent_id":"llm-wiki", "agents":[{"id":"llm-wiki", "managed_by":"llm-wiki", "model":"original-model", "persona":"Only use cited sources"}]}, "scheduler":{"disabled-job":{"enabled":False}}}
    path.write_text(yaml.safe_dump(original))
    def config(**_kwargs):
        data = yaml.safe_load(path.read_text())
        return SimpleNamespace(params=data, ai=data['ai'], params_source=path)
    monkeypatch.setattr(app_config, 'load_params', config)
    monkeypatch.setattr(configuration_routes, '_load_plugins_state', lambda: {})
    monkeypatch.setattr(builtin_plugins, 'is_enabled', lambda _state, identifier: identifier in {'ai-platform','llm-wiki'})
    scope = ExecutionScope(user_id='owner',workspace_id='personal',vault_path=str(tmp_path),role='owner')
    with execution_scope(scope):
        first = principal_agent_migration.ensure_migrated()
        second = principal_agent_migration.ensure_migrated()
    assert first == second
    assert yaml.safe_load(path.with_name('params.yaml.before-principal-v1').read_text()) == original
    assert yaml.safe_load(path.read_text())['scheduler'] == original['scheduler']
    skills, errors = UserSkillStore(tmp_path).load_all()
    assert not errors
    assert len(skills) == 1
    assert skills[0].instructions == 'Only use cited sources'
    assert skills[0].metadata['companion_for'] == ['core.gnosi-operation-knowledge', 'plugin.llm-wiki.process-source']
    assert first['agents'][0]['persona'] == ''


def test_knowledge_aliases_reuse_handlers_and_guards():
    from fastapi import APIRouter, Depends
    from backend.domains.vault.knowledge.aliases import knowledge_aliases
    def guard():
        return None
    source = APIRouter(dependencies=[Depends(guard)])
    @source.get('/llm-wiki/status/{item_id}')
    def status(item_id: str):
        return {'id':item_id}
    alias = knowledge_aliases(source).routes[0]
    assert alias.path == '/knowledge/status/{item_id}'
    assert alias.endpoint is status
    assert any(dependency.dependency is guard for dependency in alias.dependencies)


def test_nested_skill_uses_frozen_assignment_and_instructions(runtime):
    _scope, snapshot = runtime
    frozen = snapshot.model_copy(update={"skill_instructions":{"user.capture":"Original procedure"}, "skill_companions":{}})
    selected = execution.select_snapshot_skill(frozen, 'user.capture')
    assert selected.instructions == ['Original procedure']
    assert selected.profile == snapshot.profile
    assert selected.revision != snapshot.revision
    with pytest.raises(PermissionError):
        execution.select_snapshot_skill(frozen, 'user.unassigned')


def test_deadline_cancels_inflight_model_task(runtime, monkeypatch):
    import threading
    from backend.agent import factory, model_router
    from backend.domains.agent.operation_graph import operation_workflow
    scope, snapshot = runtime
    stopped = threading.Event()
    class SlowModel:
        async def ainvoke(self, *_args, **_kwargs):
            try:
                await asyncio.sleep(60)
            finally:
                stopped.set()
    async def create(*_args, **_kwargs):
        return operation_workflow(SlowModel(), "procedure", 16000), {}
    monkeypatch.setattr(factory, 'create_agent_workflow', create)
    monkeypatch.setattr(model_router, 'budget_status', lambda: {'over_cap':False})
    with execution_scope(scope), pytest.raises(TimeoutError):
        execution.run_sync(AgentOperation(skill_id=snapshot.skill_ids[0], operation='writing', input='input', timeout_seconds=1), snapshot=snapshot)
    assert stopped.wait(2), 'The provider task must not survive the operation deadline'


def test_cancellation_reaches_grandchild_model_tokens(runtime):
    from backend.services.agent_cancellation import create_cancel_token, is_cancelled, release
    scope, snapshot = runtime
    with execution_scope(scope):
        execution.create_job_run(snapshot, 'root', 'conversation-group')
        execution.create_job_run(snapshot, 'child', 'podcast')
        store.update(scope, 'child', parent_run_id='root')
        execution.create_job_run(snapshot, 'grandchild', 'phase')
        store.update(scope, 'grandchild', parent_run_id='child')
        token = create_cancel_token()
        execution._tokens['grandchild'] = token
        try:
            execution.cancel_run('root')
            assert is_cancelled(token)
            assert store.cancelled(scope, 'grandchild')
        finally:
            execution._tokens.pop('grandchild', None)
            release(token)


def test_snapshot_freezes_file_instructions(monkeypatch, runtime, tmp_path):
    from backend.domains.agent import workflow
    scope, original = runtime
    monkeypatch.setattr(workflow, "INSTRUCTIONS_DIR", tmp_path)
    persona = tmp_path / "personal.md"
    persona.write_text("Original instructions")
    frozen = execution.snapshot_from_runtime(scope, original.profile, SimpleNamespace())
    persona.write_text("Changed instructions")
    resumed = execution.snapshot_from_runtime(scope, frozen.profile, SimpleNamespace())
    assert frozen.profile["_execution_detailed_persona"] == "Original instructions"
    assert resumed.profile["_execution_detailed_persona"] == "Original instructions"
    assert "_execution_detailed_persona" not in original.profile


def test_same_pid_restart_is_interrupted_and_resume_claims_new_instance(runtime, monkeypatch):
    scope, snapshot = runtime
    with execution_scope(scope):
        execution.create_job_run(snapshot, "reused-pid", "reader.analysis")
        store.update(scope, "reused-pid", status="running")
        monkeypatch.setattr(store, "_WORKER_INSTANCE", "new-process-instance")
        assert store.read(scope, "reused-pid").status == "interrupted"
        request, _ = store.resume_data(scope, "reused-pid")
        assert "_worker_instance" not in request
        assert store.read(scope, "reused-pid").status == "resuming"
        store.update(scope, "reused-pid", status="running")
        assert store.read(scope, "reused-pid").status == "running"


@pytest.mark.parametrize("source", [
    "from groq import Groq as Client\nClient()",
    "client.chat.completions.create(model='legacy')",
    "client.responses.create(model='legacy')",
    "client.messages.create(model='legacy')",
])
def test_static_boundary_rejects_direct_provider_calls(tmp_path, monkeypatch, source):
    from scripts import check_agent_execution_boundary as boundary
    monkeypatch.setattr(boundary, "ROOT", tmp_path)
    module = tmp_path / "feature.py"
    module.write_text(source)
    assert boundary.violations(module)


def test_http_adapters_bind_authenticated_scope_before_the_handler(monkeypatch, tmp_path):
    from fastapi import APIRouter, FastAPI
    from fastapi.testclient import TestClient
    from backend.app import routes
    from backend.services import principal_agent_migration
    from backend.services.agent_execution_scope import current_scope
    from backend.services.context_vars import get_active_vault_path
    from backend.services.workspace_service import get_workspace_context

    monkeypatch.setattr(principal_agent_migration, "ensure_migrated", lambda: {})
    monkeypatch.setattr(routes, "require_plugins", lambda *args: lambda: None)
    adapters = {
        "agent_router": "/api", "ai_routes": "/api", "reader": "",
        "mail_routes": "", "social_routes": "/api/social", "meeting_routes": "",
        "calendar_routes": "", "vault_routes": "/api/vault", "handwriting_routes": "",
        "literature_routes": "", "notebook_routes": "", "agent_skills_routes": "/api",
        "config_routes": "/api",
    }
    def probe():
        return {"scope": current_scope().model_dump(), "vault": str(get_active_vault_path())}
    for name in adapters:
        router = APIRouter()
        router.add_api_route(f"/scope-probe-{name}", probe)
        if name == "agent_router":
            monkeypatch.setattr(routes, name, router)
        else:
            monkeypatch.setattr(getattr(routes, name), "router", router)
    app = FastAPI()
    context = SimpleNamespace(user_id="alice", workspace_id="team", role="editor", vault_path=tmp_path)
    app.dependency_overrides[get_workspace_context] = lambda: context
    routes.register_routers(app)
    with TestClient(app) as client:
        for name, prefix in adapters.items():
            response = client.get(f"{prefix}/scope-probe-{name}")
            assert response.status_code == 200, (name, response.text)
            assert response.json() == {
                "scope": {"user_id": "alice", "workspace_id": "team", "role": "editor", "vault_path": str(tmp_path)},
                "vault": str(tmp_path),
            }
    with pytest.raises(RuntimeError, match="agent_execution_scope_required"):
        current_scope()


@pytest.mark.parametrize("origin", ["button", "chat", "automation", "worker"])
def test_operation_and_durable_job_keep_the_trigger_origin(runtime, monkeypatch, origin):
    scope, snapshot = runtime
    snapshot = snapshot.model_copy(update={"origin": origin})
    install_workflow(monkeypatch, ["Result"])
    with execution.operation_session(snapshot):
        job_snapshot = execution.create_job_run(snapshot, "job", "reader.analysis")
        assert store.read(scope, "job").origin == origin
        with execution.operation_session(job_snapshot):
            result = execution.generate_result_for("writing", "Summarize")
        assert result.origin == origin
        assert result.parent_run_id == "job"
    from backend.services.agent_execution_scope import current_origin
    assert current_origin() == "button"


def test_editor_http_request_runs_executor_and_returns_activity_id(runtime, monkeypatch, tmp_path):
    from fastapi import Depends, FastAPI
    from fastapi.testclient import TestClient
    from backend.domains.configuration.ai.content_routes import router
    from backend.services import principal_agent_migration
    from backend.services.agent_execution_scope import bind_request_scope
    from backend.services.agent_run_middleware import AgentRunMiddleware
    from backend.services.workspace_service import get_workspace_context

    scope, snapshot = runtime
    monkeypatch.setattr(principal_agent_migration, "ensure_migrated", lambda: {})
    monkeypatch.setattr(execution, "prepare_snapshot", lambda *args, **kwargs: snapshot)
    calls = install_workflow(monkeypatch, ["Text generated by the principal"])
    app = FastAPI()
    app.add_middleware(AgentRunMiddleware)
    app.include_router(router, dependencies=[Depends(bind_request_scope)])
    app.dependency_overrides[get_workspace_context] = lambda: SimpleNamespace(
        user_id=scope.user_id, workspace_id=scope.workspace_id, role=scope.role, vault_path=tmp_path,
    )
    with TestClient(app) as client:
        response = client.post("/generate", json={"prompt": "Write a note"})
    assert response.status_code == 200, response.text
    assert response.json() == {"content": "Text generated by the principal", "provider": "fake"}
    row = store.read(scope, response.headers["X-Agent-Run-Id"])
    assert row.status == "completed" and row.origin == "button"
    assert row.skill_id == "core.gnosi-operation-writing" and len(calls) == 1


@pytest.mark.parametrize('enforce', [False, True])
def test_monthly_block_respects_toggle_before_transport(runtime, monkeypatch, enforce):
    from backend.agent import model_router
    scope, snapshot = runtime
    monkeypatch.setattr(model_router, 'budget_status', lambda: {'over_cap': True, 'budget': {'enforce_block': enforce}})
    with execution_scope(scope):
        execution.create_job_run(snapshot, 'monthly-budget', 'writing')
        token = execution._run.set('monthly-budget')
        try:
            if enforce:
                with pytest.raises(RuntimeError, match='agent_budget_exceeded'):
                    execution.before_model_call()
            else:
                execution.before_model_call()
        finally:
            execution._run.reset(token)
    assert store.read(scope, 'monthly-budget').model_calls == (0 if enforce else 1)


def test_reading_prose_truncation_stops_before_format_repair_or_checkpoint(runtime, monkeypatch):
    from backend.domains.llm_wiki.semantic_map_windows import MapOutputLimit
    scope, snapshot = runtime
    calls = install_workflow(monkeypatch, [AIMessage(content='A plausible but incomplete map.', response_metadata={'finish_reason': 'length'})])
    request = AgentOperation(skill_id=snapshot.skill_ids[0], operation='knowledge.process-source.phase',
        input='original sources', options={'reading_prose': True}, max_model_calls=2)
    with execution_scope(scope), pytest.raises(MapOutputLimit):
        asyncio.run(execution.execute_operation(request, snapshot=snapshot, output_validator=lambda text: text))
    assert len(calls) == 1
    assert store.list_runs(scope)[0].status == 'failed'


@pytest.mark.parametrize('metadata', [{'finish_reason': 'length'},
    {'incomplete_details': {'reason': 'max_output_tokens'}}])
def test_valid_json_from_an_incomplete_review_is_not_accepted_or_repaired(runtime, monkeypatch, metadata):
    from backend.domains.llm_wiki.reading_batch_recovery import IncompleteReadingBatch
    scope, snapshot = runtime
    calls = install_workflow(monkeypatch, [AIMessage(content='{"changes":[]}', response_metadata=metadata)])
    request = AgentOperation(skill_id=snapshot.skill_ids[0], operation='knowledge.process-source.phase',
        input='all original evidence', options={'reading_review_notes': 10}, max_model_calls=2)
    with execution_scope(scope), pytest.raises(IncompleteReadingBatch):
        asyncio.run(execution.execute_operation(request, snapshot=snapshot))
    assert len(calls) == 1
    assert store.list_runs(scope)[0].status == 'failed'


@pytest.mark.parametrize('size,limit', [(1,4096),(4,4096),(5,8192),(10,8192),(11,16384),(True,16384),(0,16384),(None,16384),('4',16384),(4.0,16384),(-1,16384)])
def test_only_small_note_reviews_have_the_smaller_output_reservation(runtime, monkeypatch, size, limit):
    _, snapshot = runtime
    captured = {}
    async def workflow(*args, **kwargs):
        captured.update(kwargs)
        return SimpleNamespace(compile=lambda: 'compiled'), {}
    monkeypatch.setattr('backend.agent.factory.create_agent_workflow', workflow)
    request = AgentOperation(skill_id=snapshot.skill_ids[0], operation='knowledge.process-source.phase',
        input='complete sources and notes', options={'reading_review_notes': size})
    asyncio.run(execution._operation_application(request, snapshot, {}, None))
    assert captured['operation_max_output_tokens'] == limit


def test_prose_map_output_reservation_is_smaller_and_frozen(runtime, monkeypatch):
    _, snapshot = runtime
    captured = {}
    async def workflow(*args, **kwargs):
        captured.update(kwargs)
        return SimpleNamespace(compile=lambda: 'compiled'), {}
    monkeypatch.setattr('backend.agent.factory.create_agent_workflow', workflow)
    request = AgentOperation(skill_id=snapshot.skill_ids[0], operation='knowledge.process-source.phase',
        input='sources', options={'reading_prose': True})
    asyncio.run(execution._operation_application(request, snapshot, {}, None))
    assert captured['operation_max_output_tokens'] == 8192
    assert captured['prepared_agent_data'] is snapshot.profile


@pytest.mark.parametrize('operation,provider,model,opt_out,enabled', [
    ('knowledge.process-source.phase', 'openai', 'gpt-6.1-sol', False, True),
    ('knowledge.process-source.phase', 'openai', 'gpt-6.1-sol', True, False),
    ('knowledge.process-source.phase', 'openrouter', 'openai/gpt-6.1-sol', False, False),
    ('knowledge.process-source.phase', 'openai', 'gpt-6-luna', False, True),
    ('knowledge.process-source.phase', 'openai', 'gpt-5.6-luna', False, False),
    ('knowledge.process-source.phase', 'openai', 'gpt-6.2-sol', False, False),
    ('podcast.coverage.briefs', 'openai', 'gpt-6.1-sol', False, False),
])
def test_reading_flex_is_scoped_to_supported_direct_phases(runtime, monkeypatch, operation, provider, model, opt_out, enabled):
    _, snapshot = runtime
    snapshot = snapshot.model_copy(update={'profile': {**snapshot.profile, 'provider': provider, 'model': model}})
    captured = {}
    async def workflow(*args, **kwargs):
        captured.update(kwargs)
        return SimpleNamespace(compile=lambda: 'compiled'), {}
    monkeypatch.setattr('backend.agent.factory.create_agent_workflow', workflow)
    request = AgentOperation(skill_id=snapshot.skill_ids[0], operation=operation,
        input='complete sources', options={'reading_performance': False} if opt_out else {})
    asyncio.run(execution._operation_application(request, snapshot, {}, None))
    assert captured['operation_reading_performance'] is enabled


@pytest.mark.parametrize("model_calls", [1, 3])
@pytest.mark.parametrize(("marked_read_timeout", "expected_calls", "single"),
                         [(True, 2, False), (False, 1, False), (True, 1, True)])
def test_reading_retries_one_standard_socket_timeout_within_call_limit(runtime, monkeypatch, model_calls, marked_read_timeout, expected_calls, single):
    from openai import APITimeoutError
    import httpx

    scope, snapshot = runtime
    install_workflow(monkeypatch, [])
    calls = []
    async def respond(_application, inputs, *_args):
        calls.append(inputs["messages"][0].content)
        error = APITimeoutError(httpx.Request("POST", "https://api.openai.com/v1/responses"))
        if marked_read_timeout:
            error.gnosi_reading_socket_timeout = True
        raise error
    monkeypatch.setattr(execution, "_operation_response", respond)
    request = AgentOperation(skill_id=snapshot.skill_ids[0], operation="knowledge.process-source.phase",
                             input="original source", max_model_calls=model_calls,
                             options={"reading_single_attempt": single} if single else {})
    with execution_scope(scope), pytest.raises(APITimeoutError):
        asyncio.run(execution.execute_operation(request, snapshot=snapshot))
    assert len(calls) == expected_calls
    assert len(set(calls)) == 1


def test_existing_note_classification_has_bounded_output_and_no_team_handoff(runtime, monkeypatch):
    _, snapshot = runtime
    captured = {}
    async def workflow(*args, **kwargs):
        captured.update(kwargs)
        return SimpleNamespace(compile=lambda: 'compiled'), {}
    monkeypatch.setattr('backend.agent.factory.create_agent_workflow', workflow)
    request = AgentOperation(skill_id=snapshot.skill_ids[0], operation='knowledge',
        data={'task': 'knowledge.classify', 'data': {'notes': []}})
    asyncio.run(execution._operation_application(request, snapshot, {}, None))
    assert captured['operation_max_output_tokens'] == 4096
    assert captured['operation_team_help'] is False


def test_oversized_complete_synthesis_is_returned_to_the_reader_without_full_source_format_repair(runtime, monkeypatch):
    from backend.domains.llm_wiki.semantic_map_reduction import MapSizeLimit
    scope, snapshot = runtime
    draft = 'The author qualifies the opponent; uncertainty remains. ' * 50
    calls = install_workflow(monkeypatch, [AIMessage(content=draft, response_metadata={'finish_reason': 'stop'})])
    request = AgentOperation(skill_id=snapshot.skill_ids[0], operation='knowledge.process-source.phase',
        input='complete source maps', options={'reading_prose': True}, max_model_calls=1)
    def validate(text):
        raise MapSizeLimit(text)
    with execution_scope(scope), pytest.raises(MapSizeLimit) as caught:
        asyncio.run(execution.execute_operation(request, snapshot=snapshot, output_validator=validate))
    assert caught.value.text == draft and len(calls) == 1
    assert store.list_runs(scope)[0].status == 'failed'


@pytest.mark.parametrize(('operation', 'profile_limit', 'expected'), [
    ('podcast.analyze.action', None, 16384),
    ('podcast.coverage.briefs', None, 16384),
    ('podcast.coverage.narration', None, 32768),
    ('podcast.coverage.segment', None, 16384),
    ('podcast.coverage.plan', None, 16384),
    ('podcast.coverage.digest', None, 16384),
    ('podcast.coverage.concise', None, 16384),
    ('podcast.coverage.write', None, 16384),
    ('podcast.coverage.audit', None, 16384),
    ('podcast.analyze.action', 24000, None),
    ('writing.analyze.action', None, None),
    ('podcast.segment', None, None),
])
def test_podcast_action_has_bounded_default_output_without_changing_other_operations(runtime, monkeypatch, operation, profile_limit, expected):
    _, snapshot = runtime
    captured = {}
    if profile_limit:
        snapshot.profile['max_output_tokens'] = profile_limit
    async def workflow(*args, **kwargs):
        captured.update(kwargs)
        return SimpleNamespace(compile=lambda: 'compiled'), {}
    monkeypatch.setattr('backend.agent.factory.create_agent_workflow', workflow)
    request = AgentOperation(skill_id=snapshot.skill_ids[0], operation=operation)
    asyncio.run(execution._operation_application(request, snapshot, {}, None))
    assert captured['operation_max_output_tokens'] == expected
    assert captured['operation_default_reasoning_effort'] == (
        'off_if_optional' if operation in {'podcast.coverage.briefs', 'podcast.coverage.plan', 'podcast.coverage.write', 'podcast.coverage.digest', 'podcast.coverage.audit'} else None)
    assert captured['prepared_agent_data'] is snapshot.profile
    if operation.startswith('podcast.coverage.'):
        assert captured['operation_team_help'] is False


@pytest.mark.parametrize('operation', ['podcast.coverage.briefs', 'podcast.coverage.narration', 'podcast.coverage.segment', 'podcast.coverage.plan', 'podcast.coverage.digest', 'podcast.coverage.concise', 'podcast.coverage.write', 'podcast.coverage.audit'])
@pytest.mark.parametrize('key', ['max_tokens', 'max_output_tokens'])
def test_podcast_coverage_preserves_explicit_profile_output_limit(runtime, monkeypatch, operation, key):
    _, snapshot = runtime
    snapshot.profile[key] = 24000
    captured = {}
    async def workflow(*args, **kwargs):
        captured.update(kwargs)
        return SimpleNamespace(compile=lambda: 'compiled'), {}
    monkeypatch.setattr('backend.agent.factory.create_agent_workflow', workflow)
    request = AgentOperation(skill_id=snapshot.skill_ids[0], operation=operation)
    asyncio.run(execution._operation_application(request, snapshot, {}, None))
    assert captured['operation_max_output_tokens'] is None
    assert captured['prepared_agent_data'][key] == 24000


def test_recent_child_window_retains_old_podcast_resume_control(runtime):
    from backend.services.agent_execution_models import AgentRun
    scope, snapshot = runtime
    def record(identifier, parent='', owner=scope):
        run = AgentRun(run_id=identifier, parent_run_id=parent, agent_id=snapshot.agent_id,
            skill_id=snapshot.skill_ids[0], operation='podcast', origin='button', status='failed',
            created_at=1, updated_at=1)
        request = {'mode': 'job', 'operation': 'podcast'} if not parent else {'resume_requires_parent': True}
        store.create(run, owner, request, {**snapshot.model_dump(), 'behavior_resources': {'test': True}})
    record('old-day')
    for index in range(60):
        record(f'part-{index}', 'old-day')
    runs = store.list_runs(scope)
    assert len(runs) == 51
    assert runs[0].run_id == 'part-59'
    parent = next(run for run in runs if run.run_id == 'old-day')
    assert parent.resumable and parent.status == 'failed'
    assert sum(run.run_id == 'old-day' for run in runs) == 1


@pytest.mark.parametrize('exists', [False, True])
def test_recent_children_cannot_expose_missing_or_foreign_parent(runtime, exists):
    from backend.services.agent_execution_models import AgentRun
    scope, snapshot = runtime
    def record(identifier, owner, parent=''):
        store.create(AgentRun(run_id=identifier, parent_run_id=parent, agent_id=snapshot.agent_id,
            skill_id=snapshot.skill_ids[0], operation='writing', origin='button', status='failed',
            created_at=1, updated_at=1), owner, {}, snapshot.model_dump())
    if exists:
        record('foreign', scope.model_copy(update={'workspace_id': 'other'}))
    record('child', scope, 'foreign')
    assert [run.run_id for run in store.list_runs(scope, limit=1)] == ['child']


@pytest.mark.parametrize('invalid,accepted', [(1241,1242),(1505,1504)])
def test_podcast_word_boundary_repair_uses_real_executor_and_latest_draft(runtime, monkeypatch, invalid, accepted):
    from backend.services.podcast_automatic import _bounded_write
    from backend.services.podcast_briefing import _Briefing
    scope, snapshot = runtime
    rejected = json.dumps({'narration': 'word ' * invalid})
    calls = install_workflow(monkeypatch, [rejected, json.dumps({'narration': 'word ' * accepted})],
                             podcast_word_contract=True)
    class Context(_Briefing):
        def request(self, task, data, schema):
            return super().request(task, data, schema).model_copy(update={'skill_id': snapshot.skill_ids[0]})
    context = Context(snapshot, 'English', 80000, lambda _: 100, lambda: None)
    with execution_scope(scope):
        result = _bounded_write(context, {'briefs': [], 'feedback': []},
                                {'min_words': 1242, 'max_words': 1504, 'target_words': 1380})
    assert len(result['narration'].split()) == accepted and len(calls) == 2
    messages = calls[1]['messages']
    assert len(messages) == 1
    repair = json.loads(json.loads(messages[0].content)['input'])['data']
    assert repair['previous_draft'] == json.loads(rejected)['narration']
    assert repair['length_repair']['current_words'] == invalid
    assert repair['length_repair']['target_words'] == 1380
    assert repair['length_repair']['word_delta'] == 1380 - invalid
    runs = store.list_runs(scope)
    assert len(runs) == 2 and sorted(row.status for row in runs) == ['completed', 'failed']
    completed = next(row for row in runs if row.status == 'completed')
    assert len(json.loads(completed.result)['narration'].split()) == accepted
    assert all(row.model_calls <= 2 for row in runs)




def test_group_length_repair_reaches_real_executor_with_current_counts(runtime, monkeypatch):
    from backend.services.podcast_automatic import _bounded_write
    from backend.services.podcast_briefing import _Briefing
    scope, snapshot = runtime
    def output(first, second):
        return json.dumps({"paragraphs": {"group:0": {"text": "word " * first, "non_editorial": False},
                                          "group:1": {"text": "word " * second, "non_editorial": False}}})
    rejected = output(1000, 505)
    from backend.tests.test_podcast_briefing import tokenized
    accepted = tokenized(json.loads(output(900, 480)), [{"key": "group:0"}, {"key": "group:1"}], text=True)
    calls = install_workflow(monkeypatch, [rejected, json.dumps(accepted)], podcast_word_contract=True)
    class Context(_Briefing):
        def request(self, task, data, schema):
            return super().request(task, data, schema).model_copy(update={"skill_id": snapshot.skill_ids[0]})
    context = Context(snapshot, "English", 80000, lambda _: 100, lambda: None)
    context.editorial_policy = context.editorial_policy.model_copy(update={'review_mode': 'full'})
    groups = [{"key": "group:0", "topic": "Housing", "target_words": 690},
              {"key": "group:1", "topic": "Community", "target_words": 690}]
    with execution_scope(scope):
        result = _bounded_write(context, {"briefs": [], "composition_groups": groups},
                                {"min_words": 1242, "max_words": 1504, "target_words": 1380})
    assert len(result["narration"].split()) == 1380 and len(calls) == 2
    assert len(calls[1]["messages"]) == 1
    repair = json.loads(json.loads(calls[1]["messages"][0].content)["input"])["data"]
    assert repair["previous_composition"] == json.loads(rejected)
    assert repair["composition_groups"] == groups
    guidance = repair["length_repair"]["paragraph_word_guidance"]
    assert guidance["group:0"]["current"] == 1000 and guidance["group:1"]["current"] == 505
    assert sum(value["suggested"] for value in guidance.values()) == 1380
    runs = store.list_runs(scope)
    assert len(runs) == 2 and sorted(row.status for row in runs) == ["completed", "failed"]
    assert all(row.model_calls <= 2 for row in runs)



@pytest.mark.parametrize('operation,failure,max_calls,expected_calls,completed', [
    ('podcast.coverage.briefs', 'once', 2, 2, True),
    ('podcast.coverage.audit', 'always', 2, 2, False),
    ('podcast.coverage.write', 'once', 1, 1, False),
    ('podcast.coverage.briefs', 'quota', 2, 1, False),
    ('podcast.coverage.audit', 'filter', 2, 1, False),
    ('podcast.coverage.briefs', 'server_once', 2, 2, True),
    ('podcast.coverage.briefs', 'server_permanent', 2, 1, False),
    ('podcast.coverage.audit', 'connection_once', 2, 2, True),
    ('podcast.coverage.audit', 'connection_always', 2, 2, False),
    ('podcast.coverage.audit', 'connection_once', 1, 1, False),
    ('writing', 'connection_once', 2, 1, False),
    ('writing', 'once', 2, 1, False),
])
def test_podcast_capacity_retry_keeps_identical_request_provider_and_call_limit(
    runtime, monkeypatch, operation, failure, max_calls, expected_calls, completed,
):
    import httpx
    from openai import InternalServerError, RateLimitError, ContentFilterFinishReasonError
    from backend.agent import factory, model_router
    from backend.services import podcast_provider_retry, agent_execution_trace
    scope, snapshot = runtime
    monkeypatch.setattr(model_router, 'budget_status', lambda: {'over_cap': False})
    error = (ContentFilterFinishReasonError() if failure == 'filter' else RateLimitError(
        'Temporarily rate-limited upstream.',
        response=httpx.Response(429, headers={'Retry-After': '7'}, request=httpx.Request('POST', 'https://provider.invalid')),
        body={'error': {'code': 'insufficient_quota' if failure == 'quota' else 429}}))
    if failure.startswith('server_'):
        status = 503 if failure == 'server_once' else 501
        error = InternalServerError('Provider server response.', response=httpx.Response(status,
            headers={'Retry-After': '7'}, request=httpx.Request('POST', 'https://provider.invalid')),
            body={'error': {'code': status}})
    if failure.startswith('connection_'):
        from backend.tests.test_llm_wiki_recovery import sdk_connection_error
        error = sdk_connection_error()
    waits, calls, setups = [], [], []
    async def sleep(seconds):
        waits.append(seconds)
    monkeypatch.setattr(podcast_provider_retry, 'sleep', sleep)
    class Application:
        async def astream(self, inputs, **kwargs):
            execution.before_model_call()
            calls.append(tuple(message.content for message in inputs['messages']))
            if len(calls) == 1 or failure in {'always', 'connection_always'}:
                raise error
            yield {'operation': {'messages': [AIMessage(content='{"answer":"complete"}')]}}
        def compile(self):
            return self
    async def create(*args, **kwargs):
        setups.append(kwargs)
        return Application(), {'model': 'same-model', 'provider': 'same-provider'}
    monkeypatch.setattr(factory, 'create_agent_workflow', create)
    request = AgentOperation(skill_id=snapshot.skill_ids[0], operation=operation, input='All original evidence',
        output_schema={'type': 'object', 'required': ['answer']}, max_model_calls=max_calls, timeout_seconds=300)
    with execution_scope(scope):
        work = execution.execute_operation(request, snapshot=snapshot)
        if completed:
            result = asyncio.run(work)
            assert result.status == 'completed' and json.loads(result.result) == {'answer': 'complete'}
        else:
            with pytest.raises(type(error)):
                asyncio.run(work)
    row = store.list_runs(scope)[0]
    assert row.model_calls == expected_calls == len(calls)
    assert row.status == ('completed' if completed else 'failed')
    assert len(set(calls)) == 1 and len(setups) == 1
    assert setups[0]['prepared_agent_data'] is snapshot.profile and setups[0]['timeout'] == 300
    events = agent_execution_trace.events(scope, row.run_id)['events']
    retries = [event for event in events if event['kind'] == 'operation.provider_retry']
    assert len(retries) == len(waits) == (1 if expected_calls == 2 else 0)
    if retries:
        assert retries[0]['value']['calls_left'] == 1
        assert waits == ([5] if failure.startswith('connection_') else [7])


@pytest.mark.parametrize('mode,completed,upstream_calls', [
    ('configured_sdk_quote_repair', True, 3),
    ('actual_operation_primary_retry', True, 2),
    ('actual_operation_repair_exhausted', False, 2),
    ('actual_operation_raw_server_retry', True, 2),
    ('actual_operation_connection_retry', True, 2),
    ('actual_operation_connection_exhausted', False, 2),
    ('actual_operation_no_retry', False, 1),
    ('actual_operation_usage', False, 1),
    ('actual_operation_nested_usage', False, 1),
])
def test_provider_response_recovery_respects_actual_operation_and_sdk_limits(
    runtime, monkeypatch, mode, completed, upstream_calls,
):
    import httpx2
    import langchain_openai
    from langchain_openai import ChatOpenAI
    from openai import APIConnectionError, InternalServerError, _base_client
    from backend.agent import factory, model_router
    from backend.domains.agent.llm import _openai_family_llm
    from backend.domains.agent.operation_graph import operation_workflow
    from backend.services import openrouter_response_validation, podcast_briefing, podcast_provider_retry
    from backend.services.podcast_brief_repair import brief_quote_repair
    scope, snapshot = runtime
    monkeypatch.setattr(model_router, 'budget_status', lambda: {'over_cap': False})
    monkeypatch.setattr(_base_client.BaseClient, '_calculate_retry_timeout', lambda *args, **kwargs: 0)
    monkeypatch.setattr('backend.services.model_reasoning.reasoning_client_kwargs', lambda *args: {})
    waits = []
    async def sleep(seconds):
        waits.append(seconds)
    monkeypatch.setattr(podcast_provider_retry, 'sleep', sleep)
    parts = [{'part_id': 'a:0', 'source_id': 'a', 'title': 'A source', 'text': 'Original evidence and qualification.'}]
    original = {'briefs': {'a:0': {'topic': 'A theme', 'summary': 'A summary', 'quote': 'Invented quotation'}}}
    patch = {'quote_ids': {'a:0': 'a:0:q1'}}
    sent = []
    primary_retry = mode == 'actual_operation_primary_retry'
    connection_retry = mode.startswith('actual_operation_connection_')
    first_server = mode in {'actual_operation_raw_server_retry', 'actual_operation_no_retry', 'actual_operation_usage', 'actual_operation_nested_usage'}
    def respond(request):
        sent.append(request)
        if connection_retry and (len(sent) == 1 or mode.endswith('_exhausted')):
            raise httpx2.ReadError('Connection interrupted.', request=request)
        if first_server and len(sent) == 1:
            error = {'code': 503, 'message': 'temporarily unavailable'}
            payload = {'id': 'gen-unusable', 'choices': None, 'error': error}
            headers = {'x-should-retry': 'false'} if mode == 'actual_operation_no_retry' else {}
            usage = {'prompt_tokens': 10, 'completion_tokens': 2}
            if mode == 'actual_operation_usage':
                payload['usage'] = usage
            elif mode == 'actual_operation_nested_usage':
                error['metadata'] = {'usage': usage}
            return httpx2.Response(503, json=payload, headers=headers)
        if not first_server and not connection_retry and len(sent) == (1 if primary_retry else 2):
            return httpx2.Response(200, json={'id': 'gen-unusable', 'choices': None})
        result = original if len(sent) == 1 else patch
        if primary_retry or first_server or connection_retry:
            result = {'briefs': {'a:0': {**original['briefs']['a:0'], 'quote': 'Original evidence'}}}
        return httpx2.Response(200, json={'id': 'gen-valid', 'model': 'fixture', 'object': 'chat.completion',
            'created': 1, 'choices': [{'index': 0, 'finish_reason': 'stop', 'message': {
                'role': 'assistant', 'content': json.dumps(result)}}]})
    route = {'provider': {'order': ['xiaomi'], 'allow_fallbacks': False}}
    with httpx2.Client(transport=httpx2.MockTransport(respond)) as client:
        async_client = httpx2.AsyncClient(transport=httpx2.MockTransport(respond))
        def construct(**kwargs):
            kwargs.setdefault('extra_body', route)
            return ChatOpenAI(http_client=client, http_async_client=async_client, **kwargs)
        monkeypatch.setattr(langchain_openai, 'ChatOpenAI', construct)
        if mode.startswith('actual_operation'):
            # Exercise the real timeout300 constructor, including max_retries0.
            model = _openai_family_llm('openrouter', 'fixture', 'fixture', 'https://openrouter.invalid/api/v1', 300)
            assert model.root_client.max_retries == model.root_async_client.max_retries == 0
        else:
            model = construct(model='fixture', api_key='fixture', base_url='https://openrouter.invalid/api/v1', max_retries=2)
        openrouter_response_validation.install(model)
        async def create(*args, **kwargs):
            assert kwargs['timeout'] == 300
            return operation_workflow(model, 'Return only the supplied structured contract.', 32000,
                provider='openrouter', output_schema=kwargs['output_schema']), {'provider': 'openrouter', 'model': 'fixture'}
        monkeypatch.setattr(factory, 'create_agent_workflow', create)
        schema = podcast_briefing._brief_schema(parts)
        request = AgentOperation(skill_id=snapshot.skill_ids[0], operation='podcast.coverage.briefs',
            input=json.dumps({'sources': parts}), output_schema=schema, max_model_calls=2, timeout_seconds=300)
        def validate(text):
            podcast_briefing._validate_briefs(json.loads(text), parts)
            return text
        with execution_scope(scope):
            work = execution.execute_operation(request, snapshot=snapshot,
                output_validator=validate, output_repair=brief_quote_repair(parts, schema))
            if completed:
                result = asyncio.run(work)
                assert result.status == 'completed' and result.model_calls == 2
                restored = json.loads(result.result)
                expected_quote = parts[0]['text'] if mode == 'configured_sdk_quote_repair' else 'Original evidence'
                assert restored['briefs']['a:0'] == {**original['briefs']['a:0'], 'quote': expected_quote}
            else:
                with pytest.raises(APIConnectionError if connection_retry else InternalServerError):
                    asyncio.run(work)
                row = store.list_runs(scope)[0]
                assert row.status == 'failed' and row.model_calls == min(2, upstream_calls) and not row.result
    asyncio.run(model.root_async_client.close())
    assert len(sent) == upstream_calls
    if upstream_calls > 1:
        assert sent[0 if primary_retry or first_server or connection_retry else 1].content == sent[-1].content
    assert waits == ([5.0] if primary_retry or connection_retry or mode == 'actual_operation_raw_server_retry' else [])
    assert request.max_model_calls == 2 and request.timeout_seconds == 300


def test_specialized_engines_consume_the_authorized_download(tmp_path, monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace
    from backend.platform.files.snapshots import VaultFileSnapshot
    from backend.services import agent_execution_scope, agent_specialized_tools, handwriting, transcription

    vault = tmp_path / "vault"
    vault.mkdir()
    original = vault / "attachment"
    original.touch()
    available = tmp_path / "download"
    available.write_bytes(b"coordinated bytes")
    reads = []

    def snapshot(path, *, root):
        assert root == vault and path == original
        reads.append(path)
        return VaultFileSnapshot(available, original.stat())

    monkeypatch.setattr(agent_execution_scope, "current_scope", lambda: SimpleNamespace(vault_path=str(vault)))
    monkeypatch.setattr(agent_specialized_tools, "vault_file_snapshot", snapshot)
    monkeypatch.setattr(handwriting, "recognize", lambda data, **_: {"text": data.decode()})
    monkeypatch.setattr(transcription, "transcribe", lambda path, **_: {"text": Path(path).read_text()})
    assert agent_specialized_tools.recognize_asset(original.name)["text"] == "coordinated bytes"
    assert agent_specialized_tools.transcribe_asset(original.name)["text"] == "coordinated bytes"
    assert reads == [original, original]


@pytest.mark.parametrize("actual,allowed", [
    ({"provider": "openai", "model": "gpt-6.2-sol", "fallbacks": []}, True),
    ({"provider": "other", "model": "gpt-6.2-sol", "fallbacks": []}, False),
    ({"provider": "openai", "model": "other", "fallbacks": []}, False),
    ({"provider": "openai", "model": "gpt-6.2-sol", "fallbacks": [{"model": "other"}]}, False),
])
def test_book_phase_checks_the_actual_model_before_any_paid_call(runtime, monkeypatch, actual, allowed):
    _, snapshot = runtime
    snapshot = snapshot.model_copy(update={"profile": {**snapshot.profile, "provider": "openai", "model": "gpt-6.2-sol"}})
    async def workflow(*args, **kwargs):
        return SimpleNamespace(compile=lambda: "compiled"), actual
    monkeypatch.setattr("backend.agent.factory.create_agent_workflow", workflow)
    request = AgentOperation(skill_id=snapshot.skill_ids[0], operation="knowledge.process-source.phase",
                             input="source", options={"reading_pinned": True})
    if allowed:
        assert asyncio.run(execution._operation_application(request, snapshot, {}, None))[0] == "compiled"
    else:
        with pytest.raises(RuntimeError, match="reading_profile_route_changed"):
            asyncio.run(execution._operation_application(request, snapshot, {}, None))


def test_semantic_finding_survives_the_governed_format_repair_boundary(runtime, monkeypatch):
    from backend.domains.llm_wiki.reading_batch_recovery import PendingPassagesRemaining
    from backend.services.llm_wiki_reading_runtime import ReadingRuntime
    from backend.tests.test_semantic_review_parallel import prepared

    scope, snapshot = runtime
    finding = "The supplied manuscript does not establish the named author."
    initial = {"assessment": "Authorship needs qualification.", "changes": {"note_1": None, "note_2": None},
               "warnings": [], "unresolved_issues": [finding], "evidence_requests": []}
    erased = {**initial, "assessment": "Looks fine.", "unresolved_issues": []}
    calls = install_workflow(monkeypatch, [json.dumps(initial), json.dumps(erased)])
    engine, global_map, notes_map, _, checkpoints = prepared(count=2)
    with execution_scope(scope):
        frozen = execution.create_job_run(snapshot, "review-finding-parent", "knowledge.process-source")
        reader = ReadingRuntime(snapshot.agent_id, "test", "fake", "", 1_000_000, frozen,
                                skill_id=snapshot.skill_ids[0])
        engine.deps.generate_structured = reader.generate_structured
        with execution.operation_session(frozen), pytest.raises(PendingPassagesRemaining):
            engine.review(global_map, notes_map)
    state = checkpoints["new", "semantic-state"]
    assert len(calls) == 1 and not state["reviewed_groups"]
    assert finding in json.dumps(state["pending_review_groups"])


def test_aggregate_avoids_rescanning_history_for_each_child(runtime, monkeypatch):
    from contextlib import contextmanager
    from backend.services.agent_execution_models import AgentRun

    scope, snapshot = runtime

    def add(identifier, parent="", mode="phase", owner=scope):
        run = AgentRun(run_id=identifier, parent_run_id=parent, agent_id=snapshot.agent_id,
                       skill_id=snapshot.skill_ids[0], operation="reading", origin="worker",
                       status="completed", created_at=1, updated_at=1, input_tokens=2,
                       output_tokens=3, model_calls=1, usage_available=True)
        store.create(run, owner, {"mode": mode}, snapshot.model_dump())

    add("root", mode="job")
    add("nested", "root", "job")
    add("foreign", "root", owner=scope.model_copy(update={"workspace_id": "elsewhere"}))
    for i in range(60):
        add(f"child-{i}", "nested")
        add(f"other-{i}")

    original = store.connect
    ticks = 0

    def progress():
        nonlocal ticks
        ticks += 1
        return 0

    @contextmanager
    def measured():
        with original() as db:
            db.set_progress_handler(progress, 1000)
            yield db

    monkeypatch.setattr(store, "connect", measured)
    store.aggregate(scope, "root")
    parent = store.read(scope, "root")
    assert (parent.model_calls, parent.input_tokens, parent.output_tokens) == (60, 120, 180)
    assert parent.usage_available
    # A full table scan per child exceeds this SQLite instruction budget.
    assert ticks < 20
