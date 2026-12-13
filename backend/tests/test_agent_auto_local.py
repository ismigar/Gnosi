"""Automatic recovery never submits a new chat turn, replays a mutation or calls a provider."""
import asyncio
import errno
import json
import sqlite3
from unittest.mock import Mock

import pytest

from backend.domains.agent import automatic_recovery as auto, gnosi_vault_tools, page_format
from backend.domains.agent.routes.chat_stream_errors import stream_error_events
from backend.domains.agent.routes.contracts import ChatRequest
from backend.services import agent_reliability as rel, agent_steps as steps
from backend.tests.test_agent_local_resume import begin, scope as scope, local as local


def busy():
    return OSError(errno.EBUSY, "sync")


def test_only_one_delayed_read(scope, monkeypatch):
    state = begin(scope, "List the headings", "headings", "page-1")
    sleep = Mock()
    monkeypatch.setattr("time.sleep", sleep)
    first = Mock(side_effect=[busy(), busy(), "ok"])
    assert rel.read_once_more(first) == "ok" and first.call_count == 3
    assert state.diagnostics.flags >= {"recovered", "retry"}
    repeated = Mock(side_effect=busy())
    with pytest.raises(OSError):
        rel.local_read(repeated)
    assert repeated.call_count == sleep.call_count == 1


@pytest.mark.parametrize("error", [PermissionError(), ValueError(), OSError(errno.ENOSPC, "full"),
                                   rel.MetadataUnavailable(reason="permission"), sqlite3.OperationalError("invalid")])
def test_permanent_failure(scope, error):
    begin(scope, "List the headings", "headings", "page-1")
    read = Mock(side_effect=error)
    with pytest.raises(type(error)):
        rel.read_once_more(read)
    read.assert_called_once()


def test_cancel_during_delay(scope, monkeypatch):
    begin(scope, "List the headings", "headings", "page-1")
    monkeypatch.setattr("backend.domains.agent.policy._turn_is_cancelled", Mock(side_effect=[False, True]))
    read = Mock(side_effect=busy())
    with pytest.raises(OSError):
        rel.local_read(read)
    read.assert_called_once()


def test_readback_resumes_without_second_write(scope, local, monkeypatch):
    path, _ = local
    begin(scope, "Numera les llistes", "numbered", "page-1")
    real_read = page_format.read_page_revision
    real_save = Mock(wraps=page_format._write_page)
    def locked(*args, **kwargs):
        if read.call_count in (3, 4):
            raise busy()
        return real_read(*args, **kwargs)
    read = Mock(side_effect=locked)
    monkeypatch.setattr(page_format, "read_page_revision", read)
    monkeypatch.setattr(page_format, "_write_page", real_save)
    assert page_format.format_page(path, "page-1", "numbered")["verified"]
    assert read.call_count == 5 and real_save.call_count == 1


def test_recover_tag_inventory_without_silently_dropping_pages(scope, local, monkeypatch):
    path, _ = local
    begin(scope, "Llista les etiquetes del vault", "tags")
    monkeypatch.setattr(gnosi_vault_tools, "_page_files", lambda: [path])
    parse = Mock(side_effect=[busy(), ({"tags": ["test"]}, "")])
    monkeypatch.setattr(gnosi_vault_tools, "_parse", parse)
    assert json.loads(gnosi_vault_tools.list_tags.invoke({})) == [{"tag": "test", "count": 1}]
    monkeypatch.setattr(gnosi_vault_tools, "_parse", Mock(side_effect=busy()))
    with pytest.raises(OSError):
        gnosi_vault_tools.list_tags.invoke({})


def test_automatic_saved_progress_keeps_failure_and_disables_resubmission(scope):
    state = begin(scope, "Create two notes")
    steps.created(steps.reserve_creation("create_page", "one"), "p")
    steps.reserve_creation("create_page", "uncertain")
    assert "Notes creades · 1" in auto.saved_progress(state, "ca")
    async def failure():
        return [json.loads(e) async for e in stream_error_events(
            TimeoutError(), state=state, vault_scope="v", workspace_context=scope, agent_id="a",
            session_id="default", turn_timeout_seconds=10, chat_req=ChatRequest(message="Create two notes"))]
    events = asyncio.run(failure())
    assert events[0]["type"] == "error" and "· 1" in events[0]["content"]
    assert not events[0]["retryable"] and not events[0]["recovery"]["retryable"]
    assert events[-1]["type"] == "done"
    begin(scope, "different")
    assert not auto.saved_progress(state, "ca")


def test_no_duplicate_verified_answer_or_replay_on_denial(scope):
    state = begin(scope, "List the headings", "headings", "page-1")
    state.answer_count = 1
    state.quality_verification = {"status": "passed"}
    workflow = Mock()
    def finish(error):
        return asyncio.run(auto.finish_interrupted(state, workflow, error, "", []))
    assert finish(busy()) == []
    assert finish(PermissionError()) is None
    state.diagnostics.stopped = True
    assert finish(busy()) is None
    workflow._render_local_result.assert_not_called()


@pytest.mark.parametrize("op", ["tags", "tagged"])
def test_permission_lost_during_inventory_never_reports_empty(scope, local, monkeypatch, op):
    path, _ = local
    begin(scope, "List vault tags" if op == "tags" else "Find notes tagged #demo", op)
    monkeypatch.setattr(gnosi_vault_tools, "_page_files", lambda: [path])
    parse = Mock(side_effect=[rel.MetadataUnavailable(reason="pending"), rel.MetadataUnavailable(reason="permission")])
    monkeypatch.setattr(gnosi_vault_tools, "_parse", parse)
    with pytest.raises(rel.MetadataUnavailable) as failure:
        if op == "tags":
            gnosi_vault_tools.list_tags.invoke({})
        else:
            gnosi_vault_tools.find_pages_by_tag.invoke({"tag": "demo"})
    assert failure.value.reason == "permission" and parse.call_count == 2


def test_tag_search_returns_the_same_recovered_snapshot(scope, local, monkeypatch):
    path, _ = local
    begin(scope, "Find notes tagged #demo", "tagged")
    monkeypatch.setattr(gnosi_vault_tools, "_page_files", lambda: [path])
    parse = Mock(side_effect=[busy(), ({"id": "p", "title": "Recovered", "tags": ["demo"]}, "private body")])
    monkeypatch.setattr(gnosi_vault_tools, "_parse", parse)
    monkeypatch.setattr("backend.domains.agent.gnosi_support._parse", parse)
    rows = json.loads(gnosi_vault_tools.find_pages_by_tag.invoke({"tag": "demo"}))
    assert parse.call_count == 2 and rows[0]["id"] == "p" and rows[0]["title"] == "Recovered"
    assert "private body" not in str(rows)
