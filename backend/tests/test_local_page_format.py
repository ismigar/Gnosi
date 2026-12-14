"""Replays of formatting turns against disposable pages, without a model."""
import asyncio
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from langchain_core.messages import HumanMessage

from backend.domains.agent import page_format
from backend.domains.agent.format_commands import COMMANDS, apply_format_plan, chat_format_options, parse_command
from backend.domains.agent.routes import workflow
from backend.domains.agent.routes.contracts import ChatRequest
from backend.services.context_vars import active_vault_path
from backend.services.gnosi_ai_contributions import core_gnosi_registrations

PAGE = {"type": "page", "id": "vault-page:page-1", "ref": "page-1"}
TABLE = {"type": "table", "id": "vault-table:index", "ref": "index"}
REQUEST = "Fes que les llistes siguin numerades"
BODY = "## A\n\n- **Primera** [[n|Nota]] · [p. 6](gnosi-cite:?p=6)\n- Segona\n\n## B\n\n- Tercera\n"
NUMBERED = "## A\n\n1. **Primera** [[n|Nota]] · [p. 6](gnosi-cite:?p=6)\n2. Segona\n\n## B\n\n1. Tercera\n"


@pytest.fixture
def local(tmp_path, monkeypatch, isolated_validation_runtime):
    path = tmp_path / "Example.md"
    path.write_text("---\nid: page-1\ntitle: Index\n---\n\n" + BODY)
    monkeypatch.setattr("backend.domains.agent.gnosi_vault_tools._resolve_page", lambda _: path)
    descriptor, handler = next((d, h) for d, h in core_gnosi_registrations() if d.id == "core.gnosi.replace-in-page")
    runtime = SimpleNamespace(tools=[handler], tool_descriptors=[descriptor], active_skill_ids=["core.gnosi-vault"])
    monkeypatch.setattr(workflow, "prepare_agent_runtime", lambda *a, **k: ({}, {"id": "principal", "team": {"enabled": True}}, runtime))
    monkeypatch.setattr(workflow, "create_agent_workflow", Mock(side_effect=AssertionError("model selection")))
    token = active_vault_path.set(tmp_path)
    try:
        yield path, runtime
    finally:
        active_vault_path.reset(token)


async def run_turn(message=REQUEST, refs=(PAGE, TABLE), role="editor"):
    req = ChatRequest(message=message, context_refs=list(refs))
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(mcp_client=object())))
    graph, selection = await workflow.get_agent_workflow(
        request, "principal", user_message=message, turn_context_refs=list(refs), **chat_format_options(req, False))
    plan = {}
    apply_format_plan(plan, selection)
    assert plan["budgets"]["max_model_calls"] == 0
    return (await graph.compile().ainvoke({
        "user_request": message, "messages": [HumanMessage(content=message)],
        "turn_authorized_tool_names": selection["turn_grant_tool_names"],
        "active_skill_ids": selection["active_skill_ids"], "current_user_role": role, "turn_plan": plan,
    }))["messages"]


@pytest.mark.parametrize("message", [REQUEST, "Haz qie la lista de notas sea numerada", "Numera les llistes.",
                                      "Please number the lists!", "Numérote les listes"])
def test_real_turns_do_not_call_models_or_inventory(local, message):
    path, _ = local
    expected = NUMBERED
    if message.startswith("Haz qie"):
        path.write_text(path.read_text().split("## B")[0].replace("## A", "## Notas"))
        expected = NUMBERED.split("## B")[0].replace("## A", "## Notas")
    messages = asyncio.run(run_turn(message))
    assert messages[-1].additional_kwargs["gnosi_verification"]["status"] == "passed", messages
    assert path.read_text().endswith(expected)
    assert [m.name for m in messages if m.type == "tool"] == ["replace_in_page"]
    stamp = path.stat().st_mtime_ns
    repeated = asyncio.run(run_turn(message))
    assert repeated[-1].additional_kwargs["gnosi_verification"]["status"] == "passed"
    assert path.stat().st_mtime_ns == stamp


