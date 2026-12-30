"""Profile priorities through real graph execution with in-memory HTTP responses."""
import asyncio
import json
from dataclasses import dataclass
from types import SimpleNamespace

import httpx
import pytest
from langchain_core.messages import HumanMessage
from langchain_openai import ChatOpenAI

from backend.agent import factory, model_router
from backend.config import app_config
from backend.domains.agent import llm, workflow_setup
from backend.domains.agent.runtime_tools import _select_agent_profile
from backend.services import agent_execution as execution
from backend.services import agent_execution_store as store
from backend.services import agent_skill_catalog, provider_health
from backend.services.agent_execution_models import AgentExecutionSnapshot, AgentOperation, ExecutionScope
from backend.services.agent_execution_scope import execution_scope
from backend.services.agent_model_strategy import validate_model_strategies
from backend.services.agent_operation_catalog import skill_id
from backend.services.plugin_agent_profiles import select_profile


def registry():
    return [dict(provider=p, model_id=m, enabled=True, tags=["tools"], context_window=64000)
            for p, m in [("openrouter", "openai/luna"), ("openai", "luna"), ("openai", "backup"),
                         ("ollama", "local"), ("other", "unused")]]


def agent():
    return dict(id="translation", managed_by="builtin:translation", skill_ids=[skill_id("translation")],
                provider="openrouter", model="openai/luna", persona="Translate faithfully.",
                openrouter_route=dict(model="openai/luna", provider="openai"),
                model_strategy=dict(schema_version=1, mode="ordered", decision_engine="rules",
                                    allowed_models=[dict(provider="openai", model="luna"),
                                                    dict(provider="openai", model="backup")]))


