"""Distant originals are retrieved once, grounded, checkpointed and budgeted."""
from copy import deepcopy
import json

import pytest

from backend.domains.llm_wiki import semantic_review_execution as execution
from backend.domains.llm_wiki import semantic_review_evidence as lookup
from backend.domains.llm_wiki.reading_batch_recovery import PendingPassagesRemaining
from backend.domains.llm_wiki.chunking import encoded
from backend.domains.llm_wiki.semantic_quote_selection import quote_selection
from backend.tests.test_semantic_reading import contradictory_drafts, response, setup
from backend.tests.test_semantic_review_parallel import prepared
from backend.tests.test_agent_execution import runtime as runtime, install_workflow


def request_evidence(query='Argument 7', pages=None):
    return {'note': 1, 'document': 'Argument', 'query': query, 'pages': pages or [],
            'reason': 'Resolve the first note against the later refutation.'}


def retrieval_case(monkeypatch):
    monkeypatch.setattr(execution, 'relevant', lambda *args, **kwargs: [])
    engine, gm, nm, calls, checkpoints = prepared(count=8, size=2)
    for i, chunk in enumerate(engine.reader.chunks):
        chunk['segments'][0]['locator']['page'] = i + 1
    return engine, gm, nm, calls, checkpoints


def reviewing(request):
    answer = response(request)
    if 'Argument 0:' in request['notes'][0]['note']['title']:
        if not request.get('provisional_review'):
            answer.update(evidence_requests=[request_evidence('', [8])])
        else:
            ending = next(s for s in request['retrieved_originals'] if s['location'].get('page') == 8)
            replacement = deepcopy(request['notes'][0]['note'])
            replacement.update(body_md='The later argument refutes the opponent, preserving the qualification.',
                               quotes=[request['notes'][0]['primary']['text'], ending['text']])
            answer.update(changes=[{'note': 1, 'replacement': replacement}], evidence_requests=[])
            if request.get('prior_findings'):
                answer['resolution_proofs'] = {
                    key: {'note': 1, 'evidence_quote': ending['text'], 'reason':
                          f"The later original supplies the opponent's knowledge claim: {ending['text']}. "
                          f"This is the requested evidence for {binding['finding']}"}
                    for key, binding in request['prior_findings'].items()}
    return answer


def test_distant_refutation_uses_complete_original_and_survives_restart(monkeypatch):
    engine, gm, nm, calls, checkpoints = retrieval_case(monkeypatch)
    def generate(prompt, validate, timeout):
        request = json.loads(prompt)
        calls.append(request)
        answer = reviewing(request)
        validate(answer)
        return encoded(answer), 'offline'
    engine.deps.generate_structured = generate
    original = deepcopy(engine.state['plans'])
    result = engine.review(gm, nm)
    first = result[0][1]['notes'][0]
    distant = engine.reader.chunks[7]['segments'][0]
    assert first['citations'][1] == {'segment_id': distant['id'], 'quote': distant['text']}
    assert distant['text'] in [s['text'] for s in result[0][1]['evidence_segments']]
    assert engine.state['plans'] == original
    assert len([c for c in calls if c['phase'] == 'verify']) == 5
    engine.deps.generate_structured = lambda *args: pytest.fail('Repeat paid review')
    assert engine.review(gm, nm) == result
    assert checkpoints['new', 'semantic-state']['review_sources']


@pytest.mark.parametrize('reason', ['reading_budget_pending_cost', 'reading_budget_exhausted'])
@pytest.mark.parametrize('named', [False, True])
def test_pending_cost_after_request_replays_request_without_paying_it_again(monkeypatch, reason, named):
    from threading import Barrier
    first_round = Barrier(4)
    finding = "The opponent's knowledge claim must be checked against the later original."
    engine, gm, nm, calls, checkpoints = retrieval_case(monkeypatch)
    review_attempts = []
    def generate(prompt, validate, timeout):
        request = json.loads(prompt)
        review_attempts.append(request)
        if request.get('provisional_review'):
            raise RuntimeError(reason)
        first_round.wait(timeout=5)
        answer = reviewing(request)
        if named and answer.get('evidence_requests'):
            answer['unresolved_issues'] = [finding]
        validate(answer)
        return encoded(answer), 'offline'
    engine.deps.generate_structured = generate
    with pytest.raises(RuntimeError, match=reason):
        engine.review(gm, nm)
    assert len(engine.state['reviewed_groups']) == 3  # all participating peers survive
    assert sum(bool(r.get('provisional_review')) for r in review_attempts) == 1
    assert all(len(r['notes']) == 2 for r in review_attempts)
    reader, resumed_calls, _ = setup(checkpoints=checkpoints, resume='new', generate=reviewing)
    reader.chunks = engine.reader.chunks
    reader.job_id = 'resumed'
    engine.reader = reader
    engine.deps = reader.dependencies
    if named:
        with pytest.raises(PendingPassagesRemaining):
            engine.review(gm, nm)
        assert finding in json.dumps(engine.state['pending_review_groups'])
    else:
        engine.review(gm, nm)
    first_calls = [c for c in resumed_calls if 'Argument 0:' in c['notes'][0]['note']['title']]
    assert len(first_calls) == 1 and first_calls[0]['provisional_review']
    assert any(job == 'resumed' and key.endswith('evidence-0') for job, key in checkpoints)


