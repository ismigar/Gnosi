"""Validate visible print independently of sheet labels and transcript geometry."""
from __future__ import annotations

from contextlib import closing
from hashlib import sha256
from io import BytesIO
from types import SimpleNamespace

import pypdfium2
import pytest
from PIL import Image
from pypdfium2 import raw

from backend.domains.llm_wiki.pdf_correction_facsimile import prepare_facsimile
from backend.tests.test_llm_wiki_pdf_annotations import _demo_pdf


@pytest.mark.parametrize('shade, rotation', [(0, 0), (215, 90), (255, 0)])
def test_each_bound_region_contains_its_own_visible_glyphs(tmp_path, shade, rotation):
    path = _demo_pdf(tmp_path, context_repetitions=0)
    copy = tmp_path / 'printed.pdf'
    with pypdfium2.PdfDocument(path) as document, closing(document[0]) as page:
        page.set_rotation(rotation)
        for item in page.get_objects():
            assert raw.FPDFPageObj_SetFillColor(item.raw, shade, shade, shade, 255)
        page.gen_content()
        document.save(copy)
    lines = ['Persistent citation highlights span multiple lines', 'in this portable PDF fixture']
    originals = [dict(id=str(i), text=text, locator={'page':1, 'paragraph':i}) for i,text in enumerate(lines,1)]
    owner = {'origin_id':'test','segments':originals,'label':'fixture','content_hash':'text',
             '_annotation_pdf_path':str(copy),'_annotation_pdf_sha256':sha256(copy.read_bytes()).hexdigest()}
    entries = [SimpleNamespace(case=SimpleNamespace(primary=s, drafts=[], occurrence=s['id'], chunk={'origin_id':'test'}),
                               key=s['id'], evidence=[s], material={}) for s in originals]
    answer = prepare_facsimile(SimpleNamespace(origins=[owner]), entries)
    if shade == 255:
        assert answer is None
        return
    assert answer is not None
    png, manifest = answer
    with Image.open(BytesIO(png)) as sheet:
        for row in manifest['panels']:
            with sheet.crop(row['panel_rect']) as actual:
                assert actual.getextrema() == (0, 255)
                assert actual.histogram()[0] > 150
    assert len(manifest['panels']) == 2


def test_one_verified_lowercase_continuation_only_for_its_own_slot(tmp_path):
    path = _demo_pdf(tmp_path, context_repetitions=0)
    words = ['Persistent citation highlights span multiple lines', 'in this portable PDF fixture']
    originals = [dict(id=str(i), text=text, locator={'page': 1, 'paragraph': i}, order=i)
                 for i, text in enumerate(words, 1)]
    origin = {'origin_id': 'doc', 'segments': originals, 'label': 'printed', 'content_hash': 'frozen',
              '_annotation_pdf_path': str(path), '_annotation_pdf_sha256': sha256(path.read_bytes()).hexdigest()}
    entries = [SimpleNamespace(case=SimpleNamespace(primary={**s, 'origin_label': 'printed'}, drafts=[],
                                occurrence=s['id'], chunk={'origin_id': 'doc'}), key=s['id'], material={},
                                evidence=[s]) for s in originals]
    _, manifest = prepare_facsimile(SimpleNamespace(origins=[origin]), entries)
    first, second = manifest['slots'].values()
    link, = first['same_page_continuations']
    assert first['segment_ids'] == ['1', '2'] and second['segment_ids'] == ['2']
    assert link['text'] == words[1] and link['segment_id'] == '2' and link['to_panel'] in first['panels']
    assert 'same_page_continuations' not in second
    origin['segments'][1]['order'] = 7
    _, manifest = prepare_facsimile(SimpleNamespace(origins=[origin]), entries)
    assert manifest['slots']['passage_1']['segment_ids'] == ['1']


def test_damaged_hyphen_adds_one_adjacent_original_without_extending_to_a_chain():
    from backend.domains.llm_wiki.pdf_correction_facsimile import _continuations, _following
    from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key

    originals = [dict(id=str(i), text=text, order=i, origin_label='Doc', locator={'page': 8, 'paragraph': i})
                 for i, text in enumerate(['siempre rela:.', 'tiva y nunca absoluta', 'y lo demás'], 1)]
    origin = {'label': 'Doc', 'segments': originals}
    sources = {segment_source_key(originals[0]): originals[0]}
    links = _continuations(sources, {s['id']: [s] for s in originals}, _following(origin))
    assert [item['text'] for item in links] == ['tiva y nunca absoluta']
    assert [s['id'] for s in sources.values()] == ['1', '2']