@pytest.mark.parametrize("text", ["No numeris la llista", "Fes que les llistes siguin numerades?",
    "Fes la llista numerada i esborra la pàgina", "Number the lists in my other page", "Llista les notes",
    "“Numera les llistes”", "Si us plau, no numeris la llista", "Tradueix: numera les llistes"])
def test_no_implicit_authority(text):
    assert parse_command(text, [PAGE]) is None


@pytest.mark.parametrize("refs,role", [([], "editor"), ([PAGE, dict(PAGE, ref="other")], "editor"),
                                      ([PAGE], "viewer"), ([dict(PAGE, ref="wrong-id")], "editor")])
def test_no_writes_without_unique_matching_id_and_access(local, refs, role):
    path, _ = local
    original = path.read_bytes()
    result = asyncio.run(run_turn(refs=refs, role=role))
    assert result[-1].additional_kwargs["gnosi_verification"]["status"] == "limited"
    assert path.read_bytes() == original


def test_read_back_failure_never_claims_success_or_rewrites(local, monkeypatch):
    save = Mock(wraps=page_format._write_page)
    monkeypatch.setattr(page_format, "_write_page", save)
    monkeypatch.setattr(page_format, "_verify", lambda *args: False)
    result = asyncio.run(run_turn())
    assert result[-1].additional_kwargs["gnosi_verification"]["limitations"] == ["format_verification"]
    assert save.call_count == 1


def test_markdown_boundaries():
    code = "\n\n~~~md\n- **Code**\n~~~\n\n    - Sample\n\n- [ ] Task\n"
    assert page_format.transform("- A\n  - B\n- C" + code, "numbered")[0] == "1. A\n   1. B\n2. C" + code
    assert page_format.transform(NUMBERED, "bullet")[0] == BODY
    assert page_format.transform(BODY, "h3")[0] == BODY.replace("##", "###")
    assert page_format.transform(BODY, "bold_headings")[0] == BODY.replace("## A", "## **A**").replace("## B", "## **B**")
    assert page_format.transform(BODY, "numbered_strip")[0] == (
        NUMBERED.replace("**", "").replace("## A", "## **A**").replace("## B", "## **B**"))


@pytest.mark.parametrize("operation", COMMANDS)
def test_supported_replays(operation):
    for message in COMMANDS[operation]:
        assert parse_command(message, [PAGE]).operation == operation


def test_failed_readback_creates_anonymous_runnable_regression(tmp_path, monkeypatch):
    from backend.services import agent_quality_telemetry as telemetry
    from backend.agent.evals.runner import run_evaluations
    monkeypatch.setattr(telemetry, "resolve_data_dir", lambda **kwargs: tmp_path)
    scope = {"vault_scope": "v", "workspace_id": "w", "user_id": "u"}
    def record(turn, op, ok):
        telemetry.record_quality_signal(scope, agent_id="a", session_id="secret-session", turn_id=turn,
            signal="turn", language="ca", mode="action", domains=["vault"], route="Brain",
            output_strategy="format_" + op, required_tool="replace_in_page",
            verification_status="passed" if ok else "limited", limitations=[] if ok else ["format_verification"])
    record("1", "numbered", True)
    record("2", "numbered", False)
    record("3", "bullet", False)
    candidates = telemetry.list_evaluation_candidates(scope)
    assert {item["scenario"]["error_code"] for item in candidates} == {"format_regression", "format_unverified"}
    assert "secret-session" not in str(candidates)
    assert run_evaluations([item["synthetic_case"] for item in candidates])["score"] == 1


def test_transient_read_retries_without_second_save(local, monkeypatch):
    read = page_format._read
    def flaky(path):
        if reads.call_count == 3:
            raise OSError("transient read")
        return read(path)
    reads = Mock(side_effect=flaky)
    save = Mock(wraps=page_format._write_page)
    monkeypatch.setattr(page_format, "_read", reads)
    monkeypatch.setattr(page_format, "_write_page", save)
    messages = asyncio.run(run_turn())
    assert messages[-1].additional_kwargs["gnosi_verification"]["status"] == "passed"
    assert reads.call_count == 4 and save.call_count == 1


