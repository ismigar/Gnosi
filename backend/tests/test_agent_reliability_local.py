"""Integration boundaries with synthetic requests, real permissions and isolated storage."""
import errno
import json
from unittest.mock import Mock

import pytest

from backend.domains.agent import gnosi_mutation, gnosi_vault_tools
from backend.domains.agent.procedure_memory import options
from backend.domains.agent.routes.chat_stream_state import AgentStreamState
from backend.domains.agent.routes.contracts import ChatRequest
from backend.services import agent_quality_telemetry as telemetry, agent_reliability as rel
from backend.tests.test_local_page_format import PAGE, local as local

SCOPE = {"vault_scope": "v", "workspace_id": "w", "user_id": "u"}


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(telemetry, "resolve_data_dir", lambda **kwargs: tmp_path / "signals")
    trace = rel.Diagnostics()
    token = rel.current.set(trace)
    try:
        yield trace
    finally:
        rel.current.reset(token)


def _event(n, status, *, role="editor", tool="read_page", profile="a", op="local_headings", provider="local"):
    request = ChatRequest(message="secret phrase", profile_id=profile, context_refs=[PAGE])
    state = AgentStreamState(0, 0, {"mode": "routine", "model": "secret model", "provider": provider,
        "context_refs": [PAGE], "tools": [{"name": tool, "minimum_role": "editor"}]},
        {"required_tool": tool}, "trace")
    state.diagnostics = rel.preflight(state, request, role, "a")
    state.quality_verification = {"status": status}
    telemetry.record_quality_signal(SCOPE, agent_id="a", session_id="s", turn_id=str(n),
        signal="turn", verification_status=status, output_strategy=op,
        required_tool=tool, diagnostics=rel.snapshot(state))


def test_reuse_only_after_verified_same_agent_scope_with_new_target(isolated):
    page = dict(PAGE, id="page:new", ref="new")
    request = ChatRequest(message="Mostra els encapçalaments", context_refs=[page])
    assert not options(request, False, SCOPE, "a", "a")
    _event(1, "passed")
    cmd = options(request, False, SCOPE, "a", "a")["format_command"]
    assert cmd.reused and cmd.arguments() == {"page_id_or_title": "new"}
    assert not options(request, False, SCOPE, "a", "other")
    assert not options(request, False, dict(SCOPE, user_id="other"), "a", "a")
    assert not options(request, True, SCOPE, "a", "a")
    assert not options(request.model_copy(update={"message": "No mostris els encapçalaments"}), False, SCOPE, "a", "a")
    _event(2, "limited")
    assert not options(request, False, SCOPE, "a", "a")


def test_scope_and_permission_preflight(isolated):
    request = ChatRequest(message="Add tag #demo")
    cmd = options(request, False, SCOPE, "a", "a")["format_command"]
    assert cmd.ref == {}
    state = AgentStreamState(0, 0, {"mode": "routine", "missing_scope": True}, {"required_tool": "add_tags"}, "trace")
    state.diagnostics = rel.preflight(state, request, "viewer", "a")
    assert "source" in rel.preflight_reply(state)
    state.llm_selection = {"mode": "routine", "tools": [{"name": "add_tags", "minimum_role": "editor"}],
                           "connector_health": [{"status": "disconnected"}]}
    state.diagnostics = rel.preflight(state, request, "viewer", "a")
    assert rel.preflight_reply(state)
    assert state.diagnostics.flags == {"permission", "connector"}


def test_diagnostics_scoped_and_exclude_raw_input(isolated):
    _event(1, "passed")
    _event(2, "limited", role="viewer", provider="changed")
    _event(3, "limited", profile="other")
    telemetry.record_quality_signal(SCOPE, agent_id="a", session_id="s", turn_id="1", signal="feedback", rating="up")
    data = telemetry.quality_dashboard(SCOPE)["reliability"]
    assert data["current"] == {"ok": 1, "total": 3, "limited": 2, "unknown": 0, "errors": 0}
    assert data["recent"][1]["changed"] == ["provider", "permissions"]
    assert data["recent"][0]["compared"] is False
    assert data["causes"]["permission"] == 1
    assert not telemetry.quality_dashboard(dict(SCOPE, workspace_id="w2"))["reliability"]["recent"]
    with telemetry._database_connection() as db:
        diagnostics = str([x[0] for x in db.execute("SELECT diagnostics_json FROM agent_quality_events")])
    assert "secret" not in diagnostics and "page-1" not in diagnostics


