"""Model-free recovery using scoped SQLite stores, synthetic streams and disposable pages."""
import json
from uuid import uuid4

import pytest

from backend.domains.agent import recovery, routine_results
from backend.domains.agent.procedure_memory import options
from backend.domains.agent.routes.contracts import ChatRequest
from backend.domains.agent.routes.chat_stream_state import AgentStreamState
from backend.domains.agent.stream_protocol import encode_event
from backend.services import agent_steps as steps, agent_stream_journal as journal, agent_reliability
from backend.services.agent_execution_scope import execution_scope
from backend.services.agent_execution_models import ExecutionScope
from backend.services.workspace_service import WorkspaceContext
from backend.tests.test_local_page_format import PAGE, TABLE, local as local

OWNER = dict(vault_scope="v", user_id="u", workspace_id="w")
CHAT = steps.Scope.from_request(OWNER, "a", "a", "default")
REFS = [PAGE, dict(TABLE, scope={"view_id": "v1"})]


@pytest.fixture
def scope(local, tmp_path):
    with execution_scope(ExecutionScope(user_id="u", workspace_id="w", role="editor", vault_path=str(tmp_path)), origin="chat"):
        token = agent_reliability.current.set(None)
        try:
            yield WorkspaceContext("w", "u", "editor", tmp_path)
        finally:
            agent_reliability.current.reset(token)


def begin(scope, message, operation="", target="", **extra):
    request = ChatRequest(message=message, context_refs=REFS)
    state = AgentStreamState(0, 0, dict(mode="routine" if operation else "team", operation=operation,
                                       step_target=target, **extra), {}, uuid4().hex)
    steps.begin(state, request, "v", scope, "a", "default", "")
    agent_reliability.current.set(state.diagnostics)
    return state


def resume(text="Reprèn l’operació", refs=REFS, profile="a", session="default", excluded=False):
    request = ChatRequest(message=text, context_refs=refs, session_id=session)
    return options(request, excluded, OWNER, "a", profile)["format_command"]


@pytest.mark.parametrize("op", sorted(recovery.PAGE | recovery.PLAIN | recovery.TABLE))
def test_interrupted_before_result(scope, op):
    target = "page-1" if op in recovery.PAGE else "index" if op in recovery.TABLE else ""
    prompt = {"math": "Quant fan 8 + 5?", "tag": "Add tag #demo", "tagged": "Find notes tagged #demo"}.get(op, "query")
    begin(scope, prompt, op, target)
    cmd = resume()
    assert cmd.operation == ("check_tag" if op == "tag" else op)
    assert cmd.ref.get("ref", "") == target and cmd.reused
    if op in {"tag", "tagged"}:
        assert cmd.value == "demo" and "demo" not in str(steps.load(CHAT.chat, "recovery"))
    if op == "math":
        assert "13" in cmd.value
    if op in recovery.TABLE:
        assert cmd.ref["scope"]["view_id"] == "v1"
    assert resume(refs=[PAGE, TABLE]).operation == "recovery_missing"
    assert resume(profile="other").operation == resume(session="another").operation == "recovery_missing"
    assert resume(excluded=True).operation == "recovery_missing"


@pytest.mark.parametrize("stale", [False, True])
def test_tag_resume_only_if_still_pending(scope, local, stale):
    from backend.domains.agent.page_format import _read
    path, _ = local
    begin(scope, "Add tag #demo", "tag", "page-1")
    assert recovery.tag_ready("page-1", "demo", _read(path)[3])
    if stale:
        path.write_text(path.read_text() + "later")
    cmd = resume()
    assert cmd.operation == "tag"
    begin(scope, "Reprèn", cmd.operation, "page-1")
    result = routine_results.verified_tag(path, "page-1", [cmd.value])
    if stale:
        assert result["error"] == "conflict" and path.read_text().endswith("later")
    else:
        assert result["verified"] and resume().operation == "check_tag"
        assert path.read_text().count("demo") == 1