@pytest.mark.parametrize("prompt,calls", [(REQUEST, 1), ("Quant fan 8 + 5?", 0), ("List the headings", 1), ("Add tag #demo", 1)])
def test_chat_stream_with_real_policy_and_checkpoints(local, monkeypatch, tmp_path, prompt, calls):
    import json
    from unittest.mock import AsyncMock
    from backend.domains.agent.routes import chat_route, learning_context
    from backend.services import agent_execution, agent_skill_catalog, principal_agent_migration
    from backend.services.agent_execution_models import ExecutionScope
    from backend.services.agent_execution_scope import execution_scope
    from backend.services.workspace_service import WorkspaceContext
    from backend.config import app_config
    from backend.api import vault_routes  # noqa: F401 - load the actual routes before isolating settings

    path, runtime = local
    from backend.domains.vault.history.repository import HistoryRepository
    monkeypatch.setattr(vault_routes, "_create_page_version",
                        lambda page, p, force: HistoryRepository(tmp_path).create_file_version(page, p, force=force))
    monkeypatch.setattr("backend.domains.agent.gnosi_confirmations._resolve_page", lambda _: path)
    monkeypatch.setattr("backend.agent.vault_tools._resolve_page_path", lambda _: path)
    for d, h in core_gnosi_registrations():
        if h.name in {"read_page", "add_tags", "restore_page_version"}:
            runtime.tools.append(h)
            runtime.tool_descriptors.append(d)
    profile = {"id": "principal", "name": "Assistant", "team": {"enabled": True},
               "skill_ids": runtime.active_skill_ids, "_execution_detailed_persona": ""}
    config = {"agents": [profile], "active_agent_id": "principal"}
    monkeypatch.setattr(workflow, "prepare_agent_runtime", lambda *a, **k: (config, profile, runtime))
    monkeypatch.setattr(principal_agent_migration, "ensure_migrated", lambda: config)
    monkeypatch.setattr(app_config, "load_params", lambda **k: SimpleNamespace(ai=config, paths={}))
    monkeypatch.setattr(agent_skill_catalog, "resolve_agent_runtime", lambda *a, **k: runtime)
    monkeypatch.setattr(chat_route, "_vault_scope", lambda: (tmp_path, "test"))
    monkeypatch.setattr(chat_route, "cfg", SimpleNamespace(paths={"CHECKPOINTS": tmp_path}))
    monkeypatch.setattr(learning_context, "prepare_learning_context", lambda *a, **k: ("", [], "", None))
    monkeypatch.setattr(agent_execution, "revalidate_scope", lambda _: None)
    monkeypatch.setattr(agent_execution, "revalidate_scope_async", AsyncMock())
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace()), headers={}, is_disconnected=AsyncMock(return_value=False))
    scope = ExecutionScope(user_id="u", workspace_id="w", role="editor", vault_path=str(tmp_path))

    async def stream(text=prompt):
        with execution_scope(scope, origin="chat"):
            response = await chat_route.chat_endpoint(request, ChatRequest(
                agent_id="principal", message=text, context_refs=[PAGE, TABLE]), WorkspaceContext("w", "u", "editor", tmp_path))
            return [json.loads(chunk) async for chunk in response.body_iterator]

    events = asyncio.run(stream())
    if prompt == REQUEST:
        assert path.read_text().endswith(NUMBERED), events
        undo = asyncio.run(stream("Desfés l’últim canvi"))
        assert any("confirmation" in e["type"] for e in undo), undo
        assert path.read_text().endswith(NUMBERED)
    elif prompt.startswith("Add tag"):
        assert "demo" in path.read_text(), events
    else:
        assert path.read_text().endswith(BODY), events
    metrics = next(event for event in events if event["type"] == "turn_metrics")
    assert metrics["model_calls"] == 0 and metrics["tool_calls"] == calls and metrics["estimated_cost_usd"] == 0
    assert next(event for event in events if event["type"] == "message")["verification"]["status"] == "passed"

    if prompt != REQUEST:
        before = path.read_bytes()
        restored = asyncio.run(stream("Reprèn l’operació"))
        timing = next(e for e in restored if e["type"] == "turn_metrics")
        assert timing["model_calls"] == timing["estimated_cost_usd"] == 0
        assert timing["tool_calls"] == calls, restored
        recovered = next(e for e in restored if e["type"] == "message")
        assert recovered["verification"]["status"] == "passed", restored
        assert path.read_bytes() == before
        if prompt.startswith("Add tag"):
            assert "ja desada" in recovered["content"]
        elif prompt.startswith("Quant"):
            assert "13" in recovered["content"]
    if prompt == "List the headings":
        import errno
        from backend.agent import vault_tools
        from backend.services.agent_quality_telemetry import quality_dashboard
        read = vault_tools._read_text_prefix
        attempts = []
        def flaky(*args):
            attempts.append(True)
            if len(attempts) == 1:
                raise OSError(errno.EBUSY, "busy")
            return read(*args)
        monkeypatch.setattr(vault_tools, "_read_text_prefix", flaky)
        replay = asyncio.run(stream("Show the headings"))
        assert next(e for e in replay if e["type"] == "turn_metrics")["model_calls"] == 0
        assert next(e for e in replay if e["type"] == "message")["verification"]["status"] == "passed"
        report = quality_dashboard({"vault_scope": "test", "workspace_id": "w", "user_id": "u"})["reliability"]
        assert report["reused"] == 2 and report["recovered"] == 1, report
        assert len(attempts) == 2
        for phrase, count in [("Fes el mateix", 1), ("Ara amb aquesta", 1),
                              ("Quan digui «esquema ràpid», vull dir «llista els encapçalaments»", 0),
                              ("Esquema ràpid", 1), ("Oblida «esquema ràpid»", 0)]:
            follow = asyncio.run(stream(phrase))
            metrics = next(e for e in follow if e["type"] == "turn_metrics")
            assert metrics["model_calls"] == 0 and metrics["tool_calls"] == count, follow
            assert next(e for e in follow if e["type"] == "message")["verification"]["status"] == "passed", follow

        # Both immediate reads fail. The same turn continues without a second tool call.
        delayed = Mock(side_effect=[OSError(errno.EBUSY, "sync"), OSError(errno.EBUSY, "sync"), read(path, 5000, tmp_path)])
        monkeypatch.setattr(vault_tools, "_read_text_prefix", delayed)
        automatic = asyncio.run(stream("List the headings"))
        assert delayed.call_count == 3
        assert "A\nB" in next(e for e in automatic if e["type"] == "message")["content"]
        timing = next(e for e in automatic if e["type"] == "turn_metrics")
        assert timing["model_calls"] == timing["estimated_cost_usd"] == 0 and timing["tool_calls"] == 1

        # The tool succeeded but the checkpoint failed before the assistant message.
        from backend.domains.agent.routes import chat_stream_updates
        original_node = chat_stream_updates._node_events
        def fail_checkpoint(node, *args, **kwargs):
            if node == "verify_local":
                raise OSError(errno.EBUSY, "checkpoint")
            return original_node(node, *args, **kwargs)
        with monkeypatch.context() as patch:
            once = Mock(wraps=read)
            patch.setattr(vault_tools, "_read_text_prefix", once)
            patch.setattr(chat_stream_updates, "_node_events", fail_checkpoint)
            restored = asyncio.run(stream("List the headings"))
            assert not any(e["type"] == "error" for e in restored), restored
            assert once.call_count == 1 and sum(e["type"] == "message" for e in restored) == 1
            assert "A\nB" in next(e for e in restored if e["type"] == "message")["content"]
            assert next(e for e in restored if e["type"] == "turn_metrics")["model_calls"] == 0

        def interrupted(*args):
            raise OSError(errno.EBUSY, "unavailable")

        monkeypatch.setattr(vault_tools, "_read_text_prefix", interrupted)
        failed = asyncio.run(stream("List the headings"))
        assert not any(e.get("verification", {}).get("status") == "passed" for e in failed if e.get("verification"))
        monkeypatch.setattr(vault_tools, "_read_text_prefix", read)
        resumed = asyncio.run(stream("Reprèn la tasca"))
        assert "A\nB" in next(e for e in resumed if e["type"] == "message")["content"], resumed
        timing = next(e for e in resumed if e["type"] == "turn_metrics")
        assert timing["model_calls"] == timing["estimated_cost_usd"] == 0 and timing["tool_calls"] == 1


