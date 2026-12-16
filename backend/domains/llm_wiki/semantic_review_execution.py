"""Two independent reviews with one coordinator and inherited spending scope."""
from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from typing import Any, TYPE_CHECKING, cast

from backend.domains.llm_wiki.review_followup import (
    authorize_scope, isolate_request, next_request, rejected_followup, reported_issues, resume_request, unscoped,
)
from backend.domains.llm_wiki.review_planning import dispatch, planned, recover_wave as recover_wave, restore_parts, window_size
from backend.domains.llm_wiki.review_prefix import InterruptedReview, recover_review
from backend.domains.llm_wiki.audit_findings import validate_resolution_proofs
from backend.domains.llm_wiki.chunking import encoded, record, records
from backend.domains.llm_wiki.contextual_reading import ContextualReader, ReadingCheckpointUnavailable, fingerprint
from backend.domains.llm_wiki.pdf_page_context import PageContext, page_context
from backend.domains.llm_wiki.reading_batch_recovery import (
    PassageReviewIssue, PendingPassagesRemaining, ReadingInputTooLarge, _has_answer_tokens,
)
from backend.domains.llm_wiki.semantic_review_findings import PartialJointReview, ReportedJointIssues, defer_review, disputed_pdf, include_prior_findings, isolate_findings, pending_windows
from backend.domains.llm_wiki.reading_concurrency import is_sibling_stop, reading_queue, reading_worker
from backend.domains.llm_wiki.semantic_context import auxiliary_limit, iter_groups, relevant, source_view
from backend.domains.llm_wiki.semantic_contracts import bind_review, fields, review_schema
from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key
from backend.domains.llm_wiki.reading_quality import REVIEW_QUALITY_VERSION, validate_reviewed_prose
from backend.domains.llm_wiki import semantic_review_evidence as evidence_lookup

if TYPE_CHECKING:
    from backend.domains.llm_wiki.semantic_reading import SemanticReader

REVIEW_WORKERS = 4
Target = tuple[int, int, dict[str, object], dict[str, object], list[dict[str, object]]]


@dataclass(frozen=True)
class ReviewBatch:
    offset: int
    entries: list[dict[str, object]]
    targets: list[Target]
    retrieved: list[dict[str, object]]
    payload: dict[str, object]
    schema: dict[str, Any]
    key: str
    pdf_reviewer: bool
    checkpoint_owners: tuple[str, ...] = ()
    assessment_eligible: bool = False
    defer_joins: bool = False
    continuity: bool = False
    request_history: tuple[str, ...] = ()
    parts: tuple[int, ...] = ()
    receipt_only: bool = False
    redistribution: dict[str, Any] | None = None
    rollback: dict[str, Any] | None = None
    section_guide: list[dict[str, Any]] | None = None

    @property
    def has_margin(self) -> bool:
        return not self.parts and not self.redistribution and "_review_output_tokens" in self.payload

    def for_replay(self) -> ReviewBatch:
        # A paid, fully grounded legacy JOIN still has to pass every original
        # check. Only new reviews defer the decision to editorial synthesis.
        return replace(self, defer_joins=False) if self.defer_joins else self

    @property
    def evidence(self) -> list[dict[str, object]]:
        # Every original offered in the shared catalog remains available when
        # a replacement cites another note's primary or supporting passage.
        return [s for _, _, _, _, sources in self.targets for s in sources] + self.retrieved

    @property
    def evidence_targets(self) -> list[tuple[dict[str, object], dict[str, object], list[dict[str, object]]]]:
        return [(n, p, [*e, *self.retrieved]) for _, _, n, p, e in self.targets]


def layout_range_end(start: int, stop: int, pages: dict[int, tuple[str, int]]) -> int:
    first = pages.get(start)
    allowed: set[int] = set()
    for pos in range(start, stop):
        current = pages.get(pos)
        if current == first:
            continue
        if current is None or first is None or current[0] != first[0]:
            return pos
        allowed.add(current[1])
        if len(allowed) >= 4:
            return pos
    return stop


def review_capacity(state: dict[str, Any], offset: int, count: int) -> int:
    """Bound retries to the failed interval, including across a restart."""
    limits = state.get("review_range_limits", {})
    cap: int = min(count - offset, state.get("review_size_limit", count))
    boundaries = state.get("review_boundaries", {})
    if boundaries:
        cap = min(cap, boundaries.get(str(offset), cap))
        cap = next((i for i in range(1, cap) if str(offset + i) in boundaries), cap)
    local = limits.get(str(offset))
    if local is not None:
        cap = min(cap, local)
    if not limits:
        return cap
    for position in range(offset + 1, offset + cap):
        if limits.get(str(position)) != local:
            return position - offset
    return cap


def localize_legacy_limit(state: dict[str, Any], count: int) -> None:
    """Old PDF runs could apply a single difficult note's limit to the entire book."""
    if (state.get("review_size_limit") != 1 or not state.get("pdf_review_revisions")
            or not any(size > 1 for size in state.get("reviewed_ranges", {}).values())):
        return
    # Retain the previous grouping for unfinished findings and evidence rounds.
    # An old rejected parent can overlap several already accepted children.
    limits = state.setdefault("review_range_limits", {})
    for field in ("pending_review_groups", "evidence_round_findings"):
        for item in state.get(field, {}).values():
            start = item["offset"]
            for position in range(max(0, start), min(count, start + item["size"])):
                limits[str(position)] = 1
    del state["review_size_limit"]


