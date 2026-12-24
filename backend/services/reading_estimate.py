"""Read-only source preflight; includes repeated context, output and repair allowance."""
from __future__ import annotations

import math
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

from backend.domains.llm_wiki.chunking import encoded, reading_chunk_budget, reading_chunks, records
from backend.domains.llm_wiki.contextual_reading import fingerprint
from backend.domains.llm_wiki.reading_action_contracts import action_schemas
from backend.services import llm_wiki, llm_wiki_config, llm_wiki_extractors, llm_wiki_storage
from backend.services.llm_wiki_reading_runtime import ReadingRuntime, prepare_reading_runtime
from backend.services.agent_context_budget import reading_price_counter
from backend.services import reading_budget, reading_review_forecast
from backend.services.ai_usage_dashboard import currency_context
from backend.domains.llm_wiki.reading_batch_recovery import batch_limit, reduce_batch
from backend.domains.llm_wiki.semantic_context import state_progress
from backend.domains.llm_wiki.reading_identity import canonical_hash, job_identity, identity_parts, resume_semantic_state


def estimate(resource_id: str, metadata: dict[str, object], body: str, vault_root: Path,
             source_table: dict[str, object], source_config: dict[str, object],
             brain_table_id: str, *, force: bool = False, batch_size: int = 4, granularity: str = "balanced", source_title: str = "", language: str = "") -> dict[str, Any]:
    from backend.domains.llm_wiki.reading_granularity import granularity_estimate_factors, normalize_granularity
    granularity = normalize_granularity(granularity)
    factors = granularity_estimate_factors(granularity)
    runtime = prepare_reading_runtime(vault_root)
    with llm_wiki_extractors.without_pdf_margins():
        origins, warnings = llm_wiki_extractors.extract_resource_sources(metadata, body, vault_root, source_table, source_config)
    if not origins:
        raise ValueError("No readable configured attachment or URL was found")
    semantic = getattr(runtime, "reading_engine", "legacy") == "semantic"
    from backend.services.llm_wiki_reading_runtime import prepare_review_runtime
    reviewer = prepare_review_runtime(vault_root, runtime.snapshot) if semantic else None
    capacity = min(runtime.input_budget, reviewer.input_budget) if reviewer else runtime.input_budget
    chunks = reading_chunks(origins, budget=reading_chunk_budget(capacity), count=runtime.count_tokens)
    _, dimensions = llm_wiki._dimension_context(llm_wiki_config.load_config(), source_table, source_config, metadata)
    index = llm_wiki._load_brain_index(brain_table_id, resource_id)
    parts = identity_parts(runtime.identity, chunks, dimensions, index, granularity=granularity) if semantic else {}
    identity = (canonical_hash(parts) if semantic else
                fingerprint([runtime.identity, chunks, dimensions, index]))
    previous = llm_wiki_storage.get_job_status(resource_id, str(source_table.get("id") or ""))
    saved, previous_plans = _saved_state(previous, identity, semantic, force, source_title, language, parts,
                                         getattr(runtime, "compatible_legacy_revision", None))
    from backend.domains.llm_wiki.review_synthesis import refresh_restated_claim_review
    editorial_refresh = bool(reviewer and refresh_restated_claim_review(saved, reviewer.identity))
    routes = _draft_routes(previous, saved, force, reviewer, parts, fingerprint([source_title, language]),
                           origins, chunks, dimensions)
    count, token_method = reading_price_counter(runtime.provider, runtime.model)
    source_tokens = sum(count(str(segment.get("text", ""))) for origin in origins for segment in records(origin.get("segments")))
    budget = None
    if previous.get("job_id") or previous.get("budget_id"):
        budget = reading_budget.book_status(str(previous.get("budget_id") or ""), vault_root, str(source_table.get("id") or ""), resource_id)
    from backend.services.reading_cost_observations import observations
    budget_id = str((budget or {}).get("id") or "")
    scope = getattr(getattr(reviewer, "snapshot", None), "scope", None)
    history = observations(scope, budget_id, reviewer.provider, reviewer.model) if reviewer else []

    def quote(saved: dict[str, Any], draft_source: dict[str, Any] | None, batch_size: int,
              identity: str, warnings: list[Any]) -> dict[str, Any]:
        semantic_cost: dict[str, Any] = {}
        from backend.domains.llm_wiki.front_matter import exclude_cover_audits, omitted_cover_ids
        exclude_cover_audits(chunks, saved)
        if any(omitted_cover_ids(c, saved.get("plans", {}).get(str(c["id"]), {})) for c in chunks):
            warnings = [*warnings, "pdf_cover_omitted"]
        batch_size = batch_limit(batch_size, saved)
        remaining = [chunk for chunk in chunks if str(chunk["id"]) not in saved.get("plans", {})]
        joint = reading_review_forecast.Work()
        projected = saved
        def route_review(planned: int) -> tuple[int, int]:
            nonlocal joint, projected
            from backend.domains.llm_wiki.contextual_reading import ContextualReader
            from backend.domains.llm_wiki.ingestion import IngestionDependencies
            if reviewer is None:
                return planned, 0
            # Only the read-only token counter and context budget are used during planning.
            from backend.domains.llm_wiki.reading_language import reading_language
            prose = reading_language(language, chunks, saved)
            reader = ContextualReader(cast(IngestionDependencies, runtime), chunks, origins, source_title, prose, index, dimensions)
            from backend.services.reading_coverage_forecast import projected_state
            projected = projected_state(reader, saved, reviewer.identity)
            projected = {**projected, "risk_sampling": 1} if not saved or draft_source else projected
            regular, joint = reading_review_forecast.allocate(reader, reviewer, saved, planned,
                budget_id, factors.review_escalation_rate, history)
            return regular, joint.calls - joint.followups
        concept_mode = bool(semantic and not saved.get("plans") and not editorial_refresh and not draft_source)
        if concept_mode:
            from backend.services.reading_concept_estimate import concept_phase_estimate
            semantic_cost = concept_phase_estimate(
                runtime, origins, reviewer=reviewer, price_count=count, granularity=granularity,
            )
            calls = semantic_cost["planned_calls"]
            restore_calls = 0
            input_bound = semantic_cost["input_token_bound"]
            output_assumed = semantic_cost["output_tokens_assumed"]
            output_bound = semantic_cost["output_token_bound"]
        elif semantic:
            from backend.domains.llm_wiki.pdf_visual_pages import visual_pages_for_origins
            from backend.services.reading_semantic_estimate import phase_estimate
            semantic_cost = phase_estimate(runtime, chunks, remaining, dimensions, saved, batch_size,
                                           visual=visual_pages_for_origins(origins) if remaining else {},
                                           price_count=count, granularity=granularity, route_review=route_review)
            calls = semantic_cost["planned_calls"]
            restore_calls = 0
            input_bound = semantic_cost["input_token_bound"]
            output_assumed = semantic_cost["output_tokens_assumed"]
            output_bound = semantic_cost["output_token_bound"]
        else:
            calls, restore_calls, input_bound, output_assumed, output_bound = _legacy_bounds(
                runtime, dimensions, remaining, batch_size, saved, count, factors.note_ratio,
            )
        rates = _rates(runtime)
        low, high, flex = _quote(runtime, rates, semantic, input_bound, output_assumed, output_bound, semantic_cost)
        priced = rates is not None
        review_fields = {}
        outstanding: set[str] = set()
        if concept_mode and reviewer is not None:
            review_rates = _rates(reviewer)
            editor_calls = int(semantic_cost.get("editor_calls") or 0)
            editor_input = int(semantic_cost.get("editor_input") or 0)
            editor_output_assumed = int(semantic_cost.get("editor_output_assumed") or 0)
            editor_output_bound = int(semantic_cost.get("editor_output_bound") or 0)
            review_low, review_high, _ = _quote(
                reviewer, review_rates, True, editor_input, editor_output_assumed, editor_output_bound,
                {"evidence_input_token_bound": int(editor_input * 0.15),
                 "evidence_output_token_bound": int(editor_output_assumed * 0.25)},
            )
            low = low + review_low if low is not None and review_low is not None else None
            high = high + review_high if high is not None and review_high is not None else None
            priced = priced and review_rates is not None
            calls += editor_calls
            input_bound += editor_input
            output_assumed += editor_output_assumed
            output_bound += editor_output_bound
            review_agent_id, review_agent_name, review_agent_managed_by = _agent_identity(reviewer)
            draft_review_calls = int(semantic_cost.get("phase_calls", {}).get("review", 0))
            reading_only_usd = (
                round(max(0.0, low - review_low), 8)
                if low is not None and review_low is not None
                else None
            )
            phase_costs_payload = (
                {
                    "reading_usd": reading_only_usd,
                    "visual_usd": 0.0,
                    "corrections_usd": 0.0,
                    "audit_usd": round(review_low, 8),
                    "audit_samples": 0,
                }
                if reading_only_usd is not None and review_low is not None
                else None
            )
            review_fields = {
                "_joint_calls": draft_review_calls,
                "_joint_cost": review_low,
                "_audit_cost": 0.0 if review_low is not None else None,
                "_audits": 0,
                "_audit_passages": 0,
                "_synthesis": 1,
                "phase_costs": phase_costs_payload,
                "review_provider": reviewer.provider,
                "review_model": reviewer.model,
                "review_agent_id": review_agent_id,
                "review_agent_name": review_agent_name,
                "review_agent_managed_by": review_agent_managed_by,
                "review_cost_in_per_million_usd": review_rates["cost_in"] if review_rates else None,
                "review_cost_out_per_million_usd": review_rates["cost_out"] if review_rates else None,
            }
            identity = job_identity(identity, reviewer.identity)
        elif reviewer is not None:
            from backend.domains.llm_wiki.independent_review import validate_review_capacity
            from backend.services.reading_semantic_estimate import independent_estimate, independent_work
            validate_review_capacity(reviewer, chunks, dimensions, source_title, language)
            from backend.domains.llm_wiki.review_draft_batches import additional_review_calls, check_draft_capacity
            check_draft_capacity(reviewer, chunks, saved.get("plans", {}), dimensions, source_title, language)
            review_rates = _rates(reviewer)
            sampled, outstanding, targeted = independent_work(chunks, projected, reviewer.identity, granularity=granularity)
            sample_count = len(outstanding)
            # Forecast one extra flagged passage per remaining extraction batch. Allow
            # every remaining passage and additional map reductions in the upper projection.
            remaining_segments = sum(len(records(c.get("segments"))) for c in remaining)
            raw_flags = min(semantic_cost["phase_calls"]["interpretation"], remaining_segments)
            possible_flags = min(remaining_segments, math.ceil(raw_flags * factors.review_flag_factor)) if raw_flags else 0
            passages = sum(len(records(c.get("segments"))) for c in chunks)
            completed = saved.get("independent_revision") == reviewer.identity and saved.get("independent_synthesis")
            extra_batches = additional_review_calls(reviewer, chunks, saved.get("plans", {}), sampled, dimensions, source_title, language)
            expected_passages = min(passages, sample_count + possible_flags)
            review_count, _ = reading_price_counter(reviewer.provider, reviewer.model)
            typical_passage = max(1, sum(review_count(encoded(segment)) for chunk in chunks for segment in records(chunk.get("segments")))
                                  // max(1, sum(len(records(c.get("segments"))) for c in chunks)))
            input_per_call = review_count(reviewer.instructions) + 6 * typical_passage + 4096
            audit = independent_estimate(
                reviewer, review_count, expected_passages, targeted, extra_batches, int(not completed), typical_passage,
                granularity=granularity, history=tuple(history))
            review_calls, review_input, review_output, review_bound = audit.calls, audit.inputs, audit.outputs, 16384 * audit.calls
            possible_reviews = min(passages, sample_count + remaining_segments)
            extra_calls = max(0, possible_reviews + extra_batches + int(not completed) - review_calls)
            if possible_reviews > 1:
                extra_calls += possible_reviews  # Includes intermediate evidence syntheses.
            if (saved.get("document_editorial") or not saved.get("plans")) and not completed:
                expected_notes = sum(len(records(p.get("notes"))) for p in records(list(saved.get("plans", {}).values())))
                expected_notes += math.ceil(remaining_segments * factors.note_ratio)
                # One optional bounded request per group of candidate pairs. This
                # is a contingency estimate, not a target for notes or actual calls.
                extra_calls += math.ceil(expected_notes / 8)
            # Each remaining passage can also need a source-grounded correction
            # during extraction, before its independent final audit.
            review_low, review_high, _ = _quote(reviewer, review_rates, True, review_input, review_output, review_bound,
                {"evidence_input_token_bound": extra_calls * input_per_call + remaining_segments * reviewer.input_budget + max(0, audit.original_inputs - review_input),
                 "evidence_output_token_bound": (extra_calls + remaining_segments) * 16384})
            if review_low is not None and review_high is not None:
                measured, _, _ = _quote(reviewer, review_rates, True, audit.observed_inputs, audit.observed_outputs, 0, {})
                review_low += max(0.0, audit.observed_usd - (measured or 0))
                review_high = max(review_low, review_high)
            audit_cost = review_low
            joint_low: float | None = 0.0
            if joint.calls:
                joint_low, joint_high = _joint_quote(reviewer, review_rates, joint)
                if review_low is not None and review_high is not None and joint_low is not None and joint_high is not None:
                    review_low += joint_low
                    review_high += joint_high
                semantic_cost["phase_calls"]["review"] += joint.calls
                calls += joint.calls
                input_bound += joint.inputs
                output_assumed += joint.outputs
                output_bound += joint.calls * 16384
            breakdown = _breakdown(reviewer, review_rates, low, joint, joint_low, audit, audit_cost)
            low = low + review_low if low is not None and review_low is not None else None
            high = high + review_high if high is not None and review_high is not None else None
            priced = priced and review_rates is not None
            calls += review_calls
            input_bound += review_input
            output_assumed += review_output
            output_bound += review_bound
            semantic_cost["phase_calls"]["independent_review"] = review_calls
            review_agent_id, review_agent_name, review_agent_managed_by = _agent_identity(reviewer)
            # Price only the repeating reader envelope. Source material is still reviewed after a merge.
            frame_usd = _quote(runtime, rates, True, semantic_cost.get("_review_frame", 0), 512, 0, {})[0]
            windows = _window_rates(reviewer, review_rates, history, review_count(reviewer.instructions) + 8192,
                                    factors.review_escalation_rate, frame_usd)
            review_fields = {"_window_rates": windows, "_reader_frame_usd": frame_usd, "phase_costs": breakdown, "_joint_cost": joint_low, "_joint_calls": joint.calls, "_audit_cost": audit_cost,
                "_audits": len(saved.get("independent_reviews", {})) if saved.get("independent_revision") == reviewer.identity else 0,
                "_audit_passages": expected_passages, "_synthesis": int(not completed),
                "review_provider": reviewer.provider, "review_model": reviewer.model,
                "review_agent_id": review_agent_id, "review_agent_name": review_agent_name,
                "review_agent_managed_by": review_agent_managed_by,
                "review_cost_in_per_million_usd": review_rates["cost_in"] if review_rates else None,
                "review_cost_out_per_million_usd": review_rates["cost_out"] if review_rates else None}
            identity = job_identity(identity, reviewer.identity)
        agent_id, agent_name, agent_managed_by = _agent_identity(runtime)
        review_checkpoint_job_id = str(previous.get("job_id") or "").strip()
        can_publish_with_warnings = bool(review_checkpoint_job_id and previous.get("published_with_warnings") is not True
                                         and not any(origin.get("kind") in {"audio", "video"} for origin in origins)
                                         and _can_publish_with_warnings(semantic, remaining, saved))
        from backend.services.reading_pending_passages import pending_passages
        from backend.services.reading_progress import coverage
        checks = pending_passages(saved, chunks, outstanding if saved.get("independent_revision") else set())
        resume = None
        if ((editorial_refresh or previous.get("published_with_warnings")) and not force and reviewer and not remaining
                and chunks and previous_plans <= len(saved.get("plans", {}))):
            raw_synthesis = review_fields.get("_synthesis")
            synthesis_steps = raw_synthesis if isinstance(raw_synthesis, int) else 0
            resume = _pending_steps(semantic_cost["phase_calls"], synthesis_steps, bool(checks or outstanding))
        binding = [review_checkpoint_job_id, resume, sorted(outstanding), checks] if resume else []
        return {"_draft_source": draft_source, "_reviewed": coverage(saved)["review_done"] if semantic else 0, **semantic_cost, **review_fields, "_reading_identity": identity, "estimate_id": fingerprint([identity, source_title, language, rates, batch_size, *([draft_source] if draft_source else []), len(saved.get("plans", {})), previous_plans, token_method, input_bound, output_assumed, low, high, flex, *binding, *([granularity] if granularity != "balanced" else [])]),
                "granularity": granularity,
                "agent_id": agent_id, "agent_name": agent_name, "agent_managed_by": agent_managed_by,
                "provider": runtime.provider, "model": runtime.model, "currency": "USD", "priced": priced,
                "processing_tier": "flex" if flex else "default",
                "display_currency": currency_context(),
                "cost_in_per_million_usd": rates["cost_in"] if rates else None,
                "cost_out_per_million_usd": rates["cost_out"] if rates else None,
                "incompatible_saved_chunks": max(0, previous_plans-len(saved.get("plans", {}))),
                "chunks_total": len(chunks), "saved_chunks": len(saved.get("plans", {})), "remaining_chunks": len(remaining),
                "batch_size": batch_size, "planned_calls": calls, "memory_restore_calls": restore_calls,
                "source_token_bound": source_tokens, "token_count_method": token_method, "input_token_bound": input_bound,
                "output_tokens_assumed": output_assumed, "output_token_bound": output_bound,
                "cost_usd": low, "cost_with_repairs_usd": high, "budget": budget, "warnings": warnings, "_editorial_refresh": editorial_refresh,
                "pending_verifications": checks, "pending_review_steps": resume,
                "can_publish_saved_review": previous.get("published_with_warnings") is not True and _can_publish_saved(semantic, remaining, saved),
                "can_publish_with_warnings": can_publish_with_warnings,
                "review_checkpoint_job_id": review_checkpoint_job_id if can_publish_with_warnings else None}

    options = [quote(state, source, batch_size, identity, warnings) for state, source in routes]
    return _economical_route(options)


def _economical_route(options: list[dict[str, Any]]) -> dict[str, Any]:
    return min((r for r in options if r["priced"] and r["cost_usd"] is not None),
               key=lambda r: (r["cost_usd"], r["planned_calls"]), default=options[0])


def _draft_routes(previous: dict[str, Any], saved: dict[str, Any], force: bool, reviewer: Any,
                  parts: dict[str, str], context: str, origins: list[dict[str, object]],
                  chunks: list[dict[str, object]], dimensions: list[dict[str, object]]
                  ) -> list[tuple[dict[str, Any], dict[str, Any] | None]]:
    from backend.domains.llm_wiki.incremental_reading import reusable_drafts
    if not (force and reviewer and previous.get("phase") == "done" and previous.get("job_id")):
        return [(saved, None)]
    prior = llm_wiki_storage.load_checkpoint(str(previous["job_id"]), "semantic-state")
    args = (prior, parts, context, origins, chunks, dimensions, reviewer.identity)
    drafts = reusable_drafts(*args)
    if not drafts:
        return [({}, None)]
    # Freshly interpreted passages use the normal risk and sampling policy.
    # A shifted draft may never be used without its mandatory recheck.
    routes: list[tuple[dict[str, Any], dict[str, Any] | None]] = [(drafts, _draft_reference(previous, drafts)), ({}, None)]
    stable = reusable_drafts(*args, stable_only=True)
    if stable and len(stable["plans"]) < len(drafts["plans"]):
        routes.append((stable, {"job": str(previous["job_id"]), "digest": canonical_hash(stable), "stable_only": True}))
    return routes


def _draft_reference(previous: dict[str, Any], saved: dict[str, Any]) -> dict[str, str] | None:
    from backend.domains.llm_wiki.reading_identity import canonical_hash
    return {"job": str(previous["job_id"]), "digest": canonical_hash(saved)} if saved else None


def _agent_identity(runtime: Any) -> tuple[str | None, str | None, str | None]:
    snapshot = getattr(runtime, "snapshot", None)
    profile = getattr(snapshot, "profile", None)
    profile_dict = profile if isinstance(profile, dict) else {}
    raw_id = getattr(runtime, "agent_id", None) or getattr(snapshot, "agent_id", None) or profile_dict.get("id")
    agent_id = str(raw_id).strip() if isinstance(raw_id, str) and raw_id.strip() else None
    raw_name = profile_dict.get("name")
    agent_name = str(raw_name).strip() if isinstance(raw_name, str) and raw_name.strip() else None
    raw_managed = profile_dict.get("managed_by")
    managed_by = str(raw_managed).strip() if isinstance(raw_managed, str) and raw_managed.strip() else None
    return agent_id, agent_name, managed_by


def _can_publish_saved(semantic: bool, remaining: list[dict[str, object]], saved: dict[str, Any]) -> bool:
    reviewed = saved.get("reviewed_groups") or saved.get("previous_reviewed_groups")
    return bool(
        semantic
        and not remaining
        and not saved.get("review_drafts")
        and saved.get("global_map")
        and saved.get("notes_map")
        and reviewed
        and not saved.get("pending_review_groups")
        and (saved.get("pending_audits") or saved.get("independent_revision"))
    )



def _can_publish_with_warnings(semantic: bool, remaining: list[dict[str, object]], saved: dict[str, Any]) -> bool:
    # _saved_state has already checked source, engine, depth and runtime identity.
    plans = saved.get("plans")
    return bool(semantic and not remaining and isinstance(plans, dict) and plans
                and any(records(plan.get("notes")) for plan in plans.values() if isinstance(plan, dict))
                and not saved.get("review_drafts") and not saved.get("extraction_requests")
                and saved.get("global_map") and saved.get("notes_map") and saved.get("pending_review_groups"))


def _rates(runtime: Any) -> dict[str, Any] | None:
    from backend.agent.model_catalog import catalog_model_cost
    from backend.agent.model_router import load_registry
    rates = catalog_model_cost(runtime.provider, runtime.model)
    if rates is None:
        row = next((r for r in load_registry(with_catalog_prices=False) if r.get("provider") == runtime.provider and r.get("model_id") == runtime.model), {})
        if "cost_in" in row and "cost_out" in row and (row["cost_in"] or row["cost_out"] or row.get("is_free")):
            rates = {"cost_in": row["cost_in"], "cost_out": row["cost_out"]}
    if runtime.provider in {"ollama", "local", "lmstudio", "llama-cpp", "llama.cpp"}:
        rates = {"cost_in": 0, "cost_out": 0}
    from backend.services.ai_usage_ledger import decimal_cost
    priced = bool(rates and decimal_cost(rates.get("cost_in")) is not None and decimal_cost(rates.get("cost_out")) is not None)
    return rates if priced else None


def _quote(runtime: Any, rates: Any, semantic: bool, input_bound: int, output_assumed: int,
           output_bound: int, evidence: dict[str, Any]) -> tuple[float | None, float | None, bool]:
    low = high = None
    from backend.services.reading_performance import direct_endpoint, eligible
    base_url = getattr(runtime, "provider_base_url", None)
    flex = eligible(runtime.provider, runtime.model, base_url) and getattr(runtime, "cost_optimization", True)
    if rates:
        from backend.services.openai_usage_pricing import LONG_INPUT, reading_model
        direct = direct_endpoint(base_url) and reading_model(runtime.provider, runtime.model)
        multiplier = 0.5 if flex else 1.0
        # Hits depend on actual provider cache reuse. Forecast no hits and
        # include the 30-minute write premium instead of promising a discount.
        input_rate = float(rates["cost_in"]) * multiplier * (1.25 if direct else 1)
        output_rate = float(rates["cost_out"]) * multiplier
        low = (input_bound*input_rate+output_assumed*output_rate)/1_000_000
        # Include bounded evidence rounds as well as each call's format repair.
        repair_input = input_bound + evidence.get("evidence_input_token_bound", 0)
        repair_output = output_bound + evidence.get("evidence_output_token_bound", 0)
        high_in = float(rates["cost_in"]) * (1.25 if direct else 1)
        high_out = float(rates["cost_out"])
        if direct and runtime.input_budget > LONG_INPUT:
            high_in *= 2
            high_out *= 1.5
        high = (2 if semantic else 3)*(repair_input*high_in+repair_output*high_out)/1_000_000*1.10
    return low, high, flex


def _breakdown(reviewer: Any, rates: Any, reading: float | None, joint: reading_review_forecast.Work,
               joint_cost: float | None, audit: Any, audit_cost: float | None) -> dict[str, Any] | None:
    if reading is None or joint_cost is None or audit_cost is None:
        return None
    corrections, _, _ = _quote(reviewer, rates, True, audit.correction_inputs, audit.correction_outputs, 0, {})
    repairs = min(corrections or 0.0, audit_cost)
    contingent, _, _ = _quote(reviewer, rates, True, audit.contingency_inputs, audit.contingency_outputs, 0, {})
    allowance = min(repairs, contingent or 0.0)
    visual = total = 0.0
    for group, part in joint.parts:
        amount = _joint_quote(reviewer, rates, part)[0] or 0.0
        total += amount
        # Evidence requests share the observed group average. Nonvisual PDF
        # repairs are corrections even on their first call.
        if group.visual:
            visual += amount * (part.calls - part.followups) / max(1, part.calls)
    visual = joint_cost * visual / total if total else 0.0
    return {"reading_usd": reading, "visual_usd": visual, "contingency_usd": allowance,
            "corrections_usd": repairs - allowance + max(0, joint_cost - visual),
            "audit_usd": audit_cost - repairs, "audit_samples": audit.samples}


def _joint_quote(reviewer: Any, rates: Any, work: reading_review_forecast.Work) -> tuple[float | None, float | None]:
    from backend.domains.llm_wiki.semantic_review_evidence import MAX_EVIDENCE_ROUNDS
    rounds = MAX_EVIDENCE_ROUNDS * (work.calls - work.followups) - work.followups
    low, high, _ = _quote(reviewer, rates, True, work.inputs, work.outputs, 16384 * work.calls,
                          {"evidence_input_token_bound": rounds * reviewer.input_budget,
                           "evidence_output_token_bound": rounds * 16384})
    if low is None or high is None:
        return None, None
    # Reprice settled token volumes at the current tariff. Keep historical
    # spend as a floor when the ledger includes extra provider charges.
    observed, _, _ = _quote(reviewer, rates, True, work.observed_inputs, work.observed_outputs, 0, {})
    low += max(0, work.observed_usd - (observed or 0))
    return low, max(high, low)


def _saved_state(previous: dict[str, Any], identity: str, semantic: bool, force: bool,
                 source_title: str, language: str, parts: dict[str, str] | None = None,
                 legacy_revision: Callable[[str], str] | None = None) -> tuple[dict[str, Any], int]:
    saved: dict[str, Any] = {}
    previous_plans = 0
    if not force and (previous.get("phase") in {llm_wiki.PHASE_PARTIAL, llm_wiki.PHASE_ERROR}
                      or previous.get("published_with_warnings") is True):
        for job_id in llm_wiki_storage.resume_checkpoint_jobs(str(previous.get("job_id") or "")):
            legacy = llm_wiki_storage.load_checkpoint(job_id, "agent-state")
            if semantic and isinstance(legacy, dict) and isinstance(legacy.get("plans"), dict):
                previous_plans = max(previous_plans, len(legacy["plans"]))
            checkpoint = llm_wiki_storage.load_checkpoint(job_id, "semantic-state") if semantic else legacy
            if isinstance(checkpoint, dict) and isinstance(checkpoint.get("plans"), dict):
                previous_plans = max(previous_plans, len(checkpoint["plans"]))
            if semantic:
                checkpoint = resume_semantic_state(checkpoint, identity, parts or {}, fingerprint([source_title, language]),
                                                  (lambda: legacy_revision(job_id)) if legacy_revision else None)
            if (isinstance(checkpoint, dict) and checkpoint.get("identity") == identity
                    and (not semantic or (checkpoint.get("engine") == 2
                         and checkpoint.get("reading_context") == fingerprint([source_title, language])))):
                plans = checkpoint.get("plans", {})
                if isinstance(plans, dict) and (not saved or state_progress(checkpoint) > state_progress(saved)):
                    saved = dict(checkpoint)
                    reduce_batch(saved, str(llm_wiki_storage.get_job_status(job_id).get("error") or ""))
    return saved, previous_plans


def _legacy_bounds(runtime: ReadingRuntime, dimensions: list[dict[str, object]],
                   remaining: list[dict[str, object]], batch_size: int, saved: dict[str, Any],
                   count: Callable[[str], int], note_ratio: float) -> tuple[int, int, int, int, int]:
    # Keep the legacy engine's context bounds without preparing and then
    # discarding this work for every semantic quote.
    schema, _ = action_schemas(dimensions)
    groups: list[list[dict[str, object]]] = []
    for chunk in remaining:
        if (not groups or len(groups[-1]) >= batch_size or
                runtime.count_tokens(encoded([groups[-1]+[chunk], "x"*(runtime.input_budget//8), schema, dimensions])) > runtime.input_budget//2):
            groups.append([])
        groups[-1].append(chunk)
    restore_calls = 0
    if saved.get("plans") and not saved.get("memory"):
        restore_calls = math.ceil(len(encoded(saved["plans"]).encode()) / max(1, runtime.input_budget//3)) + 1
    calls = len(groups) + 1 + restore_calls
    repeated = calls * (2*count(runtime.instructions) + 3*count(encoded(schema)) + min(8000, runtime.input_budget//8) + 8192)
    passages = sum(count(encoded(group)) for group in groups)
    restore_input = count(encoded(saved.get("plans", {}))) if restore_calls else 0
    input_bound = 2*passages + repeated + 2*restore_input
    output_assumed = int(sum(count(encoded(chunk)) for chunk in remaining) * note_ratio) + 512*calls
    output_bound = 16384*calls
    return calls, restore_calls, input_bound, output_assumed, output_bound


def _pending_steps(phases: dict[str, int], synthesis: int, has_pending: bool) -> list[str]:
    steps = [key for key in ("overview", "joint_map", "review") if phases[key]]
    if has_pending or phases["independent_review"] > synthesis:
        steps.append("audit")
    if synthesis:
        steps.append("synthesis")
    return steps or ["publication"]

def _window_rates(reviewer: Any, rates: Any, rows: list[Any], framing: int, escalation: float,
                  frame: float | None) -> dict[str, float | None]:
    """Cost per initial window including its expected evidence rounds."""
    from collections import Counter
    from backend.services.reading_review_forecast import Group, history, price_work
    samples = history(reviewer, "", rows)
    # The reader frame excludes the variable source and note text, which survive consolidation.
    result = {"reader_single": frame, "reader_batch": frame}
    for kind in ("text", "image", "scan"):
        for suffix in ("single", "batch"):
            group = Group(kind != "text", suffix == "single")
            # No settled scan-only history: use the visual fallback without borrowing clean image outcomes.
            work = price_work(Counter({group: 100}), {} if kind == "scan" else samples, framing, escalation)
            quote = _joint_quote(reviewer, rates, work)[0]
            result[kind + "_" + suffix] = None if quote is None else quote / 100
    return result
