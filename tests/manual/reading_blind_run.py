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


def _operation(runtime, prompt, schema):
    options = dict(reading_pinned=True, reading_review_notes=4, reading_result_cache=False, reading_single_attempt=True)
    return runtime._structured_operation(prompt, schema, 240, 1, options)


def _settings(runtime):
    if runtime.correction_crop is not None:
        raise ValueError("Unexpected external context")
    operation = _operation(runtime, "{}", {"type": "object"}).model_dump(mode="json")
    return canonical_hash([runtime.provider, runtime.model, runtime.agent_id, runtime.skill_id,
                           runtime.input_budget, runtime.instructions, runtime.performance_options,
                           runtime.provider_base_url, runtime.cost_optimization, runtime.reuse_results,
                           runtime.snapshot.model_dump(mode="json"), operation])


def _pair(reader, reviewer):
    from backend.services.reading_model_qualification import profile

    left, right = profile(reader, "book"), profile(reviewer, "fragments")
    if (reader.snapshot.scope != reviewer.snapshot.scope or not left.pricing or not right.pricing
            or (left.provider, left.model) == (right.provider, right.model)):
        raise ValueError("Expected distinct priced models in the same scope")
    status = reviewer.qualification("fragments")
    if status["status"] != "qualified" or status.get("key") != right.key:
        raise PermissionError("Unqualified verifier")
    return [_settings(reader), _settings(reviewer), left.key, right.key]


def engine_id(runtime, reviewer=None):
    """Fingerprint the executing reading package and the governed provider snapshot."""
    from hashlib import sha256
    from backend.services import reading_source_trial

    backend = Path(reading_source_trial.__file__).resolve().parents[1]
    modules = [path for path in backend.rglob("*.py")
               if "tests" not in path.relative_to(backend).parts and "__pycache__" not in path.parts]
    code = {str(path.relative_to(backend)): sha256(path.read_bytes()).hexdigest() for path in modules}
    code["transport"] = sha256(Path(__file__).read_bytes()).hexdigest()
    return canonical_hash([code, _settings(runtime) if reviewer is None else _pair(runtime, reviewer)])


def run_sample(runtime, identifier: str, ceiling: Decimal, pdf: Path, first: int, output: Path, stop: Path,
               *, reviewer=None, last: int | None = None, expected_pdf: str | None = None, expected_engine: str | None = None):
    """Stop on uncertain writes. Never replay a different prompt or rely on a response cache."""
    from backend.services.agent_execution import operation_session, run_sync

    identity = engine_id(runtime, reviewer)
    settings = _settings(runtime) if reviewer is None else _pair(runtime, reviewer)

    def check():
        current = _settings(runtime) if reviewer is None else _pair(runtime, reviewer)
        if current != settings:
            raise RuntimeError("Runtime changed during sample")

    if expected_engine is not None and expected_engine != identity:
        raise ValueError("Changed engine")
    output.mkdir(mode=0o700, exist_ok=False)
    records = []

    def transport(prompt, schema, role):
        if stop.exists() or not budget.active():
            raise RuntimeError("Stopped before dispatch")
        check()
        target = reviewer if reviewer is not None and role in {"review", "verify"} else runtime
        if target.count_tokens(prompt, output_schema=schema) >= target.input_budget:
            raise ValueError("Request outside input budget")
        op = _operation(target, prompt, schema)
        request = canonical_hash([target.provider, target.model, target.snapshot.revision, op.model_dump(mode="json")])
        base = output / f"{len(records):02}"
        saved = base.with_suffix(".json")
        _write(base.with_suffix(".started"), dict(request=request, role=role))
        with operation_session(target.snapshot), budget.attempted_requests(include_free=True) as calls:
            result = run_sync(op, snapshot=target.snapshot)
        if len(calls) != 1 or result.model != target.model:
            raise RuntimeError("Unaccounted model response")
        check()
        receipt = dict(provider=target.provider, model=target.model, request=request, role=role, calls=calls, text=result.result,
                       response=canonical_hash(result.result))
        _write(saved, receipt)
        records.append({k: v for k, v in receipt.items() if k != "text"})
        return receipt["text"]

    with budget.session(identifier), budget.trial_limit(identifier, ceiling):
        result = _run(pdf, first, first + 3 if last is None else last, "ca", compact(transport), compact(transport),
                      expected_pdf=expected_pdf, planned=True)
    check()
    if reviewer is not None:
        result.update(shared_model=False, verifier_key=settings[3])
    result.pop("seal")
    result["mode"] = "metered"
    result["engine"] = identity
    result["qualification_key"] = runtime.qualification().get("key")
    result["seal"] = canonical_hash(result)
    _write(output / "trace.json", records)
    _write(output / "result.json", result)
    return result