def test_recover_only_transient_reads(isolated):
    read = Mock(side_effect=[OSError(errno.EBUSY, "busy"), "ok"])
    assert rel.read_once_more(read) == "ok" and read.call_count == 2
    assert "recovered" in isolated.flags
    for exc in (PermissionError(), rel.MetadataUnavailable(reason="permission")):
        denied = Mock(side_effect=exc)
        with pytest.raises(type(exc)):
            rel.read_once_more(denied)
        denied.assert_called_once()


def test_save_checked_once_and_no_retry_after_failed_commit(local, isolated, monkeypatch):
    path, _ = local
    save = Mock()
    monkeypatch.setattr(gnosi_mutation, "_write_page", save)
    with pytest.raises(rel.UnverifiedWrite):
        gnosi_vault_tools.update_page.invoke({"page_id_or_title": "page-1", "properties": {"status": "done"}})
    assert save.call_count == 1 and isolated.stopped
    assert "done" not in path.read_text()
    with pytest.raises(rel.UnverifiedWrite):
        rel.model_attempt(None, [], None)


def test_real_row_and_page_readback(local, isolated):
    path, _ = local
    path.write_text(path.read_text().replace("title: Index", "title: Index\ntable_id: demo"))
    result = gnosi_vault_tools.update_table_row.invoke({"row_id_or_title": "page-1", "properties": {"status": "done"}})
    assert json.loads(result)["status"] == "updated"
    assert "write_verified" in isolated.flags and "status: done" in path.read_text()
    result = gnosi_vault_tools.append_to_page.invoke({"page_id_or_title": "page-1", "content": "Final"})
    assert json.loads(result)["status"] == "appended" and path.read_text().endswith("Final")


def test_two_windows_and_failure_phase():
    rows = [{"signal": "turn", "verification_status": "checked", "error_code": "", "agent_hash": "a",
             "output_strategy": "routine_analysis", "required_tool": None, "mode": "analysis",
             "diagnostics_json": '{"profile":"p","stage":"model"}', "updated_at": i} for i in range(55)]
    rows[-1].update(signal="error", error_code="agent_turn_timeout")
    data = rel.report(reversed(rows))
    assert data["current"]["ok"] == 49 and data["previous"]["ok"] == 5
    assert data["recent"][0]["phase"] == "model" and data["causes"] == {"timeout": 1}


@pytest.mark.parametrize("target", ["update_page", "update_table_row"])
@pytest.mark.parametrize("stored", ["Status", "fld_status", "Stage"])
def test_typed_patch_and_canonical_storage(local, monkeypatch, isolated, target, stored):
    from dataclasses import replace
    from backend.api import vault_routes  # noqa: F401
    from backend.domains.vault.pages import foundation
    path, _ = local
    path.write_text(path.read_text().replace("title: Index", "title: Index\ntable_id: demo\nx: 1\nnested: [{flag: 1}]\nStatus: old"))
    schema = {"id": "demo", "properties": [{"name": "Status", "id": "fld_status", "type": "text", "aliases": ["Stage"]}]}
    monkeypatch.setattr(foundation, "_PAGE_MARKDOWN_WRITER_DEPENDENCIES", replace(
        foundation._PAGE_MARKDOWN_WRITER_DEPENDENCIES, table_by_id=lambda _: schema))
    key = "page_id_or_title" if target == "update_page" else "row_id_or_title"
    tool = getattr(gnosi_vault_tools, target)
    tool.invoke({key: "page-1", "properties": {"x": True, "nested": [{"flag": True}]}})
    data, _ = gnosi_mutation._checked_read(path)
    assert data["x"] is True and data["nested"][0]["flag"] is True
    path.write_text(path.read_text().replace("Status: old", stored + ": old"))
    tool.invoke({key: "page-1", "properties": {"fld_status": "done"}})
    assert "Status: done" in path.read_text() and "fld_status" not in path.read_text() and "Stage:" not in path.read_text()
    before = path.read_bytes()
    with pytest.raises(gnosi_mutation.ActionConflictError):
        tool.invoke({key: "page-1", "properties": {"fld_status": "A", "Status": "B"}})
    assert path.read_bytes() == before


def test_nested_type_change_detected_on_readback(local, monkeypatch, isolated):
    path, _ = local
    write = gnosi_mutation._write_page
    def changed(page, meta, body):
        write(page, {**meta, "nested": [{"flag": 1}]}, body)
    monkeypatch.setattr(gnosi_mutation, "_write_page", changed)
    with pytest.raises(rel.UnverifiedWrite):
        gnosi_vault_tools.update_page.invoke({"page_id_or_title": "page-1", "properties": {"nested": [{"flag": True}]}})
    assert isolated.stopped and "flag: 1" in path.read_text()