def _saved_windows(state: dict[str, Any], count: int, checkpoints: evidence_lookup.ReviewCheckpointKeys) -> dict[int, int]:
    ranges = {}
    accepted = state["reviewed_groups"]
    for start, size in state.get("reviewed_ranges", {}).items():
        position = int(start)
        if 0 < size <= count - position and checkpoints.key(position, size) in accepted:
            ranges[position] = size
    pending = state.get("pending_review_groups", {})
    for key, finding in pending.items():
        position, size = finding["offset"], finding["size"]
        if 0 < size <= review_capacity(state, position, count) and checkpoints.key(position, size) == key:
            for first, width in pending_windows(finding).items():
                if not any(first < a + n and a < first + width for a, n in ranges.items()):
                    ranges[first] = width
    return ranges


def review_window(reader: ContextualReader, state: dict[str, Any], entries: list[dict[str, object]],
                  offset: int, pdf_repairs: set[int], checkpoints: evidence_lookup.ReviewCheckpointKeys,
                  layout_pages: dict[int, tuple[str, int]] | None,
                  *, saved_windows: dict[int, int] | None = None,
                  all_accepted_ranged: bool | None = None,
                  encoded_entries: list[str] | None = None) -> tuple[list[dict[str, object]], bool]:
    from backend.domains.llm_wiki.review_page_planning import page_boundary
    layout_pages = layout_pages or {}
    maximum = review_capacity(state, offset, len(entries))
    ranges = _saved_windows(state, len(entries), checkpoints) if saved_windows is None else saved_windows
    accepted = state["reviewed_groups"]
    width = window_size(state, offset, maximum, checkpoints)
    from backend.domains.llm_wiki.review_cohesion import section_window
    if size := section_window(state, offset, maximum, ranges, checkpoints, layout_pages):
        return entries[offset:offset + size], True
    if width and offset not in ranges:
        if (offset in layout_pages and layout_range_end(offset, offset + width, layout_pages) == offset + width
                and not any(offset < i < offset + width for i in ranges)
                and not any(str(i) in state.get("review_range_limits", {}) for i in range(offset, offset + width))):
            return entries[offset:offset + width], True
    if offset in ranges:
        batch = entries[offset:offset + ranges[offset]]
    else:
        bound = maximum
        for position in ranges:
            if offset < position < offset + bound:
                bound = position - offset
        for position in range(offset + 1, offset + bound):
            # Same-page visual notes already share the specialist. Preserve
            # every citation finding and its individual validation.
            if state.get("page_planning") and offset in layout_pages and layout_pages.get(position) == layout_pages[offset]:
                continue
            if (position in pdf_repairs) != (offset in pdf_repairs):
                bound = position - offset
                break
        if all_accepted_ranged is None:
            all_accepted_ranged = not accepted or sum(
                1 for pos, sz in ranges.items() if checkpoints.key(pos, sz) in accepted
            ) >= len(accepted)
        if all_accepted_ranged:
            # No unrecorded accepted group can match at this offset, so final
            # layout and response-size bounds can cap iter_groups up front.
            end = layout_range_end(offset, offset + bound, layout_pages)
            from backend.domains.llm_wiki.review_sizing import response_group_size
            end = offset + response_group_size(entries[offset:end])
            if state.get("page_planning"):
                end = page_boundary(offset, end, layout_pages)
            bound = max(1, min(bound, end - offset))
        batch = next(iter_groups(
            entries[offset:offset + bound],
            reader.dependencies.count_tokens,
            reader.budget // 3,
            bound,
            encoded_values=encoded_entries[offset:offset + bound] if encoded_entries is not None else None,
        ))
    existing = checkpoints.key(offset, len(batch)) in accepted
    # Keep validated ranges at their existing identities, regardless of new
    # visual-routing rules. Only unsaved work gets a new specialist boundary.
    if not existing:
        limit = layout_range_end(offset, offset + len(batch), layout_pages)
        batch = batch[:limit - offset]
        if offset not in ranges:
            from backend.domains.llm_wiki.review_sizing import response_group_size
            end = offset + response_group_size(batch)
            if state.get("page_planning"):
                end = page_boundary(offset, end, layout_pages)
            batch = batch[:end - offset]
    specialist = any(i in pdf_repairs for i in range(offset, offset + len(batch))) or (not existing and offset in layout_pages)
    return batch, specialist


