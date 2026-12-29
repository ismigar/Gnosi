"""Provider failover that is safe for cached, request-independent workflows."""

from __future__ import annotations

import asyncio
import logging
import re

from typing import Any, Callable, Iterable, Protocol, runtime_checkable

from backend.services.agent_cancellation import check_provider_cancellation
from backend.services.agent_execution_trace import record
from backend.services.provider_health import (
    is_available,
    record_failure,
    record_success,
)


log = logging.getLogger(__name__)


def is_retryable_provider_error(error: BaseException, *, ordered: bool = False) -> bool:
    """Fail over on capacity and transport errors, never policy or access refusals."""
    from backend.services.agent_cancellation import AgentTurnCancelled
    from backend.services.openrouter_response_validation import provider_fallback_blocked

    if isinstance(error, (AgentTurnCancelled, PermissionError, FileNotFoundError)):
        return False
    text = str(error).lower()
    body = getattr(error, "body", None)
    if provider_fallback_blocked(error) or "agent_budget_exceeded" in text:
        return False
    status = getattr(error, "status_code", None) or getattr(getattr(error, "response", None), "status_code", None)
    if status is None and (match := re.search(r"(?:^|\bhttp(?:/\d(?:\.\d)?)? |\b(?:error code|status)[: ]+)([45]\d{2})\b", text)):
        status = int(match.group(1))
    # A rejected, unbilled 402 envelope can move to a separately authorized
    # provider. Never replay a buffered answer or re-enable SDK retries.
    if ordered and status == 200 and isinstance(body, dict) and not body.get("choices") and not body.get("id"):
        detail = body.get("error")
        return isinstance(detail, dict) and str(detail.get("code")) == "402"
    if status is not None:
        return status in {408, 429, 500, 502, 503, 504, 529} or (ordered and status == 402)
    if isinstance(error, (TimeoutError, ConnectionError, OSError)):
        return True
    return any(marker in text for marker in (
        "timeout", "timed out", "temporarily unavailable", "connection reset", "connection error",
    ))


def _model_label(model: object) -> str:
    return str(getattr(model, "model_name", None) or getattr(model, "model", None) or "ai")


@runtime_checkable
class ProviderCandidate(Protocol):
    """Minimal runnable surface required by the failover proxy."""

    def invoke(
        self,
        input: object,
        config: object = None,
        **kwargs: object,
    ) -> object: ...

    def bind_tools(self, tools: object, **kwargs: object) -> "ProviderCandidate": ...


def require_provider_candidate(value: object) -> ProviderCandidate:
    """Validate the minimal LangChain surface at the third-party boundary."""
    if not isinstance(value, ProviderCandidate):
        raise TypeError("provider model must expose invoke() and bind_tools()")
    return value