def test_concurrent_edits_block_commit(local, monkeypatch):
    path, _ = local
    read = page_format._read
    def race(page):
        if reads.call_count == 2:
            path.write_text(path.read_text().replace("Segona", "Concurrent"))
        return read(page)
    reads = Mock(side_effect=race)
    monkeypatch.setattr(page_format, "_read", reads)
    result = asyncio.run(run_turn())
    assert result[-1].additional_kwargs["gnosi_verification"]["limitations"] == ["format_conflict"]
    assert path.read_text().endswith(BODY.replace("Segona", "Concurrent"))


def test_unavailable_tool_never_falls_back_to_provider(local):
    path, runtime = local
    runtime.tools = runtime.tool_descriptors = []
    result = asyncio.run(run_turn())
    assert result[-1].additional_kwargs["gnosi_verification"]["limitations"] == ["format_access"]
    assert path.read_text().endswith(BODY)


def test_combined_heading_and_list_replay(local):
    path, _ = local
    path.write_text(path.read_text().split("## B")[0])
    result = asyncio.run(run_turn("Deixa en negra només els títols i fes la llista numerada."))
    assert result[-1].additional_kwargs["gnosi_verification"]["status"] == "passed"
    assert path.read_text().endswith(NUMBERED.split("## B")[0].replace("**", "").replace("## A", "## **A**"))


