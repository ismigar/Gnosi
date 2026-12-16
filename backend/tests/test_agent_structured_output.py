"""Check the actual provider payload, including existing tools and routing policy."""
import json

import httpx
import pytest
from langchain_core.messages import HumanMessage
from langchain_openai import ChatOpenAI

from backend.domains.agent.structured_output import constrain_output
from backend.domains.llm_wiki.directed_reading import ACTION_SCHEMA


@pytest.mark.parametrize('responses', [False, True])
def test_direct_openai_receives_complete_contract_without_router_parameters(responses):
    import copy
    import jsonschema
    from backend.services.agent_execution import _validate_output
    schema = {'type': 'object', 'properties': {'reason': {'$ref': '#/$defs/reason'}},
              'required': ['reason'], 'additionalProperties': False,
              '$defs': {'reason': {'type': 'string', 'minLength': 1}}}
    before = copy.deepcopy(schema)
    model = ChatOpenAI(model='gpt-6-luna', api_key='fixture', use_responses_api=responses,
                       store=False, max_retries=0)
    constrained = constrain_output(model, 'openai', schema)
    payload = model._get_request_payload([HumanMessage(content='Return JSON')], **constrained.kwargs)
    wire = payload['text']['format'] if responses else payload['response_format']['json_schema']
    assert wire['strict'] is True and wire['schema'] == before
    assert 'provider' not in payload and 'provider' not in payload.get('extra_body', {})
    assert payload['store'] is False and schema == before
    with pytest.raises(jsonschema.ValidationError):
        _validate_output('{"reason":""}', schema)
    assert json.loads(_validate_output('{"reason":"Supported by the passage."}', schema))['reason']



@pytest.mark.parametrize('responses', [False, True])
def test_direct_openai_uniqueness_is_enforced_locally_without_rejected_wire_keyword(responses):
    import copy
    import jsonschema
    from backend.services.agent_execution import _validate_output

    schema = {'type': 'object', 'properties': {'ids': {'type': 'array', 'uniqueItems': True,
        'items': {'$ref': '#/$defs/id'}}}, 'required': ['ids'], 'additionalProperties': False,
        '$defs': {'id': {'type': 'string', 'enum': ['a', 'b']}}}
    original = copy.deepcopy(schema)
    model = ChatOpenAI(model='gpt-6.1-sol', api_key='fixture', use_responses_api=responses,
                       store=False, max_retries=0)
    constrained = constrain_output(model, 'openai', schema)
    payload = model._get_request_payload([HumanMessage(content='Return JSON')], **constrained.kwargs)
    wire = payload['text']['format'] if responses else payload['response_format']['json_schema']
    assert wire['strict'] is True and 'uniqueItems' not in wire['schema']['properties']['ids']
    assert wire['schema']['$defs'] == original['$defs'] and schema == original
    assert 'provider' not in payload and 'extra_body' not in constrained.kwargs
    with pytest.raises(jsonschema.ValidationError):
        _validate_output('{"ids":["a","a"]}', schema)
    assert json.loads(_validate_output('{"ids":["a","b"]}', schema)) == {'ids': ['a', 'b']}


def test_direct_openai_dynamic_contract_keeps_complete_local_validation():
    model = ChatOpenAI(model='gpt-6-luna', api_key='fixture')
    constrained = constrain_output(model, 'openai', {'type': 'object'})
    assert constrained.kwargs['response_format'] == {'type': 'json_object'}
    assert 'extra_body' not in constrained.kwargs