def run_extension(runtime, identifier: str, start: Decimal, release: dict, expected_hash: str,
                  engine: str, sources: dict, output: Path, stop: Path, *, reviewer=None):
    """Execute a reviewed release once, with a single shared ceiling. Never read assessments."""
    from hashlib import sha256

    if (canonical_hash(release) != expected_hash or set(release) != {"engine", "samples"}
            or not engine or release["engine"] != engine or engine_id(runtime, reviewer) != engine or len(release["samples"]) != 8
            or len(sources) != 8 or {item["pdf"] for item in release["samples"]} != sources.keys()
            or any(set(item) != {"first", "pdf"} or type(item["first"]) is not int or item["first"] < 1
                   for item in release["samples"])):
        raise ValueError("Invalid or changed release")
    for digest, path in sources.items():
        if sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("Changed PDF")
    state = budget.status(identifier)
    if (not start.is_finite() or start < 0 or start != Decimal(str(state["spent_usd"]))
            or state["reserved_usd"] or stop.exists()):
        raise ValueError("Stale baseline or unsettled reservation")
    output.mkdir(mode=0o700, exist_ok=False)
    ceiling = start + Decimal("0.15")
    for index, item in enumerate(release["samples"]):
        if stop.exists():
            raise RuntimeError("Stopped before dispatch")
        run_sample(runtime, identifier, ceiling, sources[item["pdf"]], item["first"],
                   output / str(index), stop, reviewer=reviewer, expected_pdf=item["pdf"], expected_engine=engine)
        balance = budget.status(identifier)
        if balance["reserved_usd"] or Decimal(str(balance["spent_usd"])) > ceiling:
            raise RuntimeError("Unsettled extension")


def run_windows(runtime, reviewer, identifier, ceiling, pdf, output, stop, *,
                expected_pdf, expected_engine, eur_per_usd, baseline):
    """Private staged reading only. Reserve the final share for cross-window synthesis."""
    from hashlib import sha256
    from io import BytesIO

    from pypdf import PdfReader
    from reading_blind_gate import book_envelope

    data = pdf.read_bytes()
    if (reviewer is None or sha256(data).hexdigest() != expected_pdf
            or engine_id(runtime, reviewer) != expected_engine):
        raise ValueError("Unbound book or verifier")
    pages = len(PdfReader(BytesIO(data)).pages)
    envelope = book_envelope(pages, eur_per_usd)[5]
    if (not baseline.is_finite() or baseline < 0 or not ceiling.is_finite() or ceiling <= baseline):
        raise ValueError("Invalid book budget")
    limit = min(ceiling, baseline + envelope["page_usd"] * pages)

    def settled():
        state = budget.status(identifier)
        cost = Decimal(str(state["spent_usd"]))
        if state["reserved_usd"] or not baseline <= cost <= limit:
            raise RuntimeError("Unsettled book balance")
        return cost

    if settled() != baseline or stop.exists():
        raise RuntimeError("Stale baseline or stopped book")
    output.mkdir(mode=0o700, exist_ok=False)
    windows = []
    for first in range(1, pages + 1, 4):
        if stop.exists() or settled() >= limit:
            raise RuntimeError("Stopped before window")
        last = min(pages, first + 3)
        row = run_sample(runtime, identifier, limit, pdf, first, output / str(first), stop,
                         reviewer=reviewer, last=last, expected_pdf=expected_pdf, expected_engine=expected_engine)
        settled()
        if (row["seal"] != canonical_hash({k: v for k, v in row.items() if k != "seal"})
                or row["engine"] != expected_engine or row["pdf_sha256"] != expected_pdf
                or (row["first"], row["last"]) != (first, last)):
            raise ValueError("Unbound window")
        if row["status"] != "candidate" and not row.get("pending_review"):
            raise RuntimeError("Technical stop during reading")
        windows.append(dict(first=first, last=last, seal=row["seal"], status=row["status"]))
    if sha256(pdf.read_bytes()).hexdigest() != expected_pdf:
        raise ValueError("Book changed")
    result = dict(windows=windows, pending=[w["first"] for w in windows if w["status"] != "candidate"],
                  spent_usd=str(settled() - baseline), automatic_approval=False, synthesis_pending=True)
    _write(output / "windows.json", result)
    return result
