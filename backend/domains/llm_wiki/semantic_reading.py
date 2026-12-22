"""Application-directed reading: interpret text, then verify it as a whole.

No model-selected actions, memory edits or persisted identifiers cross this
boundary. Every paid phase remains inside the governed runtime and budget.
"""
from __future__ import annotations

from backend.domains.llm_wiki.reading_quality import REVIEW_QUALITY_VERSION, validate_boundary_coverage

from copy import deepcopy
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from backend.domains.llm_wiki.audit_findings import ReportedAuditIssues, active_prior_findings, issue_texts
from backend.domains.llm_wiki.chunking import encoded, record, records
from backend.domains.llm_wiki.contextual_reading import ContextualReader, fingerprint
from backend.domains.llm_wiki.reading_batch_recovery import PendingPassagesRemaining, batch_limit, reduce_batch, resume_incomplete_review
from backend.domains.llm_wiki.reading_concurrency import (
    ReadingOutcome, is_sibling_stop, reading_queue, reading_worker, repair_passages,
)
from backend.domains.llm_wiki.reading_hierarchy import grounded_plans, interpretation_wave, orient, upward_windows
from backend.domains.llm_wiki.reading_identity import reading_identity, identity_parts, map_identity, resume_semantic_state
from backend.domains.llm_wiki.semantic_map_windows import map_windows
from backend.domains.llm_wiki.structured_overview import extract_with_overview, progress
from backend.domains.llm_wiki.semantic_map_reduction import MapSizeLimit, map_limit, reduce_maps
from backend.domains.llm_wiki.semantic_context import auxiliary_limit, order_extraction, overview_groups, source_view, state_progress
from backend.domains.llm_wiki.semantic_contracts import (
    MAP_SCHEMA, bind_interpretation, fields, interpretation_schema, validate_schema,
)

if TYPE_CHECKING:
    from backend.domains.llm_wiki.passage_repair import DraftReview

RepairResult = tuple[dict[str, object], list[dict[str, object]], list[str]]
RepairOutcomes = dict[tuple[str, int], ReadingOutcome[tuple[str, int], RepairResult]]

ENGINE_VERSION = 2
EXTRACTION_WORKERS = 3
REPAIR_WORKERS = 6


def _labelled_chunks(chunks: list[dict[str, object]]) -> list[dict[str, object]]:
    return [{**c, "segments": [{**s, "origin_label": c.get("origin_label")} for s in records(c.get("segments"))]}
            for c in chunks]