@pytest.mark.parametrize('reason', ['reading_budget_pending_cost', 'reading_budget_exhausted'])
@pytest.mark.parametrize('ambiguous_offset', [0, 4])
def test_mixed_cost_failure_preserves_group_key_and_paid_evidence_on_resume(monkeypatch, reason, ambiguous_offset):
    from backend.services.reading_budget import ReadingBudgetError
    engine, gm, nm, _, checkpoints = retrieval_case(monkeypatch)
    engine.state['review_size_limit'] = 4
    original = deepcopy(engine.state['plans'])
    title = f'Argument {ambiguous_offset}:'
    attempts = []
    def generate(prompt, validate, timeout):
        request = json.loads(prompt)
        attempts.append(request)
        if title not in request['notes'][0]['note']['title']:
            raise ReadingBudgetError('reading_budget_pending_cost')
        if request.get('provisional_review'):
            raise RuntimeError(reason)
        answer = response(request)
        answer.update(evidence_requests=[request_evidence('', [8])])
        validate(answer)
        return encoded(answer), 'offline'
    engine.deps.generate_structured = generate
    with pytest.raises(RuntimeError, match=reason) as failure:
        engine.review(gm, nm)
    assert not isinstance(failure.value, ReadingBudgetError)
    assert engine.state['review_size_limit'] == 4
    assert engine.state['plans'] == original and not engine.state['reviewed_groups']
    assert sum(bool(r.get('provisional_review')) for r in attempts) == 1
    reader, resumed_calls, _ = setup(checkpoints=checkpoints, resume='new')
    reader.chunks = engine.reader.chunks
    reader.job_id = 'mixed-resumed'
    engine.reader = reader
    engine.deps = reader.dependencies
    assert len(engine.review(gm, nm)) == 8
    ambiguous = [c for c in resumed_calls if title in c['notes'][0]['note']['title']]
    assert len(ambiguous) == 1 and ambiguous[0]['provisional_review']
    assert engine.state['reviewed_ranges'] == {'0': 4, '4': 4}


@pytest.mark.parametrize('final_defect', [False, True])
def test_requests_can_defer_known_prose_defects_but_final_acceptance_cannot(monkeypatch, final_defect):
    engine, gm, nm, _, _ = retrieval_case(monkeypatch)
    first = next(iter(engine.state['plans'].values()))['notes'][0]
    first['body_md'] += ' [[123]]'
    def generate(prompt, validate, timeout):
        request = json.loads(prompt)
        answer = reviewing(request)
        if final_defect and request.get('provisional_review'):
            answer['changes'] = []
        validate(answer)
        return encoded(answer), 'offline'
    engine.deps.generate_structured = generate
    if final_defect:
        with pytest.raises(PendingPassagesRemaining):
            engine.review(gm, nm)
        assert any('Unresolved internal source IDs' in group['reason'] for group in engine.state['pending_review_groups'].values())
    else:
        result = engine.review(gm, nm)
        assert '[[123]]' not in result[0][1]['notes'][0]['body_md']


