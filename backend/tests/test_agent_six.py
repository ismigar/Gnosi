"""Offline recovery, verification, loop and regression coverage."""
import json
from unittest.mock import Mock

import pytest
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.errors import GraphRecursionError

from backend.domains.agent import page_format, restart, routine_checks, turn_guards
from backend.domains.agent.gnosi_support import ActionConflictError
from backend.domains.agent.routes.shared import chat_stream_scope
from backend.domains.agent.stream_protocol import encode_event
from backend.services import agent_steps as steps, agent_quality_telemetry as telemetry, agent_reliability as rel
from backend.services.agent_stream_journal import scope_digest
from backend.tests.test_agent_local_resume import begin, scope as scope, local as local, OWNER


def test_prevent_change_during_backup(scope, local, monkeypatch):
    from backend.api import vault_routes
    begin(scope, "Number the lists", "numbered", "page-1")
    path, _ = local
    before = path.read_text()
    monkeypatch.setattr(vault_routes, "_create_page_version", lambda *args: path.write_text(before + "external"))
    with pytest.raises(ActionConflictError):
        page_format.format_page(path, "page-1", "numbered")
    assert path.read_text() == before + "external"


def test_preflight_space_and_permissions(scope, local, monkeypatch):
    path, _ = local
    begin(scope, "Number the lists", "numbered", "page-1")
    original = path.read_bytes()
    monkeypatch.setattr(turn_guards.shutil, "disk_usage", lambda _: Mock(free=0))
    with pytest.raises(rel.MetadataUnavailable) as error:
        page_format.format_page(path, "page-1", "numbered")
    assert error.value.reason == "no_space"
    with monkeypatch.context() as patch:
        patch.setattr(turn_guards.os, "access", lambda *a: False)
        with pytest.raises(rel.MetadataUnavailable) as denied:
            turn_guards.check_destination(path)
        assert denied.value.reason == "permission"
    assert path.read_bytes() == original


@pytest.mark.parametrize("names", [["read"], ["list", "read"], ["list", "read", "find"]])
def test_loop_before_next_call(scope, names):
    state = begin(scope, "Review")
    for name in names * 2:
        turn_guards.before_step(name, {"a": 1})
        turn_guards.after_step(name, {"a": 1}, ToolMessage(content="sample", tool_call_id="x"))
    with pytest.raises(GraphRecursionError):
        turn_guards.before_step(names[0], {"a": 1})
    with pytest.raises(GraphRecursionError):
        rel.model_attempt(None, [], None)
    assert "sample" not in repr(state.diagnostics)
    begin(scope, "New")
    for n in range(8):
        turn_guards.before_step("read", {"a": 1})
        turn_guards.after_step("read", {"a": 1}, ToolMessage(content=str(n), tool_call_id="x"))


def test_restart_verified_only(scope, monkeypatch):
    state = begin(scope, "Count the words", "words", "page-1")
    turn = state.diagnostics.turn
    with steps.transaction() as db:
        restart.register(db, turn, scope, "a", "default", "turn")
    owner = scope_digest(chat_stream_scope(scope, "a", "default"))
    events = [encode_event({"type": "stream_open"}, stream_id=turn.trace, trace_id=turn.trace, turn_id="turn", sequence=1)]
    def read(role="editor"):
        return restart.restored(events, turn.trace, owner, role)
    reply = AIMessage(content="Words · 12", additional_kwargs={"gnosi_verification": {"status": "passed"}})
    restart.save_verified({"messages": [reply]})
    assert read() == events
    assert "Words" not in str(steps.load(owner, "reply:" + steps.digest(turn.trace)))
    monkeypatch.setattr(restart, "_BOOT", "new")
    assert read("viewer") == events
    assert restart.restored(events, turn.trace, "other", "editor") == events
    assert json.loads(read()[1])["content"] == reply.content
    assert json.loads(read()[2])["type"] == "done"
    events.append(json.dumps({"type": "confirmation_required"}))
    assert read() == events


def test_false_success_and_explicit_counts(scope):
    state = begin(scope, "Create a page")
    state.turn_plan["language"] = "ca"
    state.routine_family = "action"
    state.request_text = "Create a page"
    routine_checks.monitor(state, "I created the page", {})
    assert state.quality_verification["status"] == "limited"
    assert "No he pogut" in routine_checks.checked_content(state, "I created the page")
    assert routine_checks.problem("summary", "Resumeix en 2 punts", "- one\n  - nested", False) == "routine_count"
    assert not routine_checks.problem("summary", "Resumeix en 2 punts", "1. A\n2. B", False)
    assert not routine_checks.problem("summary", "Resumeix en un màxim de 2 punts", "- A", False)