def prepare_batch(engine: SemanticReader, entries: list[dict[str, object]], destinations: list[Target],
                  offset: int, global_map: str, notes_map: str, pdf_repairs: set[int],
                  checkpoints: evidence_lookup.ReviewCheckpointKeys,
                  layout_pages: dict[int, tuple[str, int]] | None = None) -> ReviewBatch:
    reader = engine.reader
    batch, specialist = review_window(reader, engine.state, entries, offset, pdf_repairs, checkpoints, layout_pages)
    from backend.domains.llm_wiki.review_cohesion import recovery_slot
    slot = planned(engine.state, offset, checkpoints, len(batch)) or recovery_slot(
        engine.state, offset, len(batch), checkpoints, destinations)
    if slot:
        specialist = True
    widths = tuple(slot["widths"]) if slot else ()
    def base(start: int, items: list[dict[str, object]], *, pooled: bool = False) -> ReviewBatch:
        return _build_batch(engine, items, destinations, start, global_map, notes_map, checkpoints, specialist, pooled)
    prepared = base(offset, batch, pooled=len(widths) > 1 or bool(slot and slot.get("redistribution")))
    if slot and prepared.key in engine.state["reviewed_groups"]:
        # Revalidate before new pooling or margin allocation, even on resume.
        return replace(prepared, parts=widths if len(widths) > 1 else (), continuity=False, receipt_only=True,
                       redistribution=slot.get("redistribution"))
    if slot and "redistribution" in slot:
        from backend.domains.llm_wiki.review_boundary import restore
        return restore(reader, prepared, slot)
    if len(widths) > 1:
        assert slot is not None
        from backend.domains.llm_wiki.review_pool import pool
        parts = []
        start = offset
        for width in widths:
            parts.append(base(start, entries[start:start + width]))
            start += width
        limit = slot["output"] if slot.get("check_indexed_group") else None
        combined = pool(reader, prepared, parts, indexed_output=limit)
        if combined is None:
            restore_parts(engine.state, offset, widths)
            return parts[0]
        # Repricing an interrupted group against a lower remaining balance
        # must not change its identity before checking the paid checkpoint.
        if limit is not None:
            # The redistribution probe has its own pool but shares its slots.
            slot = slot.copy()
            del slot["check_indexed_group"]
            engine.state["review_pool"][str(offset)] = slot
        prepared = combined
    if slot:
        prepared.payload["_review_output_tokens"] = slot["output"]
    return prepared


def _build_batch(engine: SemanticReader, batch: list[dict[str, object]], destinations: list[Target],
                 offset: int, global_map: str, notes_map: str, checkpoints: evidence_lookup.ReviewCheckpointKeys,
                 specialist: bool, pooled: bool) -> ReviewBatch:
    reader = engine.reader
    pending = engine.state.get("pending_review_groups", {})
    targets = destinations[offset:offset + len(batch)]
    original = evidence_lookup.originals(reader.chunks)
    from backend.domains.llm_wiki.review_page_planning import review_sources
    limit = auxiliary_limit(reader.budget, 10, 8000)
    kind = reader.chunks[targets[0][0]].get("kind")
    eligible = bool(len(batch) == 1 and kind == "pdf" and engine.state.get("autonomous_units")
                    and getattr(engine.deps, "reviewer", None))
    disputed = len(batch) == 1 and disputed_pdf(kind, offset, pending)
    if eligible and disputed:
        specialist = True
    if pooled:
        retrieved: list[dict[str, object]] = []
    elif reader.legacy_review:
        present = {s["id"] for _, _, _, _, sources in targets for s in sources}
        retrieved = relevant([s for s in original if s["id"] not in present], encoded(batch), engine.deps.count_tokens, limit)
    else:
        retrieved = review_sources(reader.chunks, original, targets, batch, engine.deps.count_tokens, limit, relevant,
                                   disputed=disputed)
    payload: dict[str, object] = {
        "global_map": global_map, "all_notes_map": notes_map, "notes": batch,
        "available_originals": evidence_lookup.catalog(original, engine.deps.count_tokens, auxiliary_limit(reader.budget, 12, 6000)),
        "retrieved_originals": [source_view(s) for s in retrieved],
        "brain_notes": [] if pooled else reader.relevant_index(encoded(batch), [target[3] for target in targets],
                                              maximum=8, limit=auxiliary_limit(reader.budget, 12, 4000)),
        "properties": fields(reader.dimensions),
        "instruction": "Reassess every prior_observation against the original evidence; retain in warnings only limitations still present and relevant to the supplied notes. Explain resolved observations in assessment. Review EVERY supplied note against its original evidence and the joint map of ALL notes. Correct false attribution, missing caveats, contradicted conclusions and unsupported links. Brain notes are current navigation candidates, never source evidence: reassess proposed connections and remove unsupported ones. Full adjacent originals are supplied as support: read them before declaring a page-ending sentence incomplete. Correct all validation_issues, undefined footnotes, leaked numeric source links and corrupt language. Return only changed notes with their one-based position; unchanged notes are retained by the application. Preserve distinct substantive ideas. You may omit a note only when the active reading policy excludes its original passage or the supplied source cannot support any substantive note (for example isolated metadata or a detached connector). Give a specific source-grounded omit_reason; never omit substantive content to avoid correcting it, and never change workflow state. Excluded passages remain covered and available as context. New quotes must be exact originals and include the note's own primary passage. In unresolved_issues list each note with a remaining defect or missing evidence that prevents a reliable interpretation; do not bury defects in warnings. Warnings describe only limitations genuinely present in the original, not unfinished corrections. An empty changes list means you found no needed correction, not that accuracy is guaranteed.",
    }
    payload["instruction"] = evidence_lookup.REVIEW_CONTEXT_INSTRUCTION + str(payload["instruction"])
    payload["instruction"] = str(payload["instruction"]) + (" Treat warnings as unresolved reading defects that block acceptance."
        " Put author attribution, qualified uncertainty and resolved observations in the notes and assessment,"
        " not in warnings. Independent external fact-checking is outside this source-reading task: faithfully"
        " attribute claims and retain their caveats. A page boundary is not missing evidence when its continuation"
        " is supplied; read it or request the complete pages before claiming that the argument is unavailable."
        " Correct every citation validation issue, including redundant isolated words selected as quotations.")
    payload["instruction"] = str(payload["instruction"]) + (
        " Check conceptual coverage in the note bodies against every distinct substantive claim in their primary originals."
        " Retaining a claim only in a quotation or coverage record does not explain it in a note."
        " Preserve the source's argument steps, conditions, modal force and provisional status of premises."
        " A following truncated list does not erase a preceding complete, supported claim; do not invent its missing items."
        " Correct supported points missing from the bodies, and preserve them when editing wording, citations or links."
        " Another supplied note may cover the point, but verify that its body actually explains it.")
    extra = (
            " Check retrieved_originals in page and paragraph order for the missing context. Prose may continue"
            " after an intervening table or illustration. Verify the actual link, cite each passage separately,"
            " and never treat non-adjacent pages as one literal quote. Keep unresolved issues if still uncertain.") if disputed else ""
    if not engine.state.get("review_continuity"):
        payload["instruction"] = str(payload["instruction"]) + extra
    if engine.state.get("autonomous_units"):
        from backend.domains.llm_wiki.reading_granularity import granularity_review_instruction, normalize_granularity
        from backend.domains.llm_wiki.reading_units import AUTONOMY, CHECK, JOIN, REVIEW_SUMMARY, candidates
        mode = normalize_granularity(reader.granularity)
        payload["autonomous_units"] = True
        payload["instruction"] = str(payload["instruction"]) + granularity_review_instruction(mode) + AUTONOMY + CHECK
        payload["instruction"] = str(payload["instruction"]) + REVIEW_SUMMARY
        if mode == "balanced" and getattr(engine.deps, "reviewer", None):
            pairs = candidates(batch, targets)
            if pairs:
                payload["unit_candidates"] = pairs
            if engine.state.get("hierarchical_reading") and (pairs or engine.state.get("review_continuity")):
                payload["instruction"] = str(payload["instruction"]) + (
                    " For unit_candidates check each distinct claim and its scope. Keep both drafts for"
                    " independent editorial synthesis. Do not remove, concatenate or repeat examples.")
            elif pairs:
                payload["instruction"] = str(payload["instruction"]) + JOIN
    if engine.state.get("review_continuity"):
        payload["instruction"] = str(payload["instruction"]) + extra
    key = checkpoints.key(offset, len(batch))
    owners = tuple(dict.fromkeys(job for item in pending.values()
                                if item["offset"] <= offset < item["offset"] + item["size"]
                                for job in item.get("review_jobs", [])))
    standalone = "review_pair_hints" in engine.state and bool(payload.get("autonomous_units"))
    schema = review_schema(len(batch), reader.dimensions, require_resolution=True, allow_requests=True, standalone=standalone)
    if standalone:
        from backend.domains.llm_wiki.review_claims import request_claims
        request_claims(payload, schema)
    if engine.state.get("review_continuity"):
        authorize_scope(schema, payload)
    from backend.domains.llm_wiki.review_section_context import guides
    context = guides(engine.state.get("review_sections", []), (offset, offset + len(batch)))
    return ReviewBatch(offset, batch, targets, retrieved, payload, schema,
                       key, specialist,
                       owners, eligible, section_guide=context or None, defer_joins=bool(engine.state.get("hierarchical_reading")),
                       continuity=bool(engine.state.get("review_continuity") and kind == "pdf"))