def test_repeated_requests_stop_without_marking_batch_reviewed(monkeypatch):
    engine, gm, nm, _, _ = retrieval_case(monkeypatch)
    calls = []
    def generate(prompt, validate, timeout):
        request = json.loads(prompt)
        answer = response(request)
        if 'Argument 0:' in request['notes'][0]['note']['title']:
            calls.append(request)
            answer['evidence_requests'] = [request_evidence('no-matching-original')]
        validate(answer)
        return encoded(answer), 'offline'
    engine.deps.generate_structured = generate
    with pytest.raises(PendingPassagesRemaining):
        engine.review(gm, nm)
    pending, = engine.state['pending_review_groups'].values()
    assert 'did not converge' in pending['reason']
    assert len(calls) == 2 and len(engine.state['reviewed_groups']) == 3
    assert calls[1]['evidence_lookup'][0]['matched_passages'] == 0
    retried = []
    def resolve(prompt, validate, timeout):
        request = json.loads(prompt)
        retried.append(request)
        answer = response(request)
        validate(answer)
        return encoded(answer), 'offline'
    engine.deps.generate_structured = resolve
    assert len(engine.review(gm, nm)) == 8
    assert len(retried) == 1 and retried[0]['provisional_review']
    assert not engine.state['pending_review_groups']


def test_complete_pages_query_scope_and_saved_evidence_integrity():
    sources = [{'id': str(i), 'text': text, 'origin_label': doc, 'locator': {'page': page, 'section': 'Final'}}
               for i, (text, doc, page) in enumerate([
                   ('A long complete first passage.', 'Argument', 8),
                   ('A second complete passage on the same page.', 'Argument', 8),
                   ('A different document refutes the idea.', 'Other', 8)])]
    selected, reports = lookup.retrieve(sources, [request_evidence('', [8, 9])], [], len, 2000)
    assert selected == sources[:2] and reports[0]['missing_pages'] == [9]
    with pytest.raises(RuntimeError, match='complete pages exceed'):
        lookup.retrieve(sources, [request_evidence('', [8])], [], len, 30)
    request = request_evidence('refutes'); request['document'] = 'Other'
    selected, _ = lookup.retrieve(sources, [request], [], len, 2000)
    assert selected == sources[2:]
    refs = lookup.references(selected)
    assert lookup.restore(sources, refs) == selected
    sources[2]['text'] = 'Changed original'
    with pytest.raises(RuntimeError, match='saved review evidence changed'):
        lookup.restore(sources, refs)


def test_wire_contract_requires_requests_and_preserves_exact_citations(monkeypatch):
    engine, gm, nm, _, _ = retrieval_case(monkeypatch)
    def generate(prompt, validate, timeout):
        request = json.loads(prompt)
        selection = quote_selection(request)
        # Reproduce Upstage's real schema rejection before producing a response.
        if '"uniqueItems"' in encoded(selection.schema):
            raise RuntimeError("Invalid schema for response_format: uniqueItems is not supported")
        raw = {'assessment': 'Checked this batch only.', 'changes': {'note_1': None, 'note_2': None},
               'warnings': [], 'unresolved_issues': []}
        with pytest.raises(ValueError, match='evidence_requests'):
            selection.restore(encoded(raw))
        raw['evidence_requests'] = []
        answer = selection.restore(encoded(raw)); validate(json.loads(answer))
        raw['evidence_requests'] = [request_evidence('', [8, 8])]
        duplicate = json.loads(selection.restore(encoded(raw)))
        with pytest.raises(ValueError, match='non-unique'):
            validate(duplicate)
        assert 'other batches cover the other notes' in request['instruction']
        assert 'active skill\'s inclusion/exclusion' in request['instruction']
        assert request['available_originals']['sections']
        return answer, 'offline'
    engine.deps.generate_structured = generate
    assert len(engine.review(gm, nm)) == 8


