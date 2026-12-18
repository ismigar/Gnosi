from __future__ import annotations

import asyncio
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock

import pytest

from backend.services import llm_wiki_editorial_retry as retry
from backend.services.workspace_service import WorkspaceContext
from backend.tests.test_document_editorial import _index, _rewrite


def test_rebinds_pairs_to_published_keys_without_trusting_old_ids():
    notes = [p['notes'][0] for _, p in _index()]
    pair = [{**n, '_document_editorial': True} for n in notes[:2]]
    for note in pair:
        note.pop('managed_key')
    saved = [{**n, 'editorial_selection': 'review'} for n in notes]
    result = retry._pairs({'groups': [pair]}, saved)
    assert [n['managed_key'] for n in result[0]] == ['note-13', 'note-29']
    saved[1]['body_md'] += ' changed evidence'
    assert retry._pairs({'groups': [pair]}, saved) == []


def test_only_independent_or_proof_bearing_support_can_change_classification():
    notes = [{**p['notes'][0], '_document_editorial': True} for _, p in _index()][:2]
    answer = {'editorial_choices': [{'pair': 1, 'disposition': 'support'}], 'edits': [_rewrite(notes)]}
    result = retry._decision(notes, answer, 'es', [])
    assert [n['editorial_selection'] for n in result] == ['principal', 'support']
    assert [n['body_md'] for n in result] == [n['body_md'] for n in notes]
    bad = deepcopy(answer)
    bad['edits'][0]['outputs'][0]['citations'] = [1]
    with pytest.raises(ValueError):
        retry._decision(notes, bad, 'es', [])
    assert [n['editorial_selection'] for n in retry._decision(
        notes, {'editorial_choices': [{'pair': 1, 'disposition': 'independent'}]}, 'es', [],
    )] == ['principal', 'principal']


def test_worker_persists_completed_pairs_and_does_not_reread_source(monkeypatch, tmp_path: Path):
    async def exercise():
        notes = [{**p['notes'][0], '_document_editorial': True, 'editorial_selection': 'review'} for _, p in _index()][:2]
        ctx = WorkspaceContext('workspace', 'user', 'editor', tmp_path)
        saved = {}
        manifest = {'groups': [notes]}
        monkeypatch.setattr(retry, '_publication', lambda res, table: ('job', manifest, notes))
        monkeypatch.setattr(retry, '_unchanged_publication', lambda job, table, resource: True)
        monkeypatch.setattr(retry.llm_wiki_storage, 'load_checkpoint', lambda job, key: saved.get(key))
        monkeypatch.setattr(retry.llm_wiki_storage, 'save_checkpoint', lambda job, key, value: saved.update({key: value}))
        monkeypatch.setattr(retry.llm_wiki_config, 'load_config', lambda: {'brain_table_id': 'brain'})
        from backend.services import llm_wiki_index_jobs
        refresh = Mock(return_value={})
        monkeypatch.setattr(llm_wiki_index_jobs, 'refresh_published_resource', refresh)
        monkeypatch.setattr(retry, '_page_ids', lambda *args: {n['managed_key']: n['managed_key'] for n in notes})
        monkeypatch.setattr(retry, '_page_state', lambda *args: (
            'etag', {'Status': 'Pending', 'Parent': []}, {'editorial_selection': 'Pending', 'editorial_primary': []},
        ))
        from backend.api import vault_routes as vr
        monkeypatch.setattr(vr, '_table_by_id', lambda _: {'properties': [
            {'id': 'status', 'name': 'Status', 'type': 'select', 'config': {
                'plugin_roles': {'llm-wiki': 'editorial_selection'}, 'plugin_option_values': {'review': 'Pending'},
            }},
            {'id': 'parent', 'name': 'Parent', 'type': 'relation', 'config': {
                'plugin_roles': {'llm-wiki': 'editorial_primary'},
            }},
        ]})
        compare = Mock(return_value=notes)
        monkeypatch.setattr(retry, '_checked_answer', compare)

        async def apply(*args):
            return True
        monkeypatch.setattr(retry, '_apply', apply)
        assert retry.status('book', 'resources', ctx)['remaining'] == 1
        assert (await retry.start('book', 'resources', ctx))['running']
        task = retry._RUNNING[(str(tmp_path), 'resources', 'book')]
        await asyncio.wait_for(task, 5)
        assert compare.call_count == 1
        assert refresh.call_args.args[2:4] == ('resources', 'book')
        assert retry.status('book', 'resources', ctx) == {
            'running': False, 'available': False, 'error': None, 'completed': 1, 'remaining': 0,
        }

    asyncio.run(exercise())