@pytest.mark.parametrize("message", ["Haz que la lista de notas sea numerada", "Numera la llista", "Number the list"])
def test_singular_scope_cannot_expand_to_other_lists(local, message):
    path, _ = local
    path.write_text(path.read_text().replace("## A", "## Notas").replace("## B", "## Artículos"))
    before = path.read_bytes()
    messages = asyncio.run(run_turn(message))
    assert messages[-1].additional_kwargs["gnosi_verification"]["limitations"] == ["format_ambiguous"]
    assert path.read_bytes() == before


def test_replay_detects_broken_readback(monkeypatch):
    from backend.agent.evals.page_format import sample
    from backend.agent.evals.runner import run_evaluations
    monkeypatch.setattr(page_format, "_verify", lambda *args: False)
    report = run_evaluations([dict(id="readback", **sample("numbered", "ca"))])
    assert report["score"] == 0
    assert report["results"][0]["failures"][0]["verified"] is False


@pytest.mark.parametrize("message", ["Haz que la lista de notas sea numerada", "Numera la llista de notes",
                                     "Haz qie la lista de notas sea numerada", "Numera les llistes de notes"])
def test_notes_qualifier_never_edits_unrelated_sole_list(local, message):
    path, _ = local
    path.write_text(path.read_text().replace(BODY, "## Notas\n\nSin notas.\n\n## Artículos\n\n- B\n"))
    before = path.read_bytes()
    messages = asyncio.run(run_turn(message))
    assert messages[-1].additional_kwargs["gnosi_verification"]["limitations"] == ["format_ambiguous"]
    assert path.read_bytes() == before


@pytest.mark.parametrize("body", [
    "## Articles\n\n> ## Notes\n> Empty.\n\n- A\n",
    "## Articles\n\n> ## Notes\n\n- A\n",
    "## Notes\n\n> - A\n",
    "## Notes\n\nArticles:\n\n- A\n",
])
def test_notes_scope_cannot_cross_containers_or_intervening_blocks(local, body):
    path, _ = local
    path.write_text(path.read_text().replace(BODY, body))
    before = path.read_bytes()
    messages = asyncio.run(run_turn("Numera la llista de notes"))
    assert messages[-1].additional_kwargs["gnosi_verification"]["status"] == "limited"
    assert path.read_bytes() == before
