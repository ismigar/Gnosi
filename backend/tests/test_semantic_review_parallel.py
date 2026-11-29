"""Concurrent review preserves serial evidence, ordering, scope and paid progress."""
from contextvars import ContextVar
from copy import deepcopy
from threading import Barrier, Event, Lock, get_ident
import uuid
import json

import pytest

from backend.domains.llm_wiki import semantic_review_execution as execution
from backend.domains.llm_wiki.semantic_reading import SemanticReader
from backend.tests.test_semantic_reading import response, setup
from backend.tests.test_agent_execution import runtime as runtime


def test_unique_review_groups_keep_historical_keys_and_colliding_groups_keep_only_proven_owners():
    from backend.domains.llm_wiki.contextual_reading import fingerprint
    from backend.domains.llm_wiki.semantic_review_evidence import ReviewCheckpointKeys

    entries = [{"note": title} for title in ("Shared", "Edition one", "Shared", "Edition two")]
    originals = [[{"id": str(i), "text": entry["note"], "origin_label": "Book"},
                  {"id": f"heading-{i}", "text": "Common heading", "origin_label": "Book"}] for i, entry in enumerate(entries)]
    keys = ReviewCheckpointKeys(entries, originals)
    legacy = fingerprint(entries[:1])
    assert keys.key(0, 1) != keys.key(2, 1)
    assert keys.key(1, 1) == fingerprint(entries[1:2])
    for start in (0, 2):
        assert keys.key(start, 2) == fingerprint(entries[start:start + 2])
    answer = {"assessment": "Previously checked"}
    sources = [{"id": "2"}]
    state = {"reviewed_groups": {legacy: answer}, "reviewed_ranges": {"2": 1}, "review_sources": {legacy: sources}}
    keys.recover_unique_ranges(state)
    assert state["reviewed_groups"] == {keys.key(2, 1): answer}
    assert state["review_sources"] == {keys.key(2, 1): sources}
    mixed = {"reviewed_groups": {legacy: answer}, "reviewed_ranges": {"0": 1, "2": 1}, "review_sources": {legacy: sources}}
    keys.recover_unique_ranges(mixed)
    assert not mixed["reviewed_groups"] and mixed["invalidated_review_groups"][legacy]["answer"] == answer


@pytest.mark.parametrize("owners", [{"2": 2}, {"0": 2, "2": 2}])
def test_identical_group_checkpoint_migrates_only_to_its_recorded_owner(owners):
    from backend.domains.llm_wiki.contextual_reading import fingerprint
    from backend.domains.llm_wiki.semantic_review_evidence import ReviewCheckpointKeys

    entries = [{"note": "Identical draft"} for _ in range(4)]
    sources = [[{"id": "shared", "text": "One original", "origin_label": "Book"}] for _ in entries]
    keys = ReviewCheckpointKeys(entries, sources)
    assert keys.key(0, 2) != keys.key(2, 2)
    old = fingerprint(entries[:2])
    answer = {"assessment": "Previously checked positions"}
    state = {"reviewed_groups": {old: answer}, "reviewed_ranges": owners}
    keys.recover_unique_ranges(state)
    if len(owners) == 1:
        assert state["reviewed_groups"] == {keys.key(2, 2): answer}
    else:
        assert not state["reviewed_groups"]
        assert state["invalidated_review_groups"][old]["answer"] == answer


def prepared(generate=response, *, count=8, size=2):
    reader, calls, checkpoints = setup(count=count, generate=generate)
    engine = SemanticReader(reader)
    global_map = engine.overview()
    engine.extract(global_map)
    notes_map = engine.note_map()
    engine.state['review_size_limit'] = size
    engine.save()
    return engine, global_map, notes_map, calls, checkpoints