def test_apply_metadata_preserves_or_conflicts_without_rewriting(monkeypatch, tmp_path: Path):
    async def exercise():
        from backend.api import vault_routes as vr

        notes = [{**p['notes'][0], '_document_editorial': True} for _, p in _index()][:2]
        notes[0]['editorial_selection'] = 'principal'
        notes[1].update(editorial_selection='support', editorial_primary_key=notes[0]['managed_key'])
        ctx = WorkspaceContext('workspace', 'user', 'editor', tmp_path)
        monkeypatch.setattr(vr, '_table_by_id', lambda _: {'properties': [
            {'id': 'status', 'name': 'Status', 'config': {'plugin_roles': {'llm-wiki': 'editorial_selection'},
                'plugin_option_values': {'review': 'Pending', 'principal': 'Main', 'support': 'Support'}}},
            {'id': 'parent', 'name': 'Parent', 'config': {'plugin_roles': {'llm-wiki': 'editorial_primary'}}},
        ]})
        monkeypatch.setattr(retry, '_unchanged_publication', lambda *_: True)
        current = {'main': 'Pending', 'support': 'Main'}
        monkeypatch.setattr(retry, '_page_state', lambda page, *_: (
            'etag-' + page, {'Status': current[page], 'Parent': []},
            {'editorial_selection': 'Pending', 'editorial_primary': []},
        ))
        patches = []
        async def patch(ident, etag, metadata, context, identity):
            patches.append((ident, etag, metadata))
        monkeypatch.setattr(retry, '_patch_editorial_page', patch)
        ids = {'note-13': 'main', 'note-29': 'support'}
        assert not await retry._apply(ctx, 'j', notes, 'brain', 'sources', 'book', ids)
        assert not patches
        current['support'] = 'Pending'
        assert await retry._apply(ctx, 'j', notes, 'brain', 'sources', 'book', ids)
        assert patches == [
            ('main', 'etag-main', {'status': 'Main', 'parent': [],
                'llm_wiki_editorial_baseline': {'editorial_selection': 'Main', 'editorial_primary': []}}),
            ('support', 'etag-support', {'status': 'Support', 'parent': ['main'],
                'parent_id': 'main', 'llm_wiki_editorial_parent_id': 'main',
                'llm_wiki_editorial_baseline': {'editorial_selection': 'Support', 'editorial_primary': ['main']}}),
        ]

    asyncio.run(exercise())


def test_page_evidence_requires_the_exact_published_managed_body(monkeypatch, tmp_path: Path):
    from hashlib import sha256
    from backend.api import vault_routes as vr

    note = _index()[0][1]['notes'][0]
    key = note['managed_key']
    text = note['body_md'] + '\n\nOriginal citations'
    meta = {'title': note['title'], 'table_id': 'brain', 'llm_wiki_key': key, 'llm_wiki_resource_id': 'resource',
            'llm_wiki_source_table_id': 'source', 'llm_wiki_editorial_body_sha': sha256(text.encode()).hexdigest()}
    current = [f'<!-- gnosi:llm-wiki:start note:{key} -->\n{text}\n<!-- gnosi:llm-wiki:end note:{key} -->']
    monkeypatch.setattr(vr, '_find_and_read_patch_page', lambda *args: (tmp_path, meta, current[0], None, 'etag'))
    monkeypatch.setattr(retry.llm_wiki_storage, 'merge_page_metadata', lambda raw, page: raw)
    assert retry._page_state('page', 'brain', 'source', 'resource', note)[0] == 'etag'
    current[0] = current[0].replace('Original citations', 'Citations edited by the user')
    assert retry._page_state('page', 'brain', 'source', 'resource', note) is None


def test_reuses_durable_answer_before_budget_and_never_resends(monkeypatch, tmp_path: Path):
    notes = [{**p['notes'][0], '_document_editorial': True} for _, p in _index()][:2]
    answer = {'summary': 'Confirmed', 'combine': [], 'covered': [], 'edits': [_rewrite(notes)],
              'editorial_choices': [{'pair': 1, 'disposition': 'support'}]}
    key = 'editorial-answer-' + retry._key(notes)
    monkeypatch.setattr(retry.llm_wiki_storage, 'load_checkpoint', lambda job, name: {'key': key, 'answer': answer})
    read_budget = Mock(side_effect=AssertionError('A saved decision must not authorize another model call'))
    monkeypatch.setattr(retry.reading_budget, 'book_status', read_budget)
    ctx = WorkspaceContext('workspace', 'user', 'editor', tmp_path)
    result = retry._checked_answer(notes, 'Book', {'language': 'es'}, ctx, 'job', 'sources', 'book')
    assert result[1]['editorial_selection'] == 'support'
    read_budget.assert_not_called()
