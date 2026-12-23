"""Private metered transport. The host supplies a scoped runtime and an existing grant."""
from decimal import Decimal
import json
from pathlib import Path

from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.services import reading_budget as budget
from backend.services.reading_source_trial import _run
from backend.services.reading_source_wire import compact


def _write(path, value):
    with path.open("x", encoding="utf-8") as file:
        json.dump(value, file, ensure_ascii=False)


def run_sample(runtime, identifier: str, ceiling: Decimal, pdf: Path, first: int, output: Path, stop: Path):
    """Stop on uncertain writes. Never replay a different prompt or rely on a response cache."""
    from backend.services.agent_execution import operation_session, run_sync

    output.mkdir(mode=0o700, exist_ok=False)
    records = []

    def transport(prompt, schema, role):
        if stop.exists() or not budget.active():
            raise RuntimeError("Stopped before dispatch")
        if runtime.count_tokens(prompt, output_schema=schema) >= runtime.input_budget:
            raise ValueError("Request outside input budget")
        options = dict(reading_review_notes=4, reading_result_cache=False, reading_single_attempt=True)
        op = runtime._structured_operation(prompt, schema, 240, 1, options)
        request = canonical_hash([runtime.provider, runtime.model, runtime.snapshot.revision, op.model_dump(mode="json")])
        base = output / f"{len(records):02}"
        saved = base.with_suffix(".json")
        _write(base.with_suffix(".started"), dict(request=request, role=role))
        with operation_session(runtime.snapshot), budget.attempted_requests() as calls:
            result = run_sync(op, snapshot=runtime.snapshot)
        if len(calls) != 1 or result.model != runtime.model:
            raise RuntimeError("Unaccounted model response")
        receipt = dict(request=request, role=role, calls=calls, text=result.result,
                       response=canonical_hash(result.result))
        _write(saved, receipt)
        records.append({k: v for k, v in receipt.items() if k != "text"})
        return receipt["text"]

    with budget.session(identifier), budget.trial_limit(identifier, ceiling):
        result = _run(pdf, first, first + 3, "ca", compact(transport), compact(transport))
    _write(output / "trace.json", records)
    _write(output / "result.json", result)
    return result
