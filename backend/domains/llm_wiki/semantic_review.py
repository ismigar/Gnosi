"""Source-grounded joint review with sparse semantic replacements, never a rewrite loop."""
from __future__ import annotations

from copy import deepcopy
from typing import Any, TYPE_CHECKING, cast

from backend.domains.llm_wiki.chunking import encoded, records
from backend.domains.llm_wiki.semantic_context import source_view
from backend.domains.llm_wiki.semantic_contracts import semantic_note
from backend.domains.llm_wiki.reading_quality import validate_boundary_coverage, validate_coverage_rows
from backend.domains.llm_wiki.reading_quality import REVALIDATABLE_REVIEW_VERSIONS, REVIEW_QUALITY_VERSION, adjacent_originals, prose_issues


if TYPE_CHECKING:
    from backend.domains.llm_wiki.contextual_reading import ContextualReader
    from backend.domains.llm_wiki.semantic_reading import SemanticReader
    from backend.domains.llm_wiki.semantic_review_execution import Target


def citation_findings(engine: SemanticReader, entries: list[dict[str, object]], notes: list[dict[str, object]]) -> set[int]:
    check = getattr(engine.deps, "citation_issues", None)
    if not check:
        return set()
    groups = check(notes, engine.reader.origins)
    repairs = apply_citation_findings(entries, groups)
    return repairs if getattr(engine.deps, "reviewer", None) else set()


def apply_citation_findings(entries: list[dict[str, object]], groups: list[list[str]]) -> set[int]:
    for entry, findings in zip(entries, groups, strict=True):
        entry["validation_issues"] = [*cast(list[str], entry["validation_issues"]), *findings]
    return {i for i, group in enumerate(groups) if group}


def _finalize_review_plans(
    reviewed: list[tuple[dict[str, object], dict[str, object]]], reader: ContextualReader,
) -> None:
    for chunk, plan in reviewed:
        omitted = [n for n in records(plan.get("notes")) if "_review_omission" in n]
        plan["notes"] = [n for n in records(plan.get("notes")) if "_review_omission" not in n]
        plan["review_omissions"] = [{"title": n["title"], "segment_id": n["source_segment_id"],
                                    "reason": n["_review_omission"]} for n in omitted]
        retained = {n["source_segment_id"] for n in records(plan["notes"])}
        coverage = records(plan["coverage"])
        for row in coverage:
            reasons = [str(n["_review_omission"]) for n in omitted if n["source_segment_id"] == row["segment_id"]]
            if reasons and row["segment_id"] not in retained:
                prefix = "" if all(r.startswith("Consolidated: ") for r in reasons) else "Excluded during review: "
                row["reason"] = prefix + "; ".join(dict.fromkeys(reasons))
            validate_boundary_coverage(row.get('reason', ''))
            limitations = row.get("source_limitations")
            if isinstance(limitations, list):
                reader.warnings.extend(text for text in limitations if isinstance(text, str) and text not in reader.warnings)
        plan["coverage"] = coverage
        from backend.domains.llm_wiki.reading_contracts import validate_notes
        from backend.domains.llm_wiki.reading_action_contracts import validate_note_dimensions
        validate_notes(plan, records(chunk.get("segments")), records(plan.get("evidence_segments")))
        validate_note_dimensions(plan, reader.dimensions)
        warnings = plan.get("warnings", [])
        if isinstance(warnings, list):
            reader.warnings.extend(str(w) for w in warnings if isinstance(w, str))


def _prepare_review_state(engine: SemanticReader) -> None:
    # Check even previously paid/cached plans before requesting another review.
    for plan in engine.state['plans'].values():
        validate_coverage_rows(plan.get('coverage'))
    if engine.state.get("review_quality_version") != REVIEW_QUALITY_VERSION:
        # Retain the paid interpretations and maps, but an earlier review did
        # not check prose integrity or unresolved evidence. Never certify it.
        engine.state["previous_reviewed_groups"] = deepcopy(engine.state.get("reviewed_groups", {}))
        if engine.state.get("review_quality_version") not in REVALIDATABLE_REVIEW_VERSIONS:
            engine.state["reviewed_groups"] = {}
            engine.state["reviewed_ranges"] = {}
            engine.state["review_sources"] = {}
            engine.state["pdf_review_revisions"] = {}
        engine.state["review_quality_version"] = REVIEW_QUALITY_VERSION
        engine.state["completed"] = False
        engine.save()


def review_material(reader: ContextualReader, plans: dict[str, Any], *, precise: bool = False) -> tuple[
    list[tuple[dict[str, object], dict[str, Any]]], list[dict[str, object]], list[Target],
]:
    """Construct identical review entries for scheduling and offline pricing."""
    from backend.domains.llm_wiki.quantity_checks import discrepancies
    reviewed = [(chunk, deepcopy(plans[str(chunk["id"])])) for chunk in reader.chunks]
    neighbours = adjacent_originals(reader.chunks)
    entries: list[dict[str, object]] = []
    destinations = []
    for ci, (chunk, plan) in enumerate(reviewed):
        plan["prior_warnings"] = list(dict.fromkeys(str(w) for w in plan.get("warnings", []) if isinstance(w, str)))
        plan["warnings"] = []
        for ni, note in enumerate(records(plan.get("notes"))):
            primary = {**next(s for s in records(chunk.get("segments")) if s["id"] == note["source_segment_id"]),
                       "origin_label": chunk.get("origin_label")}
            cited = {c["segment_id"] for c in records(note.get("citations"))}
            support = [s for s in records(plan.get("evidence_segments")) if s["id"] in cited and s != primary]
            support = list({encoded(s): s for s in [*support, *neighbours.get(str(primary["id"]), [])]}.values())
            entries.append({"note": semantic_note(note, reader.dimensions), "primary": source_view(primary),
                            "support": [source_view(s) for s in support],
                            "prior_observations": plan.get("prior_warnings", []),
                            "validation_issues": prose_issues(note, [primary, *support], reader.language)
                            + (discrepancies(note, [primary, *support]) if precise else [])})
            destinations.append((ci, ni, note, primary, [primary, *support]))
    return reviewed, entries, destinations


