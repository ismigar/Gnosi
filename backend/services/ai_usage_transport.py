"""Observe raw provider responses before LangChain/tool output conversion."""
from __future__ import annotations

import inspect
import logging
import threading
import time
from contextvars import ContextVar
from decimal import Decimal
from typing import Any, AsyncIterator, Iterator

import httpx
import httpx2
from langchain_core.callbacks import BaseCallbackHandler
from openai import APIConnectionError, RateLimitError

from backend.services import ai_usage_ledger as ledger

log = logging.getLogger(__name__)
_active: ContextVar[dict[str, Any] | None] = ContextVar("ai_usage_call", default=None)


def _mapping(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    return value.model_dump() if callable(getattr(value, "model_dump", None)) else {}


def observe(value: Any, *, state: dict[str, Any] | None = None) -> None:
    state = state if state is not None else _active.get()
    if state is None:
        return
    payload = _mapping(value)
    response = _mapping(payload.get("response")) or payload
    usage = _mapping(response.get("usage"))
    if usage:
        state["raw_usage"] = usage
    if isinstance(response.get('is_byok'), bool):
        state['is_byok'] = response['is_byok']
    if response.get("id"):
        state["generation_id"] = str(response["id"])
    if response.get("model"):
        state["actual_model"] = str(response["model"])
    if response.get("status"):
        state["response_status"] = str(response["status"])
    if response.get("service_tier"):
        state["service_tier"] = str(response["service_tier"])


class ObservedStream:
    def __init__(self, stream: Any) -> None:
        self.stream = stream
    def __iter__(self) -> Iterator[Any]:
        for value in self.stream:
            observe(value)
            yield value
    async def __aiter__(self) -> AsyncIterator[Any]:
        async for value in self.stream:
            observe(value)
            yield value
    def __enter__(self) -> ObservedStream:
        self.stream.__enter__()
        return self
    def __exit__(self, *args: Any) -> Any:
        return self.stream.__exit__(*args)
    async def __aenter__(self) -> ObservedStream:
        await self.stream.__aenter__()
        return self
    async def __aexit__(self, *args: Any) -> Any:
        return await self.stream.__aexit__(*args)
    def __getattr__(self, name: str) -> Any:
        return getattr(self.stream, name)


def _observe_http_response(response: Any, *, state: dict[str, Any] | None = None) -> None:
    """Inspect only already buffered bodies, without consuming live streams."""
    if response is not None and getattr(response, "is_stream_consumed", False):
        state = state if state is not None else _active.get()
        if state is not None and "sdk_started" in state and "sdk_returned" not in state:
            state["sdk_returned"] = time.perf_counter()
            # An allowlist avoids attaching request ids, credentials, or arbitrary headers.
            value = getattr(response, "headers", {}).get("openai-processing-ms", "")
            if isinstance(value, str) and value.isascii() and value.isdecimal() and len(value) <= 9:
                state["provider_processing_ms"] = int(value)
            try:
                state["http_roundtrip_ms"] = round(response.elapsed.total_seconds() * 1000)
            except (AttributeError, RuntimeError):
                pass  # Some transports do not expose an elapsed time.
        try:
            observe(response.json(), state=state)
        except (ValueError, RuntimeError):
            pass


def _observed_result(value: Any) -> Any:
    if callable(getattr(value, "parse", None)) and not hasattr(value, "model_dump"):
        _observe_http_response(getattr(value, "http_response", None))
        return ObservedResource(value)
    observe(value)
    if not isinstance(value, (dict, str)) and not hasattr(value, "model_dump") and (hasattr(value, "__iter__") or hasattr(value, "__aiter__")):
        return ObservedStream(value)
    return value



def _standard_reading_timeout(current: Any) -> httpx.Timeout | None:
    """Bound connection setup and honor the reading operation's read timeout."""
    if current is None or isinstance(current, (float, int)):
        current = httpx.Timeout(current)
    if not isinstance(current, (httpx.Timeout, httpx2.Timeout)):
        return None
    connect = 45 if current.connect is None else min(current.connect, 45)
    return httpx.Timeout(connect=connect, read=current.read, write=current.write, pool=current.pool)

class ObservedResource:
    """Preserve the SDK surface, including raw-response parse and streams."""
    def __init__(self, resource: Any, sdk_client: Any = None) -> None:
        self.resource = resource
        self.sdk_client = sdk_client or getattr(resource, "_client", None)
    def __getattr__(self, name: str) -> Any:
        attribute = getattr(self.resource, name)
        if name in {"with_raw_response", "with_streaming_response"}:
            return ObservedResource(attribute, self.sdk_client)
        if name not in {"create", "parse", "stream"} or not callable(attribute):
            return attribute
        def call(*args: Any, **kwargs: Any) -> Any:
            from backend.services import reading_budget
            state = _active.get()
            if reading_budget.active():
                sdk = self.sdk_client
                if sdk is not None and hasattr(sdk, "max_retries"):
                    sdk.max_retries = 0
            if state is not None and "sdk_started" not in state:
                state["sdk_started"] = time.perf_counter()
                if (state["direct_openai"] and state["attribution"].get("operation") == "knowledge.process-source.phase"
                        and kwargs.get("service_tier") in {None, "auto", "default"}):
                    from backend.services.openai_usage_pricing import reading_model
                    if reading_model(state["provider"], state["model"]):
                        # Bind the quoted Standard tariff independently of the
                        # OpenAI project's automatic service-tier preference.
                        kwargs["service_tier"] = "default"
                    current = kwargs.get("timeout", getattr(self.sdk_client, "timeout", None))
                    timeout = _standard_reading_timeout(current)
                    if timeout is not None:
                        kwargs["timeout"] = timeout
                        state["standard_reading_transport"] = True
            result = attribute(*args, **kwargs)
            if inspect.isawaitable(result):
                async def finish() -> Any:
                    return _observed_result(await result)
                return finish()
            return _observed_result(result)
        return call


def _count(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def normalize(usage: dict[str, Any], metadata: dict[str, Any]) -> dict[str, Any]:
    input_details = _mapping(usage.get("prompt_tokens_details") or usage.get("input_tokens_details") or metadata.get("input_token_details"))
    output_details = _mapping(usage.get("completion_tokens_details") or usage.get("output_tokens_details") or metadata.get("output_token_details"))
    return {
        "input_tokens": _count(usage.get("prompt_tokens", usage.get("input_tokens", metadata.get("input_tokens")))),
        "output_tokens": _count(usage.get("completion_tokens", usage.get("output_tokens", metadata.get("output_tokens")))),
        "cached_tokens": _count(input_details.get("cached_tokens", input_details.get("cache_read"))),
        "reasoning_tokens": _count(output_details.get("reasoning_tokens", output_details.get("reasoning"))),
    }


def price(provider: str, model: str, tokens: dict[str, Any], raw: dict[str, Any], rates: dict[str, Any] | None) -> tuple[Decimal | None, str]:
    reported = ledger.decimal_cost(raw.get("cost"))
    if reported is not None:
        return reported, "reported"
    if provider in {"ollama", "local", "lmstudio", "llama-cpp", "llama.cpp"}:
        return Decimal(0), "local"
    if rates is not None and tokens["input_tokens"] is not None and tokens["output_tokens"] is not None:
        value = (Decimal(tokens["input_tokens"]) * Decimal(str(rates["cost_in"])) + Decimal(tokens["output_tokens"]) * Decimal(str(rates["cost_out"]))) / Decimal(1_000_000)
        return value, "estimated"
    return None, "unknown"


def _attach_provider_timing(messages: list[Any], state: dict[str, Any]) -> None:
    if "sdk_returned" not in state:
        return
    timing: dict[str, int] = {
        "before_sdk_ms": round((state["sdk_started"] - state["started_monotonic"]) * 1000),
        "sdk_roundtrip_ms": round((state["sdk_returned"] - state["sdk_started"]) * 1000),
    }
    timing.update((key, state[key]) for key in ("http_roundtrip_ms", "provider_processing_ms") if key in state)
    for item in messages:
        item.response_metadata["gnosi_provider_timing"] = timing


def _connection_failure(error: BaseException) -> BaseException | None:
    cause = error.__cause__
    while isinstance(cause, APIConnectionError):
        cause = cause.__cause__
    return cause


def _rejected_without_usage(error: Any, state: dict[str, Any]) -> bool:
    if state.get("raw_usage") or not state.get("sdk_started"):
        return False
    if state["direct_openai"] and isinstance(error, RateLimitError):
        body = _mapping(error.body)
        return error.status_code == 429 and not (body.get("usage") or _mapping(body.get("error")).get("usage"))
    if isinstance(error, APIConnectionError):
        return isinstance(_connection_failure(error), (
            httpx.ConnectError, httpx.ConnectTimeout, httpx2.ConnectError, httpx2.ConnectTimeout))
    return False


class UsageCallback(BaseCallbackHandler):
    run_inline = True
    raise_error = True
    def __init__(self, provider: str, model: str, api_key: str = "", *, direct_openai: bool = False) -> None:
        self.provider, self.model = provider, model
        self.api_key = api_key
        self.direct_openai = direct_openai
        self.pending: dict[str, dict[str, Any]] = {}
        self.lock = threading.Lock()
    def on_chat_model_start(self, serialized: Any, messages: Any, *, run_id: Any, **kwargs: Any) -> None:
        from backend.services import reading_budget
        state: dict[str, Any] = {"id": str(run_id), "provider": self.provider, "model": self.model, "started": time.time(),
            "started_monotonic": time.perf_counter(), "attribution": ledger.context_metadata(), "raw_usage": {},
            "reading_budget_active": reading_budget.active(), "direct_openai": self.direct_openai}
        try:
            from backend.agent.model_catalog import catalog_model_cost
            from backend.agent.model_router import load_registry
            # Ordinary metering uses published tariffs and explicit registry fields.
            # A budgeted reservation still resolves the live tariff before dispatch.
            rates = catalog_model_cost(self.provider, self.model, not state["reading_budget_active"])
            registry = load_registry(with_catalog_prices=False, metering_only=not state["reading_budget_active"],
                                     route=None if state["reading_budget_active"] else (self.provider, self.model))
            row = next((r for r in registry if r.get("provider") == self.provider and r.get("model_id") == self.model), {})
            if rates is None and "cost_in" in row and "cost_out" in row and (row["cost_in"] or row["cost_out"] or row.get("is_free")):
                rates = {"cost_in": row["cost_in"], "cost_out": row["cost_out"]}
            state["rates"] = rates
            profile = row.get("profile")
            if not profile:
                from backend.services.artificial_analysis import published_route_profile
                profile = published_route_profile(self.provider, self.model)
            state["attribution"]["profile"] = str(profile or "unrated")
        except Exception:
            state.setdefault("rates", None)
        parameters = kwargs.get("invocation_params") or {}
        state["cache_options"] = parameters.get("prompt_cache_options")
        reading_budget.reserve(str(run_id), messages, parameters, state.get("rates"), self.provider, self.model,
                               direct_openai=self.direct_openai)
        with self.lock:
            self.pending[str(run_id)] = state
        _active.set(state)
    def _finish(self, run_id: Any, result: Any = None, error: Any = None) -> None:
        with self.lock:
            state = self.pending.pop(str(run_id), None)
        if state is None:
            return
        try:
            messages = [g.message for group in getattr(result, "generations", []) for g in group if hasattr(g, "message")]
            _attach_provider_timing(messages, state)
            message = messages[0] if messages else None
            metadata = getattr(message, "usage_metadata", None) or {}
            raw = state["raw_usage"] or _mapping(getattr(result, "llm_output", None)).get("token_usage") or _mapping(getattr(message, "response_metadata", None)).get("token_usage") or {}
            tokens = normalize(raw, metadata)
            response_meta = _mapping(getattr(message, "response_metadata", None))
            generation_id = state.get("generation_id") or str(response_meta.get("id") or "")
            model = state.get("actual_model") or self.model
            # Estimates use the route's tariff frozen at invocation time, never
            # a native vendor's tariff inferred from an OpenRouter model prefix.
            cost, source = price(self.provider, model, tokens, raw, state.get("rates"))
            api_equivalent_cost = None
            if self.provider in {"claude-cli", "codex-cli"}:
                from backend.domains.agent.cli_subscription_llm import estimate_api_equivalent_usd
                api_equivalent_cost = estimate_api_equivalent_usd(
                    self.provider, model, tokens.get("input_tokens"), tokens.get("output_tokens")
                )
                cost, source = Decimal(0), "subscription"
            from backend.services.openai_usage_pricing import measured
            provider_tokens = normalize(raw, {})
            pricing = measured(self.provider, model, provider_tokens, raw, state.get("rates"),
                state.get("service_tier") or response_meta.get("service_tier"), state.get("cache_options"))
            from backend.services.openai_usage_pricing import reading_model
            observed = state.get("actual_model", "")
            same_model = observed == self.model or (bool(observed) and self.model == reading_model(self.provider, observed))
            if not self.direct_openai or not same_model:
                pricing = None
            if pricing is not None and source != "reported":
                cost, source = Decimal(pricing["cost_usd"]), "estimated"
            measured_budget_cost = None
            if state["reading_budget_active"] and self.direct_openai:
                if (pricing is not None and pricing["cache_breakdown_complete"] and state.get("generation_id")
                        and state.get("raw_usage") and (error is None or state.get("response_status") in {"completed", "incomplete"})):
                    measured_budget_cost = Decimal(pricing["cost_usd"])
            if state["reading_budget_active"] and _rejected_without_usage(error, state):
                measured_budget_cost = Decimal(0)
            # A wallet charge of zero does not mean subscription credits were
            # unused. Keep the direct provider's measured consumption separate.
            defer_budget = self.provider in {'openrouter', 'openai'} and state.get('reading_budget_active', False)
            added = ledger.write_call(provider=self.provider, model_id=model, **tokens,
                cost_usd=cost, cost_source=source, call_id=state["id"], created=state["started"],
                duration_ms=(time.time() - state["started"]) * 1000,
                status="cancelled" if isinstance(error, BaseException) and (type(error).__name__ in {"CancelledError", "AgentTurnCancelled"}) else "failed" if error is not None else "completed",
                metadata=state["attribution"], generation_id=generation_id, settle_budget=not defer_budget,
                pricing_details=pricing, refine_budget=pricing is not None and state["reading_budget_active"],
                measured_budget_cost=measured_budget_cost, api_equivalent_cost_usd=api_equivalent_cost)
            funding_confirmed = False
            if added and defer_budget and self.provider == 'openrouter':
                from backend.services.ai_usage_openrouter import budget_cost
                funding = {**raw, **({'is_byok': state['is_byok']} if 'is_byok' in state else {})}
                consumed = budget_cost(funding)
                if consumed is not None and generation_id.startswith('gen-'):
                    funding_confirmed = ledger.reconcile_budget_cost(state['id'], generation_id, consumed)
            if (added and self.provider == "openrouter" and (source != "reported" or (defer_budget and not funding_confirmed))
                    and generation_id.startswith("gen-") and self.api_key):
                from backend.services.ai_usage_openrouter import schedule
                schedule(state["id"], generation_id, self.api_key)
            for item in messages:
                item.additional_kwargs["gnosi_usage_recorded"] = True
            if added and state["attribution"]["run_id"] and tokens["input_tokens"] is not None:
                from backend.services.agent_execution_scope import current_scope
                from backend.services.agent_execution_store import increment_usage
                increment_usage(current_scope(), state["attribution"]["run_id"], self.provider, model, tokens["input_tokens"], tokens["output_tokens"] or 0)
        except Exception:
            log.exception("Could not persist model usage metadata")
        finally:
            if _active.get() is state:
                _active.set(None)
    def on_llm_end(self, response: Any, *, run_id: Any, **kwargs: Any) -> None:
        self._finish(run_id, response)
    def on_llm_error(self, error: BaseException, *, run_id: Any, **kwargs: Any) -> None:
        # SDK parse failures may retain a completion or a buffered HTTP
        # response. Recover metadata by run ID even outside the call context.
        with self.lock:
            state = self.pending.get(str(run_id))
            if state is not None:
                observe(getattr(error, "completion", None), state=state)
                _observe_http_response(getattr(error, "response", None), state=state)
                if (state.get("standard_reading_transport") and isinstance(error, APIConnectionError)
                        and isinstance(_connection_failure(error), (httpx.ReadTimeout, httpx2.ReadTimeout))):
                    setattr(error, "gnosi_reading_socket_timeout", True)
        self._finish(run_id, result=kwargs.get("response"), error=error)


def instrument(model: Any, provider: str, model_id: str | None) -> Any:
    from langchain_core.language_models import BaseChatModel
    if not isinstance(model, BaseChatModel):
        return model
    from backend.services import reading_budget
    if reading_budget.active():
        # SDK retries are opaque to callbacks. Govern each attempt at the agent
        # boundary instead, where every new invocation reserves its own budget.
        if hasattr(model, "max_retries"):
            model.max_retries = 0
        for field in ("root_client", "root_async_client"):
            client = getattr(model, field, None)
            if client is not None and hasattr(client, "max_retries"):
                client.max_retries = 0
    actual = str(getattr(model, "model_name", None) or getattr(model, "model", None) or model_id or "")
    credential = getattr(model, "openai_api_key", None)
    get_secret = getattr(credential, "get_secret_value", None)
    api_key = get_secret() if callable(get_secret) else str(credential or "")
    from backend.services.reading_performance import direct_endpoint
    root_url = getattr(getattr(model, "root_client", None), "base_url", None)
    direct_openai = (provider == "openai" and root_url is not None and direct_endpoint(str(root_url))
                     and not getattr(model, "extra_body", None))
    callback = UsageCallback(provider, actual, api_key if provider == "openrouter" else "", direct_openai=direct_openai)
    if model.callbacks is not None and not isinstance(model.callbacks, list):
        manager = model.callbacks.copy()
        manager.add_handler(callback, inherit=True)
        model.callbacks = manager
    else:
        model.callbacks = [*(model.callbacks or []), callback]
    if provider == "openrouter":
        from backend.services.openrouter_response_validation import install
        install(model)
    if hasattr(model, "stream_usage"):
        model.stream_usage = True
    for field in ("client", "async_client"):
        client = getattr(model, field, None)
        if client is not None and hasattr(client, "create"):
            setattr(model, field, ObservedResource(client))
    for field in ("root_client", "root_async_client"):
        client = getattr(model, field, None)
        if client is not None and hasattr(client, "responses"):
            client.responses = ObservedResource(client.responses)
        if client is not None and hasattr(client, "chat"):
            client.chat.completions = ObservedResource(client.chat.completions)
    return model