@pytest.fixture
def graph(monkeypatch, tmp_path, request):
    scope = ExecutionScope(user_id="test", workspace_id="fixture", vault_path=str(tmp_path), role="owner")
    routes = registry()
    operation = getattr(request, "param", "translation")
    config = agent()
    if operation == "editing":
        from backend.services.plugin_agent_profiles import reconcile

        routes = [dict(provider=p, model_id=m, enabled=True, tags=["tools"], context_window=64000)
                  for p, m in [("openrouter", "nvidia/nemotron-3.5-super-vl:free"), ("openai", "gpt-5.6-luna")]]
        seed = {"agents": [{"id": "personal", "provider": "openai", "model": "other"}], "models": routes}
        reconcile(seed, {"schema_version": 2, "enabled_builtin": ["ai-platform"], "enabled_third_party": []})
        config = select_profile(seed, skill_id(operation))
    profile, = validate_model_strategies([config], routes)
    ai = {"agents": [profile], "active_agent_id": profile["id"]}
    sent = []
    answers = []
    statuses = [402, 200]

    @dataclass
    class Runtime:
        active_skill_ids: tuple = (skill_id(operation),)
        instructions: tuple = (config["persona"] if operation == "editing" else "Translate into English.",)
        catalog_revision: str = "1"
        tools: tuple = ()
        tool_descriptors: tuple = ()

    def respond(request):
        body = json.loads(request.content)
        sent.append((request.url.host, body))
        status = statuses.pop(0)
        if status != 200:
            return httpx.Response(status, json={"error": {"message": "No credits remaining", "code": status}})
        answer = answers.pop(0) if answers else '{"ok":true}' if "response_format" in body else "Good morning"
        return httpx.Response(200, json={"id": "fixture", "object": "chat.completion", "model": body["model"],
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": answer}}]})

    transport = httpx.MockTransport(respond)
    def client(provider, model, **kwargs):
        return ChatOpenAI(model=model, api_key="fixture", max_retries=0, base_url=f"https://{provider}.invalid/v1",
                          http_client=httpx.Client(transport=transport), http_async_client=httpx.AsyncClient(transport=transport))

    provider_health.reset()
    monkeypatch.setattr(store, "resolve_data_dir", lambda **kwargs: tmp_path)
    monkeypatch.setattr(execution, "revalidate_scope", lambda scope: None)
    monkeypatch.setattr(execution, "revalidate_scope_async", lambda scope: asyncio.to_thread(execution.revalidate_scope, scope))
    monkeypatch.setattr(app_config, "load_params", lambda **kwargs: SimpleNamespace(ai=ai, paths={}))
    monkeypatch.setattr(agent_skill_catalog, "resolve_agent_runtime", lambda *args, **kwargs: Runtime())
    monkeypatch.setattr(factory, "get_llm", client)
    monkeypatch.setattr(factory, "_provider_is_available", lambda *args: True)
    monkeypatch.setattr(factory, "resolve_provider_api_key", lambda *args: "fixture")
    monkeypatch.setattr(llm, "resolve_provider_api_key", lambda *args: "fixture")
    monkeypatch.setattr(workflow_setup, "load_registry", lambda: routes)
    monkeypatch.setattr(model_router, "load_registry", lambda **kwargs: routes)
    monkeypatch.setattr(model_router, "budget_status", lambda: {"over_cap": False})
    monkeypatch.setattr(workflow_setup, "current_routing_limits", lambda: ({}, {}))

    def run(text="Bon dia", behavior=None, **kwargs):
        selected = select_profile(ai, skill_id(operation))
        snapshot = AgentExecutionSnapshot(scope=scope, behavior_resources=behavior or {}, agent_id=profile["id"], profile=selected,
            skill_ids=profile["skill_ids"], instructions=list(Runtime.instructions), catalog_revision="1", revision="v1")
        request = AgentOperation(skill_id=skill_id(operation), operation=operation, input=text, **kwargs)
        with execution_scope(scope):
            return asyncio.run(execution.execute_operation(request, snapshot=snapshot))
    yield SimpleNamespace(answers=answers, run=run, sent=sent, statuses=statuses, ai=ai, profile=profile, routes=routes, runtime=Runtime())
    provider_health.reset()


@pytest.mark.parametrize("graph", ["editing"], indirect=True)
def test_article_editor_uses_luna_after_nemotron_is_unavailable(graph):
    graph.answers.append("**Bon dia**")
    row = graph.run(text="", data={"task": "editing.format", "data": {"text": "Bon dia", "request": "Use bold"}})
    assert row.result == "**Bon dia**"
    assert [(host, body["model"]) for host, body in graph.sent] == [
        ("openrouter.invalid", "nvidia/nemotron-3.5-super-vl:free"), ("openai.invalid", "gpt-5.6-luna")]
    assert graph.sent[0][1].get("reasoning") == {"enabled": False}
    assert "reasoning" not in graph.sent[1][1]
    assert row.model_calls == 2 and row.provider == "openai"


@pytest.mark.parametrize("graph", ["editing"], indirect=True)
def test_editor_bold_disables_optional_reasoning_on_first_request(graph):
    graph.statuses[:] = [200]
    graph.answers.append('{"passages":["Bon dia"]}')
    row = graph.run(text="", data={"task": "editing.bold", "data": {"text": "Bon dia"}})
    assert row.model_calls == 1
    assert graph.sent[0][1].get("reasoning") == {"enabled": False}
    assert json.loads(row.result) == {"passages": ["Bon dia"]}


def test_ordered_translation_preserves_fixed_upstream_and_reports_actual_provider(graph):
    row = graph.run()
    assert row.result == "Good morning"
    assert (row.model_calls, row.provider, row.model) == (2, "openai", "luna")
    assert [host for host, _ in graph.sent] == ["openrouter.invalid", "openai.invalid"]
    first, second = [body for _, body in graph.sent]
    assert first["provider"]["order"] == ["openai"] and first["provider"]["allow_fallbacks"] is False
    assert "provider" not in second
    assert first["messages"] == second["messages"]


def test_three_routes_keep_schema_and_declared_order(graph):
    graph.statuses[:] = [503, 429, 200]
    row = graph.run(max_model_calls=3, output_schema={"type": "object", "properties": {"ok": {"type": "boolean"}},
                                                     "required": ["ok"], "additionalProperties": False})
    assert json.loads(row.result) == {"ok": True}
    assert [body["model"] for _, body in graph.sent] == ["openai/luna", "luna", "backup"]
    assert all(body["response_format"]["type"] == "json_schema" for _, body in graph.sent)
    assert row.model_calls == 3 and row.model == "backup"


def test_conversation_uses_same_profile_priorities(graph, tmp_path):
    selected = _select_agent_profile(graph.ai, "translation")
    workflow, metadata = asyncio.run(factory.create_agent_workflow(
        [], None, agent_id="translation", user_message="Bon dia", prepared_ai_cfg=graph.ai,
        prepared_agent_data=selected, runtime_capabilities=graph.runtime, vault_path=tmp_path))
    assert metadata["fallbacks"] == graph.profile["model_strategy"]["allowed_models"]
    response = workflow.compile().invoke({"messages": [HumanMessage(content="Bon dia")]})
    assert response["messages"][-1].content == "Good morning"
    assert [host for host, _ in graph.sent] == ["openrouter.invalid", "openai.invalid"]


def test_disabled_and_disconnected_providers_are_skipped(graph):
    graph.ai["disconnected_providers"] = ["openrouter"]
    graph.routes[1]["enabled"] = False
    graph.statuses[:] = [200]
    assert graph.run().model == "backup"
    assert [body["model"] for _, body in graph.sent] == ["backup"]


@pytest.mark.parametrize("status", [400, 401, 403])
def test_bad_request_auth_and_access_failures_are_terminal(graph, status):
    from openai import APIStatusError
    graph.statuses[:] = [status]
    with pytest.raises(APIStatusError):
        graph.run()
    assert len(graph.sent) == 1


def test_operation_limit_and_cancellation_stop_further_attempts(graph, monkeypatch):
    with pytest.raises(RuntimeError, match="call_budget_exceeded"):
        graph.run(max_model_calls=1)
    assert len(graph.sent) == 1
    provider_health.reset()
    graph.statuses[:] = [402]
    monkeypatch.setattr(store, "cancelled", lambda *args: len(graph.sent) == 2)
    from backend.services.agent_cancellation import AgentTurnCancelled
    with pytest.raises(AgentTurnCancelled):
        graph.run()
    assert len(graph.sent) == 2


def test_profile_roundtrip_and_restrictions():
    profile = agent()
    assert validate_model_strategies([profile], registry()) == [profile]
    for provider, model in [("ollama", "local"), ("openai", "luna"), ("missing", "unknown"), ("openrouter", "openai/luna")]:
        invalid = agent()
        invalid["model_strategy"]["allowed_models"].append(dict(provider=provider, model=model))
        with pytest.raises(ValueError):
            validate_model_strategies([invalid], registry())


def test_settings_round_trip_promoted_openrouter_and_detachment(graph, monkeypatch, tmp_path):
    from backend.domains.configuration.api import settings
    from backend.domains.configuration.ai.model_bindings import detach_models
    path = tmp_path / "params.yaml"
    profile = graph.profile
    pin = profile.pop("openrouter_route")
    profile.update(provider="openai", model="luna")
    profile["model_strategy"]["allowed_models"][0] = dict(provider="openrouter", model="openai/luna", openrouter_route=pin)
    monkeypatch.setattr(settings, "load_params", lambda **kwargs: SimpleNamespace(ai=graph.ai, params_source=path))
    settings._update_config_document({"ai": graph.ai})
    saved = settings._load_current_config(path)["ai"]["agents"]
    assert saved == [profile]
    graph.ai["agents"] = saved
    assert graph.run().provider == "openrouter"
    assert graph.sent[-1][1]["provider"]["order"] == ["openai"]
    detached, _, _ = detach_models(saved, {("openai", "luna")}, graph.routes)
    assert detached[0]["openrouter_route"] == pin
    assert detached[0]["model_strategy"]["allowed_models"] == [{"provider": "openai", "model": "backup"}]
    assert validate_model_strategies(detached, graph.routes) == detached


def test_pinned_reading_does_not_inherit_alternatives(graph, monkeypatch):
    captured = {}
    async def workflow(*args, **kwargs):
        captured.update(kwargs["prepared_agent_data"])
        return SimpleNamespace(compile=lambda: object()), {"provider": "openrouter", "model": "openai/luna"}
    monkeypatch.setattr(factory, "create_agent_workflow", workflow)
    request = AgentOperation(skill_id="test", operation="knowledge.process-source.phase", options={"reading_pinned": True})
    snapshot = SimpleNamespace(agent_id="translation", profile=graph.profile, scope=SimpleNamespace(user_id="test", vault_path="."),
                               skill_ids=["test"])
    asyncio.run(execution._operation_application(request, snapshot, graph.ai, graph.runtime))
    assert not captured["model_strategy"]
    assert graph.profile["model_strategy"]["mode"] == "ordered"


def test_skip_route_that_cannot_fit_actual_messages(graph):
    graph.routes[1]["context_window"] = 2048
    assert graph.run().model == "backup"
    assert [body["model"] for _, body in graph.sent] == ["openai/luna", "backup"]


def test_exhausted_chain_stops_and_does_not_try_unassigned_provider(graph):
    from openai import APIStatusError
    graph.statuses[:] = [402] * 3
    with pytest.raises(APIStatusError):
        graph.run(max_model_calls=3)
    assert [body["model"] for _, body in graph.sent] == ["openai/luna", "luna", "backup"]


def test_no_fallback_after_success_or_without_explicit_opt_in(graph):
    from openai import APIStatusError
    graph.statuses[:] = [200, 402]
    assert graph.run().provider == "openrouter"
    graph.profile["model_strategy"]["mode"] = "resilient"
    with pytest.raises(APIStatusError):
        graph.run()
    assert [host for host, _ in graph.sent] == ["openrouter.invalid"] * 2


@pytest.mark.parametrize(("message", "expected"), [
    ("HTTP 402 Payment Required", True), ("Error code: 429", True), ("status: 503", True),
    ("HTTP 401 Unauthorized", False), ("HTTP 503 moderation blocked", False),
])
def test_text_provider_status(message, expected):
    from backend.agent.provider_resilience import is_retryable_provider_error
    assert is_retryable_provider_error(RuntimeError(message), ordered=True) is expected
    assert not is_retryable_provider_error(RuntimeError("HTTP 402 Payment Required"))


@pytest.mark.parametrize(("status", "body", "expected"), [
    (503, {"error": {"code": 503, "metadata": {"provider_error_code": 403}}}, False),
    (429, {"error": {"code": 429, "message": "moderation blocked"}}, False),
    (503, {"error": {"type": "blocked"}}, False),
    (503, {"error": {"metadata": {"raw": json.dumps({"error": {"code": 403}})}}}, False),
    (429, {"error": {"metadata": {"raw": json.dumps({"error": {"type": "blocked"}})}}}, False),
    (503, {"error": {"code": 503}, "usage": {"prompt_tokens": 12}}, False),
    (402, {"error": {"code": 402}, "usage": {"prompt_tokens": 12}}, False),
    (402, {"error": {"code": 402, "message": "no credit"}}, True),
    (200, {"error": {"code": 402, "message": "Insufficient credit"}}, True),
    (200, {"error": {"code": 402}, "usage": {"prompt_tokens": 10}}, False),
])
def test_ordered_provider_envelope_guards(status, body, expected):
    from backend.agent.provider_resilience import is_retryable_provider_error
    from backend.services.openrouter_response_validation import install
    transport = httpx.MockTransport(lambda request: httpx.Response(status, json=body))
    model = ChatOpenAI(model="test", api_key="fixture", max_retries=0, base_url="https://fixture.invalid/v1",
                       http_client=httpx.Client(transport=transport), http_async_client=httpx.AsyncClient(transport=transport))
    install(model)
    with pytest.raises(Exception) as caught:
        model.invoke("hello")
    assert is_retryable_provider_error(caught.value, ordered=True) is expected


def test_removing_primary_rechecks_stronger_capabilities():
    from backend.domains.configuration.ai.model_bindings import detach_models
    rows = registry()
    rows[1]["tags"].append("vision")
    agents = validate_model_strategies([agent()], rows)
    rows[0]["enabled"] = False
    detached, _, _ = detach_models(agents, {("openrouter", "openai/luna")}, rows)
    assert detached[0]["model"] == "luna"
    assert detached[0]["model_strategy"]["allowed_models"] == []
    assert validate_model_strategies(detached, rows) == detached


@pytest.mark.parametrize("json_adapter", [False, True])
def test_chat_cancelled_during_first_failure_does_not_send_backup(graph, json_adapter):
    from backend.agent.json_tool_model import JsonToolModel
    from backend.agent.provider_resilience import ProviderFallbackModel
    from backend.services.agent_cancellation import AgentTurnCancelled, cancel, create_cancel_token, invoke_cancellable, release

    token = create_cancel_token()
    called = []

    class Primary:
        def invoke(self, prompt, **kwargs):
            called.append("first")
            assert cancel(token)
            raise RuntimeError("HTTP 402 Payment Required")

        async def ainvoke(self, prompt, **kwargs):
            await asyncio.sleep(0)
            return self.invoke(prompt)

    class Backup:
        def invoke(self, prompt, **kwargs):
            called.append("backup")

    chain = ProviderFallbackModel([("openrouter", "openai/luna", Primary()), ("openai", "luna", Backup())], ordered=True)
    try:
        with pytest.raises(AgentTurnCancelled):
            invoke_cancellable(JsonToolModel(chain) if json_adapter else chain, [HumanMessage(content="hi")], token)
        assert called == ["first"]
    finally:
        release(token)


@pytest.mark.parametrize("only_one_available", [True, False])
def test_promoted_provider_uses_its_own_context_window(graph, only_one_available):
    graph.ai["disconnected_providers"] = ["openrouter"]
    graph.routes[2]["enabled"] = not only_one_available
    graph.statuses[:] = [200]
    row = graph.run(text="t" * 12000, behavior={"test": "test"})
    assert (row.model, row.provider) == ("luna", "openai")
    assert len(graph.sent) == 1


def test_direct_openai_standard_prefix_keeps_ordered_translation(graph):
    graph.routes[1]["model_id"] = "gpt-5.6-luna"
    pin = graph.profile.pop("openrouter_route")
    graph.profile.update(provider="openai", model="gpt-5.6-luna")
    graph.profile["model_strategy"]["allowed_models"] = [
        dict(provider="openrouter", model="openai/luna", openrouter_route=pin)]
    graph.statuses[:] = [429, 200]
    # The standard prefix adapter only applies on the native endpoint.
    from backend.services import reading_performance
    from unittest.mock import patch
    with patch.object(reading_performance, "direct_endpoint", return_value=True):
        row = graph.run()
    assert row.result == "Good morning" and row.model_calls == 2
    assert [host for host, _ in graph.sent] == ["openai.invalid", "openrouter.invalid"]
    assert graph.sent[-1][1]["provider"]["order"] == ["openai"]
