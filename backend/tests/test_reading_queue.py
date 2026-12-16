"""Synthetic reading jobs only. No transport or real vault."""
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context

import pytest

from backend.services import ai_usage_ledger as ledger
from backend.services import reading_budget as budget
from backend.services import reading_queue as queue
from backend.services.agent_execution_models import ExecutionScope
from backend.services.agent_execution_scope import execution_scope
from backend.services.llm_wiki_actions import LlmWikiActionError


@pytest.fixture
def reader(tmp_path, monkeypatch):
    monkeypatch.setattr(ledger, "resolve_data_dir", lambda **kw: tmp_path)
    monkeypatch.setattr(queue, "_contexts", {})
    scope = ExecutionScope(user_id="a", workspace_id="w", vault_path=str(tmp_path), role="editor")
    started = {}

    def launch(owner, item):
        if item["title"] == "bad":
            raise LlmWikiActionError(409, "reading_estimate_changed")
        started[item["title"]] = item["token"]
        return {"status": "started"}

    monkeypatch.setattr(queue, "_launch", launch)
    with execution_scope(scope):
        yield started


def add(name):
    def launch(token):
        return queue._launch(queue.key(), dict(title=name, token=token))
    return queue.submit(name, dict(resource_id=name, source_table_id="t"), launch)


def change(action, name="", **kw):
    return queue.manage(dict(action=action, item_id=name, source_table_id="t", **kw))


def test_fifo_pause_move_remove_and_failure(reader):
    assert add("a")["status"] == "started"
    for name in ("b", "c", "bad", "d", "e"):
        assert add(name)["job"]["phase"] == "queued"
    with pytest.raises(LlmWikiActionError):
        add("b")
    change("up", "c")
    change("pause", "b")
    change("remove", "e")
    change("pause")
    queue.finished(reader["a"])
    assert list(reader) == ["a"]
    change("resume")
    assert list(reader) == ["a", "c"]
    queue.finished(reader["c"])
    assert queue.pending("bad", "t")["error"] == "reading_estimate_changed"
    assert list(reader) == ["a", "c", "d"]
    change("resume", "b")
    queue.finished(reader["d"])
    assert list(reader) == ["a", "c", "d", "b"]


def test_restart_requires_explicit_resume_and_never_replays_active(reader, monkeypatch):
    add("a")
    add("b")
    monkeypatch.setattr(queue, "_boot", "new")
    queue._contexts.clear()
    restored = queue.manage()
    assert restored["paused"]
    assert [i["state"] for i in restored["items"]] == ["interrupted", "waiting"]
    change("resume")
    assert list(reader) == ["a", "b"]
    change("remove", "a")
    with pytest.raises(LlmWikiActionError):
        change("remove", "b")


def test_concurrent_submission_and_reducing_slots(reader):
    change("configure", concurrency=2)
    with ThreadPoolExecutor(4) as executor:
        futures = [executor.submit(copy_context().run, add, str(i)) for i in range(5)]
        assert sum(f.result()["status"] == "started" for f in futures) == 2
    change("configure", concurrency=1)
    first, second = reader.values()
    queue.finished(first)
    assert len(reader) == 2
    queue.finished(second)
    assert len(reader) == 3


def test_queue_reserves_across_books_and_reconciles_real_cost(reader):
    change("configure", limit_usd=0.008)
    owner = queue.key()

    def charge(identifier):
        with budget.session(identifier, queue_owner=owner):
            try:
                budget.reserve(identifier, [], {"max_tokens": 1}, {"cost_in": 1, "cost_out": 1}, "remote")
            except budget.ReadingBudgetError as exc:
                assert str(exc) == "reading_queue_budget_exhausted"
                return False
            return True

    books = [budget.configure(1), budget.configure(1)]
    with ThreadPoolExecutor(2) as executor:
        results = list(executor.map(charge, books))
    assert sum(results) == 1
    assert 0.004 < queue.manage()["spent_usd"] < 0.008
    with ledger.connect() as db:
        budget.settle(db, books[results.index(True)], "0.001")
    assert queue.manage()["spent_usd"] == 0.001
    assert charge(books[results.index(False)])
    with pytest.raises(LlmWikiActionError):
        change("configure", limit_usd=0.001)


