"""Exercise Flex/cache on the actual SDK boundary and conservative money holds."""
from __future__ import annotations

import asyncio
from decimal import Decimal
import json
from types import SimpleNamespace

import httpx
import httpx2
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
import pytest

from backend.domains.agent.structured_output import constrain_output
from backend.services import ai_usage_ledger as ledger, reading_budget
from backend.services.ai_usage_transport import instrument
from backend.services.openai_usage_pricing import measured
from backend.services.reading_performance import MODEL, prepare


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    from backend.config import app_config
    from backend.agent import model_catalog, model_router
    monkeypatch.setenv("GNOSI_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(app_config, "load_params", lambda **kwargs: SimpleNamespace(paths={}, get=lambda *a: None))
    monkeypatch.setattr(ledger, "context_metadata", lambda: dict(agent_id="test", agent_name="", operation="",
        origin="", run_id="", workspace_id="", user_id="", profile=""))
    monkeypatch.setattr(model_catalog, "catalog_model_cost", lambda *a: {"cost_in": 2, "cost_out": 10})
    monkeypatch.setattr(model_router, "load_registry", lambda **kw: [])


def source(passage="Quotation: A \\\"B\\\"; ètica.\nSecond line."):
    return {"operation": "knowledge.process-source.phase", "input": json.dumps({
        "reading_engine": "semantic", "phase": "interpret", "chunks": [{"text": passage}],
        "global_map": "A shared map with caveats", "instruction": "Retain every qualification",
        "available_originals": [{"text": passage, "page": 281}], "unknown_future_field": [1, 2]}),
        "data": {}, "options": {}, "language": "ca", "sources": [], "output_schema": {"type": "object"}}


def text(blocks):
    return "".join(block["text"] for block in blocks)


def test_shared_prefix_is_stable_and_complete_values_are_lossless():
    model = ChatOpenAI(model=MODEL, api_key="fake", reasoning_effort="high")
    system = "Complete skill instruction. " * 300
    inputs = [source(), source("Another complete source ending.")]
    prefixes = []
    for payload in inputs:
        original = HumanMessage(content=json.dumps(payload))
        bound, messages = prepare(model, [SystemMessage(content=system), original])
        restored = json.loads(text(messages[1].content))
        assert json.loads(restored.pop("input")) == json.loads(payload["input"])
        assert restored == {key: value for key, value in payload.items() if key != "input"}
        assert text(messages[0].content) == system
        assert original.content == json.dumps(payload)
        assert bound.kwargs["service_tier"] == "flex"
        assert bound.bound.reasoning_effort == "high"
        prefixes.append(messages[1].content[0])
    assert prefixes[0] == prefixes[1]
    assert "Another complete" not in prefixes[1]["text"]


def test_transport_selection_is_not_exposed_as_a_different_reading_instruction():
    from backend.services.agent_behavior import operation_input
    from backend.services.agent_execution_models import AgentOperation
    request = AgentOperation(skill_id="knowledge", operation="knowledge.process-source.phase",
        input="Complete original", options={"reading_prose": True, "reading_performance": False, "reading_review_notes": 10})
    baseline = operation_input(request)
    optimized = operation_input(request.model_copy(update={"options": {**request.options, "reading_performance": True}}))
    assert baseline == optimized
    assert json.loads(baseline)["options"] == {"reading_prose": True}


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("responses", [False, True])
@pytest.mark.parametrize("reported_zero", [False, True])
def test_sdk_preserves_schema_and_sends_flex_breakpoints_and_prices_returned_usage(asynchronous, responses, reported_zero, monkeypatch):
    requests = []
    def respond(request):
        requests.append(json.loads(request.content))
        response = {"id": "chatcmpl-proof", "object": "chat.completion", "created": 1,
            "model": MODEL, "service_tier": "flex", "choices": [{"index": 0, "finish_reason": "stop",
            "message": {"role": "assistant", "content": '{"answer":"faithful"}'}}],
            "usage": {"prompt_tokens": 2000, "completion_tokens": 100, "total_tokens": 2100,
                "prompt_tokens_details": {"cached_tokens": 1024, "cache_write_tokens": 512},
                "completion_tokens_details": {"reasoning_tokens": 20}}}
        if reported_zero:
            response["usage"]["cost"] = 0
        if responses:
            response.update(id="resp-proof", object="response", created_at=1, status="completed",
                output=[{"id": "msg-proof", "type": "message", "role": "assistant", "status": "completed",
                    "content": [{"type": "output_text", "text": '{"answer":"faithful"}', "annotations": []}]}])
            response["usage"]["input_tokens"] = response["usage"].pop("prompt_tokens")
            response["usage"]["output_tokens"] = response["usage"].pop("completion_tokens")
            response["usage"]["input_tokens_details"] = response["usage"].pop("prompt_tokens_details")
            response["usage"]["output_tokens_details"] = response["usage"].pop("completion_tokens_details")
        return httpx.Response(200, json=response)
    schema = {"type": "object", "properties": {"answer": {"type": "string"}},
              "required": ["answer"], "additionalProperties": False}
    identifier = reading_budget.configure(.50)
    client = httpx.Client(transport=httpx.MockTransport(respond))
    async_client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    def construct(**kwargs):
        kwargs.setdefault("use_responses_api", responses)
        return ChatOpenAI(http_client=client, http_async_client=async_client, **kwargs)
    monkeypatch.setattr("langchain_openai.ChatOpenAI", construct)
    from backend.domains.agent.llm import get_llm
    model = get_llm(provider="openai", model=MODEL, api_key="fake", timeout=120,
                    reasoning_effort="high" if responses else None).bind(max_tokens=16384)
    model = constrain_output(model, "openai", schema)
    model, messages = prepare(model, [SystemMessage(content="All skill text. " * 600),
                                      HumanMessage(content=json.dumps(source()))])
    with reading_budget.session(identifier):
        result = asyncio.run(model.ainvoke(messages)) if asynchronous else model.invoke(messages)
    assert "faithful" in (text(result.content) if isinstance(result.content, list) else result.content)
    assert len(requests) == 1
    sent = requests[0]
    assert sent["service_tier"] == "flex"
    assert sent["prompt_cache_options"] == {"mode": "explicit", "ttl": "30m"}
    if responses:
        assert sent["reasoning"]["effort"] == "high"
        assert sent["text"]["format"] == {"type": "text"}
        assert sent["input"][1] == {"type": "configuration_update", "text": {"format": {
            "type": "json_schema", "name": "gnosi_operation", "strict": True, "schema": schema}}}
        messages = [item for item in sent["input"] if item.get("type") != "configuration_update"]
    else:
        assert sent["response_format"]["json_schema"]["strict"] is True
        messages = sent["messages"]
    assert messages[0]["content"][0]["prompt_cache_breakpoint"] == {"mode": "explicit"}
    assert json.loads(text(messages[1]["content"]))["operation"] == "knowledge.process-source.phase"
    with ledger.connect() as db:
        row = dict(db.execute("SELECT * FROM usage_calls").fetchone())
        pricing = json.loads(db.execute("SELECT details FROM usage_pricing").fetchone()[0])
    expected = ((Decimal(464) + Decimal(1024)*Decimal(".05") + Decimal(512)*Decimal("1.25"))*2 + 100*10)/2/1_000_000
    assert Decimal(pricing["cost_usd"]) == expected
    assert Decimal(row["cost_usd"]) == (0 if reported_zero else expected)
    assert row["cost_source"] == ("reported" if reported_zero else "estimated")
    assert row["cached_tokens"] == 1024 and pricing["cache_write_tokens"] == 512
    budget = reading_budget.status(identifier)
    assert budget["spent_usd"] == float(expected)
    assert budget["reserved_usd"] == 0
    assert pricing["billing_confirmed"] is False
    client.close()
    asyncio.run(async_client.aclose())


@pytest.mark.parametrize("change", ["missing_writes", "unknown_tier", "invalid_counts", "other_model", "new_tariff", "long_ttl", "boolean_input", "missing_output", "negative_writes", "text_reads"])
def test_incomplete_or_unknown_accounting_does_not_release_holds(change):
    usage = {"input_tokens_details": {"cached_tokens": 100, "cache_write_tokens": 200}}
    args = dict(provider="openai", model=MODEL, tokens={"input_tokens": 1000, "output_tokens": 100},
                usage=usage, rates={"cost_in": 2, "cost_out": 10}, tier="flex", options={"ttl": "30m"})
    if change == "missing_writes": del usage["input_tokens_details"]["cache_write_tokens"]
    if change == "unknown_tier": args["tier"] = "auto"
    if change == "invalid_counts": usage["input_tokens_details"]["cached_tokens"] = 1001
    if change == "other_model": args["model"] = "gpt-6.2-sol"
    if change == "new_tariff": args["rates"]["cost_in"] = 3
    if change == "long_ttl": args["options"]["ttl"] = "12h"
    if change == "boolean_input": args["tokens"]["input_tokens"] = True
    if change == "missing_output": del args["tokens"]["output_tokens"]
    if change == "negative_writes": usage["input_tokens_details"]["cache_write_tokens"] = -1
    if change == "text_reads": usage["input_tokens_details"]["cached_tokens"] = "100"
    assert measured(**args) is None


def test_cache_write_premium_is_reserved_before_transport_and_cap_stops_call():
    calls = []
    model = instrument(ChatOpenAI(model=MODEL, api_key="fake", max_tokens=16384,
        http_client=httpx.Client(transport=httpx.MockTransport(lambda req: calls.append(req)))), "openai", MODEL)
    model, messages = prepare(model, [SystemMessage(content="Source reading"), HumanMessage(content=json.dumps(source()))])
    with reading_budget.session(reading_budget.configure(.001)), pytest.raises(reading_budget.ReadingBudgetError):
        model.invoke(messages)
    assert calls == []


def test_long_context_surcharge_and_nonzero_hold_are_preserved():
    result = measured("openai", MODEL, {"input_tokens": 300000, "output_tokens": 1000},
        {"input_tokens_details": {"cached_tokens": 200000, "cache_write_tokens": 50000}},
        {"cost_in": 2, "cost_out": 10}, "flex", {"ttl": "30m"})
    assert Decimal(result["cost_usd"]) == Decimal(".2525")
    assert Decimal(result["reservation_bound_usd"]) == Decimal(".83325")


@pytest.mark.parametrize("extra", [{"service_tier": "default"}, {"max_output_tokens": 128000}])
def test_flex_cannot_price_a_body_override(extra):
    model = ChatOpenAI(model=MODEL, api_key="fake", extra_body=extra)
    with pytest.raises(ValueError):
        prepare(model, [SystemMessage(content="Instructions"), HumanMessage(content=json.dumps(source()))])


def test_explicit_flex_reserves_its_tariff_and_keeps_atomic_ceiling():
    identifier = reading_budget.configure(.5)
    with reading_budget.session(identifier):
        for call in ("one", "two", "three", "four", "five"):
            reading_budget.reserve(call, "source", {"max_tokens": 16384, "service_tier": "flex"},
                                   {"cost_in": 2, "cost_out": 10}, "openai", MODEL)
        with pytest.raises(reading_budget.ReadingBudgetError):
            reading_budget.reserve("six", "source", {"max_tokens": 16384, "service_tier": "flex"},
                                   {"cost_in": 2, "cost_out": 10}, "openai", MODEL)
    assert 0 < reading_budget.status(identifier)["reserved_usd"] <= .5


@pytest.mark.parametrize(("model", "base_in", "base_out", "read_ratio"), [
    ("gpt-5.6-luna", .2, 1.2, ".10"), ("gpt-6.2-sol", 2., 10., ".05")])
def test_standard_reading_pair_prices_and_reserves_terminal_usage(model, base_in, base_out, read_ratio):
    rates = {"cost_in": base_in, "cost_out": base_out}
    tokens = {"input_tokens": 300_000, "output_tokens": 100}
    usage = {"input_tokens_details": {"cached_tokens": 10_000, "cache_write_tokens": 20_000}}
    result = measured("openai", model + "-2026-11-17", tokens, usage, rates, "default", {})
    i, o = Decimal(str(base_in))*2, Decimal(str(base_out))*Decimal("1.5")
    expected = ((270000 + 10000*Decimal(read_ratio) + 20000*Decimal("1.25"))*i + 100*o)/1000000
    assert Decimal(result["cost_usd"]) == expected and not result["billing_confirmed"]
    assert Decimal(result["reservation_bound_usd"]) == (300000*i*Decimal("1.25") + 100*o)*Decimal("1.1")/1000000


def test_standard_terminal_usage_without_cache_writes_keeps_the_premium():
    rates = {"cost_in": 2., "cost_out": 10.}
    result = measured("openai", "gpt-6.2-sol", {"input_tokens": 1000, "output_tokens": 10},
                      {"input_tokens_details": {"cached_tokens": 500}}, rates, "default", {})
    assert not result["cache_breakdown_complete"] and result["cache_write_tokens"] is None
    assert Decimal(result["reservation_bound_usd"]) == Decimal(".00286") and not result["billing_confirmed"]


@pytest.mark.parametrize(("provider", "identifier", "base_url", "flex"), [
    ("openai", "gpt-6.1-sol", "https://api.openai.com/v1", True),
    ("openai", "gpt-6.1-terra", "https://api.openai.com/v1", True),
    ("openai", "gpt-6-luna", "https://api.openai.com/v1", True),
    ("openai", "gpt-6-astra", "https://api.openai.com/v1", True),
    ("openai", "gpt-5.6-luna", "https://api.openai.com/v1", False),
    ("openai", "gpt-6.2-sol", "https://api.openai.com/v1", False),
    ("openai", "gpt-6.1-sol", "https://proxy.invalid/v1", False),
    ("openrouter", "openai/gpt-6.1-sol", "https://openrouter.ai/api/v1", False),
])
def test_wire_only_sends_flex_on_published_native_routes(provider, identifier, base_url, flex, monkeypatch):
    from backend.services.agent_behavior import operation_input
    from backend.services.agent_execution_models import AgentOperation
    from backend.services.reading_performance import eligible

    def metadata():
        return dict(agent_id="test", agent_name="", operation="knowledge.process-source.phase",
                    origin="", run_id="", workspace_id="", user_id="", profile="")
    monkeypatch.setattr(ledger, "context_metadata", metadata)
    requests = []
    payload = source()
    request = AgentOperation(skill_id="knowledge", operation=payload["operation"], input=payload["input"],
                             output_schema=payload["output_schema"])

    def respond(req):
        requests.append(req)
        return httpx.Response(200, json={"id": "chatcmpl-standard", "object": "chat.completion",
            "created": 1, "model": identifier, "choices": [{"index": 0, "finish_reason": "stop",
            "message": {"role": "assistant", "content": "grounded"}}]})

    assert eligible(provider, identifier, base_url) is flex
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        model = instrument(ChatOpenAI(model=identifier, api_key="fake", base_url=base_url,
            timeout=900, use_responses_api=False, http_client=client), provider, identifier)
        model, messages = prepare(model, [SystemMessage(content="Instructions"),
            HumanMessage(content=operation_input(request))], enabled=eligible(provider, identifier, base_url))
        assert model.invoke(messages).content == "grounded"
    body = json.loads(requests[0].content)
    native_standard = provider == "openai" and base_url == "https://api.openai.com/v1" and not flex
    expected_tier = "flex" if flex else "default" if native_standard else None
    assert body.get("service_tier") == expected_tier
    assert ("prompt_cache_options" in body) == (flex and identifier == MODEL)
    msg = body["messages"][1]["content"]
    wire = json.loads(text(msg) if isinstance(msg, list) else msg)
    inner = json.loads(wire["input"])
    assert inner == json.loads(payload["input"]) and wire["output_schema"] == payload["output_schema"]
    assert list(inner).index("instruction") < list(inner).index("chunks")
    assert requests[0].extensions["timeout"]["read"] == 900
    assert requests[0].extensions["timeout"]["connect"] == (45 if native_standard else 900)


@pytest.mark.parametrize("operation_timeout", [30, 240, 900])
def test_native_standard_structured_reading_uses_operation_timeout(operation_timeout, monkeypatch):
    metadata = ledger.context_metadata()
    monkeypatch.setattr(ledger, "context_metadata", lambda: {**metadata, "operation": "knowledge.process-source.phase"})
    requests = []
    model_id = "gpt-5.6-luna"
    schema = {"type": "object", "properties": {"answer": {"type": "string"}},
              "required": ["answer"], "additionalProperties": False}

    def respond(request):
        requests.append(request)
        return httpx2.Response(200, json={
            "id": "chatcmpl-reading", "object": "chat.completion", "created": 1, "model": model_id,
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": '{"answer":"grounded"}'}}],
        })

    async def read_passage():
        async with httpx2.AsyncClient(transport=httpx2.MockTransport(respond)) as http_client:
            model = instrument(ChatOpenAI(model=model_id, api_key="fake", timeout=operation_timeout,
                                          use_responses_api=False, http_async_client=http_client), "openai", model_id)
            return await constrain_output(model, "openai", schema).ainvoke("Interpret the supplied passage.")

    assert json.loads(asyncio.run(read_passage()).content) == {"answer": "grounded"}
    request, = requests
    assert request.extensions["timeout"] == {
        "connect": min(operation_timeout, 45), "read": operation_timeout,
        "write": operation_timeout, "pool": operation_timeout,
    }


@pytest.mark.parametrize(("failure", "settled"), [(429, True), (500, False),
    (httpx.ConnectError, True), (httpx.ReadTimeout, False)])
def test_direct_budget_only_releases_proven_uncharged_failures(failure, settled, monkeypatch):
    from openai import APIError

    def respond(request):
        if isinstance(failure, int):
            return httpx.Response(failure, json={"error": {"message": "Provider unavailable"}})
        raise failure("Transport unavailable", request=request)

    metadata = ledger.context_metadata()
    monkeypatch.setattr(ledger, "context_metadata", lambda: {**metadata, "operation": "knowledge.process-source.phase"})
    identifier = reading_budget.configure(.50)
    with reading_budget.session(identifier), httpx.Client(transport=httpx.MockTransport(respond)) as client:
        model = instrument(ChatOpenAI(model=MODEL, api_key="fake", max_tokens=4096,
            http_client=client), "openai", MODEL)
        with reading_budget.attempted_requests() as calls, pytest.raises(APIError) as caught:
            model.invoke("source")
    assert getattr(caught.value, "gnosi_reading_socket_timeout", False) is (failure is httpx.ReadTimeout)
    assert reading_budget.settled_without_charge(calls) is settled
    assert (reading_budget.status(identifier)["reserved_usd"] == 0) is settled


@pytest.mark.parametrize(("provider", "identifier", "base_url", "expected"), [
    ("openai", "gpt-6.2-sol", "https://api.openai.com/v1", .003),
    ("openrouter", "openai/gpt-6.2-sol", "https://openrouter.ai/api/v1", .0123),
])
def test_budget_settlement_uses_the_provider_that_served_the_model(provider, identifier, base_url, expected, monkeypatch):
    from backend.agent import model_catalog

    metadata = ledger.context_metadata()
    monkeypatch.setattr(ledger, "context_metadata", lambda: {**metadata, "operation": "knowledge.process-source.phase"})
    monkeypatch.setattr(model_catalog, "catalog_model_cost", lambda p, *_:
                        {"cost_in": 2, "cost_out": 10} if p == "openai" else {"cost_in": 4, "cost_out": 12})
    bodies = []

    def respond(request):
        bodies.append(json.loads(request.content))
        response = {"id": "chatcmpl-native", "object": "chat.completion", "created": 1, "model": identifier,
                    "choices": [{"index": 0, "finish_reason": "stop",
                                 "message": {"role": "assistant", "content": "Source verified"}}],
                    "usage": {"prompt_tokens": 1000, "completion_tokens": 100, "total_tokens": 1100,
                              "prompt_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 0}}}
        if provider == "openrouter":
            response.update(id="gen-provider-billing", is_byok=False)
            response["usage"]["cost"] = .0123
        else:
            response["service_tier"] = "default"
        return httpx.Response(200, json=response)

    budget_id = reading_budget.configure(.50)
    with reading_budget.session(budget_id), httpx.Client(transport=httpx.MockTransport(respond)) as client:
        model = instrument(ChatOpenAI(model=identifier, api_key="fake", base_url=base_url,
            max_tokens=4096, use_responses_api=False, http_client=client), provider, identifier)
        assert model.invoke("Source").content == "Source verified"
    assert bodies[0].get("service_tier") == ("default" if provider == "openai" else None)
    balance = reading_budget.status(budget_id)
    assert balance["spent_usd"] == expected
    assert balance["reserved_usd"] == 0