@pytest.mark.parametrize('corrected', [True, False])
@pytest.mark.parametrize('diagnostic_field', ['unresolved_issues', 'warnings'])
def test_governed_review_reopens_named_source_findings_only_on_resume(runtime, monkeypatch, corrected, diagnostic_field):
    from dataclasses import replace
    from backend.services import agent_execution as governed
    from backend.services.agent_execution_scope import execution_scope
    from backend.services.llm_wiki_reading_runtime import ReadingRuntime
    from backend.domains.llm_wiki.reading_skill import SKILL_ID
    from backend.services.agent_skill_catalog import resolve_agent_runtime

    scope, snapshot = runtime
    resolved = resolve_agent_runtime({})
    snapshot.skill_ids.append(SKILL_ID)
    monkeypatch.setattr('backend.services.agent_skill_catalog.resolve_agent_runtime', lambda *args, **kwargs:
        replace(resolved, active_skill_ids=tuple(snapshot.skill_ids)))
    finding = 'note_1: unsupported attribution'
    initial = {'assessment': 'The first note needs correction.', 'changes': {'note_1': None, 'note_2': None},
               'warnings': [], 'unresolved_issues': [], 'evidence_requests': []}
    initial[diagnostic_field] = [finding]
    final = {'assessment': 'Reassessed the attribution against the original.', 'changes': {'note_1': None},
             'unresolved_issues': [], 'warnings': [], 'evidence_requests': [],
             'resolution_proofs': {'issue_1': {
                 'note': 1, 'evidence_quote': 'Argument 0: The opponent claims innate knowledge; experience contradicts this.',
                 'reason': 'The attribution is to the opponent who claims innate knowledge in the original.'}}}
    if corrected:
        final['changes']['note_1'] = {'title': 'Argument 0: The opponent claims innate knowledge; experience contradicts this.',
                                    'body_md': ('Argument 0: The opponent claims innate knowledge; experience contradicts this. '
                                                'Argument 1: The opponent claims innate knowledge; experience contradicts this.'),
                                    'properties': {}, 'primary_quote_ids': [1], 'context_quote_ids': [2]}
    calls = install_workflow(monkeypatch, [encoded(initial), encoded(final)])
    engine, gm, nm, _, checkpoints = prepared(lambda request: contradictory_drafts(request, response(request)), count=2, size=2)
    with execution_scope(scope):
        frozen = governed.create_job_run(snapshot, 'quality-finding-parent', 'knowledge.process-source')
        reader = ReadingRuntime(snapshot.agent_id, 'test', 'fake', '', 1_000_000, frozen)
        engine.deps.generate_structured = reader.generate_structured
        with governed.operation_session(frozen), pytest.raises(PendingPassagesRemaining):
            engine.review(gm, nm)
        assert len(calls) == 1
        pending, = engine.state['pending_review_groups'].values()
        assert finding in pending['reason'] and pending['size'] == 1
        assert len(checkpoints['new', 'semantic-state']['reviewed_groups']) == 1

        engine.reader.resume_job_id, engine.reader.job_id = 'new', 'resumed-quality'
        frozen = governed.create_job_run(snapshot, 'quality-resolution-parent', 'knowledge.process-source')
        reader = ReadingRuntime(snapshot.agent_id, 'test', 'fake', '', 1_000_000, frozen)
        engine.deps.generate_structured = reader.generate_structured
        with governed.operation_session(frozen):
            if corrected:
                result = engine.review(gm, nm)
                assert result[0][1]['notes'][0]['title'] == 'Argument 0: The opponent claims innate knowledge; experience contradicts this.'
                assert not engine.state['pending_review_groups'] and engine.state['resolved_review_findings']
            else:
                with pytest.raises(PendingPassagesRemaining):
                    engine.review(gm, nm)
                assert finding in json.dumps(engine.state['pending_review_groups'])
    assert len(calls) == 2
    resumed = json.loads(json.loads(calls[1]['messages'][0].content)['input'])
    assert resumed['prior_findings']['issue_1']['finding'] == finding


def test_governed_review_correction_keeps_successful_changes_from_the_first_answer(runtime, monkeypatch):
    from dataclasses import replace
    from backend.services import agent_execution as governed
    from backend.services.agent_execution_scope import execution_scope
    from backend.services.llm_wiki_reading_runtime import ReadingRuntime
    from backend.domains.llm_wiki.reading_skill import SKILL_ID
    from backend.services.agent_skill_catalog import resolve_agent_runtime
    scope, snapshot = runtime
    resolved = resolve_agent_runtime({})
    snapshot.skill_ids.append(SKILL_ID)
    monkeypatch.setattr('backend.services.agent_skill_catalog.resolve_agent_runtime', lambda *args, **kwargs:
        replace(resolved, active_skill_ids=tuple(snapshot.skill_ids)))
    def note(title, body, quote):
        return {'title': title, 'body_md': body, 'properties': {}, 'primary_quote_ids': [quote], 'context_quote_ids': []}
    initial = {'assessment': 'Corrected both notes.', 'changes': {
        'note_1': note('Preserved correction', 'The author rejects the opponent’s claim against experience.', 1),
        'note_2': note('Needs correction', 'The excerpt is cut off, so the conclusion cannot be established.', 2)},
        'warnings': [], 'unresolved_issues': [], 'evidence_requests': []}
    amendment = {**deepcopy(initial), 'changes': {'note_1': None,
        'note_2': note('Completed correction', 'Experience contradicts the opponent’s claim.', 2)}}
    calls = install_workflow(monkeypatch, [encoded(initial), encoded(amendment)])
    engine, gm, nm, _, _ = prepared(count=2, size=2)
    with execution_scope(scope):
        frozen = governed.create_job_run(snapshot, 'review-amendment-parent', 'knowledge.process-source')
        reader = ReadingRuntime(snapshot.agent_id, 'test', 'fake', '', 1_000_000, frozen)
        engine.deps.generate_structured = reader.generate_structured
        with governed.operation_session(frozen):
            result = engine.review(gm, nm)
    assert [plan['notes'][0]['title'] for _, plan in result] == ['Preserved correction', 'Completed correction']
    assert len(calls) == 2
    feedback = str(calls[1]['messages'][-1].content)
    assert 'proposed_review' in feedback and 'Preserved correction' in feedback


