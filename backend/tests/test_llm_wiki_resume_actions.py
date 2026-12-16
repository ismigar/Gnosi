"""A previous processing date must not turn a checkpoint resume into a restart."""
from unittest.mock import Mock

import pytest


@pytest.mark.parametrize('phase,force,allowed', [
    ('published', False, False), ('partial', False, True), ('error', False, True),
    ('done', False, False), ('idle', False, False), ('done', True, True),
])
def test_processed_resource_resumes_interrupted_work(monkeypatch, tmp_path, phase, force, allowed):
    from backend.api import vault_routes as vr
    from backend.services import llm_wiki, llm_wiki_actions as actions, llm_wiki_config as config
    source = tmp_path / 'source.md'
    source.write_text('Original source')
    monkeypatch.setattr(vr, '_load_plugins_state', lambda: {})
    monkeypatch.setattr(vr, '_llm_wiki_enabled', lambda _: True)
    monkeypatch.setattr(vr, '_table_by_id', lambda table: {'id': table})
    monkeypatch.setattr(vr, 'find_page_path', lambda _: source)
    monkeypatch.setattr(vr, 'parse_frontmatter', lambda *_: ({'table_id': 'resources'}, 'Source'))
    monkeypatch.setattr(vr, '_resource_processed_value', lambda _: '2026-09-28')
    monkeypatch.setattr(vr, '_llm_wiki_source_title', lambda *_: 'Book')
    monkeypatch.setattr(vr, 'get_p', lambda _: tmp_path)
    monkeypatch.setattr(config, 'load_config', lambda: {'brain_table_id': 'brain'})
    monkeypatch.setattr(config, 'get_source_config', lambda _: {'table_id': 'resources'})
    monkeypatch.setattr(llm_wiki, 'is_running', lambda *_: False)
    status = {'phase': 'done' if phase == 'published' else phase, 'job_id': 'saved',
              'published_with_warnings': phase == 'published'}
    monkeypatch.setattr(llm_wiki, 'get_job_status', lambda *_: status)
    start = Mock(return_value={'job_id': 'next'})
    monkeypatch.setattr(llm_wiki, 'start_ingest', start)
    if allowed:
        actions.start_source_process('resource', source_table_id='resources', force=force)
        assert start.call_args.kwargs['force'] is force
    else:
        with pytest.raises(actions.LlmWikiActionError, match='Already processed'):
            actions.start_source_process('resource', source_table_id='resources', force=force)
        start.assert_not_called()

    if force:
        from backend.services.reading_budget import ReadingBudgetError

        trash = Mock()
        monkeypatch.setattr(actions, "linked_brain_notes", lambda *_: [("old", tmp_path / "old.md")])
        monkeypatch.setattr(actions, "trash_linked_brain_notes", trash)
        start.side_effect = ReadingBudgetError("reading_budget_missing")
        with pytest.raises(actions.LlmWikiActionError, match="reading_budget_missing") as rejection:
            actions.start_source_process("resource", source_table_id="resources", force=True,
                                         delete_existing_notes=True, _queue_token="test")
        assert rejection.value.status_code == 409
        trash.assert_not_called()

    if phase == "published":
        from backend.services import reading_estimate
        details = [{"fragment": "1", "excerpt": "Cover", "reason": "Ambiguous quotation"}]
        monkeypatch.setattr(actions, "linked_brain_notes", lambda *_: [])
        monkeypatch.setattr(reading_estimate, "estimate", lambda *_a, **_kw: {
            "pending_verifications": details, "estimate_id": "current",
        })
        result = actions.start_source_process("resource", source_table_id="resources", estimate_only=True)
        assert result["pending_verifications"] == details
        with pytest.raises(actions.LlmWikiActionError, match="reading_estimate_changed"):
            actions.start_source_process("resource", source_table_id="resources", estimate_id="stale")
        start.assert_not_called()