def test_action_rechecks_deferred_source_and_keeps_job_identity(tmp_path, monkeypatch):
    from backend.api import vault_routes as vr
    from backend.services import llm_wiki, llm_wiki_actions as actions, llm_wiki_config as config

    monkeypatch.setattr(ledger, "resolve_data_dir", lambda **kw: tmp_path)
    monkeypatch.setattr(queue, "revalidate_scope", lambda scope: None)
    monkeypatch.setattr(vr, "_load_plugins_state", lambda: {})
    monkeypatch.setattr(vr, "_llm_wiki_enabled", lambda _: True)
    monkeypatch.setattr(vr, "_table_by_id", lambda table: {"id": table})
    monkeypatch.setattr(vr, "find_page_path", lambda name: tmp_path / name)
    monkeypatch.setattr(vr, "parse_frontmatter", lambda text, path: ({"table_id": "t"}, text))
    monkeypatch.setattr(vr, "_resource_processed_value", lambda _: None)
    monkeypatch.setattr(vr, "_llm_wiki_source_title", lambda *args: "Book")
    monkeypatch.setattr(vr, "get_p", lambda _: tmp_path)
    monkeypatch.setattr(config, "load_config", lambda: {"brain_table_id": "brain"})
    monkeypatch.setattr(config, "get_source_config", lambda _: {"table_id": "t"})
    monkeypatch.setattr(llm_wiki, "is_running", lambda *_: False)
    monkeypatch.setattr(llm_wiki, "get_job_status", lambda *_: {"phase": "idle"})
    jobs = {}

    def start(name, *args, **kwargs):
        jobs[name] = kwargs
        return {"job_id": kwargs["queue_token"], "running": True}

    monkeypatch.setattr(llm_wiki, "start_ingest", start)
    scope = ExecutionScope(user_id="a", workspace_id="w", vault_path=str(tmp_path), role="editor")
    with execution_scope(scope):
        for name in ("first", "deleted", "last"):
            (tmp_path / name).write_text(name)
            result = actions.start_source_process(name, batch_size=2, max_cost_usd=1.5)
        assert list(jobs) == ["first"]
        assert actions.process_status(result["job_id"])["phase"] == "queued"
        (tmp_path / "deleted").unlink()

        def fail(owner):
            raise budget.ReadingBudgetError("reading_budget_exhausted")

        with pytest.raises(budget.ReadingBudgetError):
            queue.run_worker(jobs["first"]["queue_token"], fail)
        assert list(jobs) == ["first", "last"]
        assert jobs["last"]["queue_token"] == result["job_id"]
        assert jobs["last"]["batch_size"] == 2
        assert jobs["last"]["max_cost_usd"] == 1.5
        assert actions.process_status("deleted")["phase"] == "error"


def test_global_refusal_preserves_remaining_queue_until_explicit_resume(reader):
    change("configure", limit_usd=0.001)
    add("active")
    add("next")
    identifier = budget.configure(1)

    def attempt(owner):
        with budget.session(identifier, queue_owner=owner):
            budget.reserve("expensive", [], {"max_tokens": 1}, {"cost_in": 1, "cost_out": 1}, "remote")

    with pytest.raises(budget.ReadingBudgetError, match="reading_queue_budget_exhausted"):
        queue.run_worker(reader["active"], attempt)
    state = queue.manage()
    assert state["paused"] and state["spent_usd"] == 0
    assert state["items"][0]["state"] == "waiting"
    change("configure", limit_usd=1)
    assert list(reader) == ["active"]
    change("resume")
    assert list(reader) == ["active", "next"]