@pytest.mark.parametrize("raw", ["not JSON", "  ", '{"confidence":NaN}'])
def test_malformed_model_json_defers_one_range_after_governed_repair(runtime, monkeypatch, raw):
    from dataclasses import replace
    from backend.domains.llm_wiki.reading_skill import SKILL_ID
    from backend.services import agent_execution as governed
    from backend.services.agent_execution_scope import execution_scope
    from backend.services.agent_skill_catalog import resolve_agent_runtime
    from backend.services.llm_wiki_reading_runtime import ReadingRuntime

    scope, snapshot = runtime
    resolved = resolve_agent_runtime({})
    snapshot.skill_ids.append(SKILL_ID)
    monkeypatch.setattr('backend.services.agent_skill_catalog.resolve_agent_runtime', lambda *args, **kwargs:
        replace(resolved, active_skill_ids=tuple(snapshot.skill_ids)))
    calls = install_workflow(monkeypatch, [raw, raw])
    engine, overview, notes_map, _, _ = prepared(count=4, size=1)
    ordinary = engine.deps.generate_structured
    with execution_scope(scope):
        frozen = governed.create_job_run(snapshot, 'malformed-review-parent', 'knowledge.process-source')
        wire = ReadingRuntime(snapshot.agent_id, 'test', 'fake', '', 1_000_000, frozen)
        def dispatch(prompt, validate, timeout):
            request = json.loads(prompt)
            if request['notes'][0]['note']['title'].startswith('Argument 0:'):
                return wire.generate_structured(prompt, validate, timeout)
            return ordinary(prompt, validate, timeout)
        engine.deps.generate_structured = dispatch
        with governed.operation_session(frozen), pytest.raises(PendingPassagesRemaining, match='reading_passages_pending: 1'):
            engine.review(overview, notes_map)
    assert len(calls) == 2 and len(engine.state['reviewed_groups']) == 3


def test_stale_saved_review_sources_invalidates_only_affected_group_and_retries():
    from backend.tests.test_semantic_review_parallel import prepared
    from backend.tests.test_semantic_reading import response

    engine, gm, nm, _, _ = prepared(count=2, size=1)
    engine.review(gm, nm)
    first_key = next(iter(engine.state['reviewed_groups']))
    engine.state.setdefault('review_sources', {})[first_key] = [{'id': 'stale-seg', 'key': 'stale-key'}]
    engine.state['completed'] = False
    retried = []

    def generate(prompt):
        answer = response(prompt)
        retried.append(prompt['notes'][0]['note']['title'])
        return answer

    engine.deps.generate_structured = lambda p, *_: (
        encoded(generate(json.loads(p))),
        'offline',
    )
    result = engine.review(gm, nm)
    assert len(result) == 2
    assert len(retried) == 1
    assert first_key in engine.state['invalidated_review_groups']
    assert 'saved review evidence changed' in engine.state['invalidated_review_groups'][first_key]['error']
    assert engine.state['review_sources'].get(first_key) == []


