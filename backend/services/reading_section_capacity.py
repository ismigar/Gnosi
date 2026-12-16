"""One contract for quoting, restoring and dispatching large visual section reviews."""
from __future__ import annotations

from decimal import Decimal
from hashlib import sha256
import json
from typing import Any, TYPE_CHECKING

from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge
from backend.domains.llm_wiki.review_cohesion_plan import Capacity
from backend.services.agent_execution_models import AgentOperation

if TYPE_CHECKING:
    from backend.services.llm_wiki_reading_runtime import ReadingRuntime

MAX_PANELS = 13
MAX_NOTES = 48
MAX_OUTPUT = 98_304


def capacities(runtime: ReadingRuntime) -> list[Capacity]:
    """Never infer support for the largest responses from the input window."""
    from backend.agent.model_catalog import catalog_model_metadata_index
    from backend.services.reading_review_boundary import eligible
    if not eligible(runtime):
        return []
    meta = catalog_model_metadata_index().get(f"{runtime.provider}:{runtime.model}", {})
    window = meta.get("context_window")
    if type(window) is not int or window <= runtime.input_budget:
        return []
    profile = getattr(runtime.snapshot, "profile", {})
    # Without a published output limit stay on the smaller path, at most
    # the usual 64K reservation of the direct long-context reading route.
    declared = meta.get("max_output_tokens", 65_536)
    limits = [declared, window - runtime.input_budget - 2048, MAX_OUTPUT]
    limits.extend(profile[k] for k in ("max_output_tokens", "max_tokens") if profile.get(k) is not None)
    if any(type(n) is not int or n <= 0 for n in limits):
        return []
    cap = min(limits)
    if cap < 16_384:
        return []
    smaller = Capacity(32, 12, min(cap, 65_536))
    return [Capacity(MAX_NOTES, 20, cap), smaller] if cap > 65_536 else [smaller]


def section_output(request: AgentOperation) -> int | None:
    opts = request.options
    if (request.operation != "knowledge.process-source.phase" or request.max_model_calls != 1
            or request.tool_mode != "none" or opts.get("reading_pinned") is not True
            or opts.get("reading_review_redistribution") is not True or not opts.get("reading_full_review")):
        return None
    size, cap = opts.get("reading_review_notes"), opts.get("reading_review_output")
    if type(size) is not int or not 1 <= size <= MAX_NOTES or type(cap) is not int or not 4096 <= cap <= MAX_OUTPUT:
        raise ReadingInputTooLarge("Invalid section review allocation")
    data = json.loads(request.input)
    if (data.get("phase") != "verify" or data.get("reading_engine") != "semantic" or not data.get("review_units")
            or len(data.get("notes", [])) != size or not data.get("visual_pages")):
        raise ReadingInputTooLarge("Missing section review contract")
    return cap


def large_review(request: AgentOperation, digest: str | None) -> bool:
    options = getattr(request, "options", {})
    if options.get("reading_full_review"):
        return section_output(request) is not None
    if digest and options.get("reading_section_assessment") == digest and options.get("reading_pinned"):
        data = json.loads(request.input)
        return bool(data.get("phase") == "source-assessment" and data.get("original_note_positions")
                    and data.get("proposed_notes") and data.get("visual_pages", {}).get("png_sha256") == digest)
    return False


def proof(runtime: ReadingRuntime, op: AgentOperation, amount: Decimal) -> dict[str, str]:
    identity = [runtime.provider, runtime.model, runtime.instructions, op.input, op.output_schema,
                op.options, op.data.get("reading_crop_sha256")]
    return {"fingerprint": sha256(json.dumps(identity, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
            "amount": str(amount)}


def check_price(runtime: ReadingRuntime, op: AgentOperation, schema: dict[str, Any]) -> None:
    """Check the exact first request again, before the worker can reach the SDK."""
    from backend.services.reading_review_boundary import _price
    if runtime.section_reservation is None and not op.options.get("reading_full_review"):
        return
    cap = section_output(op)
    if cap is None or not any(cap <= c.output and op.options["reading_review_notes"] <= c.notes
                              for c in capacities(runtime)):
        raise ReadingInputTooLarge("Section output capacity changed")
    price = _price(runtime, op, schema, cap)
    saved = runtime.section_reservation
    if saved is None:
        # A follow-up is separately priced and reserved by the same SDK ledger.
        return
    if (price.amount > Decimal(saved["amount"])
            or proof(runtime, op, price.amount)["fingerprint"] != saved["fingerprint"]):
        raise ReadingInputTooLarge("Section request or tariff changed since planning")