def test_direct_openai_optional_help_keeps_strict_tools_and_json_output(monkeypatch):
    from backend.domains.agent import operation_graph
    from backend.domains.agent.team_help import TeamHelp
    monkeypatch.setattr(operation_graph, '_invoke_agent_model', lambda model, messages, state: model.invoke(messages))
    sent = []
    def respond(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={'id': 'fixture', 'model': 'fixture', 'object': 'chat.completion',
            'choices': [{'index': 0, 'finish_reason': 'stop', 'message': {
                'role': 'assistant', 'content': '{"action":"index","arguments":{}}'}}]})
    with httpx.Client(transport=httpx.MockTransport(respond)) as transport:
        model = ChatOpenAI(model='fixture', api_key='fixture', base_url='https://fixture.invalid/v1',
                           http_client=transport, use_responses_api=False, max_retries=0)
        graph = operation_graph.operation_workflow(model, 'Return JSON', 32000,
            team_help=TeamHelp({}, True), provider='openai', output_schema=ACTION_SCHEMA).compile()
        graph.invoke({'messages': [HumanMessage(content='Return JSON')], 'team_help_allowed': True})
    assert len(sent) == 1
    assert sent[0]['response_format'] == {'type': 'json_object'}
    assert sent[0]['tools'][0]['function']['name'] == 'request_team_help'
    assert sent[0]['tools'][0]['function']['strict'] is True
    assert 'provider' not in sent[0]


def test_google_json_transport_retains_complete_local_schema_and_fixed_recipient():
    import copy
    import jsonschema
    from backend.services.agent_execution import _validate_output
    schema = {'type': 'object', 'properties': {'ids': {'type': 'array', 'uniqueItems': True,
        'items': {'$ref': '#/$defs/id'}}}, 'required': ['ids'], 'additionalProperties': False,
        '$defs': {'id': {'type': 'string', 'enum': ['a', 'b']}}}
    original = copy.deepcopy(schema)
    model = ChatOpenAI(model='google/gemini-fixture', api_key='fixture', extra_body={
        'provider': {'order': ['google-ai-studio'], 'allow_fallbacks': False}})
    result = constrain_output(model, 'openrouter', schema)
    assert result.kwargs['response_format'] == {'type': 'json_object'}
    assert result.kwargs['extra_body']['provider'] == {
        'order': ['google-ai-studio'], 'allow_fallbacks': False, 'require_parameters': True}
    assert schema == original
    for invalid in ('{}', '{"ids":["a","a"]}', '{"ids":["unknown"]}'):
        with pytest.raises(jsonschema.ValidationError):
            _validate_output(invalid, schema)
    assert json.loads(_validate_output('{"ids":["a","b"]}', schema)) == {'ids': ['a', 'b']}


@pytest.mark.parametrize('model_id,upstream', [
    ('fixture', 'deepinfra'), ('fixture', 'openai'), ('openai/gpt-fixture', 'chosen'),
])
def test_native_wire_omits_unsupported_uniqueness_but_local_contract_still_rejects_duplicates(model_id, upstream):
    import copy
    import jsonschema
    from backend.services.agent_execution import _validate_output
    schema = {'type': 'object', 'properties': {'ids': {'type': 'array', 'uniqueItems': True,
        'items': {'$ref': '#/$defs/id'}}}, 'required': ['ids'], 'additionalProperties': False,
        '$defs': {'id': {'type': 'string', 'enum': ['a', 'b']}}}
    original = copy.deepcopy(schema)
    model = ChatOpenAI(model=model_id, api_key='fixture', extra_body={
        'provider': {'order': [upstream], 'allow_fallbacks': False}})
    constrained = constrain_output(model, 'openrouter', schema)
    native = constrained.kwargs['response_format']['json_schema']['schema']
    assert 'uniqueItems' not in native['properties']['ids'] and schema == original
    assert native['$defs'] == schema['$defs']
    assert constrained.kwargs['extra_body']['provider'] == {
        'order': [upstream], 'allow_fallbacks': False, 'require_parameters': True}
    with pytest.raises(jsonschema.ValidationError):
        _validate_output('{"ids":["a","a"]}', schema)
    assert json.loads(_validate_output('{"ids":["a","b"]}', schema)) == {'ids': ['a', 'b']}
    other = ChatOpenAI(model='fixture', api_key='fixture', extra_body={'provider': {'order': ['xiaomi']}})
    assert constrain_output(other, 'openrouter', schema).kwargs['response_format']['json_schema']['schema'] == schema