def test_four_reviews_overlap_with_identical_serial_context_and_order(monkeypatch):
    inherited = ContextVar('review_test_scope', default='missing')
    inherited.set('authenticated-vault-and-parent')
    barrier, lock = Barrier(4), Lock()
    active, maximum = 0, 0
    def generate(request):
        nonlocal active, maximum
        if request['phase'] == 'verify':
            assert inherited.get() == 'authenticated-vault-and-parent'
            with lock:
                active += 1
                maximum = max(maximum, active)
            barrier.wait(timeout=5)
            with lock:
                active -= 1
        return response(request)
    parallel, global_map, notes_map, calls, checkpoints = prepared(generate)
    owner = get_ident()
    save = parallel.deps.save_checkpoint
    def checkpoint(job, key, value):
        if key == 'semantic-state':
            assert get_ident() == owner
        save(job, key, value)
    parallel.deps.save_checkpoint = checkpoint
    parallel.deps.update_job.side_effect = lambda *args, **kwargs: pytest.fail('worker progress') if get_ident() != owner else None
    result = parallel.review(global_map, notes_map)
    assert maximum == 4
    parallel_calls = [c for c in calls if c['phase'] == 'verify']
    monkeypatch.setattr(execution, 'REVIEW_WORKERS', 1)
    serial, gm, nm, baseline_calls, _ = prepared()
    assert serial.review(gm, nm) == result
    key = lambda c: c['notes'][0]['note']['title']
    assert sorted(parallel_calls, key=key) == sorted([c for c in baseline_calls if c['phase'] == 'verify'], key=key)
    assert len(checkpoints['new', 'semantic-state']['reviewed_groups']) == 4


@pytest.mark.parametrize('error', ['agent_run_cancelled', 'provider_failed'])
def test_failed_wave_drains_and_retains_other_success_then_resumes_only_missing(error, monkeypatch):
    monkeypatch.setattr(execution, 'REVIEW_WORKERS', 2)
    both = Barrier(2)
    def generate(request):
        if request['phase'] == 'verify':
            both.wait(timeout=5)
            if 'Argument 0:' in request['notes'][0]['note']['title']:
                raise RuntimeError(error)
        return response(request)
    engine, gm, nm, _, checkpoints = prepared(generate)
    with pytest.raises(RuntimeError, match=error):
        engine.review(gm, nm)
    state = checkpoints['new', 'semantic-state']
    assert state['reviewed_ranges'] == {'2': 2}
    assert len(state['reviewed_groups']) == 1
    resumed, calls, _ = setup(checkpoints=checkpoints, resume='new')
    result, _ = resumed.run()
    assert len(result['notes']) == 8
    titles = [n['note']['title'] for c in calls if c['phase'] == 'verify' for n in c['notes']]
    assert len(titles) == 6
    assert not any('Argument 2:' in t or 'Argument 3:' in t for t in titles)


def test_truncation_splits_only_failed_range_with_later_success_retained():
    from backend.tests.test_reading_batch_recovery import exhausted
    reviews = []
    def generate(request):
        if request['phase'] == 'verify':
            titles = [n['note']['title'] for n in request['notes']]
            reviews.append(titles)
            if len(titles) == 4 and 'Argument 0:' in titles[0]:
                raise exhausted()
        return response(request)
    engine, gm, nm, _, checkpoints = prepared(generate, size=4)
    original = deepcopy(engine.state['plans'])
    result = engine.review(gm, nm)
    assert len(result) == 8 and engine.state['plans'] == original
    assert sorted(map(len, reviews)) == [2, 2, 4, 4]
    assert checkpoints['new', 'semantic-state']['reviewed_ranges'] == {'0': 2, '2': 2, '4': 4}


@pytest.mark.parametrize('reason', ['reading_budget_pending_cost', 'reading_budget_exhausted', 'input_capacity'])
def test_pretransmission_rejection_splits_complete_review_without_dropping_notes(reason):
    from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge
    from backend.services.reading_budget import ReadingBudgetError
    accepted = []
    def generate(request):
        if request['phase'] == 'verify':
            if len(request['notes']) > 2:
                if reason == 'input_capacity':
                    raise ReadingInputTooLarge("The reviewer's context cannot fit this group.")
                raise ReadingBudgetError(reason)
            accepted.extend(n['note']['title'] for n in request['notes'])
        return response(request)
    engine, gm, nm, _, checkpoints = prepared(generate, size=4)
    original = deepcopy(engine.state['plans'])
    result = engine.review(gm, nm)
    assert len(result) == 8 and engine.state['plans'] == original
    assert len(accepted) == len(set(accepted)) == 8
    assert checkpoints['new', 'semantic-state']['reviewed_ranges'] == {'0':2,'2':2,'4':2,'6':2}


