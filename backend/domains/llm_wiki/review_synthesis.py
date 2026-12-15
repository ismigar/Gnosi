"""Ground the final synthesis in accepted changes, including their exact quotations."""
from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from backend.domains.llm_wiki.chunking import encoded, records
from backend.domains.llm_wiki.contextual_reading import ContextualReader, fingerprint
from backend.domains.llm_wiki.independent_review import fits_review
from backend.domains.llm_wiki.semantic_contracts import MAP_SCHEMA, validate_schema

if TYPE_CHECKING:
    from backend.domains.llm_wiki.ingestion import ReviewRuntime
    from backend.domains.llm_wiki.semantic_reading import SemanticReader


def validate_summary(answer: dict[str, object]) -> None:
    validate_schema(answer, MAP_SCHEMA)
    if not str(answer["summary"]).strip():
        raise ValueError("Return a substantive synthesis of the source")


def reduce_for_context(worker: ContextualReader, reviewer: ReviewRuntime, material: list[dict[str, object]],
                       complete_fits: Callable[[list[dict[str, object]]], bool]) -> list[dict[str, object]]:
    maximum = max(160, min(2000, reviewer.input_budget // 12))
    def map_request(items: list[dict[str, object]]) -> dict[str, object]:
        return {"reading_engine": "semantic", "output_schema": MAP_SCHEMA, "material": items, "instruction":
                f"Synthesize ALL supplied evidence within {maximum} UTF-8 bytes. Preserve the accepted claims, "
                "corrections, attribution and qualifications for the following review."}
    def fits_items(items: list[dict[str, object]]) -> bool:
        return fits_review(reviewer, "source-synthesis", worker.title, worker.language, map_request(items))
    def compact(items: list[dict[str, object]]) -> str:
        request = map_request(items)
        def validate(answer: dict[str, object]) -> None:
            validate_summary(answer)
            if len(str(answer["summary"]).encode()) > maximum:
                raise ValueError("Compress the complete evidence within the requested synthesis size")
        answer = worker.ask("review-map-" + fingerprint(request)[:24], "source-synthesis", request, validate, MAP_SCHEMA, executor=reviewer)
        return str(answer["summary"]).strip()

    while not complete_fits(material):
        groups: list[list[dict[str, object]]] = []
        for item in material:
            if not fits_items([item]):
                raise RuntimeError("The reading reviewer needs more context for a complete synthesis finding")
            if not groups or not fits_items([*groups[-1], item]):
                groups.append([])
            groups[-1].append(item)
        summaries: list[dict[str, object]] = [{"reviewed_evidence": compact(group)} for group in groups]
        if len(summaries) >= len(material) and len(encoded(summaries)) >= len(encoded(material)):
            raise RuntimeError("The reading reviewer needs more context to combine its synthesis")
        material = summaries
    return material


def _validate_final(answer: dict[str, object], schema: dict[str, Any]) -> None:
    validate_schema(answer, schema)
    validate_summary({"summary": answer["summary"]})
    ids = [row["pair"] for row in records(answer.get("edits"))]
    for kind in ("combine", "covered"):
        values = answer.get(kind)
        if isinstance(values, list):
            ids.extend(values)
    if not all(type(i) is int for i in ids) or len(set(ids)) != len(ids):
        raise ValueError("Use integer pair numbers in only one list")


def synthesize(engine: SemanticReader, worker: ContextualReader, reviewer: ReviewRuntime, global_map: str,
               notes_map: str, findings: list[dict[str, object]], *,
               reviewed: list[tuple[dict[str, object], dict[str, object]]] | None = None) -> str:
    from backend.domains.llm_wiki.cross_fragment_units import offer, proposals, review_decisions
    instruction = ("Write the final synthesis in the requested language. Apply the accepted corrections and their evidence "
                   "to the source and note maps. Reconcile from the passages upward: revise section conclusions and the "
                   "overall thesis wherever a reviewed detail narrows, contradicts or corrects a higher-level map. "
                   "Preserve attribution, disagreement, qualifications and the limits of the sample.")
    base = {"reading_engine": "semantic", "output_schema": MAP_SCHEMA, "reviewed_passages": len(findings)}
    payload: dict[str, Any] = {**base, "source_map": global_map, "notes_map": notes_map, "findings": findings, "instruction": instruction}
    saved = engine.state.get("independent_synthesis") or {}
    if saved.get("key") == fingerprint([reviewer.identity, worker.title, worker.language, payload]):
        validate_summary(saved["answer"])
        engine.state["unit_joins"] = []
        return str(saved["answer"]["summary"]).strip()
    pairs = proposals(reviewed, worker.dimensions) if reviewed and engine.state.get("units_prepared") else []
    identity = fingerprint([reviewer.identity, worker.title, worker.language, payload,
                            *([pairs, reviewer.input_budget, offer({"instruction": ""}, pairs)] if pairs else [])])
    if saved.get("key") == identity:
        # Restore without repeating intermediate map requests on books that needed compression.
        chosen = pairs[:saved["offered"]]
        schema = offer(payload, chosen)["output_schema"] if chosen else MAP_SCHEMA
        _validate_final(saved["answer"], schema)
        engine.state["unit_joins"] = review_decisions(chosen, saved["answer"], language=worker.language)
        return str(saved["answer"]["summary"]).strip()

    def fits(phase: str, value: dict[str, object]) -> bool:
        return fits_review(reviewer, phase, worker.title, worker.language, value)

    if not fits("source-synthesis", payload):
        material: list[dict[str, object]] = [{"source_map": global_map}, {"notes_map": notes_map}]
        for finding in findings:
            corrections = finding["corrections"]
            if isinstance(corrections, list) and len(corrections) > 1:
                material.extend({**finding, "corrections": [change]} for change in corrections)
            else:
                material.append(finding)
        def complete_fits(items: list[dict[str, object]]) -> bool:
            return fits("source-synthesis", {**base, "reviewed_evidence": items, "instruction": instruction})
        summaries = reduce_for_context(worker, reviewer, material, complete_fits)
        payload = {**base, "reviewed_evidence": summaries, "instruction": instruction}
    # Offer edits only in space left after accounting for *all* review findings.
    for size in range(len(pairs), 0, -1):
        candidate = offer(payload, pairs[:size])
        if (len(encoded(candidate["possible_equivalents"]).encode()) <= 25000 and fits("source-synthesis", candidate)):
            payload = candidate
            pairs = pairs[:size]
            break
    else:
        pairs = []
    schema = payload["output_schema"]

    def validate(answer: dict[str, object]) -> None:
        _validate_final(answer, schema)

    final = worker.ask("independent-synthesis", "source-synthesis", payload, validate, schema, executor=reviewer)
    engine.state["unit_joins"] = review_decisions(pairs, final, language=worker.language)
    engine.state["independent_synthesis"] = {"key": identity, "answer": final, "offered": len(pairs)}
    engine.reader.models.extend(worker.models)
    engine.save()
    return str(final["summary"]).strip()
