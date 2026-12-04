from copy import deepcopy
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki.audit_corrections import Correction
from backend.domains.llm_wiki.audit_groups import ReviewPassage
from backend.domains.llm_wiki.audit_note_repair import finish_note_repair, prepare_note_repair
from backend.domains.llm_wiki.independent_review import audit_schema


def page_237():
    primary = {'id': 'p237-4', 'text': 'La Filosofía política tendría su punto nodal en la apercepción de sí',
               'locator': {'page': 237, 'paragraph': 4}}
    support = {'id': 'p237-3', 'text': 'la práctica reflexiva de la libertad',
               'locator': {'page': 237, 'paragraph': 3}}
    case = ReviewPassage({}, {}, primary, [{}], [support], [primary, support], '237-4', 'receipt')
    entry = Correction(case, [], 'key', {}, audit_schema(1, []), case.evidence)
    def change(source, title, body, position):
        return {'position': position, 'reason': body, 'replacement': {
            'title': title, 'body_md': body, 'quotes': [source['text']], 'properties': {}}}
    decision = {'assessment': 'Quesada presenta la apercepción como propuesta.',
                'evidence_quote': 'P. 237: «La Filosofía política tendría...»',
                'changes': [change(primary, 'Apercepción política', 'Quesada presenta la apercepción como propuesta.', 1),
                            change(support, 'La filosofía moral', 'El párrafo anterior trata de la libertad reflexiva.', 0)],
                'unresolved_issues': []}
    worker = SimpleNamespace(dimensions=[], dependencies=SimpleNamespace(), language='es', origins=[])
    return worker, entry, decision


def test_withdraw_support_only_addition_without_resending_or_mutating_paid_sibling():
    worker, entry, decision = page_237()
    original = deepcopy(decision)
    repair = prepare_note_repair(worker, entry, decision)
    assert repair.index == 1
    assert repair.payload['primary']['location'] == {'page': 237, 'paragraph': 4}
    assert repair.payload['defective_change'] == original['changes'][1]
    assert original['changes'][0]['replacement']['title'] not in str(repair.payload)
    response = {'reason': 'La idea pertenece al párrafo anterior.', 'replacement': None,
                'evidence_quote': entry.case.primary['text']}
    answer = finish_note_repair(worker, entry, repair, response)
    assert len(answer['changes']) == 1
    first = answer['changes'][0]['replacement']
    assert first['quote_segment_ids'] == ['p237-4']
    assert all(first[k] == v for k, v in original['changes'][0]['replacement'].items())
    assert answer['assessment'] == original['assessment']
    assert decision == original


def test_note_repair_limits_changes_and_validates_final_decision():
    worker, entry, decision = page_237()
    decision['evidence_quote'] = entry.case.primary['text']
    repair = prepare_note_repair(worker, entry, decision)
    assert 'evidence_quote' not in repair.payload['output_schema']['properties']
    response = {'reason': 'Only the primary passage describes this idea.',
                'replacement': decision['changes'][0]['replacement']}
    assert len(finish_note_repair(worker, entry, repair, response)['changes']) == 2
    with pytest.raises(ValueError, match='primary passage'):
        finish_note_repair(worker, entry, repair, {**response, 'replacement': decision['changes'][1]['replacement']})
    with pytest.raises(ValueError, match='Additional properties'):
        finish_note_repair(worker, entry, repair, {**response, 'assessment': 'Unrequested change'})
    worker.dependencies.citation_issues = lambda notes, origins: [['Unlocatable PDF anchor'] for _ in notes]
    with pytest.raises(ValueError, match='Unlocatable PDF anchor'):
        finish_note_repair(worker, entry, repair, response)


def test_open_findings_and_multiple_defects_are_ineligible():
    worker, entry, decision = page_237()
    decision['changes'].append(deepcopy(decision['changes'][1]))
    assert prepare_note_repair(worker, entry, decision) is None
    decision['changes'].pop()
    decision['unresolved_issues'] = ['La lectura del OCR sigue abierta.']
    assert prepare_note_repair(worker, entry, decision) is None


def test_targeted_operation_binds_the_occurrence_key_and_previous_decision():
    from dataclasses import replace
    from backend.services.reading_targeted_repair import prepare_targeted_review

    worker, entry, decision = page_237()
    worker.title = "Book"
    reviewer = SimpleNamespace(count_tokens=lambda *args, **kwargs: 10, input_budget=10000,
                               _structured_operation=lambda wire, *args: wire)
    def wire(candidate, prior):
        return prepare_targeted_review(worker, reviewer, candidate, prior).operation
    original = wire(entry, decision)
    other_entry = replace(entry, case=replace(entry.case, occurrence="different occurrence"))
    assert len({original, wire(other_entry, decision), wire(replace(entry, key="other"), decision),
                wire(entry, {**decision, "assessment": "Different previous assessment."})}) == 4
    assert wire(entry, deepcopy(decision)) == original


def test_targeted_failure_preserves_new_provider_objections(monkeypatch):
    from backend.domains.llm_wiki.audit_findings import ReportedAuditIssues
    from backend.services.reading_targeted_repair import TargetedReview, execute_targeted_review

    def failed_operation(_, **kwargs):
        kwargs["observe_model_output"]('```json\n{"unresolved_issues":["First objection"],'
                                       '"audit":{"unresolved_issues":["Second objection"]}}\n```', False)
        raise ValueError("Invalid response")
    monkeypatch.setattr("backend.services.agent_execution.run_sync", failed_operation)
    operation = SimpleNamespace(data={})
    with pytest.raises(ReportedAuditIssues) as report:
        execute_targeted_review(SimpleNamespace(snapshot=None), TargetedReview(operation, None, lambda r: r),
                                recover_only=False)
    assert report.value.issues == ["First objection", "Second objection"]
