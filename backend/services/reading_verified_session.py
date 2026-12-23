"""Governed transport for qualified verification and explicitly budgeted control runs."""
from __future__ import annotations

from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.services import reading_budget
from backend.services import reading_hybrid_review as fragments
from backend.services import reading_relation_review as relations
from backend.services.reading_model_qualification import profile


def _run(runtime, claims, citations, seed, identity):
    from backend.services.agent_execution import operation_session, run_sync

    if identity.role != "verifier" or not identity.pricing or runtime.correction_crop is not None:
        raise ValueError("Incompatible verifier")
    if not reading_budget.active():
        raise PermissionError("No active reading budget")
    records = []

    def ask(prompt, schema):
        if (profile(runtime, identity.contract) != identity or not reading_budget.active()
                or runtime.count_tokens(prompt, output_schema=schema) >= identity.context):
            raise ValueError("Changed verifier or insufficient context")
        operation = runtime._structured_operation(prompt, schema, 240, 1, dict(
            **({"reading_review_output": 2560} if schema == fragments.SCHEMA and len(claims) <= 24 else {}),
            reading_review_notes=len({v["page"] for v in citations.values()}),
            reading_pinned=True, reading_result_cache=False, reading_single_attempt=True))
        with operation_session(runtime.snapshot), reading_budget.attempted_requests(include_free=True) as calls:
            result = run_sync(operation, snapshot=runtime.snapshot)
        if (result.model != identity.model or len(calls) != 1
                or profile(runtime, identity.contract) != identity):
            raise ValueError("Unexpected verifier response")
        records.append(dict(profile=identity.key, model=result.model, call=calls[0],
                            request=canonical_hash([prompt, schema]), text=result.result))
        return result.result

    judge = fragments.assess if identity.contract == "fragments" else relations.review
    return judge(claims, citations, ask, seed=seed), records


def verify(runtime, claims, citations, *, seed, contract):
    identity = profile(runtime, contract)
    status = runtime.qualification(contract)
    if status["status"] != "qualified" or status.get("key") != identity.key:
        raise PermissionError("Unqualified reading verifier")
    return _run(runtime, claims, citations, seed, identity)[0]


def capture_panel(runtime, inputs, *, seed, contract="fragments"):
    """Calibration only, under an explicit existing grant. No answers enter this path."""
    if len(inputs) != 24 or any(set(item) != {"note", "claim", "source"} for item in inputs):
        raise ValueError("Expected 24 unlabeled controls")
    identity = profile(runtime, contract)
    claims = [fragments.Claim(item["claim"], str(i)) for i, item in enumerate(inputs)]
    citations = {str(i): dict(page=x["note"], quote=x["source"]) for i, x in enumerate(inputs)}
    results, exchanges = _run(runtime, claims, citations, seed, identity)
    report = dict(input=canonical_hash(inputs), results=results, trace=[canonical_hash(x) for x in exchanges])
    return dict(inputs=inputs, exchanges=exchanges, seal=canonical_hash(report))