def review_page_context(reader: ContextualReader, batch: ReviewBatch) -> PageContext:
    available = batch.evidence
    cited = {c["segment_id"] for target in batch.targets for c in records(target[2].get("citations"))}
    anchors = [target[3] for target in batch.targets] + [source for source in available if source["id"] in cited]
    context = page_context(reader.pdf_edges, available, anchors)
    if batch.redistribution:
        from backend.domains.llm_wiki.review_boundary import preserve_links
        return preserve_links(batch, context)
    return context


def restore_review_sources(reader: ContextualReader, saved: Any) -> list[dict[str, object]]:
    # When a PDF body segment excludes a verified running margin its exact
    # fingerprint differs from the original raw block. Recover the same slice,
    # never silently fall back to a possibly different quotation.
    originals = evidence_lookup.originals(reader.chunks)
    try:
        return evidence_lookup.restore(originals, saved)
    except RuntimeError:
        return evidence_lookup.restore([*originals, *reader.pdf_body_slices.values()], saved)


def validate_answer(answer: dict[str, object], batch: ReviewBatch, reader: ContextualReader) -> None:
    from backend.domains.llm_wiki.semantic_contracts import validate_schema
    try:
        findings = record(batch.payload.get("prior_findings"))
        canonical = {key: value for key, value in answer.items() if key != "resolution_proofs"}
        base_schema = dict(batch.schema)
        if findings:
            base_schema["properties"] = {k: v for k, v in batch.schema["properties"].items() if k not in ("resolution_proofs", "_prior_findings")}
            base_schema["required"] = [k for k in batch.schema["required"] if k != "resolution_proofs"]
        validate_schema(canonical, base_schema)
        requests = records(answer.get("evidence_requests"))
        if any(not str(r["query"]).strip() and not r["pages"] for r in requests):
            raise ValueError("Evidence requests need a query or concrete pages")
        notes = bind_review(unscoped(canonical), batch.evidence_targets, reader.dimensions, shared_evidence=batch.evidence)
        if not requests:
            from backend.domains.llm_wiki.reading_units import check_units
            check_units(batch, notes)
            validate_reviewed_prose(notes, batch.evidence, reader.language)
            from backend.domains.llm_wiki.semantic_attribution import valid_source_report

            for decision in records(answer.get("source_limitations")):
                index = int(str(decision["note"])) - 1
                primary = batch.targets[index][3]
                if not valid_source_report(decision, notes[index], primary, batch.evidence):
                    raise ValueError(f'note_{index + 1}: A source limitation needs a literal original, attribution and a specific limitation visible in the note')
    except ValueError as error:
        raise PassageReviewIssue(str(error)) from error
    if not requests:
        retained = [(i, n) for i, n in enumerate(notes) if "_review_omission" not in n]
        citation_check = getattr(reader.dependencies, "citation_issues", None)
        if citation_check:
            issues = [f"note_{i + 1}: {issue}" for (i, _), group in zip(
                retained, citation_check([n for _, n in retained], reader.origins), strict=True) for issue in group]
            if issues:
                raise PassageReviewIssue("reading_quality_unresolved: " + encoded(issues))
        unresolved = [*cast(list[str], answer.get("unresolved_issues", [])), *cast(list[str], answer.get("warnings", []))]
        if unresolved:
            # Report semantic non-resolution INSIDE the governed validator, so
            # its existing single correction can act on the actual diagnosis.
            # The prior implementation accepted the operation, then stopped
            # outside the repair boundary without offering any correction.
            raise ReportedJointIssues(unresolved, "reading_quality_unresolved: " + encoded(unresolved) +
                " This review is unfinished. Correct the affected notes, use a source-grounded exclusion only as allowed"
                " by the active policy, or request the particular missing originals in evidence_requests."
                " Do not merely clear this list or move unfinished corrections into warnings."
                " Keep source uncertainty and author attribution qualified in the note; do not invent a resolution."
                " Describe resolved findings in assessment. Warnings are for unresolved reading defects, not"
                " a request for independent external fact-checking of correctly attributed source claims.")
        if batch.payload.get("separate_pdf_assessment"):
            from backend.domains.llm_wiki.disputed_review import disputed_positions, require_revision
            for number in disputed_positions(record(batch.payload.get("disputed_claims"))):
                require_revision(notes[number - 1], batch.targets[number - 1][2])
        if findings:
            validate_resolution_proofs(answer, findings, notes, [t[3] for t in batch.targets],
                                       [t[2] for t in batch.targets], batch.evidence,
                                       page_pairs=review_page_context(reader, batch).bindings)


