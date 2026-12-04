import pytest

from backend.domains.llm_wiki.audit_note_repair import finish_note_repair, prepare_note_repair
from backend.domains.llm_wiki.audit_targeted_schedule import visual_targets
from backend.domains.llm_wiki.reading_batch_recovery import PassageReviewIssue, PendingPassagesRemaining
from backend.services.reading_budget import ReadingBudgetError
from backend.tests.test_audit_note_repair import page_237
from backend.tests.test_grouped_book_audits import configure, decisions, resolved
from backend.tests.test_semantic_reading import setup


def test_visual_targets_bind_each_quoted_literal_to_a_unique_source():
    _, entry, _ = page_237()
    source = entry.case.support[0]
    issue = 'OCR ambiguo: «reflexiva» podría significar «contemplativa».'
    assert visual_targets(entry, [issue]) == [(source, 'reflexiva')]
    assert visual_targets(entry, [issue.replace('OCR', 'Sentido')]) == []
    assert visual_targets(entry, [issue, 'Revisar también el OCR de «política».']) == [(source, 'reflexiva'), (entry.case.primary, 'política')]
    assert visual_targets(entry, ['OCR ilegible.', 'Atribución de «política».']) == []
    assert visual_targets(entry, [issue, 'Comprobar la transcripción de «tramo ausente».']) == []
    assert visual_targets(entry, ['OCR de «política».', 'La palabra «reflexiva» no se distingue en el escaneo.']) == [
        (entry.case.primary, 'política'), (source, 'reflexiva')]
    assert visual_targets(entry, [issue, 'Atribución por comprobar.']) == []
    assert visual_targets(entry, ['OCR de «política».',
                                 'Comprobar si en el párrafo 3 la palabra borrosa también dice «política».']) == []
    entry.evidence.append({**source, 'id': 'a different attachment'})
    assert visual_targets(entry, [issue]) == []


@pytest.mark.parametrize('outcome', ['cached', 'invalid', 'budget'])
def test_normal_resume_retains_grouped_decision_and_runs_one_targeted_repair(outcome):
    groups = []
    attempts = []
    issue = 'Check whether the claim is attributed correctly.'

    def review(req):
        if req['phase'] == 'source-synthesis':
            return {'summary': 'The original attributes each claim to its speaker.'}
        if req['phase'] == 'source-audit':
            assert outcome == 'invalid' and attempts[-1] == ('next', True)
            return {**resolved(req), 'assessment': 'The primary attributes the claim to the opponent.',
                    'evidence_quote': req['original']['text'], 'changes': [], 'unresolved_issues': []}
        assert req['phase'] == 'source-audit-batch'
        groups.append(req)
        if 'originals' in req:
            return {slot: {**answer, 'unresolved_issues': [issue]} for slot, answer in decisions(req).items()}
        answers = {slot: {**resolved(material), 'assessment': 'The passage attributes the claim to the opponent.',
                          'evidence_quote': material['original']['text'], 'changes': [], 'unresolved_issues': []}
                   for slot, material in req['passages'].items()}
        answers['passage_2']['changes'] = [{'position': 0, 'reason': 'Potentially distinct additional claim.',
            'replacement': {'title': 'Another claim', 'body_md': 'The attribution is contested.',
                            'quotes': ['A sentence that is absent.'], 'properties': {}}}]
        return answers

    reader, _, store = setup(count=2)
    configure(reader, review)
    def target(worker, entry, decision, *, source, anchor, recover_only):
        assert source is None and anchor == ''
        state = store[worker.job_id, 'semantic-state']
        assert len(state['independent_reviews']) == 1
        prior = state['pending_audits'][entry.case.occurrence]['grouped_correction']
        assert (prior['key'], prior['decision'], prior['findings']) == (entry.key, decision, [issue])
        attempts.append((worker.job_id, recover_only))
        if outcome != 'cached' and recover_only:
            return None
        if outcome == 'invalid':
            raise PassageReviewIssue('The correction still cites a different source')
        if outcome == 'budget' and worker.job_id == 'new':
            raise ReadingBudgetError('No reservation available')
        return finish_note_repair(worker, entry, prepare_note_repair(worker, entry, decision),
                                  {'reason': 'Withdraw the unrelated addition.', 'replacement': None})

    reader.dependencies.reviewer.targeted_correction = target
    if outcome == 'cached':
        result, _ = reader.run()
        assert result['reviewed'] and attempts == [('new', True)]
        return
    with pytest.raises(ReadingBudgetError if outcome == 'budget' else PendingPassagesRemaining):
        reader.run()
    state = store['new', 'semantic-state']
    prior, = state['pending_audits'].values()
    assert bool(prior['grouped_correction'].get('attempted')) == (outcome == 'invalid')
    resumed, ordinary, _ = setup(count=2, checkpoints=store, resume='new')
    resumed.job_id = 'next'
    configure(resumed, review)
    resumed.dependencies.reviewer.targeted_correction = target
    if outcome == 'invalid':
        result, _ = resumed.run()
        assert result['reviewed']
        assert attempts[-1] == ('next', True) and ('next', False) not in attempts
    else:
        result, _ = resumed.run()
        assert result['reviewed'] and len(store['next', 'semantic-state']['independent_reviews']) == 2
        assert attempts[-2:] == [('next', True), ('next', False)]
    assert not ordinary and len(groups) == 2