class SemanticReader:
    def __init__(self, reader: ContextualReader) -> None:
        self.reader = reader
        self.review_windows: dict[str, str] = {}
        self.review_claims: list[tuple[str, str]] = []
        self.deps = reader.dependencies
        identity = reading_identity(
            self.deps.execution_revision, reader.chunks, reader.dimensions, reader.brain_index,
            granularity=reader.granularity,
        )
        self.state: dict[str, Any] = {"engine": ENGINE_VERSION, "identity": identity, "plans": {}, "page_planning": 1,
                                      "autonomous_units": 1, "hierarchical_reading": 1,
                                      "identity_parts": identity_parts(
                                          self.deps.execution_revision, reader.chunks, reader.dimensions, reader.brain_index,
                                          granularity=reader.granularity,
                                      ),
                                      "maps": [], "observations": {}, "reviewed_groups": {}, "step": 0, "review_quality_version": REVIEW_QUALITY_VERSION,
                                      "reading_context": fingerprint([reader.title, reader.language])}
        resolve_candidates = self.deps.resume_candidates
        candidates = ([reader.resume_job_id] if resolve_candidates is None else
                      resolve_candidates(reader.resume_job_id)) if reader.resume_job_id else []
        from backend.domains.llm_wiki.section_links import Citation, saved_citations
        self._source_citations: dict[Citation, None] = {}
        self.resume_map_jobs = candidates
        selected_resume = self._restore_checkpoint_candidates(reader, candidates, identity)
        if selected_resume:
            from backend.domains.llm_wiki.review_synthesis import refresh_restated_claim_review
            refresh_restated_claim_review(self.state, getattr(getattr(self.deps, "reviewer", None), "identity", ""))
        from backend.domains.llm_wiki.front_matter import exclude_cover_audits
        exclude_cover_audits(reader.chunks, self.state)
        reader.legacy_review = not self.state.get("page_planning")
        source = getattr(self.deps, "draft_source", None)
        if not selected_resume and isinstance(source, dict) and source:
            from backend.domains.llm_wiki.incremental_reading import reusable_drafts
            from backend.domains.llm_wiki.reading_identity import canonical_hash
            previous_state = self.deps.load_checkpoint(source["job"], "semantic-state")
            drafts = reusable_drafts(previous_state, self.state["identity_parts"], self.state["reading_context"],
                                     reader.origins, reader.chunks, reader.dimensions,
                                     getattr(self.deps.reviewer, "identity", ""), stable_only=source.get("stable_only", False))
            if not drafts or canonical_hash(drafts) != source["digest"]:
                raise RuntimeError("reading_estimate_changed")
            self._source_citations.update(saved_citations(previous_state))
            self.state.update(drafts)
        from backend.domains.llm_wiki.reading_language import AUTO, reading_language
        if reader.language == AUTO:
            previous = self.state if selected_resume or self.state["plans"] else {}
            reader.language = reading_language(reader.language, reader.chunks, previous)
            self.state["resolved_language"] = reader.language
        if not selected_resume:
            self.state["reading_efficiency"] = 1
            self.state["review_continuity"] = 1
            self.state["review_planning"] = 1
            # Keep prior review prompts and their price proofs intact on resume.
            self.state["review_pair_hints"] = {}
            if getattr(self.deps, "reviewer", None):
                self.state["claim_memory"] = 3
                self.state["document_editorial"] = 1
                self.state["chapter_synthesis"] = 1
                self.state["risk_sampling"] = 1
                self.state["precise_review"] = 1
                self.state["calibrated_reading"] = 1
                self.state["editorial_layout_phase"] = 1
        elif (self.state.get("claim_memory") == 3 and not self.state.get("completed")
              and not self.state.get("independent_synthesis")):
            # An explicitly resumed extraction already has a paid draft plan.
            # Only its not-yet-run final synthesis gains the new candidates.
            self.state.setdefault("document_editorial", 1)
        for plan in self.state['plans'].values():
            for row in records(plan.get('coverage')):
                validate_boundary_coverage(row.get('reason', ''))
        reader.models.extend(self.state.get("models", []))
        self.save()

    def _restore_checkpoint_candidates(self, reader: ContextualReader, candidates: list[str],
                                       identity: str) -> bool:
        from backend.domains.llm_wiki.section_links import saved_citations
        selected_resume = False
        legacy_revision = getattr(self.deps, "legacy_reader_revision", None)
        for candidate in candidates:
            checkpoint = self.deps.load_checkpoint(candidate, "semantic-state")
            self._source_citations.update(saved_citations(checkpoint))
            saved = resume_semantic_state(checkpoint,
                                          identity, self.state["identity_parts"], self.state["reading_context"],
                                          (lambda: legacy_revision(candidate)) if legacy_revision else None)
            if (saved is not None
                    and (not selected_resume or state_progress(saved) > state_progress(self.state))):
                selected_resume = True
                self.state = deepcopy(saved)
                reader.resume_job_id = candidate
                if self.deps.resume_job_status:
                    error = str(self.deps.resume_job_status(candidate).get("error") or "")
                    if reduce_batch(self.state, error):
                        cap = batch_limit(self.deps.batch_size, self.state)
                        requests = self.state.get("extraction_requests")
                        if isinstance(requests, dict):
                            for key in [k for k, req in requests.items() if len(req.get("chunks", ())) > cap]:
                                del requests[key]
                    resume_incomplete_review(self.state, error)
        return selected_resume

    def save(self) -> None:
        self.state["models"] = list(dict.fromkeys(self.reader.models))
        if self.reader.job_id:
            self.deps.save_checkpoint(self.reader.job_id, "semantic-state", self.state)
            from backend.services.reading_progress import coverage
            from backend.services.reading_calibration import receipt
            self.deps.update_job(self.reader.job_id, chunks_done=len(self.state["plans"]), **coverage(self.state), **receipt(self.state),
                                 reading_audits=len(self.state.get("independent_reviews", {})),
                                 pending_passages=self.pending_count(),
                                 effective_batch_size=self.state.get("effective_span", batch_limit(self.deps.batch_size, self.state)),
                                 reading_engine="semantic", reading_step=self.state["step"])

    def ask(self, key: str, phase: str, payload: dict[str, object], schema: dict[str, Any], validate: Callable[[dict[str, object]], None],
            *, quote_evidence: list[dict[str, object]] | None = None) -> dict[str, object]:
        if phase != "interpret":
            self.state.update(last_action={"phase": phase}, last_result={})
            self.save()
        result = self.reader.ask(key, phase, {"reading_engine": "semantic", **payload, "output_schema": schema}, validate, schema,
                                 quote_evidence=quote_evidence)
        if phase == "interpret":
            # A specialist's later length failure must resume this paid draft,
            # never shrink the reader's batch and generate a different draft.
            self.state.update(last_action={"phase": "interpretation-received"}, last_result={})
        self.state["step"] += 1
        self.save()
        return result

    def summarize(self, key: str, material: object, *, bounded: bool = False, maximum: int | None = None) -> str:
        # A retry requests extra headroom; the shared map capacity remains
        # the acceptance boundary for a complete answer.
        limit = min(map_limit(self.reader.budget), maximum) if maximum is not None else map_limit(self.reader.budget)
        if getattr(self.deps, "generate_prose", None):
            return self.prose_map(key, material, limit, bounded=bounded)
        def validate(answer: dict[str, object]) -> None:
            validate_schema(answer, MAP_SCHEMA)
            if bounded and self.deps.count_tokens(str(answer["summary"])) > map_limit(self.reader.budget):
                raise MapSizeLimit(str(answer["summary"]))
            if self.deps.count_tokens(str(answer["summary"])) > max(2000, self.reader.budget // 8):
                raise ValueError("The argument map exceeds its reserved context capacity")
        answer = self.ask(key, "overview", {"material": material, "summary_max_tokens": limit,
            **({"map_contract": "bounded-reduction-v1"} if bounded else {}),
            "instruction": self.map_instruction(limit, bounded)}, MAP_SCHEMA, validate)
        return str(answer["summary"])

    @staticmethod
    def map_instruction(limit: int, bounded: bool) -> str:
        return (f"Write one concise argument map within {limit} estimated tokens. "
            f"Use at most {max(40, limit // 12)} words, since the application estimates tokens conservatively. "
            "Preserve the central claims, reasoning, attribution, disagreements, caveats, unanswered questions and the ending. "
            "Map each section's question and role under its parent. Group unheaded arguments by question. "
            "In draft maps, section paths apply until changed. Work from claims to parent sections to the whole. "
            "Let evidence revise the provisional thesis. Preserve document boundaries and distinct voices. "
            "Do not invent reference IDs; original passages remain authoritative and available for detailed interpretation. "
            + ("This is a reduction of existing maps: produce one shorter synthesis of ALL inputs, not a list of expanded summaries. "
               if bounded else "Map ALL supplied source material; bibliographic metadata alone is not an argument map. "))

    def prose_map(self, key: str, material: object, limit: int, *, bounded: bool = False) -> str:
        from backend.domains.llm_wiki.recovery import call_with_retry
        generate = self.deps.generate_prose
        assert generate is not None
        prompt = encoded({"reading_engine": "semantic", "phase": "overview", "resource": self.reader.title,
            "language": self.reader.language, "material": material, "summary_max_tokens": limit,
            **({"map_contract": "bounded-reduction-v1"} if bounded else {}),
            "instruction": "Return plain text, without JSON, an outer object or code fences. " + self.map_instruction(limit, bounded)})
        identity = map_identity(self.deps.execution_revision, self.reader.title, self.reader.language,
                               ["bounded-reduction-v1", limit, material] if bounded else material)
        def validate(text: str) -> str:
            clean = text.strip()
            if not clean or clean.startswith(("{", "```")):
                raise ValueError("Return a nonempty argument map as plain text, without JSON or code fences")
            if bounded and self.deps.count_tokens(clean) > map_limit(self.reader.budget):
                raise MapSizeLimit(clean)
            if self.deps.count_tokens(clean) > max(2000, self.reader.budget // 8):
                raise ValueError("The argument map exceeds its reserved context capacity")
            return clean
        cached = next((value for job in self.resume_map_jobs
                       if isinstance(value := self.deps.load_checkpoint(job, key), dict)
                       and value.get("identity") == identity and value.get("complete") is True), None)
        if isinstance(cached, dict):
            text, model = validate(str(cached["summary"])), str(cached["model"])
        else:
            if self.deps.count_tokens(prompt) > self.reader.budget:
                raise RuntimeError("The reading phase exceeds the selected model's input budget")
            self.state.update(last_action={"phase": "overview"}, last_result={})
            self.save()
            text, model = call_with_retry(lambda timeout: generate(prompt, validate, timeout),
                on_wait=lambda: self.reader.phase("retrying"), on_attempt=lambda: self.reader.phase("overview"),
                input_bytes=len(prompt.encode()), source_bytes=self.reader.source_bytes)
            text = validate(text)
        self.reader.models.append(model)
        if self.reader.job_id:
            self.deps.save_checkpoint(self.reader.job_id, key, {"identity": identity, "summary": text, "model": model, "complete": True})
        self.state["step"] += 1
        self.save()
        return text

    def combine(self, key: str, summaries: list[str]) -> str:
        return reduce_maps(self, key, summaries)

    def overview(self) -> str:
        self.reader.phase("overview", 10)
        batches = overview_groups(self.reader.chunks, self.deps.count_tokens, self.reader.budget)
        self.overview_windows = batches
        completed = self.state.setdefault("overview_complete", {})
        for index, material in enumerate(batches):
            if str(index) not in completed:
                completed[str(index)] = map_windows(self, f"semantic-overview-{index}", material)
                self.state["maps"] = [summary for i in range(len(batches)) for summary in completed.get(str(i), [])]
                self.save()
            self.reader.phase("overview", 10 + round(10 * (index + 1) / len(batches)))
        if (not self.state.get("global_map")
                or self.deps.count_tokens(str(self.state["global_map"])) > map_limit(self.reader.budget)):
            self.state["global_map"] = self.combine("semantic-global-map", self.state["maps"])
            self.save()
        return str(self.state["global_map"])

    def prepare_interpretation(self, selected: list[dict[str, object]], global_map: str) -> tuple[str, dict[str, Any]]:
        # Chunks own the document label; their stored segment records need not
        # duplicate it. Bind exactly the same source view as the model receives.
        selected = _labelled_chunks(selected)
        from backend.domains.llm_wiki.interpretation_context import prepare
        context, known, cited = prepare(self, selected)
        primary = [s for c in selected for s in records(c.get("segments"))]
        evidence = records(context.pop("evidence"))
        reviewer = getattr(self.deps, "reviewer", None)
        paired = reviewer is not None
        schema = interpretation_schema(len(primary), self.reader.dimensions, flag_review=paired)
        from backend.domains.llm_wiki.semantic_context import relevant
        from backend.domains.llm_wiki.interpretation_context import distinct_observations
        observations = distinct_observations(self.state["observations"])
        selected_memory = relevant(observations, encoded([source_view(s) for s in primary]), self.deps.count_tokens,
                                   auxiliary_limit(self.reader.budget, 20, 4000))
        from backend.domains.llm_wiki.reading_granularity import granularity_instruction, normalize_granularity

        granularity = normalize_granularity(self.reader.granularity)
        from backend.domains.llm_wiki.reading_navigation import navigation
        payload = {"global_map": navigation(self, selected, global_map), "related_observations": selected_memory, "documents": [c.get("origin_label") for c in selected],
                   "granularity": granularity,
                   "primary_passages": [source_view({**s, "origin_label": c.get("origin_label")}) for c in selected for s in records(c.get("segments"))], "properties": fields(self.reader.dimensions),
                   "brain_notes": self.reader.relevant_index("", primary, maximum=8,
                                                           limit=auxiliary_limit(self.reader.budget, 12, 4000)), **context,
                   'instruction': 'Interpret the supplied primary passages in order. Return exactly one passages entry per primary passage, either containing notes or an empty notes list with a concrete omission reason. ' + granularity_instruction(granularity, claim_memory=bool(self.state.get("claim_memory"))) + " A sentence ending mid-list does not erase its already complete claims: explain each supported claim in note bodies before considering the unfinished tail. Never invent missing list items. Coverage reasons must explain substantive claims retained or source-grounded exclusion (including consolidation into a sibling note under the selected granularity), not justify loss by a processing boundary. Each note needs an exact quote from its own primary passage. Context clarifies interpretation, not additional extraction. Preserve qualifications and distinct voices; connect supported ideas with [[wikilinks]]. Record themes, unresolved questions and contradictions. For a conflict confined to one passage, end its description with «in this passage» and mark that passage needs_specialist when available. Specify wider dependencies explicitly. Do not edit previous memory or choose workflow actions."}
        if context["related_notes"]:
            payload["instruction"] = str(payload["instruction"]) + " Related notes are provisional leads. Verify against original passages."
        orient(self, selected, payload)
        if self.state.get("autonomous_units"):
            from backend.domains.llm_wiki.reading_units import AUTONOMY, PLAN
            payload["instruction"] = str(payload["instruction"]) + AUTONOMY + (PLAN if granularity == "balanced" else "")
        if paired:
            payload["instruction"] = str(payload["instruction"]) + (
                " For each primary passage set needs_specialist when ambiguity, contradiction, uncertain attribution, "
                "missing evidence or a difficult inference needs an independent check. An open question from the author "
                "that the draft faithfully preserves need not trigger another review.")
        if self.state.get("claim_memory") and paired:
            from backend.domains.llm_wiki.claim_memory import GUIDANCE, REUSE
            from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key

            payload["instruction"] = str(payload["instruction"]) + GUIDANCE
            current_policy = self.state.get("claim_memory") in (2, 3)
            if self.state.get("claim_memory") == 3:
                from backend.domains.llm_wiki.reading_granularity import EDITORIAL_SELECTION
                payload["instruction"] = str(payload["instruction"]) + EDITORIAL_SELECTION
            if current_policy:
                from backend.domains.llm_wiki.note_language import draft_language_instruction
                payload["instruction"] = str(payload["instruction"]) + draft_language_instruction(self.reader.language)
            if known:
                payload["known_ideas"] = known
                payload["instruction"] = str(payload["instruction"]) + REUSE
                present = {segment_source_key(s) for s in evidence}
                extra = [s for s in cited if segment_source_key(s) not in present]
                evidence.extend(extra)
                payload["retrieved_originals"] = [*records(payload["retrieved_originals"]),
                                                  *(source_view(s) for s in extra)]
        from backend.domains.llm_wiki.adaptive_sections import expand_interpretation
        pages = getattr(self, "_planned_pages", {}).get(selected[0]["id"])
        partials: list[tuple[str, str]] = []
        if pages is not None:
            from backend.domains.llm_wiki.section_links import include_support
            from backend.domains.llm_wiki.panel_planning import whole_evidence
            payload, evidence = whole_evidence(self.reader.chunks, selected, evidence, payload, self.reader.budget)
            partials = include_support(getattr(self, "_section_links", {}), selected, payload, evidence)
            if selected[0]["id"] in getattr(self, "_large_sections", ()):
                payload["whole_section"] = True
        else:
            payload, evidence = expand_interpretation(self, selected, payload, evidence, schema)
        key = "semantic-extract-" + fingerprint([c["id"] for c in selected])[:20]
        return key, {"chunks": [str(c["id"]) for c in selected], "payload": payload,
                     **({"pdf_citations": partials} if partials else {}),
                     **({"panel_pages": pages} if pages is not None else {}),
                     "schema": schema, "evidence": evidence, "paired": paired}

    @staticmethod
    def ask_interpretation(reader: ContextualReader, key: str, prepared: dict[str, Any],
                           selected: list[dict[str, object]]) -> dict[str, object]:
        from backend.services.reading_correction_facsimile import with_visual_pages

        schema, evidence, paired = prepared["schema"], prepared["evidence"], prepared["paired"]
        draft_schema = deepcopy(schema)
        draft_schema["properties"]["passages"]["items"] = {}
        def validate(answer: dict[str, object]) -> None:
            if paired:
                # This is only a staged draft. Each passage must pass its
                # source and review-capacity checks before any chunk is credited.
                validate_schema(answer, draft_schema)
            else:
                bind_interpretation(answer, selected, evidence, reader.dimensions)
        request_payload: dict[str, object] = {"reading_engine": "semantic", **prepared["payload"], "output_schema": schema}
        executor: Any = None
        reader_runtime = getattr(getattr(reader.dependencies, "generate_structured", None), "__self__", None)
        if "panel_pages" in prepared:
            if prepared["panel_pages"]:
                from backend.services.reading_correction_facsimile import planned_panels
                origin = str(selected[0]["origin_id"])
                executor, request_payload = planned_panels(reader_runtime, reader, origin, prepared["panel_pages"],
                                                           request_payload, reader.pdf_visual_pages[origin])
        elif reader_runtime is not None and hasattr(reader_runtime, "correction_crop") and hasattr(reader_runtime, "generate_structured"):
            pdf_origins = {
                str(c.get("origin_id") or "")
                for c in selected
                if str(c.get("kind", "")).lower() == "pdf" and c.get("origin_id")
            }
            if len(pdf_origins) == 1:
                origin_id = next(iter(pdf_origins))
                visual_map = reader.pdf_visual_pages.get(origin_id, {})
                if visual_map:
                    batch_pages = list(dict.fromkeys(
                        page for c in selected for s in records(c.get("segments"))
                        if isinstance(page := record(s.get("locator")).get("page"), int) and page in visual_map
                    ))
                    if batch_pages:
                        bound_runtime, bound_payload = with_visual_pages(
                            reader_runtime, reader, origin_id, batch_pages, dict(request_payload),
                            phase="interpret", reasons=visual_map,
                        )
                        if bound_runtime is not reader_runtime:
                            executor = bound_runtime
                            request_payload = bound_payload
        return reader.ask(key, "interpret", request_payload, validate, schema, executor=executor, quote_evidence=evidence,
                          pdf_citations=[(sid, q) for sid, q in prepared.get("pdf_citations", [])])

    def accept_interpretation(self, key: str, prepared: dict[str, Any], selected: list[dict[str, object]],
                              answer: dict[str, object]) -> dict[str, Any]:
        evidence = prepared["evidence"]
        if prepared["paired"]:
            draft = {"chunks": prepared["chunks"], "evidence": evidence, "answer": answer, "issues": {},
                     "review_jobs": list(self.reader.checkpoint_jobs)}
            if candidates := records(prepared["payload"].get("known_ideas")):
                draft["claim_candidates"] = [str(n["id"]) for n in candidates]
            self.state.setdefault("review_drafts", {})[key] = draft
            self.state["completed"] = False
            return {}
        plans = bind_interpretation(answer, selected, evidence, self.reader.dimensions)
        self.state["observations"][key] = {k: answer[k] for k in ("themes", "questions", "contradictions", "warnings")}
        return plans

    def interpret(self, selected: list[dict[str, object]], global_map: str) -> dict[str, Any]:
        key, prepared = self.prepare_interpretation(selected, global_map)
        selected = _labelled_chunks(selected)
        answer = self.ask_interpretation(self.reader, key, prepared, selected)
        self.state["step"] += 1
        plans = self.accept_interpretation(key, prepared, selected, answer)
        self.save()
        if prepared["paired"]:
            self.review_drafts({key: self.state["review_drafts"][key]}, {str(c["id"]): c for c in selected})
            return {str(c["id"]): self.state["plans"][str(c["id"])]
                    for c in selected if str(c["id"]) in self.state["plans"]}
        return plans

    def pending_count(self) -> int:
        passages = set(self.state.get("pending_audits", {}))
        for group in self.state.get("pending_review_groups", {}).values():
            passages.update(group["passages"])
        return len(passages) + sum(len(draft["issues"]) for draft in self.state.get("review_drafts", {}).values())

    def review_drafts(self, drafts: dict[str, dict[str, Any]], chunks: dict[str, dict[str, object]]) -> None:
        from backend.domains.llm_wiki.passage_repair import prepare_draft_review, resolve_rejection
        from backend.domains.llm_wiki.reading_batch_recovery import PassageReviewIssue
        from backend.domains.llm_wiki.reading_quality import adjacent_originals
        from backend.domains.llm_wiki.review_selection import passage_key
        from backend.services.reading_budget import ReadingReservationDeclined

        if not drafts:
            return
        reviewer = getattr(self.deps, "reviewer", None)
        if reviewer is None:
            raise RuntimeError("A pending reading draft requires its independent reviewer")
        neighbours = adjacent_originals(self.reader.chunks, key=passage_key)
        wider_context = {(key, issue["source"]) for key, draft in drafts.items() for issue in draft["issues"].values()
                         if (issue.get("rejected_proposal") or {}).get("repair_context") or (
                             len(draft.get("review_jobs", [])) >= 2 and issue.get("prior_findings"))}
        surrounding = (
            adjacent_originals(self.reader.chunks, key=passage_key, radius=6, skip=self.reader.pdf_running_margins)
            if wider_context else {}
        )
        reviews = {}
        for key, draft in drafts.items():
            jobs = draft.setdefault("review_jobs", [])
            if self.reader.job_id and self.reader.job_id not in jobs:
                jobs.append(self.reader.job_id)
            selected = _labelled_chunks([chunks[i] for i in draft["chunks"]])
            review = prepare_draft_review(self.reader, reviewer, selected, draft["evidence"], draft["answer"],
                                          self.state["plans"])
            for position in tuple(review.rejected):
                saved = draft.get("accepted_repairs", {}).get(str(position), {})
                if saved.get("reviewer") == reviewer.identity:
                    review.accept(position, saved["answer"], saved["evidence"])
                    del review.rejected[position]
            reviews[key] = review
        self.save()

        bindings = {(key, position): fingerprint([
            reviewer.identity, self.deps.execution_revision, self.reader.language, review.primary[position],
            review.passages[position], drafts[key]["evidence"], neighbours.get(passage_key(review.primary[position])),
            surrounding.get(passage_key(review.primary[position])) if (key, passage_key(review.primary[position])) in wider_context else None,
            # Reassessing a saved proposal is a different task from reconstructing it.
            "assessment" if (drafts[key]["issues"].get(str(position), {}).get("rejected_proposal") or {}).get("assessment_retry")
            else bool(drafts[key]["issues"].get(str(position), {}).get("rejected_proposal")),
            (drafts[key]["issues"].get(str(position), {}).get("rejected_proposal") or {}).get("repair_context"),
        ]) for key, review in reviews.items() for position in review.rejected}

        def repair(item: tuple[str, int], _report: Callable[[list[str]], None]) -> RepairResult:
            key, position = item
            draft, review = drafts[key], reviews[key]
            worker = reading_worker(self.reader)
            source, owner = review.primary[position], review.owners[position]
            prior: dict[str, Any] = next((issue for issue in draft["issues"].values()
                          if issue["chunk_id"] == owner and issue["source"] == passage_key(source)), {})
            if prior.get("repair_binding") == bindings[item] and prior.get("unchanged_failures", 0) >= 2:
                raise PassageReviewIssue(prior["reason"])
            extra = surrounding.get(passage_key(source)) if (key, passage_key(source)) in wider_context else None
            candidate_reader = getattr(getattr(worker.dependencies, "generate_structured", None), "__self__", None)
            reader_repair_runtime = (
                candidate_reader
                if candidate_reader is not None and hasattr(candidate_reader, "identity")
                and hasattr(candidate_reader, "generate_structured")
                and getattr(candidate_reader, "identity", None) != getattr(reviewer, "identity", None)
                else None
            )
            passage, sources = resolve_rejection(worker, reviewer, review, position, neighbours, draft["evidence"],
                                                 tuple(draft["review_jobs"]), prior.get("reason", ""),
                                                 active_prior_findings(prior),
                                                 prior.get("rejected_proposal"), surrounding=extra,
                                                 reader_runtime=reader_repair_runtime)
            return passage, sources, worker.models

        remaining = [(key, position) for key, review in reviews.items() for position in review.rejected]
        if remaining:
            # Repair threads share the original PDF layout for this resource.
            _ = self.reader.pdf_edges
            _ = self.reader.next_pdf_body_passages
        outcomes = repair_passages(remaining, repair, workers=REPAIR_WORKERS)

        for key, review in reviews.items():
            self.merge_draft_repair(key, drafts[key], review, outcomes, reviewer.identity, bindings)
        order_extraction(self.state, self.reader.chunks)
        self.save()
        failures = [error for result in outcomes.values() if (error := result.error) is not None
                    and not isinstance(error, PassageReviewIssue) and not is_sibling_stop(error)]
        if failures:
            raise next((e for e in failures if not isinstance(e, ReadingReservationDeclined)), failures[0])

    def merge_draft_repair(self, key: str, draft: dict[str, Any], review: DraftReview,
                           outcomes: RepairOutcomes, reviewer_identity: str, bindings: dict[tuple[str, int], str]) -> None:
        from backend.domains.llm_wiki.passage_assessment import RejectedProposal
        from backend.domains.llm_wiki.reading_batch_recovery import PassageReviewIssue
        from backend.domains.llm_wiki.review_selection import passage_key

        issues: dict[str, Any] = {}
        incomplete = False
        for position in review.rejected:
            result = outcomes.get((key, position))
            if result is None:
                incomplete = True
                continue
            error = result.error
            if isinstance(error, PassageReviewIssue):
                source, owner = review.primary[position], review.owners[position]
                prior = draft["issues"].get(str(position), {})
                findings = issue_texts(prior.get("prior_findings", prior.get("reason")))
                if isinstance(error, RejectedProposal) and error.issues:
                    # A separate assessment already supersedes earlier historical rounds;
                    # replacing prevents unbounded prompt growth and contradictory stale findings.
                    findings = list(dict.fromkeys(error.issues))
                elif isinstance(error, ReportedAuditIssues):
                    findings = list(dict.fromkeys([*findings, *error.issues]))
                issues[str(position)] = {**prior, "chunk_id": owner, "source": passage_key(source), "locator": source.get("locator"),
                                        "reason": str(error), "prior_findings": findings}
                if isinstance(error, RejectedProposal):
                    issues[str(position)]["rejected_proposal"] = error.revision
                from backend.domains.llm_wiki.repair_limits import repeated_issue
                repeated_issue(prior, issues[str(position)], bindings[key, position])
                review.withheld.add(owner)
            elif error is not None:
                incomplete = True
            else:
                passage, sources, models = result.future.result()
                self.reader.models.extend(models)
                review.accept(position, passage, sources)
                draft.setdefault("accepted_repairs", {})[str(position)] = {
                    "reviewer": reviewer_identity, "answer": passage, "evidence": sources,
                }
        if incomplete:
            draft["issues"].update(issues)
        else:
            plans, answer = review.bind(self.reader.dimensions)
            self.accept_draft(key, review.chunks, draft, plans, answer, issues)
        self.save()

    def accept_draft(self, key: str, selected: list[dict[str, object]], draft: dict[str, Any], plans: dict[str, Any],
                     answer: dict[str, object], issues: dict[str, Any]) -> None:
        from backend.domains.llm_wiki.review_selection import passage_key
        if self.state.get("claim_memory") in (2, 3):
            from backend.domains.llm_wiki.note_language import draft_language_instruction, enforce_note_language

            if draft_language_instruction(self.reader.language):
                worker = reading_worker(self.reader)
                # The quotations have already passed binding. Repair confidently foreign
                # prose before it enters the reusable idea list, not after synthesis.
                local = {owner: {**plan, "notes": enforce_note_language(records(plan["notes"]), worker)}
                         for owner, plan in plans.items()}
                for owner, plan in local.items():
                    plans[owner]["notes"] = plan["notes"]
                self.reader.models.extend(worker.models)
        self.state["plans"].update(plans)
        flags = list(draft.get("review_passages", []))
        primary = [(str(c["id"]), s) for c in selected for s in records(c.get("segments"))]
        if draft.get("claim_candidates"):
            from backend.domains.llm_wiki.claim_memory import attach
            attach(self.state["plans"], plans, self.reader.chunks, draft["claim_candidates"],
                   {str(s["id"]) for (_, s), outcome in zip(primary, records(answer["passages"]), strict=True)
                    if outcome.get("needs_specialist")})
        if self.state.get("autonomous_units") and self.reader.granularity == "balanced":
            from backend.domains.llm_wiki.reading_units import bind_units
            bind_units(plans, primary)
        # Only credit escalation flags from accepted passages. An invalid
        # draft held for repair must not retain its old flag after correction.
        flags.extend(passage_key(s) for (owner, s), outcome in zip(primary, records(answer["passages"]), strict=True)
                     if owner in plans and outcome.get("needs_specialist"))
        if issues:
            draft["issues"] = issues
            draft["review_passages"] = list(dict.fromkeys(flags))
        else:
            observations = {k: answer[k] for k in ("themes", "questions", "contradictions", "warnings")}
            observations["review_passages"] = list(dict.fromkeys(flags))
            self.state["observations"][key] = observations
            self.state["review_drafts"].pop(key, None)

    def extract(self, global_map: str) -> None:
        order_extraction(self.state, self.reader.chunks)
        existing = dict(self.state.get("review_drafts", {}))
        previously_pending = {key for key, draft in existing.items() if draft["issues"]}
        chunks = {str(c["id"]): c for c in self.reader.chunks}
        staged_ids = {identifier for draft in existing.values() for identifier in draft["chunks"]}

        self.review_drafts({key: draft for key, draft in existing.items() if key not in previously_pending}, chunks)
        from backend.domains.llm_wiki.front_matter import build_omitted_chunk_plan, classify_non_substantive_chunks
        omitted = classify_non_substantive_chunks(self.reader.chunks, running_margins=self.reader.pdf_running_margins)
        settled_front_matter = False
        for chunk_id, reason in omitted.items():
            if chunk_id not in self.state["plans"] and chunk_id not in staged_ids and chunk_id in chunks:
                self.state["plans"][chunk_id] = build_omitted_chunk_plan(chunks[chunk_id], reason)
                settled_front_matter = True
        if settled_front_matter:
            order_extraction(self.state, self.reader.chunks)
            self.save()
        from backend.domains.llm_wiki.topic_budget import TopicBudget
        support = TopicBudget()
        requests = self.state.setdefault("extraction_requests", {})
        while True:
            if not requests:
                remaining = [c for i, c in chunks.items() if i not in self.state["plans"] and i not in staged_ids]
                if not remaining:
                    break
                cap = batch_limit(self.deps.batch_size, self.state)
                # A bounded wave lets later sections see accepted earlier ideas.
                workers = 2 if self.state.get("claim_memory") else EXTRACTION_WORKERS
                views = interpretation_wave(self, remaining, cap, workers)
                offset = 0
                # All batches in this wave see the same accepted observations.
                # Save their actual inputs before payment so a resume also sees
                # precisely that context, even if a sibling was already merged.
                for view in views:
                    selected = remaining[offset:offset + len(view)]
                    key, prepared = self.prepare_interpretation(selected, progress(self, global_map))
                    if cap == 4:
                        prepared = support.enrich(self, selected, prepared)
                    self.state["observation_span"] = max(len(view), self.state.get("observation_span", 4))
                    self.state["effective_span"] = len(view)
                    requests[key] = prepared
                    offset += len(view)
                self.save()
            self.reader.phase("planning", 20 + round(35 * len(self.state["plans"]) / len(self.reader.chunks)))
            fresh = self.extract_wave(requests, chunks)
            staged = self.state.get("review_drafts", {})
            drafts = {key: staged[key] for key in fresh if key in staged}
            self.review_drafts(drafts, chunks)
            staged_ids.update(identifier for draft in drafts.values() for identifier in draft["chunks"])
        # Each previous unresolved batch gets one turn after untouched material.
        # A newly deferred passage is retried only on an explicit later resume.
        self.review_drafts({key: draft for key, draft in existing.items() if key in previously_pending}, chunks)
        if count := sum(len(draft["issues"]) for draft in self.state.get("review_drafts", {}).values()):
            raise PendingPassagesRemaining(count)

    def extract_wave(self, requests: dict[str, Any], chunks: dict[str, dict[str, object]]) -> list[str]:
        from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge, _has_answer_tokens
        from backend.services.reading_budget import ReadingBudgetError

        from backend.domains.llm_wiki.reading_batch_recovery import grow_after_success, lowered

        def interpret(key: str, _report: Callable[[list[str]], None]) -> tuple[dict[str, object], list[str]]:
            prepared = requests[key]
            worker = reading_worker(self.reader)
            selected = _labelled_chunks([chunks[i] for i in prepared["chunks"]])
            return self.ask_interpretation(worker, key, prepared, selected), worker.models

        def wait_for_balance(error: Exception) -> bool:
            return isinstance(error, ReadingBudgetError) and str(error) == "reading_budget_pending_cost"

        keys = list(requests)
        outcomes = {result.item: result for result in reading_queue(
            keys, interpret, workers=EXTRACTION_WORKERS, pause_on_error=lambda error: not _has_answer_tokens(error),
            stop_on_error=lambda _item, error: not (_has_answer_tokens(error) or wait_for_balance(error)),
        )}
        fresh = []
        deferred: list[Exception] = []
        for key in keys:
            outcome = outcomes.get(key)
            if outcome is None:
                continue
            prepared = requests[key]
            selected = [chunks[i] for i in prepared["chunks"]]
            if error := outcome.error:
                if is_sibling_stop(error):
                    continue
                self.state.update(last_action={"delivery": "automatic"}, last_result={"delivery": "batch", "sources": selected})
                if isinstance(error, ReadingInputTooLarge) and len(selected) > 1:
                    # Preflight rejected the envelope. Replan only this unsent range.
                    self.state["batch_size_limit"] = min(3, len(selected) // 2, self.state.get("batch_size_limit", 4))
                    lowered(self.state)
                    del requests[key]
                elif reduce_batch(self.state, error) or (
                    _has_answer_tokens(error) and len(selected) > batch_limit(self.deps.batch_size, self.state)
                ):
                    del requests[key]
                else:
                    deferred.append(error)
                self.save()
                continue
            answer, models = outcome.future.result()
            self.reader.models.extend(models)
            self.state["step"] += 1
            self.state.update(last_action={"phase": "interpretation-received"}, last_result={})
            self.state["plans"].update(self.accept_interpretation(key, prepared, _labelled_chunks(selected), answer))
            del requests[key]
            grow_after_success(self.state, self.deps.batch_size, len(selected))
            fresh.append(key)
            self.save()
        order_extraction(self.state, self.reader.chunks)
        self.save()
        for error in deferred:
            if not wait_for_balance(error) or not fresh:
                raise error
        return fresh

    def note_map(self) -> str:
        if (not self.state.get("notes_map")
                or self.deps.count_tokens(str(self.state["notes_map"])) > map_limit(self.reader.budget)):
            windows = upward_windows(self.reader.chunks, self.state, self.deps.count_tokens, self.reader.budget // 3)
            summaries = [summary for i, batch in enumerate(windows)
                         for summary in map_windows(self, f"semantic-note-map-{i}", batch)]
            self.state["notes_map"] = self.combine("semantic-all-notes", summaries)
            self.save()
        return str(self.state["notes_map"])

    def review(self, global_map: str, notes_map: str, *, continue_manual: bool = False) -> list[tuple[dict[str, object], dict[str, object]]]:
        from backend.domains.llm_wiki.semantic_review import review_plans
        return review_plans(self, global_map, notes_map, continue_manual=continue_manual)

    def run(self) -> tuple[dict[str, object], list[str]]:
        if not self.reader.chunks:
            raise RuntimeError("No readable source segments were extracted")
        if reviewer := getattr(self.deps, "reviewer", None):
            from backend.domains.llm_wiki.independent_review import validate_review_capacity
            validate_review_capacity(reviewer, self.reader.chunks, self.reader.dimensions, self.reader.title, self.reader.language)
            from backend.domains.llm_wiki.review_draft_batches import check_draft_capacity
            check_draft_capacity(reviewer, self.reader.chunks, self.state["plans"], self.reader.dimensions, self.reader.title, self.reader.language)
        global_map = extract_with_overview(self)
        from backend.domains.llm_wiki.pre_review_consolidation import consolidate_overdense_plans
        from backend.services.reading_calibration import prepare
        prepare(self)
        consolidate_overdense_plans(self, global_map)
        if reviewer and (self.reader.granularity == "balanced" or self.state.get("claim_memory")):
            from backend.domains.llm_wiki.reading_units import prepare_units
            prepare_units(self.state, self.reader.chunks)
        notes_map = self.note_map()
        if reviewer:
            from backend.services.reading_progress import route_forecast
            route_forecast(self)
        reviewed = self.review(global_map, notes_map, continue_manual=bool(reviewer))
        if self.state.get("pending_review_groups") and not any(plan["notes"] for _, plan in reviewed):
            raise PendingPassagesRemaining(self.pending_count(), manual=True)
        if getattr(self.deps, "reviewer", None):
            if self.state.get("units_prepared"):
                from backend.domains.llm_wiki.reading_units import unit_audits
                self.state["unit_audits"] = unit_audits({str(c["id"]): plan for c, plan in reviewed}, self.reader.chunks, reviewed=True)
            from backend.domains.llm_wiki.independent_review import review_reading
            global_map = review_reading(self, reviewed, global_map, notes_map)
        if pending := self.pending_count():
            raise PendingPassagesRemaining(pending)
        # Retain the pre-reduction wording even when the reducer mutates its inputs.
        editorial_drafts = deepcopy([note for _, plan in reviewed for note in records(plan.get("notes"))]) if reviewer else []
        notes, warnings = self.deps.reduce_plans(grounded_plans(reviewed), self.reader.origins, self.reader.dimensions)
        layout = bool(reviewer and self.state.get("editorial_layout_phase"))
        if layout:
            from backend.domains.llm_wiki.cross_fragment_units import editorial_selection
            notes = editorial_selection(notes, self.state.get("unit_joins") or [], self.reader.dimensions,
                                        unfinished=set(self.state.get("unfinished_editorial") or []))
        elif reviewer and self.state.get("unit_joins"):
            from backend.domains.llm_wiki.cross_fragment_units import consolidate
            notes = consolidate(notes, self.state["unit_joins"], self.reader.dimensions,
                                recovery=(self.reader.origins, self.reader.language),
                                flag_declined="review_pair_hints" in self.state,
                                retained_title_links=self.state.get("claim_memory") == 3)
        if self.state.get("document_editorial") and not layout:
            from backend.domains.llm_wiki.document_editorial import exact_redundancy
            notes, _ = exact_redundancy(notes)
            synthesis = self.state.get("independent_synthesis") or {}
            if synthesis.get("sample_policy"):
                from backend.domains.llm_wiki.document_editorial import keep_unassigned_examples_as_evidence
                notes = keep_unassigned_examples_as_evidence(notes)
        self.reader.warnings.extend(warnings)
        from backend.domains.llm_wiki.reading_coherence import coherence_observations
        self.reader.warnings.extend(coherence_observations(notes, self.reader.language))
        if reviewer:
            from backend.domains.llm_wiki.incremental_reading import seal_drafts
            seal_drafts(self.state, self.reader.chunks, self.reader.origins, reviewer.identity, self.reader.granularity)
        from backend.domains.llm_wiki.claim_final import check_final_notes
        check_final_notes(notes, self.reader.warnings, self.reader.language, origins=self.reader.origins)
        from backend.domains.llm_wiki.origins import import_warnings
        source_issues = import_warnings(self.reader.origins)
        self.reader.warnings.extend(w for w in source_issues if w not in self.reader.warnings)
        from backend.domains.llm_wiki.reading_units import missing_claims
        coverage = [{**row, "chunk_id": c["id"]} for c, p in reviewed for row in records(p["coverage"])]
        self.reader.warnings.extend(missing_claims(coverage, notes, self.reader.chunks, self.state if reviewer else None))
        if reviewer and self.reader.job_id:
            from backend.domains.llm_wiki.editorial_agent import review as shadow_review
            self.state["editorial_shadow"] = shadow_review(
                self.reader.origins, editorial_drafts, notes, self.reader.language,
                previous=self.state.get("editorial_shadow"), warnings=self.reader.warnings,
            )
        self.state["final_note_count"] = len(notes)
        self.state["completed"] = not self.pending_count()
        self.save()
        return {"summary": global_map, "notes": notes, "warnings": self.reader.warnings,
                "reviewed": not source_issues and not self.pending_count(), "quality_review_version": REVIEW_QUALITY_VERSION,
                "coverage": coverage}, self.reader.models


def run_semantic(reader: ContextualReader) -> tuple[dict[str, object], list[str]]:
    return SemanticReader(reader).run()