def ask_batch(reader: ContextualReader, batch: ReviewBatch,
              report: Callable[[list[str]], None] | None = None,
              ) -> tuple[dict[str, object], list[str], list[dict[str, object]]]:
    from backend.domains.llm_wiki.disputed_review import preload
    from backend.domains.llm_wiki.review_continuity import complete_edges
    # Only this isolated reader writes its unique phase checkpoint. Shared state,
    # progress, warnings and the final note order belong to the coordinator.
    if batch.receipt_only:
        raise ReadingCheckpointUnavailable("A saved review must be replanned before dispatch")
    worker = reading_worker(reader, owners=batch.checkpoint_owners)
    baseline = preload(worker, batch)
    batch = complete_edges(worker, baseline)
    try:
        return _ask_rounds(worker, batch, report, enriched=batch is not baseline)
    except _OptionalContextTooLarge:
        return _ask_rounds(worker, baseline, report)


class _OptionalContextTooLarge(Exception):
    """The first local preflight rejected an optional continuation."""


def _round_validator(worker: ContextualReader, proposed: ReviewBatch, round_number: int, seen: set[str],
                     failed_answers: list[tuple[dict[str, object], PassageReviewIssue]]) -> Callable[..., None]:
    def check_round(value: dict[str, object], *, replay: bool = False) -> None:
        try:
            validate_answer(value, proposed.for_replay() if replay else proposed, worker)
        except PassageReviewIssue as issue:
            if (proposed.request_history and not isinstance(issue, ReportedJointIssues)
                    and (value.get("evidence_requests") or reported_issues(value))):
                raise rejected_followup(value, issue) from issue
            failed_answers.append((value, issue))
            raise
        requested = records(unscoped(value).get("evidence_requests"))
        if requested and (round_number == evidence_lookup.MAX_EVIDENCE_ROUNDS or fingerprint(requested) in seen):
            if proposed.request_history:
                raise rejected_followup(value)
            raise ReportedJointIssues(reported_issues(value),
                                      "reading_quality_unresolved: evidence requests did not converge: " + encoded(requested))

    return check_round