def test_native_adapter_preserves_literal_data_and_a_property_named_unique_items():
    from backend.domains.agent.structured_output import _native_schema
    schema = {'type': 'object', 'properties': {'uniqueItems': {'type': 'array', 'uniqueItems': True,
        'items': {'type': 'object', 'enum': [{'uniqueItems': 'literal value'}]}}},
        'required': ['uniqueItems'], 'additionalProperties': False}
    result = _native_schema(schema)
    assert 'uniqueItems' in result['properties']
    assert 'uniqueItems' not in result['properties']['uniqueItems']
    assert result['properties']['uniqueItems']['items']['enum'] == [{'uniqueItems': 'literal value'}]


def test_bounded_reader_uses_supported_low_reasoning_on_the_wire(monkeypatch):
    from backend.domains.agent import operation_graph
    monkeypatch.setattr('backend.services.model_reasoning.reasoning_options',
                        lambda *_: {'supported_efforts': ['low', 'high', 'max'], 'default_effort': 'max'})
    monkeypatch.setattr(operation_graph, '_invoke_agent_model', lambda model, messages, state: model.invoke(messages))
    sent = []
    def respond(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={'id': 'fixture', 'model': 'fixture', 'object': 'chat.completion',
            'choices': [{'index': 0, 'finish_reason': 'stop', 'message': {
                'role': 'assistant', 'content': '{"action":"index","arguments":{}}'}}]})
    with httpx.Client(transport=httpx.MockTransport(respond)) as transport:
        model = ChatOpenAI(model='fixture', api_key='fixture', http_client=transport,
                           base_url='https://test.invalid/v1', extra_body={'provider': {'order': ['chosen']}})
        graph = operation_graph.operation_workflow(model, 'Return one action', 32000,
            provider='openrouter', output_schema=ACTION_SCHEMA,
            max_output_tokens=16384, default_reasoning_effort='low').compile()
        graph.invoke({'messages': [HumanMessage(content='Read this passage')], 'team_help_allowed': False})
    assert len(sent) == 1
    assert sent[0]['reasoning'] == {'effort': 'low'}
    assert sent[0]['max_completion_tokens'] == 16384
    assert sent[0]['provider'] == {'order': ['chosen'], 'require_parameters': True}
    assert sent[0]['response_format'] == {'type': 'json_object'}
    assert 'reasoning' not in model.extra_body


@pytest.mark.parametrize('explicit', [
    {'reasoning': {'effort': 'max'}}, {'reasoning_effort': 'high'},
    {'extra_body': {'reasoning': {'enabled': False}}},
])
def test_reading_default_does_not_override_explicit_reasoning(monkeypatch, explicit):
    from backend.domains.agent.structured_output import constrain_default_reasoning
    monkeypatch.setattr('backend.services.model_reasoning.reasoning_options', lambda *_: pytest.fail('explicit setting'))
    model = ChatOpenAI(model='fixture', api_key='fixture', **explicit)
    assert constrain_default_reasoning(model, 'openrouter', 'low') is model


def test_unknown_reasoning_support_does_not_invent_a_setting(monkeypatch):
    from backend.domains.agent.structured_output import constrain_default_reasoning
    monkeypatch.setattr('backend.services.model_reasoning.reasoning_options', lambda *_: {'supported_efforts': []})
    model = ChatOpenAI(model='fixture', api_key='fixture')
    assert constrain_default_reasoning(model, 'openrouter', 'low') is model
    assert constrain_default_reasoning(model, 'other', 'low') is model