class ProviderFallbackModel:
    """A small Runnable-compatible proxy that tries equivalent candidates."""

    def __init__(self, candidates: Iterable[tuple[str, str, ProviderCandidate]], *, ordered: bool = False) -> None:
        self.ordered = ordered
        self._candidates = [
            (str(p), str(m), model) for p, m, model in candidates if model is not None
        ]
        if not self._candidates:
            raise ValueError("at least one provider candidate is required")
        self.fallback_events: list[dict[str, str]] = []
        self.gnosi_provider = self._candidates[0][0]
        self.model_name = self._candidates[0][1]
        self.model = self.model_name

    def map_candidates(self, transform: Callable[[str, str, Any], Any]) -> ProviderFallbackModel:
        """Apply transport bindings to each client without dropping the chain."""
        return ProviderFallbackModel(
            [(p, name, transform(p, name, model)) for p, name, model in self._candidates],
            ordered=self.ordered,
        )

    def bind(self, **kwargs: Any) -> ProviderFallbackModel:
        return self.map_candidates(lambda _provider, _name, client: client.bind(**kwargs))

    @staticmethod
    def _fits(provider: str, name: str, client: Any, prompt: Any) -> bool:
        from backend.domains.agent.runtime_tools import _model_context_window
        from backend.services.agent_context_budget import messages_budget

        messages = prompt.to_messages() if hasattr(prompt, "to_messages") else prompt
        if not isinstance(messages, list):
            return True
        budget = messages_budget(messages, name, _model_context_window(provider, name),
                                 getattr(client, "kwargs", {}).get("tools"))
        return bool(budget["fits"])

    def _reserve_next(self) -> None:
        # The graph already reserved the first transmission. Charge every
        # additional attempt to the same operation, ancestors and spend cap.
        from backend.services.agent_execution import before_model_call
        check_provider_cancellation()
        before_model_call()

    def invoke(
        self,
        input: object,
        config: object = None,
        **kwargs: object,
    ) -> object:
        last: BaseException | None = None
        for index, (provider, model_name, candidate) in enumerate(self._candidates):
            if not is_available(provider, model_name):
                self.fallback_events.append(
                    {
                        "from": provider,
                        "to": "",
                        "model": model_name,
                        "reason": "circuit_open",
                    }
                )
                continue
            if index and self.ordered and not self._fits(provider, model_name, candidate, input):
                continue
            if last is not None:
                self._reserve_next()
            check_provider_cancellation()
            record("provider.request", {"provider": provider, "model": model_name, "messages": input, "binding": getattr(candidate, "kwargs", {})})
            try:
                response = (
                    candidate.invoke(input, config=config, **kwargs)
                    if config is not None
                    else candidate.invoke(input, **kwargs)
                )
                record("provider.response", {"provider": provider, "model": model_name, "response": response})
                record_success(provider, model_name)
                if index:
                    metadata = getattr(response, "additional_kwargs", None)
                    if not isinstance(metadata, dict):
                        metadata = {}
                    metadata["gnosi_provider_fallback"] = {
                        "from": self._candidates[0][0],
                        "to": provider,
                        "model": model_name,
                        "reason": type(last).__name__ if last else "transient_error",
                    }
                    try:
                        setattr(response, "additional_kwargs", metadata)
                    except Exception:  # pragma: no cover - provider message may be immutable
                        pass
                return response
            except Exception as error:  # noqa: BLE001
                record("provider.error", {"provider": provider, "model": model_name, "type": type(error).__name__, "message": str(error)})
                last = error
                retryable = is_retryable_provider_error(error, ordered=self.ordered)
                circuit = record_failure(provider, model_name, error) if retryable else {}
                if not retryable or index == len(self._candidates) - 1:
                    raise
                self.fallback_events.append(
                    {
                        "from": provider,
                        "to": self._candidates[index + 1][0],
                        "model": self._candidates[index + 1][1],
                        "reason": type(error).__name__,
                        "cooldown_seconds": str(circuit["cooldown_seconds"]),
                    }
                )
                log.warning(
                    "Provider %s/%s failed transiently; trying %s/%s",
                    provider,
                    model_name,
                    self._candidates[index + 1][0],
                    self._candidates[index + 1][1],
                )
        raise last or RuntimeError("all provider candidates are temporarily unavailable")

    async def ainvoke(
        self,
        input: object,
        config: object = None,
        **kwargs: object,
    ) -> object:
        """Invoke candidates asynchronously so request cancellation reaches providers.

        LangGraph's synchronous nodes can still use :meth:`invoke`, while the
        cancellation bridge prefers this method when a provider exposes it. A
        candidate without ``ainvoke`` is isolated in a worker thread and still
        benefits from bounded graph cancellation and provider failover.
        """
        last: BaseException | None = None
        for index, (provider, model_name, candidate) in enumerate(self._candidates):
            if not is_available(provider, model_name):
                self.fallback_events.append(
                    {
                        "from": provider,
                        "to": "",
                        "model": model_name,
                        "reason": "circuit_open",
                    }
                )
                continue
            if index and self.ordered and not await asyncio.to_thread(self._fits, provider, model_name, candidate, input):
                continue
            if last is not None:
                await asyncio.to_thread(self._reserve_next)
            check_provider_cancellation()
            record("provider.request", {"provider": provider, "model": model_name, "messages": input, "binding": getattr(candidate, "kwargs", {})})
            try:
                method = getattr(candidate, "ainvoke", None)
                if callable(method):
                    if config is not None:
                        response = await method(input, config=config, **kwargs)
                    else:
                        response = await method(input, **kwargs)
                elif config is not None:
                    response = await asyncio.to_thread(
                        candidate.invoke, input, config=config, **kwargs
                    )
                else:
                    response = await asyncio.to_thread(candidate.invoke, input, **kwargs)
                record("provider.response", {"provider": provider, "model": model_name, "response": response})
                record_success(provider, model_name)
                if index:
                    metadata = getattr(response, "additional_kwargs", None)
                    if not isinstance(metadata, dict):
                        metadata = {}
                    metadata["gnosi_provider_fallback"] = {
                        "from": self._candidates[0][0],
                        "to": provider,
                        "model": model_name,
                        "reason": type(last).__name__ if last else "transient_error",
                    }
                    try:
                        setattr(response, "additional_kwargs", metadata)
                    except Exception:  # pragma: no cover - provider message may be immutable
                        pass
                return response
            except asyncio.CancelledError:
                raise
            except Exception as error:  # noqa: BLE001
                record("provider.error", {"provider": provider, "model": model_name, "type": type(error).__name__, "message": str(error)})
                last = error
                retryable = is_retryable_provider_error(error, ordered=self.ordered)
                circuit = record_failure(provider, model_name, error) if retryable else {}
                if not retryable or index == len(self._candidates) - 1:
                    raise
                self.fallback_events.append(
                    {
                        "from": provider,
                        "to": self._candidates[index + 1][0],
                        "model": self._candidates[index + 1][1],
                        "reason": type(error).__name__,
                        "cooldown_seconds": str(circuit["cooldown_seconds"]),
                    }
                )
                log.warning(
                    "Provider %s/%s failed transiently; trying %s/%s",
                    provider,
                    model_name,
                    self._candidates[index + 1][0],
                    self._candidates[index + 1][1],
                )
        raise last or RuntimeError("all provider candidates are temporarily unavailable")

    def bind_tools(
        self,
        tools: object,
        **kwargs: object,
    ) -> "ProviderFallbackModel":
        bound: list[tuple[str, str, ProviderCandidate]] = []
        for provider, model_name, candidate in self._candidates:
            try:
                bound.append((provider, model_name, candidate.bind_tools(tools, **kwargs)))
            except Exception as error:  # noqa: BLE001
                if not is_retryable_provider_error(error):
                    raise
                log.warning(
                    "Provider %s/%s could not bind tools; excluding it", provider, model_name
                )
        return ProviderFallbackModel(
            bound, ordered=self.ordered,
        )

    def __getattr__(self, name: str) -> object:
        return getattr(self._candidates[0][2], name)


def wrap_provider_candidates(
    primary: tuple[str, str, ProviderCandidate],
    fallbacks: Iterable[tuple[str, str, ProviderCandidate]],
    *, ordered: bool = False,
) -> ProviderFallbackModel:
    """Create a proxy while preserving the configured primary candidate first."""
    return ProviderFallbackModel([primary, *list(fallbacks)], ordered=ordered)
