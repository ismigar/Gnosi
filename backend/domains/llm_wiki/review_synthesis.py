"""Ground the final synthesis in accepted changes, including their exact quotations."""
from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from backend.domains.llm_wiki import synthesis_grounding
from backend.domains.llm_wiki.chunking import encoded, records
from backend.domains.llm_wiki.contextual_reading import ContextualReader, fingerprint
from backend.domains.llm_wiki.independent_review import fits_review
from backend.domains.llm_wiki.review_chapters import chapter_material, plan_chapters
from backend.domains.llm_wiki.semantic_contracts import MAP_SCHEMA, validate_schema

if TYPE_CHECKING:
    from backend.domains.llm_wiki.ingestion import ReviewRuntime
    from backend.domains.llm_wiki.semantic_reading import SemanticReader


def validate_summary(answer: dict[str, object]) -> None:
    validate_schema(answer, MAP_SCHEMA)
    if not str(answer["summary"]).strip():
        raise ValueError("Return a substantive synthesis of the source")


def map_request(maximum: int, items: list[dict[str, object]]) -> dict[str, object]:
    return {"reading_engine": "semantic", "output_schema": MAP_SCHEMA, "material": items, "instruction":
            f"Synthesize ALL supplied evidence within {maximum} UTF-8 bytes. Preserve the accepted claims, "
            "corrections, attribution and qualifications for the following review."}


