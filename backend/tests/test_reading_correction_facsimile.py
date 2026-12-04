"""Initial correction images must belong to the exact book operation being validated."""
from hashlib import sha256
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki.audit_corrections import _ask_correction
from backend.domains.llm_wiki.contextual_reading import ReadingCheckpointUnavailable
from backend.services.agent_execution_models import AgentOperation
from backend.services.reading_correction_facsimile import bind_image
from backend.services.reading_visual_message import reading_message
from backend.tests.test_agent_execution import runtime as runtime


def test_bound_image_only_travels_with_the_exact_correction_request():
    image = b'\x89PNG\r\n\x1a\n' + b'source-bound test'
    manifest = {'png_sha256': sha256(image).hexdigest()}
    request = AgentOperation(skill_id='book-review', operation='knowledge.process-source.phase',
                             input='book evidence', max_model_calls=1)
    envelope = {'phase': 'source-audit-batch', 'facsimile': manifest}
    for wrong_envelope, wrong_bytes in [(envelope, None), (envelope, b'other'),
                                        ({**envelope, 'phase': 'interpret'}, image)]:
        with pytest.raises(ValueError):
            bind_image(request, wrong_envelope, wrong_bytes)
    bind_image(request, envelope, image)
    assert reading_message(request, 'openai', image).content[1]['type'] == 'image_url'


@pytest.mark.parametrize('paid', [True, False])
def test_cached_text_precedes_any_image_preparation_or_dispatch(paid):
    text = {'output_schema': {}, 'instruction': 'old text'}
    visual = {**text, 'facsimile': {'png_sha256': 'digest'}}
    calls = []
    bound_runtime = object()
    answer = {'passage_1': {}}
    def bind(worker, entries, material):
        assert material is text
        calls.append('prepare')
        return bound_runtime, visual
    reviewer = SimpleNamespace(with_correction_facsimile=bind)
    def ask(key, phase, material, validator, schema, *, executor, checkpoint_only, recover_governed):
        if checkpoint_only:
            assert recover_governed and material is text and executor is reviewer
            calls.append('recover')
            if not paid:
                raise ReadingCheckpointUnavailable(key)
        else:
            assert material is visual and executor is bound_runtime
            calls.append('visual')
        return answer
    worker = SimpleNamespace(origins=[{'_annotation_pdf_path': 'doc.pdf'}], ask=ask)
    assert _ask_correction(worker, reviewer, [], text) is answer
    assert calls == (['recover'] if paid else ['recover', 'prepare', 'visual'])


def test_exact_paid_group_recovered_before_charging_an_image(runtime, monkeypatch):
    import json
    from backend.services import agent_execution as execution
    from backend.services.agent_execution_scope import execution_scope
    from backend.services.llm_wiki_reading_runtime import ReadingRuntime
    from backend.tests.test_agent_execution import install_workflow

    scope, snapshot = runtime
    data = {'phase': 'source-audit-batch', 'passages': {'passage_1': {}}, 'source_binding': 'book-A',
            'instruction': 'Review this original.', 'output_schema': {'type': 'object'}}
    calls = install_workflow(monkeypatch, ['{"passage_1":{"assessment":"Complete"}}'])
    with execution_scope(scope):
        old = execution.create_job_run(snapshot, 'first-correction', 'knowledge.process-source')
        reviewer = ReadingRuntime('personal', 'test', 'fake', '', 100_000, old, skill_id=old.skill_ids[0])
        old_result = reviewer.generate_structured(json.dumps(data), lambda _: None, 240)
        reviewer.snapshot = execution.create_job_run(snapshot, 'resumed-correction', 'knowledge.process-source')
        checked = []
        result, model = reviewer.recover_audit(json.dumps(data), checked.append, 240)
        assert json.loads(result) == json.loads(old_result[0]) == checked[0] and model == 'fake'
        with pytest.raises(ReadingCheckpointUnavailable):
            reviewer.recover_audit(json.dumps({**data, 'source_binding': 'book-B'}), checked.append, 240)
    assert len(calls) == len(checked) == 1


