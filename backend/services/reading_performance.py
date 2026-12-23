"""Native Flex eligibility and explicit cache transport for source reading."""
from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlsplit

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage

from backend.agent.reading_model_catalog import FLEX_MODELS
from backend.services.agent_behavior import READING_PREFIX
from backend.services.agent_execution_models import AgentOperation

MODEL = "gpt-6.1-sol"
CACHE_OPTIONS = {"mode": "explicit", "ttl": "30m"}


def output_allowance(request: AgentOperation) -> int:
    """Bound a single reader response, including reserved whole-section capacity."""
    if request.options.get("reading_full_review"):
        from backend.services.reading_section_capacity import section_output
        if (bound := section_output(request)) is not None:
            return bound
    review_size = request.options.get("reading_review_notes")
    review_count = review_size if isinstance(review_size, int) and not isinstance(review_size, bool) else 0
    small_review = 0 < review_count <= 10
    review_output = 4096 if small_review and review_count <= 4 else 8192 if small_review else 16384
    if (request.operation == "knowledge.process-source.phase" and request.max_model_calls == 1
            and request.options.get("reading_pinned") and request.options.get("reading_whole_section") is True):
        # The section planner has reserved two ordinary interpretation slots.
        review_output = 32768
    if request.operation == "knowledge.process-source.phase" and review_count == 1:
        # A single note cannot split further. Evidence and resolution proofs
        # can exceed the small first-pass allowance even for one note.
        try:
            envelope = json.loads(request.input)
        except ValueError:
            envelope = None
        if isinstance(envelope, dict) and envelope.get("phase") == "verify":
            review_output = 8192
    planned = request.options.get("reading_review_output")
    # A bounded fragment verdict contains IDs and enums, never note prose.
    if (request.operation == "knowledge.process-source.phase" and request.max_model_calls == 1
            and request.options.get("reading_pinned") is True and type(planned) is int and planned == 2560):
        from backend.services.reading_hybrid_review import SCHEMA
        if request.output_schema == SCHEMA:
            return planned
    # Only a prepriced, single-call visual redistribution can borrow one
    # extra block of 2048 tokens from the eliminated middle request.
    borrowed = (planned == 18432 and review_count >= 2 and request.max_model_calls == 1
                and request.options.get("reading_review_redistribution") is True)
    if (request.operation == "knowledge.process-source.phase" and request.options.get("reading_pinned")
            and 1 <= review_count <= 12 and type(planned) is int and review_output < planned and (planned <= 16384 or borrowed)):
        try:
            envelope = json.loads(request.input)
        except ValueError:
            envelope = None
        if isinstance(envelope, dict) and envelope.get("phase") == "verify":
            return planned
    return review_output


def direct_endpoint(base_url: str | None) -> bool:
    url = urlsplit(str(base_url or "https://api.openai.com/v1"))
    return (url.scheme, url.netloc, url.path.rstrip("/"), url.query, url.fragment) == (
        "https", "api.openai.com", "/v1", "", "")


def eligible(provider: str, model: str, base_url: str | None = None) -> bool:
    return provider == "openai" and model in FLEX_MODELS and direct_endpoint(base_url)


def validate_route(selection: Any, *, enabled: bool) -> None:
    if enabled and (not eligible(selection.provider_name, str(selection.model_name or ""))
                    or selection.fallback_metadata):
        raise RuntimeError("reading_performance_route_changed")


def _block(text: str, *, cached: bool = False) -> dict[str, Any]:
    return {"type": "text", "text": text,
            **({"prompt_cache_breakpoint": {"mode": "explicit"}} if cached else {})}


def _shared_input(content: str) -> list[dict[str, Any]] | None:
    try:
        outer = json.loads(content)
        if not isinstance(outer, dict) or outer.get("operation") != "knowledge.process-source.phase":
            return None
        inner = json.loads(outer["input"])
        if not isinstance(inner, dict):
            return None
    except (ValueError, KeyError, TypeError):
        return None
    from backend.services.reading_cache_transport import REVIEW_PREFIX
    review = inner.get("phase") == "verify" and bool(inner.get("global_map"))
    keys = REVIEW_PREFIX if review else READING_PREFIX
    shared = {key: inner[key] for key in keys if key in inner}
    rest = {key: value for key, value in inner.items() if key not in shared}
    if not shared or not rest:
        return None
    def encode(value: Any) -> str:
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    # Split only the representation. Concatenating the two blocks gives one
    # complete operation envelope with exactly the same parsed values.
    common = encode(shared)[:-1] + ","
    suffix = encode(rest)[1:]
    if review and isinstance(instruction := rest.get("instruction"), str):
        from backend.domains.llm_wiki.reading_units import REVIEW_SUMMARY
        # The transport adds page-, label- and repair-specific rules after
        # this invariant. Split inside the encoded string, before those tails.
        rules, end, _ = instruction.partition(REVIEW_SUMMARY)
        if end:
            fixed = '"instruction":' + encode(rules + end)[:-1]
            rest_json = encode({"instruction": instruction, **rest})[1:]
            if rest_json.startswith(fixed):
                common += fixed
                suffix = rest_json[len(fixed):]
    prefix = '{"operation":' + encode(outer["operation"]) + ',"input":"' + encode(common)[1:-1]
    tail = encode(suffix)[1:-1] + '"'
    tail += "".join("," + encode(key) + ":" + encode(value) for key, value in outer.items()
                    if key not in {"operation", "input"}) + "}"
    return [_block(prefix, cached=True), _block(tail)]


def prepare(model: Any, messages: list[BaseMessage], *, enabled: bool = True) -> tuple[Any, list[BaseMessage]]:
    """Keep the selected model/effort/contract and never fall back from Flex."""
    base = getattr(model, "bound", model)
    identifier = str(getattr(base, "model_name", ""))
    base_url = getattr(base, "openai_api_base", None)
    if not enabled:
        from backend.services.reading_cache_transport import _STANDARD_PREFIX_MODELS, preserve_format_prefix
        extra = getattr(base, "extra_body", None) or getattr(model, "kwargs", {}).get("extra_body")
        is_standard_pair = any(identifier == name or identifier.startswith(name + "-") for name in _STANDARD_PREFIX_MODELS)
        if is_standard_pair and direct_endpoint(base_url) and not extra:
            return preserve_format_prefix(model), messages
        return model, messages
    if not eligible("openai", identifier, base_url):
        return model, messages
    extra = getattr(base, "extra_body", None) or getattr(model, "kwargs", {}).get("extra_body")
    if extra:
        raise ValueError("Reading Flex requires the direct OpenAI endpoint without body overrides")
    if identifier != MODEL:
        return model.bind(service_tier="flex"), messages
    prepared = []
    marked_input = False
    for message in messages:
        if isinstance(message, SystemMessage) and isinstance(message.content, str):
            message = message.model_copy(update={"content": [_block(message.content, cached=True)]})
        elif isinstance(message, HumanMessage) and not marked_input and isinstance(message.content, str):
            blocks = _shared_input(message.content)
            if blocks is not None:
                message = message.model_copy(update={"content": blocks})
                marked_input = True
        prepared.append(message)
    from backend.services.reading_cache_transport import preserve_format_prefix
    return preserve_format_prefix(model).bind(service_tier="flex", prompt_cache_options=dict(CACHE_OPTIONS)), prepared
