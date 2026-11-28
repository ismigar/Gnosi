"""A partial batch may finish a sibling, but cannot certify a truncated passage."""
import json

import pytest

from backend.domains.llm_wiki.reading_batch_recovery import IncompleteReadingBatch
from backend.domains.llm_wiki.truncated_corrections import parse_slots
from backend.services.reading_budget import ReadingBudgetError
from backend.tests.test_grouped_book_audits import configure, decisions, resolved
from backend.tests.test_semantic_reading import setup
from backend.tests.test_agent_execution import runtime as runtime


@pytest.mark.parametrize('text', [
    '{"passage_2":{},"passage_1":',
    '{"passage_1":{},"passage_1":{}',
    '{"passage_1":{"a":1,"a":2},"passage_2":',
    '{"passage_1":{},"unknown":',
    '{"passage_1":{},"passage_2":{}}',
])
def test_ambiguous_or_complete_envelopes_cannot_certify_a_truncated_result(text):
    assert not parse_slots(text,['passage_1','passage_2']).decisions


@pytest.mark.parametrize('matching', [True, False])
def test_truncated_correction_validates_siblings_and_reduces_following_work(matching):
    calls = []
    first_source = ''
    def answer(material):
        return {**resolved(material), 'assessment': "The author attributes the claim to the opponent.",
                'evidence_quote': material['original']['text'], 'changes': [], 'unresolved_issues': []}

    def generate(request):
        nonlocal first_source
        if 'originals' in request:
            initial = decisions(request)
            for row in initial.values():
                row['unresolved_issues'] = ['Who made the claim?']
            return initial
        if request['phase'] == 'source-audit-batch':
            group = list(request['passages'].values())
            calls.append(len(group))
            if len(calls) == 1:
                first_source = group[0]['original']['text']
                complete = json.dumps(answer(group[0]))
                partial = '{"passage_1":' + complete + ',"passage_2":{"unresolved_issues":["Check the caveat.","Unfin'
                raise IncompleteReadingBatch(partial, request['source_binding'] if matching else 'foreign')
            raise ReadingBudgetError('reading_budget_pending_cost')
        raise AssertionError('unexpected independent operation')
    reader, _, store = setup(count=8)
    configure(reader, generate)
    with pytest.raises(ReadingBudgetError):
        reader.run()
    state = store['new','semantic-state']
    assert calls == [4,2] and state['correction_batch_limit'] == 2
    receipts = list(state['independent_reviews'].values())
    assert len(receipts) == int(matching)
    if matching:
        assert receipts[0]['answer']['evidence_quote'] == first_source
    pending = list(state['pending_audits'].values())
    assert len(pending) == 8 - int(matching)
    assert sum('Check the caveat.' in p['audit_findings'] for p in pending) == int(matching)
    assert not state.get('independent_synthesis')


def test_failed_wire_recovers_only_for_original_operation(runtime, monkeypatch):
    import asyncio
    from langchain_core.messages import AIMessage
    from backend.services import agent_execution as execution, agent_execution_store as store, agent_execution_trace as trace
    from backend.services.agent_execution_models import AgentOperation
    from backend.services.agent_execution_scope import execution_scope
    from backend.tests.test_agent_execution import install_workflow
    scope, snapshot = runtime
    monkeypatch.setattr("backend.services.agent_execution_scope.revalidate_scope", lambda _: None)
    cut = '{"passage_1":{"unresolved_issues":[]},"passage_2":{"assessment":"unfinished'
    response = AIMessage(content=cut, response_metadata={'finish_reason':'length'})
    calls = install_workflow(monkeypatch, [response, response])
    request = AgentOperation(skill_id=snapshot.skill_ids[0],operation='knowledge.process-source.phase',
        input=json.dumps({'phase':'source-audit-batch','source_binding':'first'}),
        options={'reading_review_notes':2,'reading_pinned':True},max_model_calls=1)
    with execution_scope(scope):
        with pytest.raises(IncompleteReadingBatch) as first:
            asyncio.run(execution.execute_operation(request,snapshot=snapshot))
        assert first.value.text == cut and first.value.source_binding == 'first'
        row, = store.list_runs(scope)
        if not any(e['kind']=='model.response' for e in trace.events(scope,row.run_id)['events']):
            trace.append(scope,row.run_id,'model.response',response.model_dump(mode='json'))
        with pytest.raises(IncompleteReadingBatch) as recovered:
            asyncio.run(execution.execute_operation(request,snapshot=snapshot))
        assert recovered.value.text == cut and len(calls)==1
        changed = request.model_copy(update={'input':json.dumps({'phase':'source-audit-batch','source_binding':'other'})})
        with pytest.raises(IncompleteReadingBatch):
            asyncio.run(execution.execute_operation(changed,snapshot=snapshot))
        assert len(calls)==2



@pytest.mark.parametrize('tail', ['"unfinished":', '"unfinished":"par'])
def test_duplicate_members_retain_every_closed_objection_in_an_unfinished_slot(tail):
    text = ('{"passage_1":{},"passage_2":{"unresolved_issues":["A"],"unresolved_issues":["B"],'
            '"finding_resolutions":{"id":{"status":"unresolved","reason":"C","reason":["D"]}},' + tail)
    recovered = parse_slots(text,['passage_1','passage_2','passage_3'])
    assert list(recovered.decisions)==['passage_1']
    assert recovered.findings['passage_2']==['A','B','C','D']


def test_duplicate_members_in_closed_slot_do_not_hide_later_siblings():
    text = ('{"passage_1":{"unresolved_issues":["A"],"unresolved_issues":["B"]},'
            '"passage_2":{"unresolved_issues":["C"]},"passage_3":{"unresolved_issues":["D","cut')
    recovered = parse_slots(text,['passage_1','passage_2','passage_3'])
    assert list(recovered.decisions)==['passage_2']
    assert recovered.findings=={'passage_1':['A','B'],'passage_2':['C'],'passage_3':['D']}