def test_budget_rejection_stops_at_one_note_with_all_drafts_preserved():
    from backend.services.reading_budget import ReadingBudgetError
    attempts = []
    def generate(request):
        if request['phase'] == 'verify':
            attempts.append(len(request['notes']))
            raise ReadingBudgetError('reading_budget_pending_cost')
        return response(request)
    engine, gm, nm, _, _ = prepared(generate, size=4)
    original = deepcopy(engine.state['plans'])
    with pytest.raises(ReadingBudgetError):
        engine.review(gm, nm)
    assert engine.state['review_size_limit'] == 1
    assert engine.state['plans'] == original and not engine.state['reviewed_groups']
    assert set(attempts) == {4,2,1} and len(attempts) <= 10


@pytest.mark.parametrize('cancelled', [False, True])
def test_governed_review_children_keep_parent_scope_and_cancellation(runtime, monkeypatch, cancelled):
    from dataclasses import replace
    from langchain_core.messages import AIMessage
    from backend.services import agent_execution as governed, agent_execution_store as store, reading_budget as budget
    from backend.services.agent_execution_scope import current_scope, execution_scope
    from backend.services.context_vars import active_vault_path
    from backend.services.llm_wiki_reading_runtime import ReadingRuntime
    from backend.services.agent_skill_catalog import resolve_agent_runtime
    from backend.domains.llm_wiki.reading_skill import SKILL_ID
    scope, snapshot = runtime
    snapshot.skill_ids.append(SKILL_ID)
    resolved = resolve_agent_runtime({})
    monkeypatch.setattr('backend.services.agent_skill_catalog.resolve_agent_runtime', lambda *a, **kw:
                        replace(resolved, active_skill_ids=tuple(snapshot.skill_ids)))
    monkeypatch.setattr('backend.agent.model_router.budget_status', lambda: {'over_cap': False})
    barrier, calls = Barrier(2), []
    class Application:
        def compile(self):
            return self
        async def astream(self, inputs, **kwargs):
            governed.before_model_call()
            assert current_scope() == scope
            assert str(active_vault_path.get()) == scope.vault_path
            assert budget.active()
            calls.append(governed._run.get())
            barrier.wait(timeout=5)
            yield {'operation': {'messages': [AIMessage(content=json.dumps({
                'assessment': 'Checked full evidence and both maps.',
                'changes': {'note_1': None, 'note_2': None}, 'warnings': [], 'unresolved_issues': [], 'evidence_requests': []}))]}}
    async def factory(*args, **kwargs):
        assert not kwargs['operation_team_help']
        return Application(), {'provider': 'test', 'model': 'fake'}
    monkeypatch.setattr('backend.agent.factory.create_agent_workflow', factory)
    engine, gm, nm, _, _ = prepared(count=4)
    with execution_scope(scope):
        frozen = governed.create_job_run(snapshot, 'review-parent', 'knowledge.process-source')
        reader = ReadingRuntime(snapshot.agent_id, 'test', 'fake', '', 1_000_000, frozen)
        engine.deps.generate_structured = reader.generate_structured
        if cancelled:
            store.cancel(scope, 'review-parent')
        with governed.operation_session(frozen), budget.session('inherited-budget'):
            if cancelled:
                with pytest.raises(RuntimeError, match='agent_run_cancelled'):
                    engine.review(gm, nm)
            else:
                assert len(engine.review(gm, nm)) == 4
    assert len(calls) == (0 if cancelled else 2)
    assert all(store.read(scope, run).parent_run_id == 'review-parent' for run in calls)


