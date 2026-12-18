"""Carry a passage's supported notes across an independent correction."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from backend.domains.llm_wiki.audit_findings import preserves_source_evidence
from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.reading_quality import validate_boundary_coverage
from backend.domains.llm_wiki.semantic_contracts import TEXT, bind_quotations, obj


COVERAGE_QUOTES = {"type": "array", "items": {**obj({"quote": TEXT, "source_key": TEXT}), "required": ["quote"]}}
COVERAGE_INSTRUCTION = (
    "Keep the coverage reason concise. Cite exact primary evidence even"
    " for an omission. In coverage_quotes supply the additional exact excerpts supporting each claim in the"
    " coverage reason, including a continuation, attribution or qualification from a neighbouring original."
    " Citing those words only in the prose does not attach their evidence.")
FINDING_REFERENCES = "Previous findings and anchors use the keys of prior_findings."


def shortened_repair_draft(request: dict[str, Any]) -> dict[str, Any]:
    return {**request, "rejected_draft": {"omitted": "Reconstruct the passage from the supplied originals and return concise notes."}}


def single_quote_proposal(request: dict[str, Any]) -> dict[str, Any] | None:
    """Reconstruct the previous paid request for a cache lookup with the same originals and findings."""
    schema = request.get("output_schema", {})
    instruction = request.get("instruction", "")
    if (request.get("reading_engine") != "semantic" or request.get("phase") != "source-repair"
            or "coverage_quotes" not in schema.get("properties", {}) or COVERAGE_INSTRUCTION not in instruction):
        return None
    properties = {k: v for k, v in schema["properties"].items() if k != "coverage_quotes"}
    return {**request, "output_schema": {**schema, "properties": properties}, "instruction":
            instruction.replace(COVERAGE_INSTRUCTION, "Use exact primary evidence even for an omission.", 1)}


def _map_previous_findings(previous: dict[str, Any], names: dict[str, str]) -> dict[str, Any]:
    history = previous.copy()
    if "findings" in history:
        history["findings"] = [names[f] for f in previous["findings"]]
    if "anchors" in history:
        history["anchors"] = {names[f]: target for f, target in previous["anchors"].items()}
    return history


def compact_proposal_history(request: dict[str, Any]) -> dict[str, Any]:
    """Reference exact findings already present in the request, retaining all original text and targets."""
    previous = request.get("previously_rejected_proposal")
    if not previous or not request.get("prior_findings"):
        return request
    names = {row["finding"]: key for key, row in request["prior_findings"].items()
             if isinstance(row, dict) and isinstance(row.get("finding"), str)}
    # Avoid conflating a literal finding named like a reference with a different finding.
    literals = set(previous.get("findings", ())) | set(previous.get("anchors", {}))
    if not literals or not literals <= names.keys():
        return request
    return {**request, "previously_rejected_proposal": _map_previous_findings(previous, names),
            "finding_references": FINDING_REFERENCES}


def original_proposal_history(request: dict[str, Any]) -> dict[str, Any]:
    """Restore the literal historical request for governed replay without purchasing a new proposal."""
    if request.get("finding_references") != FINDING_REFERENCES:
        return request
    previous = request["previously_rejected_proposal"]
    names = {key: row["finding"] for key, row in request["prior_findings"].items()}
    if not (set(previous.get("findings", ())) | set(previous.get("anchors", {}))) <= names.keys():
        return request
    return {**{k: v for k, v in request.items() if k != "finding_references"},
            "previously_rejected_proposal": _map_previous_findings(previous, names)}


def coverage_citations(answer: dict[str, object], primary: dict[str, object],
                       originals: list[dict[str, object]]) -> list[dict[str, object]]:
    citations = [{"segment_id": primary["id"], "quote": answer["evidence_quote"]}]
    for item in records(answer.get("coverage_quotes")):
        quote = str(item["quote"])
        if not quote.strip():
            raise ValueError("Coverage evidence must contain a literal excerpt")
        selected: dict[str, object] = {"quotes": [item["quote"]]}
        if "source_key" in item:
            selected["quote_source_keys"] = [item["source_key"]]
        elif len({s["id"] for s in [primary, *originals] if quote in str(s["text"])}) != 1:
            raise ValueError("Coverage evidence must identify one supplied original")
        bound, _ = bind_quotations(selected, primary, originals)
        if bound[0] not in citations:
            citations.extend(bound)
    return [citations[0], *sorted(citations[1:], key=lambda c: (str(c["segment_id"]), str(c["quote"])))]


def amendment_schema(count: int) -> dict[str, Any]:
    return {"type": "array", "maxItems": count, "items": obj({
        "retained_note": {"type": "integer", "minimum": 1, "maximum": count},
        "replacement_note": {"type": "integer", "minimum": 0},
        "reason": TEXT, "evidence_quote": TEXT})}


def amended_passage(answer: dict[str, object], retained: list[dict[str, object]],
                    primary: dict[str, object]) -> tuple[dict[str, object], list[int | None]]:
    """Return amended notes and the original retained-note position for each of them."""
    passage = records(answer["passages"])[0]
    proposed = records(passage["notes"])
    amended: set[int] = set()
    replacements: dict[int, int] = {}
    excluded: list[dict[str, object]] = []
    for change in records(answer.get("amendments")):
        original, replacement = int(str(change["retained_note"])), int(str(change["replacement_note"]))
        quote, reason = str(change["evidence_quote"]), str(change["reason"])
        if original in amended or (replacement and (replacement in replacements or replacement > len(proposed))):
            raise ValueError("Each amendment must identify a distinct retained note and an existing replacement or zero")
        if not reason.strip() or not quote.strip() or quote not in str(primary["text"]):
            raise ValueError("Explain each changed or excluded draft note with an exact primary quotation")
        validate_boundary_coverage(reason)
        amended.add(original)
        if replacement:
            replacements[replacement] = original - 1
        else:
            excluded.append(retained[original - 1])
    kept = [note for i, note in enumerate(retained, 1) if i not in amended]
    original_positions: list[int | None] = [i for i in range(len(retained)) if i + 1 not in amended]
    accepted = list(kept)
    for i, note in enumerate(proposed, 1):
        if note in kept:
            if i in replacements:
                raise ValueError("A replacement must be distinct from the notes it keeps")
            continue
        accepted.append(note)
        original_positions.append(replacements.get(i, retained.index(note) if note in retained else None))
    if any(note not in accepted for note in excluded):
        raise ValueError("Keep a grounded original note unless an identical copy remains. Correct its text or leave the exclusion unresolved.")
    return {**passage, "notes": accepted}, original_positions


def recover_draft_evidence(unsupported: list[dict[str, object]], primary: dict[str, object],
                           sources: list[dict[str, object]], *,
                           check_locations: Callable[[list[dict[str, object]]], list[list[str]]] | None,
                           ) -> list[dict[str, object]]:
    recovered: list[dict[str, object]] = []
    for rejected in unsupported:
        citations, _ = bind_quotations(rejected, primary, sources, allow_unbound=True)
        recovered.extend({"citations": [citation], "body_md": rejected.get("body_md", "")} for citation in citations)
    if recovered and check_locations is not None:
        results = check_locations(recovered)
        recovered = [item for item, issues in zip(recovered, results, strict=True) if not issues]
    return recovered


def _missing_body_quote(notes: list[dict[str, object]], old: dict[str, object]) -> bool:
    old_body = str(old.get("body_md", ""))
    new_bodies = [str(note.get("body_md", "")) for note in notes]
    return any(
        (quote := str(citation["quote"])) in old_body and not any(quote in body for body in new_bodies)
        for citation in records(old.get("citations"))
    )


def validate_preserved_evidence(notes: list[dict[str, object]], previous: list[dict[str, object] | None],
                                recovered: list[dict[str, object]], sources: list[dict[str, object]], *,
                                page_pairs: tuple[tuple[str, str], ...] = ()) -> None:
    comparisons = [([note], old) for note, old in zip(notes, previous, strict=True) if old is not None]
    comparisons.extend((notes, old) for old in recovered)
    for current, old in comparisons:
        if preserves_source_evidence(current, old, sources, page_pairs=page_pairs):
            continue
        if _missing_body_quote(current, old):
            raise ValueError(
                "Substantiate the correction while preserving its previous source evidence: "
                "keep the exact quoted excerpt from the previous draft inside body_md as well as in citations"
            )
        raise ValueError("Substantiate the correction while preserving its previous source evidence")