@pytest.mark.parametrize("phrase", ["Reprèn la tasca", "Reanuda la operación", "Resume the last request", "Reprends la tâche"])
def test_encrypted_replay(scope, phrase):
    state = begin(scope, "Tradueix el text")
    item = steps.load(CHAT.chat, "recovery")
    payload = dict(type="message", role="ai", content="Saved translation", evidence_security={"status": "clear"})
    def emit(n, **kwargs):
        journal.append(state.trace_id, item["stream"], n,
                       encode_event({**payload, **kwargs}, stream_id=state.trace_id, trace_id=state.trace_id, sequence=n))
    emit(1)
    cmd = resume(phrase)
    begin(scope, phrase, cmd.operation)
    text, limited = recovery.result(cmd)
    assert not limited and "Saved translation" in text
    assert "Saved translation" not in str(item)
    emit(2, evidence_security={"status": "tainted"})
    assert recovery.result(cmd)[1]
    emit(3, verification={"status": "limited"})
    assert recovery.result(cmd)[1]
    begin(scope, "New turn")
    assert recovery.result(cmd)[1]


def test_no_stale_or_unauthorized_replay(scope):
    begin(scope, "Restricted", recovery_excluded=True)
    assert resume().operation == "recovery_missing"
    begin(scope, "Current")
    with execution_scope(ExecutionScope(user_id="u", workspace_id="w", role="viewer", vault_path=str(scope.vault_path))):
        assert resume().operation == "recovery_missing"
    assert not recovery.language("No reprenguis l’operació")
    assert not recovery.language("Resume the operation and delete a page")


def test_progress_does_not_repeat_writes(scope):
    begin(scope, "Create a note and two rows")
    for tool, identifier in (("create_page", "p"), ("create_table_row", "r"), ("create_table_row", "r2")):
        slot = steps.reserve_creation(tool, identifier)
        steps.created(slot, identifier)
        steps.created(slot, identifier)
    steps.reserve_creation("create_page", "uncertain")
    cmd = resume()
    assert not cmd.tool
    begin(scope, "Reprèn", cmd.operation)
    text, limited = recovery.result(cmd)
    assert limited and "Notes creades · 1" in text and "Files o tasques creades · 2" in text


def test_format_resume_without_refs_and_with_different_page(scope):
    state = begin(scope, "Numera les llistes i posa els títols en negreta", "numbered_bold", "page-1")
    with steps.transaction() as db:
        steps.put(db, CHAT.chat, "edit", {"kind": "sequence", "page": "page-1", "trace": state.trace_id, "step": 1})
    assert resume(refs=[]).page_id == resume(refs=[PAGE]).page_id == "page-1"
    assert resume(refs=[dict(PAGE, ref="other")]).operation == "recovery_missing"
    assert resume(refs=[PAGE, PAGE]).operation == "recovery_missing"
    with steps.transaction() as db:
        db.execute("DELETE FROM agent_steps WHERE slot='recovery'")
    assert resume(refs=[]).page_id == "page-1"


@pytest.mark.parametrize("uncertain", [False, True])
def test_mixed_response_and_saved_steps(scope, uncertain):
    state = begin(scope, "Summarize and create a note")
    steps.created(steps.reserve_creation("create_page", "p"), "p")
    if uncertain:
        steps.reserve_creation("create_table_row", "unknown")
    item = steps.load(CHAT.chat, "recovery")
    payload = dict(type="message", role="ai", content="Saved summary", verification={"status": "passed"})
    journal.append(state.trace_id, item["stream"], 1,
                   encode_event(payload, stream_id=state.trace_id, trace_id=state.trace_id, sequence=1))
    cmd = resume()
    begin(scope, "Reprèn", cmd.operation)
    text, limited = recovery.result(cmd)
    assert "Notes creades · 1" in text
    assert ("Saved summary" in text) is not uncertain
    assert limited is uncertain
