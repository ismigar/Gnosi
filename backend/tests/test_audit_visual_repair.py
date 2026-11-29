from copy import deepcopy

import pytest

from backend.domains.llm_wiki.audit_visual_repair import apply_visual, visual_crop
from backend.domains.llm_wiki.semantic_context import source_view
from backend.tests.test_audit_note_repair import page_237


def test_visual_review_retains_printed_reading_and_stays_pending_when_uncertain():
    worker, entry, previous = page_237()
    source = entry.case.primary
    entry.material.update(original=source_view(source), coverage=[], drafts=[], properties=[])
    previous['unresolved_issues'] = ['La reproducción OCR dice «apercepclón».']
    audit = {**previous, 'unresolved_issues': [], 'evidence_quote': source['text'],
             'changes': previous['changes'][:1]}
    response = {'legible': True, 'printed_reading': 'apercepción', 'explanation': 'En el impreso figura «apercepción».',
                'dispositions': {'issue_1': {'status': 'addressed', 'reason': 'La impresión es legible.'}},
                'prior_changes': {'change_1': 'Se conserva.', 'change_2': 'Pertenece a otro párrafo.'}, 'audit': audit}
    def checked(value):
        return apply_visual(worker, entry, previous, source, 'política', value)
    answer = checked(response)
    assert previous['unresolved_issues'][0] in answer['assessment']
    assert response['explanation'] in answer['assessment']
    for bad in [dict(legible=False), dict(printed_reading='otra palabra'),
                dict(dispositions={'issue_1': {'status': 'source_limitation', 'reason': 'Parece dudoso.'}})]:
        with pytest.raises(ValueError):
            checked({**response, **bad})
    worker.origins = [{'segments':[deepcopy(source)], '_annotation_pdf_path':'missing.pdf'}] * 2
    with pytest.raises(ValueError, match='one identifiable PDF'):
        visual_crop(worker, entry, source, 'política')


def test_each_numbered_excerpt_needs_an_explained_reading(monkeypatch):
    from io import BytesIO
    from PIL import Image
    from backend.domains.llm_wiki import audit_visual_excerpts

    worker, entry, previous = page_237()
    source, support = entry.evidence
    entry.material.update(original=source_view(source), coverage=[], drafts=[], properties=[])
    previous['unresolved_issues'] = ['OCR de «política» y «reflexiva».']
    png = BytesIO()
    Image.new('L', (20, 12), color=0).save(png, 'PNG')
    anchors = []
    def render(worker, entry, source, anchor):
        anchors.append((source['id'], anchor))
        return png.getvalue()

    monkeypatch.setattr(audit_visual_excerpts, 'visual_crop', render)
    payload, sheet, check = audit_visual_excerpts.prepare_excerpts(
        worker, entry, previous, [(source, 'política'), (support, 'reflexiva')])
    assert anchors == [(source['id'], 'política'), (support['id'], 'reflexiva')]
    with Image.open(BytesIO(sheet)) as image:
        assert image.getpixel((40, 5)) == image.getpixel((40, 25)) == 0
    assert payload['excerpts']['excerpt_2']['source'] == source_view(support)
    answer = {'legible': True, 'printed_readings': {'excerpt_1': 'política', 'excerpt_2': 'reflexiva'},
              'explanation': 'La primera imagen dice política y la segunda reflexiva.',
              'dispositions': {'issue_1': {'status': 'addressed', 'reason': 'Ambas son legibles.'}},
              'prior_changes': {'change_1': 'Se conserva.', 'change_2': 'Pertenece a otro párrafo.'},
              'audit': {**previous, 'unresolved_issues': [], 'evidence_quote': source['text'],
                        'changes': previous['changes'][:1]}}
    assert 'reflexiva' in check(answer)['assessment']
    with pytest.raises(ValueError):
        check({**answer, 'explanation': 'Solo se ve política.'})
    with pytest.raises(ValueError):
        check({**answer, 'legible': False})