def test_resuming_a_pending_split_keeps_each_original_named_note():
    from backend.services.reading_budget import ReadingBudgetError

    finding = "The title of note_2 and the title of note_3 wrongly attribute the claim."

    def initial(request):
        result = response(request)
        if request['phase'] == 'interpret':
            notes = result['passages'][0]['notes']
            notes[:] = [{**notes[0], 'title': f'Original draft {i}'} for i in range(1, 5)]
        if request['phase'] == 'verify':
            result['unresolved_issues'] = [finding]
        return result

    engine, overview, notes_map, _, _ = prepared(initial, count=1, size=4)
    with pytest.raises(PendingPassagesRemaining):
        engine.review(overview, notes_map)

    def reviewer(*, after_split, right_position=2):
        def generate(prompt, validate, timeout):
            request = json.loads(prompt)
            batch = request['notes']
            named, = request['prior_findings'].values()
            if len(batch) == 4:
                assert named['notes'] == [2, 3]
                raise ReadingBudgetError('reading_budget_exhausted')
            left = batch[0]['note']['title'] == 'Original draft 1'
            assert named['notes'] == ([2] if left else [1])
            answer = dict(assessment='Checked original.', changes=[], unresolved_issues=[], warnings=[])
            if after_split or left:
                # The first retry attempts to repair original note four
                # while the remaining finding is about original note three.
                position = 2 if left else right_position
                item = batch[position - 1]
                source = item['primary']['text']
                answer['changes'] = [
                    {'note': position, 'replacement': {**item['note'], 'title': source}},
                ]
                answer['resolution_proofs'] = {'issue_1': {
                    'note': position, 'evidence_quote': source, 'reason': 'Source correction.',
                }}
            validate(answer)
            return json.dumps(answer), 'test-model'
        return generate

    engine.deps.generate_structured = reviewer(after_split=False)
    with pytest.raises(PendingPassagesRemaining):
        engine.review(overview, notes_map)
    remaining, = engine.state['pending_review_groups'].values()
    assert remaining['offset'] == 2 and remaining['size'] == 2
    assert remaining['prior_finding_offsets'] == {finding: [2]}

    engine.deps.generate_structured = reviewer(after_split=True)
    with pytest.raises(PendingPassagesRemaining):
        engine.review(overview, notes_map)
    remaining, = engine.state['pending_review_groups'].values()
    assert remaining['prior_finding_offsets'] == {finding: [2]}

    engine.deps.generate_structured = reviewer(after_split=True, right_position=1)
    result = engine.review(overview, notes_map)
    titles = [note["title"] for _, passage in result for note in passage["notes"]]
    assert titles[0] == "Original draft 1" and titles[3] == "Original draft 4"
    assert titles[1] == titles[2] and titles[2] != "Original draft 3"
    assert not engine.state["pending_review_groups"]


def test_identical_drafts_keep_both_named_positions_after_split(monkeypatch):
    from backend.services.reading_budget import ReadingBudgetError

    monkeypatch.setattr(execution, "REVIEW_WORKERS", 1)
    finding = "The title of note_2 and the title of note_3 wrongly attribute the claim."
    original_title = "Original draft"
    def initial(request):
        result = response(request)
        if request["phase"] == "interpret":
            notes = result["passages"][0]["notes"]
            notes[:] = [{**notes[0], "title": original_title} for _ in range(4)]
        if request["phase"] == "verify":
            result["unresolved_issues"] = [finding]
        return result

    engine, overview, notes_map, _, _ = prepared(initial, count=1, size=4)
    with pytest.raises(PendingPassagesRemaining):
        engine.review(overview, notes_map)

    calls = []
    def reviewer(prompt, validate, timeout):
        request = json.loads(prompt)
        batch = request["notes"]
        named, = request["prior_findings"].values()
        calls.append(named["notes"])
        if len(batch) == 4:
            raise ReadingBudgetError("reading_budget_exhausted")
        position, = named["notes"]
        item = batch[position - 1]
        source = item["primary"]["text"]
        answer = dict(assessment="Checked original.", changes=[
            {"note": position, "replacement": {**item["note"], "title": source}}
        ], unresolved_issues=[], warnings=[], resolution_proofs={
            "issue_1": {"note": position, "evidence_quote": source, "reason": "Source correction."}
        })
        validate(answer)
        return json.dumps(answer), "test-model"

    engine.deps.generate_structured = reviewer
    result = engine.review(overview, notes_map)
    titles = [note["title"] for _, passage in result for note in passage["notes"]]
    assert calls == [[2, 3], [2], [1]], (calls, titles)
    assert [i for i, title in enumerate(titles, 1) if title != original_title] == [2, 3], titles