@pytest.mark.parametrize('supported,default,expected', [
    (['max', 'high', 'low'], 'max', 'high'),
    (['none', 'low', 'medium', 'high', 'xhigh', 'max'], 'medium', 'low'),
    (['none', 'low', 'medium', 'high', 'xhigh', 'max'], 'max', 'xhigh'),
    (['none', 'low', 'high'], 'low', None),
    (['none', 'minimal', 'low', 'high'], 'none', None),
    (['none', 'minimal', 'low', 'high'], 'minimal', None),
    (['low', 'high'], None, None),
    ([], 'high', None),
    (['low', 'high'], 'max', None),
])
def test_planning_reduces_only_one_declared_level_without_raising_a_default(monkeypatch, supported, default, expected):
    from backend.domains.agent.structured_output import constrain_default_reasoning
    monkeypatch.setattr('backend.services.model_reasoning.reasoning_options',
        lambda *_: {'supported_efforts': supported, 'default_effort': default})
    model = ChatOpenAI(model='fixture', api_key='fixture', extra_body={'provider': {'order': ['chosen']}})
    reduced = constrain_default_reasoning(model, 'openrouter', 'one_step_lower')
    if expected is None:
        assert reduced is model
    else:
        assert reduced.kwargs['extra_body']['reasoning'] == {'effort': expected}
        assert reduced.kwargs['extra_body']['provider'] == {'order': ['chosen'], 'require_parameters': True}
    assert 'reasoning' not in model.extra_body