@pytest.mark.parametrize('settled', [True, False])
def test_concurrent_budget_reservations_share_cap_and_preserve_pending_cost(tmp_path, monkeypatch, settled):
    from backend.services import ai_usage_ledger as ledger, reading_budget as budget
    monkeypatch.setenv('GNOSI_DATA_DIR', str(tmp_path))
    # This test never constructs a provider client or uses a real vault.
    identifier = budget.configure(.03)
    rejected, lock = Event(), Lock()
    reservations, provider_calls = [], []
    def generate(request):
        if request['phase'] != 'verify':
            return response(request)
        call_id = uuid.uuid4().hex
        try:
            budget.reserve(call_id, 'original evidence', {'max_tokens': 16384}, {'cost_in': 1, 'cost_out': 1}, 'openrouter')
        except budget.ReadingBudgetError:
            rejected.set()
            raise
        with lock:
            reservations.append(call_id)
            provider_calls.append(request)
            first = len(provider_calls) == 1
        if first:
            assert rejected.wait(5)
        if settled:
            with ledger.connect() as db:
                budget.settle(db, call_id, '.001')
        return response(request)
    engine, gm, nm, _, checkpoints = prepared(generate, count=4)
    with budget.session(identifier):
        if settled:
            assert len(engine.review(gm, nm)) == 4
        else:
            with pytest.raises(budget.ReadingBudgetError, match='reading_budget_pending_cost'):
                engine.review(gm, nm)
    total = budget.status(identifier)
    assert total['spent_usd'] + total['reserved_usd'] <= .03
    assert len(provider_calls) == (2 if settled else 1)
    assert len(checkpoints['new', 'semantic-state']['reviewed_groups']) == len(provider_calls)
    assert total['reserved_usd'] == 0 if settled else total['reserved_usd'] > 0


def test_joint_review_refills_a_free_slot_while_the_first_batch_is_still_active():
    slow_started, release_slow = Event(), Event()
    def generate(request):
        if request['phase'] == 'verify':
            title = request['notes'][0]['note']['title']
            if title.startswith('Argument 0:'):
                slow_started.set()
                assert release_slow.wait(5), 'A free review slot was left idle'
            elif title.startswith('Argument 2:'):
                assert slow_started.wait(5)
            elif title.startswith('Argument 8:'):
                release_slow.set()
        return response(request)
    engine, gm, nm, _, _ = prepared(generate, count=12)
    result = engine.review(gm, nm)
    assert [c["id"] for c, _ in result] == [c["id"] for c in engine.reader.chunks]


def test_extraction_workers_keep_frozen_context_and_merge_out_of_order_batches_by_source():
    simultaneous, entered, release = Barrier(3), Event(), Event()
    def generate(request):
        if request['phase'] == 'interpret':
            text = request['primary_passages'][0]['text']
            if not text.startswith('Argument 12:'):
                simultaneous.wait(timeout=5)
            if text.startswith('Argument 0:'):
                entered.set()
                assert release.wait(5)
            elif text.startswith(('Argument 4:', 'Argument 8:')):
                assert entered.wait(5)
                assert not request['related_notes']
                release.set()
            else:
                assert request['related_notes'] and request['related_observations']
        return response(request)
    reader, _, checkpoints = setup(count=16, generate=generate)
    owner = get_ident()
    save = reader.dependencies.save_checkpoint
    def checkpoint(job, key, value):
        if key == 'semantic-state':
            assert get_ident() == owner
        save(job, key, value)
    reader.dependencies.save_checkpoint = checkpoint
    result, _ = reader.run()
    assert len(result['coverage']) == 16
    assert list(checkpoints['new', 'semantic-state']['plans']) == [c['id'] for c in reader.chunks]


def test_sibling_stop_blocks_an_already_running_worker_before_its_next_provider_attempt():
    from backend.domains.llm_wiki.reading_concurrency import check_reading_stop, is_sibling_stop, reading_queue
    started, released = Event(), Event()
    calls = []
    def work(item, report):
        if item == 0:
            started.set()
            assert released.wait(5)
            check_reading_stop()
        elif item == 1:
            assert started.wait(5)
            raise RuntimeError('provider_fatal')
        calls.append(item)
    failures = []
    for outcome in reading_queue(range(3), work, workers=2, pause_on_error=lambda _: True, stop_on_error=lambda _item, _error: True):
        failures.append(outcome.error)
        if str(outcome.error) == 'provider_fatal':
            released.set()
    assert not calls
    assert str(failures[0]) == 'provider_fatal'
    assert is_sibling_stop(failures[1])