@pytest.mark.parametrize("code", ["agent_loop_exhausted", "metadata_unavailable", "agent_save_unverified"])
def test_repeat_generates_scoped_probe(tmp_path, monkeypatch, code):
    from backend.agent.evals.incident import exercise
    monkeypatch.setattr(telemetry, "resolve_data_dir", lambda **kwargs: tmp_path)
    for i in range(2):
        telemetry.record_quality_signal(OWNER, agent_id="a", session_id="secret", turn_id=str(i),
                                        signal="error", error_code=code, output_strategy="routine_general")
    candidate, = telemetry.list_evaluation_candidates(OWNER)
    assert candidate["scenario"]["probe_status"] == "passed"
    assert candidate["occurrence_count"] == 2 and candidate["review_status"] == "pending_review"
    assert exercise(candidate["synthetic_case"]["incident_probe"])
    assert "secret" not in str(candidate)


def test_late_edit_survives_write_failure(scope, local, monkeypatch):
    from backend.domains.vault.pages import foundation
    begin(scope, "Number the lists", "numbered", "page-1")
    path, _ = local
    changed = path.read_text() + "later"
    def fail(*args):
        path.write_text(changed)
        raise OSError("write interrupted")
    monkeypatch.setattr(foundation, "write_page_with_revision", fail)
    with pytest.raises(rel.UnverifiedWrite):
        page_format.format_page(path, "page-1", "numbered")
    assert path.read_text() == changed


@pytest.mark.parametrize("prompt", ["Create a poem about spring", "Crea un poema", "Crée un poème"])
def test_writing_not_a_mutation(scope, prompt):
    state = begin(scope, prompt)
    state.routine_family = routine_checks.family(prompt, {"mode": "action"})
    state.request_text = prompt
    answer = "Done!\n\nThe wind is warm,\nthe birds return."
    routine_checks.monitor(state, answer, {})
    assert routine_checks.checked_content(state, answer) == answer
    assert routine_checks.family("Crea una fitxa", {}) == "action"


@pytest.mark.parametrize("table", [False, True])
def test_bulk_abort_keeps_concurrent_edits(scope, local, monkeypatch, table):
    begin(scope, "Update row")
    check_abort(local, monkeypatch, table)


@pytest.mark.parametrize("table", [False, True])
def test_confirmation_worker_keeps_later_edits(scope, local, monkeypatch, table):
    from backend.agent.action_confirmations import confirmation_context
    assert not steps.active()
    with confirmation_context(**OWNER, role="editor", agent_id="a", session_id="s"):
        check_abort(local, monkeypatch, table)


def check_abort(local, monkeypatch, table):
    from backend.api import vault_routes
    from backend.domains.agent import gnosi_dispatch_rows as rows, gnosi_dispatch_tables as tables
    path, _ = local
    metadata, body = rows._parse(path)
    original = path.read_bytes()
    item = dict(id=metadata["id"], path=path, original=original, metadata=metadata,
                body=body, **rows._sidecar_snapshot(path, metadata["id"]))
    monkeypatch.setattr(vault_routes, "_create_page_version", lambda *args: path.write_bytes(original + b"later"))
    monkeypatch.setattr(vault_routes, "register_page_in_index", lambda *args: None)
    if table:
        _, result = tables._unlink_table_rows([item])
    else:
        result = rows._write_transaction([item], "conflict")
    assert result and result["rollback_failed_ids"] == [metadata["id"]]
    assert path.read_bytes() == original + b"later"


@pytest.mark.parametrize("table", [False, True])
@pytest.mark.parametrize("late", [False, True])
def test_bulk_availability_failure(scope, local, monkeypatch, table, late):
    from backend.api import vault_routes
    from backend.agent.action_confirmations import confirmation_context
    from backend.domains.agent import gnosi_dispatch_rows as rows, gnosi_dispatch_tables as tables
    items = []
    for key in ("one", "two"):
        path = local[0].with_name(key + ".md")
        path.write_text(f"---\nid: {key}\ntitle: Index\ntable_id: index\n---\n\n123")
        metadata, body = rows._parse(path)
        items.append(dict(id=key, path=path, original=path.read_bytes(), metadata=metadata,
                          body=body, **rows._sidecar_snapshot(path, key)))
    backed_up = []
    def backup(key, *args):
        backed_up.append(key)
        if key == "two":
            raise rel.MetadataUnavailable(path=path, reason="permission")
    monkeypatch.setattr(vault_routes, "_create_page_version", backup)
    monkeypatch.setattr(vault_routes, "register_page_in_index", lambda *args: None)
    if not late:
        access = turn_guards.os.access
        monkeypatch.setattr(turn_guards.os, "access", lambda p, *a, **kw: p != path and access(p, *a, **kw))
    with confirmation_context(**OWNER, role="editor", agent_id="a", session_id="s"):
        with pytest.raises(rel.MetadataUnavailable):
            if table:
                tables._unlink_table_rows(items)
            else:
                rows._write_transaction(items, "conflict")
    assert backed_up == (["one", "two"] if late else [])
    assert all(item["path"].read_bytes() == item["original"] for item in items)