def test_schema_reaches_provider_and_preserves_tools_routing_and_reasoning():
    requests = []
    def respond(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, json={
            "id": "fixture", "model": "fixture", "object": "chat.completion",
            "choices": [{"index": 0, "finish_reason": "stop", "message": {
                "role": "assistant", "content": '{"action":"index","arguments":{}}',
            }}],
        })
    original_extra = {"provider": {"order": ["fixture"], "allow_fallbacks": False},
                      "reasoning": {"effort": "low"}}
    with httpx.Client(transport=httpx.MockTransport(respond)) as transport:
        model = ChatOpenAI(model="fixture", api_key="fixture", max_retries=0,
                           base_url="https://openrouter.invalid/api/v1", http_client=transport,
                           extra_body=original_extra)
        with_tools = model.bind_tools([{"type": "function", "function": {
            "name": "help", "strict": True, "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        }}]).bind(extra_body={"provider": {"ignore": ["excluded"]}})
        constrained = constrain_output(with_tools, "openrouter", ACTION_SCHEMA)
        response = constrained.invoke([HumanMessage(content="Return one JSON action.")])
    assert json.loads(response.content)["action"] == "index"
    assert len(requests) == 1
    payload = requests[0]
    assert payload["response_format"] == {"type": "json_object"}
    assert payload["provider"] == {"order": ["fixture"], "allow_fallbacks": False,
                                   "ignore": ["excluded"], "require_parameters": True}
    assert payload["reasoning"] == {"effort": "low"}
    assert payload["tools"][0]["function"]["name"] == "help"
    assert "require_parameters" not in original_extra["provider"]
    assert "response_format" not in with_tools.kwargs


def test_responses_transport_receives_json_mode_for_optional_action_fields():
    model = ChatOpenAI(model="fixture", api_key="fixture", use_responses_api=True,
                       use_previous_response_id=False, store=False)
    constrained = constrain_output(model, "openrouter", ACTION_SCHEMA)
    payload = model._get_request_payload([HumanMessage(content="Return JSON")], **constrained.kwargs)
    assert payload["text"]["format"] == {"type": "json_object"}
    assert payload["extra_body"]["provider"]["require_parameters"] is True
    assert payload["store"] is False


def test_operation_read_tools_are_strict_in_the_responses_payload(monkeypatch):
    from types import SimpleNamespace
    from langchain_core.messages import AIMessage
    from langchain_core.tools import tool
    from backend.domains.agent import operation_graph
    from backend.models.agent_skills import ToolDescriptor
    @tool
    def lookup_source(page_id: str) -> str:
        """Read one source."""
        return "Body"
    descriptor = ToolDescriptor(id="user.lookup-source", name="Source", origin={"type": "user", "id": "fixture"})
    runtime = SimpleNamespace(tools=(lookup_source,), tool_descriptors=(descriptor,))
    model = ChatOpenAI(model="fixture", api_key="fixture", use_responses_api=True, store=False)
    schema = {"type": "object", "properties": {"value": {"type": "number"}},
              "required": ["value"], "additionalProperties": False}
    payloads = []
    def invoke(active, messages, state):
        payloads.append(model._get_request_payload(messages, **active.kwargs))
        return AIMessage(content='{"value":7}')
    monkeypatch.setattr(operation_graph, "_invoke_agent_model", invoke)
    graph = operation_graph.operation_workflow(model, "Read the source", 32000,
        runtime=runtime, provider="openrouter", output_schema=schema).compile()
    graph.invoke({"messages": [HumanMessage(content="Return a value")], "team_help_allowed": False})
    assert payloads[0]["tools"][0]["strict"] is True
    assert payloads[0]["tools"][0]["parameters"]["additionalProperties"] is False
    assert not payloads[0].get("text", {}).get("format")


def test_generic_object_contract_uses_json_mode_without_inventing_fields():
    model = ChatOpenAI(model="fixture", api_key="fixture")
    constrained = constrain_output(model, "openrouter", {"type": "object"})
    assert constrained.kwargs["response_format"] == {"type": "json_object"}
    assert constrained.kwargs["extra_body"]["provider"]["require_parameters"] is True


def test_ordered_learning_criteria_use_json_transport_with_complete_local_schema():
    from backend.services.agent_learning_review import review_schema
    schema = review_schema(["Conserva el nombre de participants", "No inventa el pressupost"])
    model = ChatOpenAI(model="fixture", api_key="fixture", use_responses_api=True)
    constrained = constrain_output(model, "openrouter", schema)
    payload = model._get_request_payload([HumanMessage(content="Return JSON")], **constrained.kwargs)
    assert payload["text"]["format"] == {"type": "json_object"}
    assert schema["properties"]["checks"]["prefixItems"][0]["properties"]["criterion"]["const"] == "Conserva el nombre de participants"


def test_button_variants_use_json_transport_and_keep_the_full_local_contract():
    from backend.services.button_action_contracts import button_action_schema

    schema = button_action_schema([{"name": "stat", "type": "status", "options": ["Revisió"]}], [])
    model = ChatOpenAI(model="fixture", api_key="fixture", use_responses_api=True)
    constrained = constrain_output(model, "openrouter", schema)
    payload = model._get_request_payload([HumanMessage(content="Return JSON")], **constrained.kwargs)
    assert payload["text"]["format"] == {"type": "json_object"}
    assert schema["oneOf"][0]["properties"]["button_config"]["properties"]["assignments"]["items"]["anyOf"][0]["properties"]["value"]["enum"] == ["Revisió"]


def test_dynamic_literature_maps_keep_json_transport_without_a_rejected_strict_schema():
    from backend.services.literature_ai_contracts import literature_output_schema

    schema = literature_output_schema("query_strategy", [])
    model = ChatOpenAI(model="fixture", api_key="fixture", use_responses_api=True)
    constrained = constrain_output(model, "openrouter", schema)
    payload = model._get_request_payload([HumanMessage(content="Return JSON")], **constrained.kwargs)
    assert payload["text"]["format"] == {"type": "json_object"}
    assert "concepts" in schema["properties"]
    assert schema["properties"]["concepts"]["additionalProperties"]


@pytest.mark.parametrize("provider,schema", [("other", ACTION_SCHEMA), ("openrouter", None)])
def test_unstructured_calls_and_other_transports_are_unchanged(provider, schema):
    model = object()
    assert constrain_output(model, provider, schema) is model


def test_unsupported_binding_never_silently_weakens_the_requested_format():
    with pytest.raises(ValueError, match="cannot enforce"):
        constrain_output(object(), "openrouter", ACTION_SCHEMA)


def test_operation_graph_binds_schema_after_optional_tools(monkeypatch):
    from backend.domains.agent import operation_graph
    from backend.domains.agent.team_help import TeamHelp
    requests = []
    def respond(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, json={
            "id": "fixture", "model": "fixture", "object": "chat.completion",
            "choices": [{"index": 0, "finish_reason": "stop", "message": {
                "role": "assistant", "content": '{"action":"index","arguments":{}}',
            }}],
        })
    monkeypatch.setattr(operation_graph, "_invoke_agent_model", lambda model, messages, state: model.invoke(messages))
    with httpx.Client(transport=httpx.MockTransport(respond)) as transport:
        model = ChatOpenAI(model="fixture", api_key="fixture", max_retries=0,
                           base_url="https://openrouter.invalid/api/v1", http_client=transport)
        graph = operation_graph.operation_workflow(model, "Return JSON", 32000,
            team_help=TeamHelp({}, True), provider="openrouter", output_schema=ACTION_SCHEMA).compile()
        for help_allowed in [True, False]:
            result = graph.invoke({"messages": [HumanMessage(content="Return JSON")],
                                   "team_help_allowed": help_allowed})
            assert json.loads(result["messages"][-1].content)["action"] == "index"
    assert requests[0]["tools"][0]["function"]["strict"] is True
    assert "tools" not in requests[1]
    assert all(r["response_format"] == {"type": "json_object"} for r in requests)


def test_fallback_tool_transport_keeps_its_protocol_and_validates_final_answer():
    from backend.agent.json_tool_model import JsonToolModel
    from backend.domains.agent.team_help import HELP_TOOL
    requests = []
    def respond(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, json={
            "id": "fixture", "model": "fixture", "object": "chat.completion",
            "choices": [{"index": 0, "finish_reason": "stop", "message": {
                "role": "assistant", "content": json.dumps({"action": "finish", "text":
                    '{"action":"index","arguments":{}}'}),
            }}],
        })
    with httpx.Client(transport=httpx.MockTransport(respond)) as transport:
        model = ChatOpenAI(model="fixture", api_key="fixture", max_retries=0,
                           base_url="https://openrouter.invalid/api/v1", http_client=transport)
        wrapped = JsonToolModel(model).bind_tools([HELP_TOOL])
        constrained = constrain_output(wrapped, "openrouter", ACTION_SCHEMA)
        response = constrained.invoke([HumanMessage(content="Return JSON")])
    assert json.loads(response.content) == {"action": "index", "arguments": {}}
    assert constrained.schemas == wrapped.schemas
    assert requests[0]["response_format"] == {"type": "json_object"}
    assert requests[0]["provider"]["require_parameters"] is True
    unwrapped = constrain_output(JsonToolModel(model), "openrouter", ACTION_SCHEMA)
    assert unwrapped.model.kwargs["response_format"] == {"type": "json_object"}


def test_capped_podcast_action_preserves_fallback_transport_and_provider_settings(monkeypatch):
    from backend.agent.json_tool_model import JsonToolModel
    from backend.domains.agent import operation_graph
    from backend.domains.agent.team_help import HELP_TOOL
    monkeypatch.setattr(operation_graph, '_invoke_agent_model', lambda model, messages, state: model.invoke(messages))
    sent = []
    def respond(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={'id': 'fixture', 'model': 'fixture', 'object': 'chat.completion',
            'choices': [{'index': 0, 'finish_reason': 'stop', 'message': {'role': 'assistant',
                'content': json.dumps({'action': 'finish', 'text': '{"action":"index","arguments":{}}'})}}]})
    with httpx.Client(transport=httpx.MockTransport(respond)) as transport:
        model = ChatOpenAI(model='fixture', api_key='fixture', http_client=transport,
            base_url='https://test.invalid/v1', extra_body={'provider': {'order': ['chosen']}})
        wrapped = JsonToolModel(model).bind_tools([HELP_TOOL])
        graph = operation_graph.operation_workflow(wrapped, 'Return one action', 32000,
            provider='openrouter', output_schema=ACTION_SCHEMA, max_output_tokens=16384).compile()
        result = graph.invoke({'messages': [HumanMessage(content='Read this passage')], 'team_help_allowed': False})
    assert json.loads(result['messages'][-1].content) == {'action': 'index', 'arguments': {}}
    assert sent[0]['max_completion_tokens'] == 16384
    assert sent[0]['response_format'] == {'type': 'json_object'}
    assert sent[0]['provider'] == {'order': ['chosen'], 'require_parameters': True}
    assert 'tools' not in sent[0]
    assert model.max_tokens is None


@pytest.mark.parametrize('optional', [True, False, None])
@pytest.mark.parametrize('responses', [True, False])
def test_binary_off_default_preserves_schema_transport_and_provider_policy(monkeypatch, optional, responses):
    from backend.domains.agent.structured_output import constrain_default_reasoning
    monkeypatch.setattr('backend.services.model_reasoning.reasoning_options',
        lambda *_: {'supported_efforts': [], 'supports_reasoning_disable': optional})
    model = ChatOpenAI(model='binary', api_key='fixture', use_responses_api=responses,
        extra_body={'provider': {'order': ['chosen'], 'allow_fallbacks': False}})
    formatted = constrain_output(model, 'openrouter', ACTION_SCHEMA).bind(max_tokens=16384)
    result = constrain_default_reasoning(formatted, 'openrouter', 'off_if_optional')
    if optional is not True:
        assert result is formatted
        return
    payload = model._get_request_payload([HumanMessage(content='One bounded assignment')], **result.kwargs)
    assert payload['extra_body']['reasoning'] == {'enabled': False}
    assert payload['extra_body']['provider'] == {'order': ['chosen'], 'allow_fallbacks': False, 'require_parameters': True}
    assert ('text' in payload) is responses
    assert 'reasoning' not in model.extra_body
    assert result.kwargs['max_tokens'] == 16384


@pytest.mark.parametrize('explicit', [{'reasoning': {}}, {'reasoning': {'enabled': True}},
    {'reasoning': {'enabled': False}}, {'thinking': {'type': 'enabled'}}, {'thinking': {'type': 'disabled'}}])
def test_binary_off_never_overrides_explicit_native_or_gateway_choice(monkeypatch, explicit):
    from backend.domains.agent.structured_output import constrain_default_reasoning
    monkeypatch.setattr('backend.services.model_reasoning.reasoning_options', lambda *_: pytest.fail('explicit setting wins'))
    model = ChatOpenAI(model='binary', api_key='fixture', extra_body=explicit)
    assert constrain_default_reasoning(model, 'openrouter', 'off_if_optional') is model


def test_optional_binary_default_keeps_fallback_tool_protocol(monkeypatch):
    from backend.agent.json_tool_model import JsonToolModel
    from backend.domains.agent.structured_output import constrain_default_reasoning
    from backend.domains.agent.team_help import HELP_TOOL
    monkeypatch.setattr('backend.services.model_reasoning.reasoning_options',
        lambda *_: {'supported_efforts': [], 'supports_reasoning_disable': True})
    model = ChatOpenAI(model='binary', api_key='fixture', extra_body={'provider': {'order': ['chosen']}})
    wrapped = JsonToolModel(model).bind_tools([HELP_TOOL])
    constrained = constrain_default_reasoning(constrain_output(wrapped, 'openrouter', ACTION_SCHEMA),
        'openrouter', 'off_if_optional')
    assert isinstance(constrained, JsonToolModel) and constrained.schemas == wrapped.schemas
    payload = model._get_request_payload([HumanMessage(content='Return JSON')], **constrained.model.kwargs)
    assert payload['extra_body']['reasoning'] == {'enabled': False}
    assert payload['response_format'] == {'type': 'json_object'}
    assert payload['extra_body']['provider'] == {'order': ['chosen'], 'require_parameters': True}


@pytest.mark.parametrize('model_id,upstream,adapted', [
    ('openai/gpt-fixture', 'chosen', True), ('fixture', 'openai', True), ('fixture', 'deepinfra', False),
])
def test_quoted_anchor_enums_are_portable_on_openai_and_remain_strict_locally(model_id, upstream, adapted):
    import copy
    import jsonschema
    from backend.services.agent_execution import _validate_output
    from backend.services.podcast_brief_edits import _anchor_schema
    schema = {'type': 'object', 'properties': {
        'before': _anchor_schema('La font diu "provisional". Cal esperar.'),
        'path': {'type': 'string', 'enum': [r'C:\Docs', 'safe']}},
        'required': ['before', 'path'], 'additionalProperties': False}
    original = copy.deepcopy(schema)
    model = ChatOpenAI(model=model_id, api_key='fixture', extra_body={
        'provider': {'order': [upstream], 'allow_fallbacks': False}})
    constrained = constrain_output(model, 'openrouter', schema)
    native = constrained.kwargs['response_format']['json_schema']['schema']
    for name in ('before', 'path'):
        assert ('enum' not in native['properties'][name]) == adapted
    assert native['properties']['before']['maxLength'] == 512
    assert schema == original
    assert constrained.kwargs['extra_body']['provider'] == {
        'order': [upstream], 'allow_fallbacks': False, 'require_parameters': True}
    valid = {'before': 'La font diu "provisional".', 'path': r'C:\Docs'}
    assert json.loads(_validate_output(json.dumps(valid), schema)) == valid
    with pytest.raises(jsonschema.ValidationError):
        _validate_output(json.dumps({**valid, 'before': 'An invented anchor.'}), schema)
    with pytest.raises(jsonschema.ValidationError):
        _validate_output(json.dumps({**valid, 'path': 'unknown'}), schema)


def test_openai_safe_enums_and_literal_enum_data_are_preserved():
    from backend.domains.agent.structured_output import _native_schema
    schema = {'type': 'object', 'properties': {'choice': {'type': 'string', 'enum': ['a', 'b']},
        'literal': {'enum': [{'enum': ['quoted "data"']}]}}}
    assert _native_schema(schema, openai_literals=True) == schema


@pytest.mark.parametrize("responses", [True, False])
def test_synthesis_json_mode_includes_an_explicit_input_instruction(monkeypatch, responses):
    from backend.domains.agent import operation_graph
    sent = []
    def capture(model, messages, state):
        from langchain_core.messages import AIMessage
        sent.append(model.bound._get_request_payload(messages, **model.kwargs))
        return AIMessage(content='{"summary":"Checked"}')
    monkeypatch.setattr(operation_graph, "_invoke_agent_model", capture)
    model = ChatOpenAI(model="gpt-6.2-sol", api_key="fixture", use_responses_api=responses)
    schema = {"type": "object", "properties": {"summary": {"type": "string"}, "extra": {"type": "object"}}}
    graph = operation_graph.operation_workflow(model, "Review the evidence.", 32000,
        provider="openai", output_schema=schema).compile()
    prompt = '{"phase":"source-synthesis","reviewed_passages":57}'
    graph.invoke({"messages": [HumanMessage(content=prompt)]})
    payload, = sent
    assert (payload["text"]["format"] if responses else payload["response_format"]) == {"type": "json_object"}
    inputs = payload["input" if responses else "messages"]
    assert "JSON" in str(inputs[0]["content"])
    assert prompt in str(inputs[-1]["content"])