def review_plans(engine: SemanticReader, global_map: str, notes_map: str, *,
                 checkpoints_only: bool = False, allow_unverified: bool = False,
                 continue_manual: bool = False) -> list[tuple[dict[str, object], dict[str, object]]]:
    reader = engine.reader
    engine.review_windows = {}
    engine.review_claims = []
    _prepare_review_state(engine)
    reviewed, entries, destinations = review_material(reader, engine.state["plans"], precise=bool(engine.state.get("precise_review")))
    pdf_repairs = citation_findings(engine, entries, [target[2] for target in destinations])
    layout = {}
    if getattr(engine.deps, "reviewer", None):
        from backend.services.reading_correction_facsimile import review_layout_locations

        layout = review_layout_locations(reader, [target[3] for target in destinations])
    from backend.domains.llm_wiki.semantic_review_execution import review_batches
    verified: set[tuple[int, int]] = set()
    for batch, validated in review_batches(engine, entries, destinations, global_map, notes_map, pdf_repairs,
                                           checkpoints_only=checkpoints_only, layout_pages=layout, allow_unverified=allow_unverified,
                                           continue_manual=continue_manual):
        if not checkpoints_only and engine.state.get("claim_memory") in (2, 3):
            from backend.domains.llm_wiki.note_language import reviewed_note_language
            from backend.domains.llm_wiki.editorial_pending import _required_positions, flag
            # This is a materialization policy; historical paid receipts stay
            # byte-for-byte unchanged and require no new review invocation.
            answer = engine.state["reviewed_groups"].get(batch.key, {})
            required = _required_positions(batch, answer, engine.state.get("resolved_review_findings", {}).get(batch.key))
            joins = {index: int(reason.split()[1]) - 1 for index, n in enumerate(validated)
                     if (reason := str(n.get("_review_omission", "")).strip()).startswith("JOIN ")}
            checked = [reviewed_note_language(n, target[2], reader.language, required_correction=i in required)
                       for i, (n, target) in enumerate(zip(validated, batch.targets, strict=True))]
            # Do not silently drop a second note when the language of its
            # combined replacement was rejected. Recover that attached draft
            # as pending in its own original source.
            for dependent, anchor_index in joins.items():
                if checked[anchor_index] is not validated[anchor_index]:
                    prior = flag(batch.targets[dependent][2], "language")
                    checked[dependent] = reviewed_note_language(prior, None, reader.language)
            validated = checked
        if hints := engine.state.get("review_pair_hints", {}).get(batch.key):
            from backend.domains.llm_wiki.review_claims import confirmed_pairs
            engine.review_claims.extend(confirmed_pairs(batch, hints, validated, reviewed))
        for (ci, ni, _, _, _), note in zip(batch.targets, validated, strict=True):
            if engine.state.get("autonomous_units") and str(note.get("_review_omission", "")).strip().startswith("JOIN "):
                slot = int(str(note["_review_omission"]).split()[1]) - 1
                anchor = batch.targets[slot][3]
                for row in reviewed[ci][1]["coverage"]:
                    if row["segment_id"] == note["source_segment_id"]:
                        row["unit_anchor"] = [str(reviewed[batch.targets[slot][0]][0]["id"]), anchor["id"], anchor.get("locator")]
                note = {**note, "_review_omission": "Consolidated: " + str(validated[slot]["title"])}
            if "_review_omission" not in note and engine.state.get("units_prepared"):
                from backend.domains.llm_wiki.cross_fragment_units import signature
                key = signature({**note, "origin_id": reviewed[ci][0].get("origin_id")})
                # An indistinguishable occurrence is not evidence of a separate review.
                windows = engine.review_windows
                origin = engine.state.get("review_window_origins", {}).get(batch.key, batch.key)
                windows[key] = origin if windows.get(key, origin) == origin else ""
            verified.add((ci, ni))
            updated = records(reviewed[ci][1]["notes"])
            updated[ni] = note
            reviewed[ci][1]["notes"] = updated
        for ci in {target[0] for target in batch.targets}:
            warnings = engine.state["reviewed_groups"].get(batch.key, {}).get("warnings", [])
            reviewed[ci][1]["warnings"] = list(dict.fromkeys([*reviewed[ci][1]["warnings"], *warnings]))
            evidence = [*records(reviewed[ci][1].get("evidence_segments")), *batch.evidence]
            reviewed[ci][1]["evidence_segments"] = list({encoded(s): s for s in evidence}.values())
    if continue_manual and engine.state.get("pending_review_groups"):
        _retain_verified(reviewed, verified)
    from backend.domains.llm_wiki.review_anchor import relocate
    relocate(reviewed)
    if allow_unverified:
        from backend.domains.llm_wiki.offline_review import keep_bound_pending_notes

        keep_bound_pending_notes(reviewed, reader)
    _finalize_review_plans(reviewed, reader)
    return reviewed


def _retain_verified(reviewed: list[tuple[dict[str, object], dict[str, Any]]], verified: set[tuple[int, int]]) -> None:
    # Keep paid drafts unchanged in state. Only restored, verified positions
    # can enter independent review, even when two notes share a passage.
    for ci, (_, plan) in enumerate(reviewed):
        plan["notes"] = [note for ni, note in enumerate(records(plan["notes"])) if (ci, ni) in verified]