def test_ordinary_batch_dispatches_bound_original_panels_and_keeps_text_only_fallback(tmp_path, monkeypatch):
    import json
    from backend.services.llm_wiki_reading_runtime import ReadingRuntime
    from backend.tests.test_llm_wiki_pdf_annotations import _demo_pdf

    path = _demo_pdf(tmp_path)
    sources = [
        {'id': 'a', 'text': 'Persistent citation highlights span multiple lines', 'locator': {'page': 1, 'paragraph': 1}},
        {'id': 'b', 'text': 'in this portable PDF fixture', 'locator': {'page': 1, 'paragraph': 2}},
    ]
    origin = {'origin_id': 'file-1', 'content_hash': 'snapshot', 'segments': sources, 'label': 'doc',
              '_annotation_pdf_path': str(path), '_annotation_pdf_sha256': sha256(path.read_bytes()).hexdigest()}
    worker = SimpleNamespace(origins=[origin], title='doc', language='en')
    entries = [SimpleNamespace(case=SimpleNamespace(primary=s, drafts=[], occurrence=s['id'],
                 chunk={'origin_id': 'file-1'}), key='key-' + s['id'], material={}, evidence=[s]) for s in sources]
    reviewer = ReadingRuntime('review', 'test', 'model', '', 100_000, SimpleNamespace(behavior_resources=True))
    payload = {'instruction': 'Review', 'source_binding': 'originals', 'output_schema': {'type': 'object'},
               'passages': {'passage_1': {}, 'passage_2': {}}}
    tags = ['vision']
    monkeypatch.setattr('backend.agent.model_catalog.catalog_model_metadata_index', lambda: {'test:model': {'tags': tags}})
    bound, actual = reviewer.with_correction_facsimile(worker, entries, payload)
    assert actual['facsimile']['slots']['passage_1']['segment_ids'] == ['a']
    assert actual['facsimile']['slots']['passage_2']['segment_ids'] == ['b']
    assert bound.correction_crop and reviewer.correction_crop is None
    def execute(operation, **options):
        assert options['reading_crop'] == bound.correction_crop
        assert operation.data['reading_crop_sha256'] == actual['facsimile']['png_sha256']
        assert json.loads(operation.input)['facsimile'] == actual['facsimile']
        assert operation.max_model_calls == 1
        return SimpleNamespace(result=options['output_validator']('{}'), model='model')
    monkeypatch.setattr('backend.services.agent_execution.run_sync', execute)
    assert bound.generate_structured(json.dumps({'phase': 'source-audit-batch', **actual}), lambda _: None, 240)[0] == '{}'
    worker.origins.append(dict(origin))
    assert reviewer.with_correction_facsimile(worker, entries, payload) == (reviewer, payload)
    worker.origins.pop()
    # Replacing the PDF can preserve all visible OCR anchors while changing the printed source.
    with path.open('ab') as f:
        f.write(b'\n% different file')
    assert reviewer.with_correction_facsimile(worker, entries, payload) == (reviewer, payload)
    tags.clear()
    assert reviewer.with_correction_facsimile(worker, entries, payload) == (reviewer, payload)


@pytest.mark.parametrize('image_available', [True, False])
def test_adaptive_singleton_review_keeps_its_image_or_uses_the_individual_reader(image_available):
    from backend.domains.llm_wiki.reading_batch_recovery import IncompleteReadingBatch
    from backend.tests.test_grouped_book_audits import configure, decisions, resolved
    from backend.tests.test_semantic_reading import setup

    calls = []
    def correct(material):
        return {**resolved(material), 'assessment': 'The claim belongs to the opponent.',
                'evidence_quote': material['original']['text'], 'changes': [], 'unresolved_issues': []}
    def answer(req):
        if req['phase'] == 'source-synthesis':
            return {'summary': 'The author distinguishes the opponent’s claim from experience.'}
        if 'originals' in req:
            return {slot: {**value, 'unresolved_issues': ['Who makes this claim?']}
                    for slot, value in decisions(req).items()}
        if req['phase'] == 'source-audit':
            return correct(req)
        calls.append(len(req['passages']))
        if len(req['passages']) == 2:
            raise IncompleteReadingBatch('', req['source_binding'])
        assert req['facsimile'] and set(req['passages']) == {'passage_1'}
        return {'passage_1': correct(req['passages']['passage_1'])}
    reader, _, store = setup(count=4)
    configure(reader, answer)
    reviewer = reader.dependencies.reviewer
    reader.origins[0]['_annotation_pdf_path'] = 'fixture.pdf'
    reviewer.audit_batch_size = 2
    reviewer.with_correction_facsimile = lambda worker, entries, payload: (
        reviewer, {**payload, 'facsimile': True} if image_available else payload)
    assert reader.run()[0]['reviewed']
    assert not store['new', 'semantic-state']['pending_audits']
    assert store['new', 'semantic-state']['correction_batch_limit'] == 1
    assert calls == ([2, 1, 1] if image_available else [2])
