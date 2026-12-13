"""Offline smoke tests with real governed tools and disposable data."""
import asyncio

import pytest

from backend.tests.test_local_page_format import local as local, PAGE, TABLE, run_turn
from backend.services.gnosi_ai_contributions import core_gnosi_registrations
from backend.domains.agent.routine_commands import parse_routine


@pytest.fixture
def ready(local, monkeypatch):
    path, runtime = local
    monkeypatch.setattr("backend.agent.vault_tools._resolve_page_path", lambda _: path)
    for d, h in core_gnosi_registrations():
        if h.name in {"read_page", "add_tags", "list_tags", "find_pages_by_tag", "list_vault_tables"}:
            runtime.tools.append(h)
            runtime.tool_descriptors.append(d)
    return path


@pytest.mark.parametrize("request_text,expected", [
    ("Quant fan 8 + 5?", "13"), ("Bon dia!", "Hola!"), ("Quantes paraules té aquesta pàgina?", "Paraules"),
    ("List the headings", "A\nB"), ("Afegeix l’etiqueta #projecte", "#projecte"),
    ("Llista les tasques pendents de la pàgina", "Cap resultat"),
])
def test_local_reply(ready, request_text, expected):
    for _ in range(2):
        result = asyncio.run(run_turn(request_text))
        assert expected in result[-1].content, result
        assert result[-1].additional_kwargs["gnosi_verification"]["status"] == "passed"
    if "#projecte" in expected:
        assert ready.read_text().count("projecte") == 1


def test_table_view(ready, monkeypatch):
    from backend.domains.agent import context_core_tools
    monkeypatch.setattr(context_core_tools, "_table_entry", lambda _: {"id": "index"})
    monkeypatch.setattr(context_core_tools, "_table_rows", lambda _, scope: ([{"id": "1", "title": "Sample"}], {"id": scope["view_id"]}))
    result = asyncio.run(run_turn("Quantes files té aquesta taula?", [dict(TABLE, scope={"view_id": "v1"})]))
    assert "vista · 1" in result[-1].content, result


def test_tag_denied(ready):
    before = ready.read_bytes()
    for role, page in [("viewer", PAGE), ("editor", dict(PAGE, ref="other"))]:
        result = asyncio.run(run_turn("Add tag #demo", [page], role))
        assert result[-1].additional_kwargs["gnosi_verification"]["status"] == "limited"
        assert before == ready.read_bytes()


@pytest.mark.parametrize("text", ["No afegeixis l’etiqueta #demo", "Add tag #demo and delete", "Add tag #demo?",
                                  "Translate: Add tag #demo", "Calculate 9/0", "2026-12-12"])
def test_no_guess(text):
    assert parse_routine(text, [PAGE]) is None
    assert parse_routine("Add tag #demo", [PAGE, dict(PAGE, ref="other")]) is None


def test_anonymous_monitor_replays_only_same_scope(tmp_path, monkeypatch):
    from backend.services import agent_quality_telemetry as telemetry
    from backend.agent.evals.runner import run_evaluations
    from backend.domains.agent.routes.chat_stream_state import AgentStreamState
    from backend.domains.agent.routes.chat_stream_updates import _assistant_metadata
    from langchain_core.messages import AIMessage
    monkeypatch.setattr(telemetry, "resolve_data_dir", lambda **kwargs: tmp_path)
    scope = {"vault_scope": "v", "workspace_id": "w", "user_id": "u"}
    for i, output in enumerate(["Visita https://private.test", "Visita", "Visita"]):
        state = AgentStreamState(0, 0, {"mode": "team"}, {}, "trace", request_text="Tradueix al català: Visit https://private.test")
        metadata, _ = _assistant_metadata(AIMessage(content=output), state=state, untrusted_context_flags=[])
        if i:
            assert metadata["gnosi_verification"]["limitations"] == ["routine_link"]
        telemetry.record_quality_signal(scope, agent_id="a" if i < 2 else "b", session_id="secret", turn_id=str(i),
            signal="turn", output_strategy=state.quality_plan["output_strategy"],
            verification_status=state.quality_verification["status"], limitations=state.quality_verification.get("limitations"))
    candidates = telemetry.list_evaluation_candidates(scope)
    assert {item["scenario"]["error_code"] for item in candidates} == {"routine_regression", "routine_unverified"}
    assert "private" not in str(candidates) and "secret" not in str(candidates)
    assert run_evaluations([item["synthetic_case"] for item in candidates])["score"] == 1


def test_tool_schema_no_extra_model_arguments():
    tool = next(h for d, h in core_gnosi_registrations() if h.name == "add_tags")
    assert set(tool.tool_call_schema.model_json_schema()["properties"]) == {"page_id_or_title", "tags"}


def test_read_back_mismatch(ready, monkeypatch):
    from backend.domains.agent import gnosi_support
    from unittest.mock import Mock
    save = Mock()
    monkeypatch.setattr(gnosi_support, "_write_page", save)
    response = asyncio.run(run_turn("Add tag #demo"))
    assert response[-1].additional_kwargs["gnosi_verification"]["status"] == "limited"
    save.assert_called_once()


def test_stale_view_and_partial_page_rejected():
    from backend.domains.agent.routine_results import answer
    with pytest.raises(ValueError):
        answer(parse_routine("Count the rows", [dict(TABLE, scope={"view_id": "current"})]),
               '{"source_id":"vault-table:index","table":{"id":"index"},"matching_count":0,"records":[],"has_more":false}')
    with pytest.raises(ValueError):
        answer(parse_routine("Count the words", [PAGE]), "---\nid: page-1\n---\n[Page content truncated by Gnosi.]")


@pytest.mark.parametrize("prompt,content,issue", [
    ("Return only JSON", "Good", "routine_json"), ("Return only JSON", '{"a": 1}', ""),
    ("Canvia el títol", "He canviat el títol", "routine_action_evidence"),
    ("Tradueix: https://example.org", "Visita https://example.org", ""),
    ("Redacta un text", "Error: 500", "routine_response")])
def test_local_checks(prompt, content, issue):
    from backend.domains.agent.routine_checks import family, problem
    assert problem(family(prompt, {}), prompt, content, False) == issue


@pytest.mark.parametrize("bad", ["invalid: [open", "tags: [extra]", "nested:\n  x: first\n  x: second", "broken: !unknown tag"])
@pytest.mark.parametrize("prompt", ["Add tag #demo", "Numera les llistes"])
def test_no_lossy_frontmatter_writes(ready, bad, prompt):
    ready.write_text("---\nid: page-1\ntitle: Index\ntags:\n  - item1\n  - item2\n" + bad + "\n---\n\n- Body\n")
    before = ready.read_bytes()
    result = asyncio.run(run_turn(prompt))
    assert result[-1].additional_kwargs["gnosi_verification"]["status"] == "limited"
    assert ready.read_bytes() == before


@pytest.mark.parametrize("op,issue", [("writing", "routine_json"), ("lookup", "routine_tool"),
    ("analysis", "routine_verification"), ("translation", "routine_copy"), ("summary", "routine_response")])
def test_specific_issue_replay(op, issue):
    from backend.agent.evals.routine import sample
    from backend.agent.evals.runner import run_evaluations
    case = sample("routine_" + op, "ca", [issue])
    assert case["check_issue"] == issue
    assert run_evaluations([{"id": op, **case}])["score"] == 1