def reduce_for_context(worker: ContextualReader, reviewer: ReviewRuntime, material: list[dict[str, object]],
                       complete_fits: Callable[[list[dict[str, object]]], bool]) -> list[dict[str, object]]:
    maximum = max(160, min(2000, reviewer.input_budget // 12))
    def fits_items(items: list[dict[str, object]]) -> bool:
        return fits_review(reviewer, "source-synthesis", worker.title, worker.language, map_request(maximum, items))
    def compact(items: list[dict[str, object]]) -> str:
        request = map_request(maximum, items)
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


def _check_binding(saved: dict[str, Any]) -> None:
    """Check integrity before treating a different identity as a change of input."""
    if "positions" not in saved and "binding" not in saved:
        return  # Pre-selection receipts have no binding.
    key, positions = saved.get("key"), saved.get("positions")
    if (not isinstance(key, str) or not isinstance(positions, list)
            or saved.get("binding") != fingerprint([key, positions, saved.get("answer")])):
        raise ValueError("Invalid cached editorial pair selection")


def refresh_restated_claim_review(state: dict[str, Any], reviewer: str) -> bool:
    """On explicit resume, re-open editorial synthesis, not already-bound passage audits."""
    saved = state.get("independent_synthesis")
    if (not reviewer or state.get("independent_revision") != reviewer or not state.get("completed")
            or not state.get("hierarchical_reading") or not state.get("units_prepared")
            or not state.get("independent_reviews") or not isinstance(saved, dict)
            or not saved.get("binding") or saved.get("phrase_pairs") is True
            or any(state.get(k) for k in ("pending_audits", "pending_review_groups", "extraction_requests"))):
        return False
    _check_binding(saved)
    state.pop("independent_synthesis")
    state["unit_joins"] = []
    state["completed"] = False
    return True


def _bound_selection(saved: dict[str, Any], size: int, *, legacy: bool) -> list[int]:
    """Never project a cached one-based decision onto a different pair."""
    offered = saved.get("offered")
    if type(offered) is not int or not 0 <= offered <= size:
        raise ValueError("Invalid cached editorial pair count")
    if legacy:
        if "positions" in saved or "binding" in saved:
            raise ValueError("Unexpected positions in a legacy editorial review")
        return list(range(offered))
    positions = saved.get("positions")
    if (not isinstance(positions, list) or len(positions) != offered
            or not all(type(i) is int and 0 <= i < size for i in positions)
            or sorted(set(positions)) != positions):
        raise ValueError("Invalid cached editorial pair selection")
    return positions


def _select_pairs(source: dict[str, Any], original: list[list[dict[str, Any]]], pairs: list[list[dict[str, Any]]],
                  questions: bool, reviewer: ReviewRuntime, fits: Callable[[str, dict[str, object]], bool],
                  ) -> tuple[list[int], dict[str, Any]]:
    """Use the original offer as the ceiling and maintain ascending checkpoint positions."""
    from backend.domains.llm_wiki.cross_fragment_units import offer

    def select(order: list[int], limit: int | None = None) -> tuple[list[int], dict[str, Any]]:
        chosen: list[int] = []
        output = source
        for index in order:
            positions = sorted([*chosen, index])
            candidate = offer(source, [original[i] for i in positions], questions=questions)
            if len(encoded(candidate["possible_equivalents"]).encode()) > 25000:
                continue
            if limit is not None and reviewer.count_tokens(encoded(candidate)) > limit:
                continue
            if fits("source-synthesis", candidate):
                chosen, output = positions, candidate
        return chosen, output

    ordinary = [i for i, pair in enumerate(original) if "_idea_field" not in pair[0]]
    selected, payload = select(ordinary)
    # Keep already fitting rule/example comparisons through both reorderings.
    # These are drawn from the initial selection under the same evidence budget.
    protected = {i for i in selected if original[i][0].get("_question_pair")}
    def preserves(chosen: list[int]) -> bool:
        return len(chosen) >= len(selected) and protected.issubset(chosen)
    by_id = {id(pair): i for i, pair in enumerate(original)}
    order = [by_id[id(pair)] for pair in pairs if "_idea_field" not in pair[0]]
    if selected and order != ordinary:
        preferred, candidate = select(order, reviewer.count_tokens(encoded(payload)))
        if preserves(preferred):
            selected, payload = preferred, candidate
    if len(ordinary) < len(original):
        from backend.domains.llm_wiki.cross_fragment_units import _quotes, signature
        # The extra candidate can overlap an ordinary nomination. Keep the
        # reserved distant pair and as many top-ranked comparisons as fit.
        ids = {signature(n) for n in original[-1]}
        eligible = [i for i in order if not ids.intersection(map(signature, original[i]))]
        distant = bool(order and not _quotes(original[order[0]][0]) & _quotes(original[order[0]][1]))
        if distant and order[0] not in eligible:
            return selected, payload
        limit = reviewer.count_tokens(encoded(payload)) if selected else None
        def size(i: int) -> int:
            block = offer({"instruction": ""}, [original[i]], questions=True)["possible_equivalents"]
            return len(encoded(block).encode())
        for keep in dict.fromkeys((len(eligible), min(len(eligible), 3), int(distant))):
            alternatives = eligible[:keep] + sorted(eligible[keep:], key=lambda i: (i not in protected, size(i)))
            alternatives.insert(int(distant), len(original) - 1)
            preferred, candidate = select(alternatives, limit)
            if len(original) - 1 in preferred and preserves(preferred):
                return preferred, candidate
    return selected, payload


def _nominations(engine: SemanticReader, worker: ContextualReader,
                 reviewed: list[tuple[dict[str, object], dict[str, object]]] | None,
                 questions: bool, *, repeated_titles: bool = False, phrase_pairs: bool = False,
                 repeated_evidence: bool = False, document_editorial: bool = False,
                 sample_policy: bool = False) -> list[list[dict[str, Any]]]:
    from backend.domains.llm_wiki.cross_fragment_units import _candidates, proposals
    from backend.domains.llm_wiki.editorial_classification import nominate
    if not reviewed:
        return []
    if document_editorial:
        pairs = proposals(reviewed, worker.dimensions, claims=engine.review_claims,
                          repeated_titles=repeated_titles, phrase_pairs=True,
                          repeated_evidence=repeated_evidence, document_editorial=True, sample_policy=sample_policy)
    elif phrase_pairs:
        pairs = proposals(reviewed, worker.dimensions, claims=engine.review_claims,
                          repeated_titles=repeated_titles, phrase_pairs=True, repeated_evidence=repeated_evidence)
    elif questions and "review_pair_hints" in engine.state:
        pairs = proposals(reviewed, worker.dimensions, claims=engine.review_claims, repeated_titles=repeated_titles)
    elif repeated_titles:
        pairs = proposals(reviewed, worker.dimensions, questions, repeated_titles=True)
    else:
        pairs = proposals(reviewed, worker.dimensions, questions)
    if questions and engine.state.get("review_planning"):
        if candidate := nominate(_candidates(reviewed), worker.dimensions):
            pairs.append(candidate)
    return pairs


def editorial_heading() -> dict[str, object]:
    return {
        "reading_engine": "semantic",
        "instruction": ("Compare these already reviewed source-backed notes from the complete document. "
                        "Do not reread or reconstruct the source. Keep every independently useful answer. "
                        "Preserve exact original quotations, conditions and attribution, and abstain if a "
                        "different application would affect what the reader does. Return a short summary of decisions."),
    }


def _remaining_editorial(engine: SemanticReader, worker: ContextualReader, reviewer: ReviewRuntime,
                        original: list[list[dict[str, Any]]], selected: list[int]) -> list[list[Any]]:
    """Compare the remaining same-source candidates without re-running extraction.

    The completed synthesis is already durable. Each optional cohort is
    fingerprinted and is still subject to the existing per-book reservation
    and context limits. If no further work is affordable, publish retained notes.
    """
    from backend.domains.llm_wiki.cross_fragment_units import offer, review_decisions, signature
    from backend.domains.llm_wiki.reading_batch_recovery import PassageReviewIssue, ReadingInputTooLarge, ReadingResultInvalid
    from backend.domains.llm_wiki.recovery import _can_retry
    from backend.services.reading_budget import ReadingBudgetError

    sent = set(selected)
    state = getattr(engine, "state", {})
    separate = bool(state.get("editorial_layout_phase"))
    state.pop("unfinished_editorial", None)
    state.pop("editorial_retry_manifest", None)
    handled = {signature(note) for number in sent for note in original[number]}
    pending = [pair for i, pair in enumerate(original)
               if i not in sent and pair[0].get("_document_editorial")
               and (separate or ("_idea_field" not in pair[0] and not pair[0].get("_editorial_in_synthesis_only")))
               and not handled.intersection(map(signature, pair))]
    if not pending or not getattr(worker, "job_id", ""):
        return []
    heading = editorial_heading()
    groups: list[list[list[dict[str, Any]]]] = []
    unfinished: list[list[dict[str, Any]]] = []
    def fits(group: list[list[dict[str, Any]]]) -> bool:
        value = offer(heading, group, questions=True)
        return (len(encoded(value["possible_equivalents"]).encode()) <= 25000 and
                fits_review(reviewer, "source-synthesis", worker.title, worker.language, value))

    for pair in pending:
        if groups and fits([*groups[-1], pair]):
            groups[-1].append(pair)
        elif fits([pair]):
            groups.append([pair])
        else:
            unfinished.append(pair)
    result: list[list[Any]] = []
    for index, group in enumerate(groups):
        payload = offer(heading, group, questions=True)
        schema = payload["output_schema"]
        def validate(answer: dict[str, object]) -> None:
            _validate_final(answer, schema)
        try:
            answer = worker.ask("document-editorial-" + fingerprint([reviewer.identity, payload])[:24],
                                "source-synthesis", payload, validate, schema, executor=reviewer)
        except ReadingBudgetError:
            unfinished.extend(pair for rest in groups[index:] for pair in rest)
            break
        except (PassageReviewIssue, ReadingInputTooLarge, ReadingResultInvalid, ValueError):
            unfinished.extend(group)
            continue
        except Exception as exc:
            if not _can_retry(exc):
                raise
            unfinished.extend(pair for rest in groups[index:] for pair in rest)
            break
        result.extend(review_decisions(group, answer, language=worker.language,
                                       standalone=True, flag_declined=True))
    if unfinished:
        if separate:
            state["unfinished_editorial"] = sorted({signature(note) for pair in unfinished for note in pair})
            state["editorial_retry_manifest"] = {
                "groups": unfinished, "runtime": reviewer.identity, "language": worker.language, "title": worker.title,
                "dimensions": worker.dimensions, "version": 1,
            }
        warning = "Document editorial review was incomplete. Notes without a verified editorial decision were kept."
        if warning not in engine.reader.warnings:
            engine.reader.warnings.append(warning)
    engine.reader.models.extend(worker.models)
    return result


def _synthesis_pairs(engine: SemanticReader, worker: ContextualReader,
                     material_ready: list[tuple[dict[str, object], dict[str, object]]] | None,
                     saved: dict[str, Any], questions: bool
                     ) -> tuple[list[list[dict[str, Any]]], bool, bool, bool, bool, bool, bool]:
    # Replaying the same paid answer must not authorize an edit rejected by the original rules.
    standalone = "review_pair_hints" in engine.state
    # A saved answer is bound to the candidates it saw under its original policy.
    # Replay may have been produced on either side of the nomination change.
    policy = bool(questions and (not saved or saved.get("repeated_titles")))
    phrase_policy = bool(questions and (not saved or saved.get("phrase_pairs")))
    evidence_policy = bool(phrase_policy and engine.state.get("claim_memory") == 3
                           and (not saved or saved.get("repeated_evidence")))
    editorial_policy = bool(evidence_policy and engine.state.get("document_editorial")
                            and (not saved or saved.get("document_editorial")))
    sample_policy = bool(editorial_policy and (not saved or saved.get("sample_policy")))
    if editorial_policy:
        pairs = _nominations(engine, worker, material_ready, questions, repeated_titles=policy,
                             phrase_pairs=True, repeated_evidence=True, document_editorial=True, sample_policy=sample_policy)
    elif evidence_policy:
        pairs = _nominations(engine, worker, material_ready, questions, repeated_titles=policy,
                             phrase_pairs=True, repeated_evidence=True)
    elif phrase_policy:
        pairs = _nominations(engine, worker, material_ready, questions, repeated_titles=policy, phrase_pairs=True)
    else:
        pairs = _nominations(engine, worker, material_ready, questions, repeated_titles=policy)

    return pairs, standalone, policy, phrase_policy, evidence_policy, editorial_policy, sample_policy


def _fit_synthesis_evidence(worker: ContextualReader, reviewer: ReviewRuntime, *,
                            payload: dict[str, Any], global_map: str, notes_map: str,
                            findings: list[dict[str, object]], base: dict[str, Any], instruction: str,
                            fits: Callable[[str, dict[str, object]], bool],
                            chapters: list[dict[str, Any]]) -> dict[str, Any]:
    if not fits("source-synthesis", payload):
        material: list[dict[str, object]] = [{"source_map": global_map}, {"notes_map": notes_map}]
        if chapters:
            material = ([] if "verified_notes" in payload else material) + chapters
            instruction += " Prefer verified chapter evidence over preliminary maps. Reconcile across chapters."
        elif "verified_notes" in payload:
            material = [{"verified_note": note} for note in records(payload["verified_notes"])]
        for finding in ([] if chapters else findings):
            corrections = finding["corrections"]
            if isinstance(corrections, list) and len(corrections) > 1:
                material.extend({**finding, "corrections": [change]} for change in corrections)
            else:
                material.append(finding)
        def complete_fits(items: list[dict[str, object]]) -> bool:
            return fits("source-synthesis", {**base, "reviewed_evidence": items, "instruction": instruction})
        summaries = reduce_for_context(worker, reviewer, material, complete_fits)
        payload = {**base, "reviewed_evidence": summaries, "instruction": instruction}
    return payload


def _finish_editorial(engine: SemanticReader, worker: ContextualReader, reviewer: ReviewRuntime,
                      enabled: bool, pairs: list[list[dict[str, Any]]], positions: list[int]) -> None:
    if enabled:
        engine.state["unit_joins"].extend(_remaining_editorial(engine, worker, reviewer, pairs, positions))
        engine.save()


def _synthesis_request(global_map: str, notes_map: str, findings: list[dict[str, object]],
                       reviewed: list[tuple[dict[str, object], dict[str, object]]] | None,
                       pending_count: int) -> tuple[dict[str, Any], dict[str, Any], str]:
    instruction = ("Write the final synthesis in the requested language. Apply the accepted corrections and their evidence "
                   "to the source and note maps. Reconcile from the passages upward: revise section conclusions and the "
                   "overall thesis wherever a reviewed detail narrows, contradicts or corrects a higher-level map. "
                   "Preserve attribution, disagreement, qualifications and the limits of the sample.")
    base = {"reading_engine": "semantic", "output_schema": MAP_SCHEMA, "reviewed_passages": len(findings)}
    if pending_count:
        instruction = ("Write a partial synthesis in the requested language from the verified notes and findings only. "
                       "State that some passages await manual review. Preserve qualifications, attribution and "
                       "disagreement. Do not infer missing claims or generalize to the whole document.")
        base["pending_passages"] = pending_count
    payload: dict[str, Any] = {**base, "source_map": global_map, "notes_map": notes_map, "findings": findings, "instruction": instruction}
    if pending_count:
        payload["verified_notes"] = [{"title": note["title"], "body": note["body_md"]}
                                     for _, plan in reviewed or [] for note in records(plan["notes"])]
    return base, payload, instruction


def _restore_grounded(engine: SemanticReader, saved: dict[str, Any], schema: dict[str, Any],
                      findings: list[dict[str, object]],
                      reviewed: list[tuple[dict[str, object], dict[str, object]]] | None,
                      worker: ContextualReader, reviewer: ReviewRuntime) -> str:
    answer = saved["answer"]
    _validate_final(answer, schema)
    grounded = synthesis_grounding.grounded(answer, findings, reviewed, worker, reviewer)
    if grounded != answer:
        saved["answer"] = grounded
        if "binding" in saved:
            saved["binding"] = fingerprint([saved["key"], saved["positions"], grounded])
        engine.reader.models.extend(worker.models)
        engine.save()
    return str(grounded["summary"]).strip()


def _ask_grounded(payload: dict[str, Any], findings: list[dict[str, object]],
                  reviewed: list[tuple[dict[str, object], dict[str, object]]] | None,
                  worker: ContextualReader, reviewer: ReviewRuntime,
                  fits: Callable[[str, dict[str, object]], bool]) -> dict[str, Any]:
    schema = payload["output_schema"]
    # Reuse paid checkpoints with their original identity. Only new synthesis
    # responses can add the short thesis; this needs no additional model call.
    from backend.domains.llm_wiki.resource_thesis import PROMPT

    with_thesis = {**payload, "instruction": str(payload.get("instruction") or "") + PROMPT}
    if fits("source-synthesis", with_thesis):
        payload = with_thesis

    if payload.get("findings") and payload["findings"] == findings:
        linked = synthesis_grounding.with_support(payload)
        if fits("source-synthesis", linked):
            payload = linked

    def validate(answer: dict[str, object]) -> None:
        _validate_final(answer, payload["output_schema"] if "support" in answer else schema)
        synthesis_grounding.links(answer, len(findings))

    raw = worker.ask("independent-synthesis", "source-synthesis", payload, validate, payload["output_schema"], executor=reviewer)
    final = synthesis_grounding.grounded(raw, findings, reviewed, worker, reviewer)
    final.pop("support", None)
    return final


def synthesize(engine: SemanticReader, worker: ContextualReader, reviewer: ReviewRuntime, global_map: str,
               notes_map: str, findings: list[dict[str, object]], *,
               reviewed: list[tuple[dict[str, object], dict[str, object]]] | None = None,
               sections: list[dict[str, Any]] | None = None, pending_count: int = 0) -> str:
    from backend.domains.llm_wiki.cross_fragment_units import offer, proposals, review_decisions
    base, payload, instruction = _synthesis_request(global_map, notes_map, findings, reviewed, pending_count)
    saved = engine.state.get("independent_synthesis") or {}
    if saved:
        engine.state["unit_joins"] = []
        _check_binding(saved)
    inputs: list[Any] = [reviewer.identity, worker.title, worker.language, payload]
    chapters = plan_chapters(engine, worker, reviewer, reviewed, findings, payload)
    if chapters:
        inputs.append(["chapter-v1", [c.identity() for c in chapters]])
    if sections:
        inputs.append(sections)
    if saved.get("key") == fingerprint(inputs):
        return _restore_grounded(engine, saved, MAP_SCHEMA, findings, reviewed, worker, reviewer)
    material_ready = reviewed if engine.state.get("units_prepared") else None
    questions = bool(engine.state.get("hierarchical_reading"))
    pairs, standalone, policy, phrase_policy, evidence_policy, editorial_policy, sample_policy = _synthesis_pairs(
        engine, worker, material_ready, saved, questions)

    def receipt(options: list[list[dict[str, Any]]], *, legacy: bool) -> str:
        shown = offer({"instruction": ""}, options, questions=questions and not legacy)
        data = [*inputs, options, reviewer.input_budget, shown]
        return fingerprint(data if legacy else ["selected-pairs-v1", *data])

    separate_editorial = bool(editorial_policy and engine.state.get("editorial_layout_phase"))
    identity = receipt(pairs, legacy=False) if pairs else fingerprint(inputs)
    if separate_editorial:
        identity = fingerprint(["separate-editorial-v1", identity])
    legacy = False
    if saved and saved.get("key") != identity and material_ready and not separate_editorial:
        # Paid earlier reviews only offered a prefix of the pre-distance ranking.
        previous = proposals(material_ready, worker.dimensions, False) if questions else pairs
        if previous and saved.get("key") == receipt(previous, legacy=True):
            legacy = True
            pairs, identity = previous, saved["key"]
    if saved.get("key") == identity:
        positions = _bound_selection(saved, len(pairs), legacy=legacy)
        chosen = [pairs[i] for i in positions]
        schema = offer(payload, chosen, questions=questions and not legacy)["output_schema"] if chosen else MAP_SCHEMA
        summary = _restore_grounded(engine, saved, schema, findings, reviewed, worker, reviewer)
        engine.state["unit_joins"] = review_decisions(chosen, saved["answer"], language=worker.language,
                                                      standalone=standalone, flag_declined=standalone)
        _finish_editorial(engine, worker, reviewer, editorial_policy, pairs, positions)
        return summary

    original = pairs
    if questions and material_ready:
        from backend.domains.llm_wiki.cross_fragment_units import across_reviews
        pairs = across_reviews(pairs, getattr(engine, "review_windows", {}), material_ready)
    def fits(phase: str, value: dict[str, object]) -> bool:
        return fits_review(reviewer, phase, worker.title, worker.language, value)

    payload = _fit_synthesis_evidence(worker, reviewer, payload=payload, global_map=global_map,
                                      notes_map=notes_map, findings=findings, base=base, instruction=instruction, fits=fits,
                                      chapters=chapter_material(engine, worker, reviewer, chapters) if chapters else [])
    # Offer edits only in space left after accounting for *all* review findings.
    # A verbose pair need not crowd out shorter ones below it. Never trim a
    # pair's evidence. Bind the actual order for one-based decisions on resume.
    selected: list[int]
    if separate_editorial:
        selected = []
    else:
        selected, payload = _select_pairs(payload, original, pairs, questions, reviewer, fits)
    pairs = [original[i] for i in selected]
    from backend.domains.llm_wiki.review_section_context import reconcile
    payload = reconcile(engine, worker, reviewer, payload, sections or [])
    final = _ask_grounded(payload, findings, reviewed, worker, reviewer, fits)
    engine.state["unit_joins"] = review_decisions(pairs, final, language=worker.language, standalone=standalone,
                                                  flag_declined=standalone)
    engine.state["independent_synthesis"] = {
        "key": identity, "answer": final, "offered": len(pairs), "positions": selected,
        **({"pending_passages": pending_count} if pending_count else {}),
        "binding": fingerprint([identity, selected, final]), "repeated_titles": policy, "phrase_pairs": phrase_policy,
        **({"repeated_evidence": True} if evidence_policy else {}),
        **({"document_editorial": True} if editorial_policy else {}),
        **({"sample_policy": True} if sample_policy else {})}
    engine.reader.models.extend(worker.models)
    engine.save()
    _finish_editorial(engine, worker, reviewer, editorial_policy, original, selected)
    return str(final["summary"]).strip()