def _ask_rounds(worker: ContextualReader, batch: ReviewBatch, report: Callable[[list[str]], None] | None,
                *, enriched: bool = False) -> tuple[dict[str, object], list[str], list[dict[str, object]]]:
    from backend.domains.llm_wiki.disputed_review import proposal, finish
    reviewer = getattr(worker.dependencies, "reviewer", None)
    from backend.domains.llm_wiki.review_pool import retained_citations
    retained = retained_citations(batch) if reviewer else []
    seen = set(batch.request_history)
    maximum = evidence_lookup.MAX_EVIDENCE_ROUNDS
    remaining = int(str(batch.payload.get("evidence_rounds_remaining", maximum)))
    for round_number in range(maximum - remaining, maximum + 1):
        # Bind physical page links for textual reviewers too. Vision is a
        # separate capability: it is not required for a readable page break.
        candidate_context = review_page_context(worker, batch)
        context = candidate_context if candidate_context.pairs or candidate_context.additions else None
        expanded = replace(batch, retrieved=[*batch.retrieved, *context.additions]) if context else batch
        proposed = proposal(expanded)
        failed_answers: list[tuple[dict[str, object], PassageReviewIssue]] = []
        check_round = _round_validator(worker, proposed, round_number, seen, failed_answers)
        from backend.domains.llm_wiki.review_pool import review_payload
        try:
            executor, payload = review_payload(worker, proposed, originals=batch.evidence)
            slot = "joint-proposal" if proposed.payload.get("separate_pdf_assessment") else "semantic-review"
            answer = worker.ask(f"{slot}-{batch.key[:20]}-v{REVIEW_QUALITY_VERSION}-evidence-{round_number}", "verify",
                                payload, check_round, batch.schema, validate_cached=lambda answer: check_round(answer, replay=True),
                                executor=executor,
                                quote_evidence=batch.evidence, offer_excerpts=batch.pdf_reviewer or bool(retained),
                                pdf_citations=retained, page_context=context)
        except ReadingInputTooLarge:
            # The exact request (including visual evidence) failed local preflight.
            if round_number == 0 and enriched:
                raise _OptionalContextTooLarge from None
            raise
        except InterruptedReview as error:
            if round_number == 0:
                recover_review(error, expanded, worker)
            raise
        except PassageReviewIssue as error:
            if failed_answers and failed_answers[-1][1] is error:
                partial = isolate_findings(failed_answers[-1][0], expanded, worker, validate_answer, error)
                if partial:
                    raise partial from error
            raise
        batch = expanded
        requests = records(answer.get("evidence_requests"))
        if not requests:
            if answer["unresolved_issues"]:
                raise PassageReviewIssue("reading_quality_unresolved: " + encoded(answer["unresolved_issues"]))
            answer = finish(worker, executor, batch, answer, payload.get("visual_pages"))
            return answer, worker.models, batch.retrieved
        if batch.request_history:
            raise next_request(batch, answer)
        if round_number == 0 and (partial := isolate_request(answer, batch, worker)):
            raise partial
        answer = unscoped(answer)
        requests = records(answer["evidence_requests"])
        batch = retain_round_findings(batch, answer, report)
        seen.add(fingerprint(requests))
        found, reports = evidence_lookup.retrieve(evidence_lookup.originals(worker.chunks), requests, batch.evidence,
                                                  worker.dependencies.count_tokens, worker.budget // 4)
        retrieved = list({segment_source_key(s): s for s in [*batch.retrieved, *found]}.values())
        batch = replace(batch, retrieved=retrieved, payload={**batch.payload,
            "retrieved_originals": [source_view(s) for s in retrieved], "evidence_lookup": reports,
            "provisional_review": answer, "evidence_rounds_remaining": evidence_lookup.MAX_EVIDENCE_ROUNDS - round_number - 1})
    raise AssertionError("unreachable")


def retain_round_findings(batch: ReviewBatch, answer: dict[str, object],
                          report: Callable[[list[str]], None] | None) -> ReviewBatch:
    findings = [*cast(list[str], answer.get("unresolved_issues", [])), *cast(list[str], answer.get("warnings", []))]
    if not findings:
        return batch
    if report:
        report(findings)
    return include_prior_findings(batch, {"round": {
        "offset": batch.offset, "size": len(batch.targets), "prior_findings": findings,
    }})


def store_result(engine: SemanticReader, batch: ReviewBatch,
                 result: tuple[dict[str, object], list[str], list[dict[str, object]]]) -> None:
    answer, models, retrieved = result
    engine.reader.models.extend(models)
    engine.state["step"] += 1
    proofs = answer.get("resolution_proofs")
    if proofs is not None:
        engine.state.setdefault("resolved_review_findings", {})[batch.key] = {
            "findings": answer.get("_prior_findings", batch.payload.get("prior_findings", {})), "proofs": proofs,
        }
    engine.state.get("review_window_origins", {}).pop(batch.key, None)
    if "review_pair_hints" in engine.state:
        engine.state["review_pair_hints"][batch.key] = answer.get("same_claims", [])
    engine.state["reviewed_groups"][batch.key] = {k: v for k, v in answer.items() if k not in (
        "resolution_proofs", "_prior_findings", "same_claims")}
    if batch.pdf_reviewer or record(proofs).get("assessment"):
        reviewer = engine.deps.reviewer
        assert reviewer is not None
        engine.state.setdefault("pdf_review_revisions", {})[batch.key] = reviewer.identity
    engine.state.get("pending_review_groups", {}).pop(batch.key, None)
    engine.state.get("evidence_round_findings", {}).pop(batch.key, None)
    engine.state.setdefault("reviewed_ranges", {})[str(batch.offset)] = len(batch.entries)
    engine.state.setdefault("review_sources", {})[batch.key] = evidence_lookup.references(retrieved)
    engine.save()


def stage_evidence_findings(engine: SemanticReader, batch: ReviewBatch, findings: list[str]) -> None:
    staged = engine.state.setdefault("evidence_round_findings", {})
    prior = staged.get(batch.key, {}).get("prior_findings", [])
    staged[batch.key] = {
        "offset": batch.offset, "size": len(batch.targets),
        "prior_findings": list(dict.fromkeys([*prior, *findings])),
    }
    engine.state["completed"] = False
    engine.save()


def _fatal_error(batch: ReviewBatch, error: Exception) -> bool:
    from backend.services.reading_budget import ReadingBudgetError
    if isinstance(error, PassageReviewIssue):
        return False
    if isinstance(error, ReadingBudgetError):
        if str(error) == "reading_budget_pending_cost" or (batch.has_margin and str(error) == "reading_budget_exhausted"):
            return False
        return len(batch.entries) == 1 or str(error) != "reading_budget_exhausted"
    if isinstance(error, ReadingInputTooLarge):
        return len(batch.entries) == 1 and not batch.has_margin
    if _has_answer_tokens(error):
        return len(batch.entries) == 1
    return True


def run_review_queue(engine: SemanticReader, batches: Iterator[ReviewBatch], deferred: set[str],
                     checkpoints: evidence_lookup.ReviewCheckpointKeys) -> bool:
    continued = False
    def pending_batches() -> Iterator[ReviewBatch]:
        nonlocal continued
        prior = engine.state.setdefault("pending_review_groups", {})
        for batch in batches:
            if batch.key in deferred or (checked := revalidate_saved_batch(engine, batch)) is None:
                continue
            if checked.receipt_only:
                continued = True  # Invalidated. Rebuild full sources and preflight on the next wave.
                continue
            if batch.key in prior and engine.reader.job_id:
                prior[batch.key]["review_jobs"] = list(dict.fromkeys((*batch.checkpoint_owners, engine.reader.job_id)))
                engine.save()
            round_findings = engine.state.get("evidence_round_findings", {})
            # The same range replays its paid evidence round before injecting
            # its new findings. A split range still inherits those findings.
            inherited = {key: value for key, value in round_findings.items() if key != batch.key}
            prepared = resume_request(engine.reader, checked, prior)
            yield include_prior_findings(prepared, {**inherited, **prior})

    engine.state.update(last_action={"phase": "verify"}, last_result={})
    engine.save()
    failures: list[tuple[ReviewBatch, Exception]] = []
    completed = 0
    def send(batch: ReviewBatch, report: Callable[[list[str]], None]) -> tuple[dict[str, object], list[str], list[dict[str, object]]]:
        from backend.services.reading_budget import attempted_requests
        if not batch.rollback:
            return ask_batch(engine.reader, batch, report)
        # A later evidence round can fail its reservation after an earlier
        # paid answer. Only an entirely unsent pair can revert to three groups.
        with attempted_requests() as attempted:
            try:
                return ask_batch(engine.reader, batch, report)
            finally:
                if attempted:
                    batch.rollback.clear()

    for outcome in reading_queue(
        pending_batches(), send, workers=REVIEW_WORKERS,
        pause_on_error=lambda error: not isinstance(error, PassageReviewIssue),
        stop_on_error=_fatal_error,
        on_findings=lambda batch, findings: stage_evidence_findings(engine, batch, findings),
    ):
        batch, error = outcome.item, outcome.error
        if isinstance(error, PartialJointReview) and error.followup:
            defer_review(engine, batch, error, set(), checkpoints)
            continued = True
        elif isinstance(error, PassageReviewIssue):
            defer_review(engine, batch, error, deferred, checkpoints)
        elif error is not None:
            if isinstance(error, InterruptedReview) and error.recovered:
                # The missing slots still follow the ordinary split/retry path.
                defer_review(engine, batch, error.recovered, set(), checkpoints)
            if not is_sibling_stop(error):
                failures.append((batch, error))
        else:
            store_result(engine, batch, outcome.future.result())
            completed += 1
    return recover_wave(engine, failures, completed) and not continued


def stale_review(state: dict[str, Any], key: str, specialist: bool, revision: str | None) -> bool:
    revisions = state.get("pdf_review_revisions", {})
    previous = revisions.get(key, state.get("independent_revision") if specialist else None)
    return bool(specialist or previous) and previous != revision


def revalidate_saved_batch(engine: SemanticReader, batch: ReviewBatch) -> ReviewBatch | None:
    """Reuse only accepted evidence; retain rejected decisions for the audit."""
    from jsonschema import ValidationError
    from backend.domains.llm_wiki.disputed_review import reopen
    answer = engine.state["reviewed_groups"].get(batch.key)
    if answer is None:
        reopen(engine, batch)
        return batch
    revisions = engine.state.get("pdf_review_revisions", {})
    reviewer = getattr(engine.deps, "reviewer", None)
    if stale_review(engine.state, batch.key, batch.pdf_reviewer, getattr(reviewer, "identity", None)):
        engine.state.setdefault("invalidated_review_groups", {})[batch.key] = {
            "answer": answer, "error": "The PDF source reviewer revision could not be verified",
        }
        del engine.state["reviewed_groups"][batch.key]
        reopen(engine, batch)
        revisions.pop(batch.key, None)
        engine.state.get("review_sources", {}).pop(batch.key, None)
        engine.state["completed"] = False
        engine.save()
        # Keep the original prompt so a legacy raw checkpoint can still prove
        # that the same specialist already paid for and validated this batch.
        return batch
    prepared = batch
    saved_sources = engine.state.get("review_sources", {}).get(batch.key)
    try:
        if saved_sources is not None:
            batch = replace(batch, retrieved=restore_review_sources(engine.reader, saved_sources))
        validate_answer(answer, batch.for_replay(), engine.reader)
    except (ValueError, TypeError, KeyError, ValidationError, RuntimeError) as error:
        engine.state.setdefault("invalidated_review_groups", {})[batch.key] = {"answer": answer, "error": str(error)}
        del engine.state["reviewed_groups"][batch.key]
        reopen(engine, batch)
        engine.state.get("pdf_review_revisions", {}).pop(batch.key, None)
        engine.state.get("review_sources", {}).pop(batch.key, None)
        engine.state["completed"] = False
        engine.save()
        return replace(prepared, payload={**prepared.payload, "prior_review_failure": str(error)})
    return None


def restore_review_result(engine: SemanticReader, batch: ReviewBatch) -> tuple[ReviewBatch, list[dict[str, object]]]:
    if batch.key not in engine.state["reviewed_groups"]:
        raise ReadingCheckpointUnavailable("The original joint review is incomplete")
    saved_sources = engine.state.get("review_sources", {}).get(batch.key)
    if saved_sources is not None:
        try:
            batch = replace(batch, retrieved=restore_review_sources(engine.reader, saved_sources))
        except RuntimeError as error:
            raise ReadingCheckpointUnavailable(str(error)) from error
    answer = engine.state["reviewed_groups"][batch.key]
    validated = bind_review(answer, batch.evidence_targets, engine.reader.dimensions, shared_evidence=batch.evidence)
    from backend.domains.llm_wiki.reading_units import check_units
    check_units(batch.for_replay(), validated)
    validate_reviewed_prose([n for n in validated if "_review_omission" not in n], batch.evidence, engine.reader.language)
    if answer.get("unresolved_issues"):
        raise RuntimeError("reading_quality_unresolved: " + encoded(answer["unresolved_issues"]))
    from backend.domains.llm_wiki.editorial_pending import retain_originals
    retain_originals(batch, answer, validated, engine.reader.dimensions,
                     resolved=engine.state.get("resolved_review_findings", {}).get(batch.key))
    engine.reader.warnings.extend(str(w) for w in answer["warnings"])
    return batch, validated


def _pending_batch_notes(engine: SemanticReader, batch: ReviewBatch) -> list[dict[str, object]]:
    pending = engine.state.get("pending_review_groups", {})
    rows = [pending.get(batch.key, {}), *pending.values()]
    findings = [record(row.get("prior_finding_offsets")) for row in rows
                if row and row["offset"] < batch.offset + len(batch.targets) and row["offset"] + row["size"] > batch.offset]
    notes: list[dict[str, object]] = []
    for index, (_, _, draft, _, _) in enumerate(batch.targets, start=batch.offset):
        detail = [text for group in findings for text, offsets in group.items()
                  if isinstance(offsets, list) and index in offsets and isinstance(text, str)]
        reason = " ".join((detail[0] if detail else "").split())[:400]
        notes.append({**draft, "review_status": "pending", "review_reason": reason})
    return notes


def _finish_review_queue(engine: SemanticReader, deferred: set[str]) -> None:
    pending = engine.state.get("pending_review_groups", {})
    # A changed batch size can replace old ranges with fully verified new
    # ones. Prune old findings only after traversing all current targets.
    engine.state["pending_review_groups"] = {k: v for k, v in pending.items() if k in deferred}
    if pending or deferred:
        engine.save()
    if deferred:
        raise PendingPassagesRemaining(engine.pending_count())


def review_batches(engine: SemanticReader, entries: list[dict[str, object]], destinations: list[Target],
                   global_map: str, notes_map: str, pdf_repairs: set[int], *,
                   checkpoints_only: bool = False, layout_pages: dict[int, tuple[str, int]] | None = None,
                   allow_unverified: bool = False,
                   ) -> Iterator[tuple[ReviewBatch, list[dict[str, object]]]]:
    if allow_unverified and not checkpoints_only:
        raise ValueError("Unverified publication must use saved review only")
    deferred: set[str] = set()
    checkpoints = evidence_lookup.ReviewCheckpointKeys(entries, [t[4] for t in destinations],
                                                      engine.state.setdefault("positioned_review_notes", {}))
    checkpoints.recover_unique_ranges(engine.state)

    from backend.domains.llm_wiki.review_cohesion import checkpoint_layout
    layout_pages = checkpoint_layout(engine, destinations, layout_pages or {},
                                     pending_view=checkpoints_only and allow_unverified)
    prepared: dict[int, ReviewBatch] = {}
    last_progress = 54

    def batches(*, schedule: bool = False) -> Iterator[ReviewBatch]:
        nonlocal last_progress
        offset = 0
        while offset < len(entries):
            if schedule:
                progress = 55 + round(18 * offset / max(1, len(entries)))
                if progress > last_progress:
                    engine.reader.phase("reviewing", progress)
                    last_progress = progress
            cached = prepared.get(offset)
            # Keep newly deferred parents intact until the next resume. Their
            # children have no checkpoints to restore in the current wave.
            if cached is not None and (cached.key in deferred or (not schedule and cached.key in engine.state["reviewed_groups"])):
                batch = cached
            else:
                batch = prepare_batch(engine, entries, destinations, offset, global_map, notes_map, pdf_repairs, checkpoints, layout_pages)
            if schedule:
                prepared[offset] = batch
            yield batch
            offset += len(batch.entries)

    # Capacity recovery inspects the drained results before allowing the next
    # queue to shrink unaccepted ranges. Accepted siblings stay addressable.
    if not checkpoints_only:
        localize_legacy_limit(engine.state, len(entries))
        from backend.domains.llm_wiki.review_boundary import plan_reviews
        previous = plan_reviews(engine, entries, destinations, global_map, notes_map, pdf_repairs, checkpoints, layout_pages or {})
        while not dispatch(engine, batches(schedule=True), deferred, checkpoints, previous):
            previous = {}  # Rollback authority is never persisted or reused after an interruption.
    for batch in batches():
        if batch.key in deferred:
            continue
        if allow_unverified:
            if revalidate_saved_batch(engine, batch) is None:
                yield restore_review_result(engine, batch)
                continue
            notes = _pending_batch_notes(engine, batch)
            yield batch, notes
            continue
        yield restore_review_result(engine, batch)
    if not checkpoints_only:
        _finish_review_queue(engine, deferred)
