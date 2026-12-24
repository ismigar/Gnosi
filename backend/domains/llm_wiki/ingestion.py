"""Typed blocking orchestration for durable LLM Wiki ingestion."""

from __future__ import annotations

from backend.domains.llm_wiki.reading_quality import REVIEW_QUALITY_VERSION

import logging
from copy import deepcopy
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, cast

from backend.domains.llm_wiki.contextual_reading import ContextualReader, fingerprint
from backend.domains.llm_wiki.source_structure import bind_note_structure, structure_catalog
from backend.domains.llm_wiki.writing import AppliedNotes
from backend.domains.vault.registry.records import is_record
from backend.utils.open_values import iterable_values

class SyncAnnotations(Protocol):
    def __call__(
        self, notes: list[dict[str, object]], origins: list[dict[str, object]], resource_id: str,
        *, partial: bool = False,
    ) -> dict[str, object]: ...


class UpdateJob(Protocol):
    def __call__(self, job_id: str, **fields: object) -> object: ...


class ExtractSources(Protocol):
    def __call__(
        self,
        metadata: dict[str, object],
        body: str,
        vault_root: Path,
        source_table: dict[str, object],
        source_config: dict[str, object],
    ) -> tuple[list[dict[str, object]], list[str]]: ...


class GenerateText(Protocol):
    def __call__(
        self,
        prompt: str,
        *,
        user_message: str,
        timeout: int,
    ) -> tuple[str, str]: ...


class ApplyPlan(Protocol):
    def __call__(
        self,
        plan: dict[str, object],
        source_page_id: str,
        source_title: str,
        brain_table_id: str,
        *,
        source_table_id: str = "",
        source_config: dict[str, object] | None = None,
        config: dict[str, object] | None = None,
        source_dimensions: dict[str, object] | None = None,
        on_progress: Callable[[int], None] | None = None,
        check_write: Callable[[], None] | None = None,
    ) -> AppliedNotes: ...


class ReviewRuntime(Protocol):
    input_budget: int
    @property
    def identity(self) -> str: ...
    def count_tokens(self, text: str) -> int: ...
    def generate_structured(self, prompt: str, validate: Callable[[dict[str, object]], None], timeout: int) -> tuple[str, str]: ...


@dataclass(frozen=True)
class IngestionPhases:
    reading: str
    planning: str
    writing: str
    retrying: str = "retrying"


@dataclass(frozen=True)
class IngestionDependencies:
    """Late-bound collaborators exposed by the compatibility facade."""

    load_config: Callable[[], dict[str, object]]
    source_config: Callable[[str], dict[str, object] | None]
    table_by_id: Callable[[str], dict[str, object] | None]
    update_job: UpdateJob
    extract_sources: ExtractSources
    save_snapshot: Callable[[str, str, dict[str, object]], dict[str, object]]
    chunk_origins: Callable[[list[dict[str, object]]], list[dict[str, object]]]
    load_brain_index: Callable[[str, str], list[dict[str, object]]]
    dimension_context: Callable[
        [dict[str, object], dict[str, object], dict[str, object], dict[str, object]],
        tuple[dict[str, object], list[dict[str, object]]],
    ]
    build_prompt: Callable[
        [dict[str, object], str, list[dict[str, object]], str, list[dict[str, object]]],
        str,
    ]
    generate_text: GenerateText
    parse_plan: Callable[[str], dict[str, object]]
    save_checkpoint: Callable[[str, str, dict[str, object]], object]
    load_checkpoint: Callable[[str, str], object]
    reduce_plans: Callable[
        [
            list[tuple[dict[str, object], dict[str, object]]],
            list[dict[str, object]],
            list[dict[str, object]],
        ],
        tuple[list[dict[str, object]], list[str]],
    ]
    apply_plan: ApplyPlan
    sync_annotations: SyncAnnotations
    load_manifest: Callable[[str, str], dict[str, object]]
    save_manifest: Callable[[str, str, dict[str, object]], object]
    clock: Callable[[], float]
    logger: logging.Logger
    phases: IngestionPhases
    reviewer: ReviewRuntime | None = None
    legacy_reader_revision: Callable[[str], str] | None = None
    generate_structured: Callable[[str, Callable[[dict[str, object]], None], int], tuple[str, str]] | None = None
    generate_prose: Callable[[str, Callable[[str], str], int], tuple[str, str]] | None = None
    resume_candidates: Callable[[str], list[str]] | None = None
    resume_job_status: Callable[[str], dict[str, object]] | None = None
    execution_revision: str = ""
    semantic_reading: bool = False
    concept_reading: bool = False
    agent_directed: bool = False
    expected_reading_identity: str = ""
    before_publication: Callable[[], None] | None = None
    draft_source: object = None
    batch_size: int = 1
    granularity: str = "balanced"
    max_action_steps: int = 64
    execution_metadata: dict[str, object] | None = None
    citation_issues: Callable[[list[dict[str, object]], list[dict[str, object]]], list[list[str]]] | None = None
    input_budget: int = 24000
    count_tokens: Callable[[str], int] = lambda text: len(text.encode("utf-8"))
    check_write: Callable[[], None] | None = None
    pdf_quote_excerpts: Callable[[list[dict[str, object]], list[dict[str, object]], list[tuple[str, str]]],
                                 dict[str, dict[str, list[tuple[int, int]]]]] | None = None


@dataclass(frozen=True)
class _PreparedSources:
    origins: list[dict[str, object]]
    warnings: list[str]
    snapshots: list[dict[str, object]]
    chunks: list[dict[str, object]]


def process_resource(
    source_page_id: str,
    source_title: str,
    metadata: dict[str, object],
    body: str,
    brain_table_id: str,
    vault_root: str | Path,
    language: str = "English",
    *,
    source_table_id: str = "",
    source_table: dict[str, object] | None = None,
    source_config: dict[str, object] | None = None,
    job_id: str = "",
    resume_checkpoint: dict[str, object] | None = None,
    resume_job_id: str = "",
    offline_only: bool = False,
    dependencies: IngestionDependencies,
) -> dict[str, object]:
    """Run one complete blocking ingest through explicit application ports."""
    config = dependencies.load_config()
    resolved_table_id = source_table_id or str(metadata.get("table_id") or "")
    resolved_table = (
        source_table
        or dependencies.table_by_id(resolved_table_id)
        or {
            "id": resolved_table_id,
            "properties": [],
        }
    )
    resolved_config = source_config or dependencies.source_config(resolved_table_id)
    if not resolved_config:
        raise RuntimeError("The resource table is not configured as an LLM Wiki source")
    sources = _prepare_sources(
        resolved_table_id,
        source_page_id,
        metadata,
        body,
        Path(vault_root),
        resolved_table,
        resolved_config,
        job_id,
        dependencies,
    )
    brain_index = dependencies.load_brain_index(brain_table_id, source_page_id)
    source_dimensions, ai_dimensions = dependencies.dimension_context(
        config,
        resolved_table,
        resolved_config,
        metadata,
    )
    from backend.domains.llm_wiki.reading_identity import job_identity, plan_revisions, reading_identity
    identity = (reading_identity(dependencies.execution_revision, sources.chunks, ai_dimensions, brain_index, granularity=dependencies.granularity)
                if dependencies.semantic_reading else fingerprint([dependencies.execution_revision, sources.chunks, ai_dimensions, brain_index]))
    review_revision = dependencies.reviewer.identity if dependencies.reviewer else ""
    identity = job_identity(identity, review_revision)
    if dependencies.expected_reading_identity and dependencies.expected_reading_identity != identity:
        raise RuntimeError("reading_estimate_changed")
    reading_revision, previous_writing_revision = plan_revisions(
        dependencies.execution_revision, source_title, language, source_dimensions, ai_dimensions,
        brain_index, sources.chunks, sources.origins, review_revision, semantic=dependencies.semantic_reading,
        granularity=dependencies.granularity,
    )
    plan, models = _resolve_plan(
        source_title,
        language,
        sources,
        brain_index,
        ai_dimensions,
        (reading_revision, previous_writing_revision),
        resume_checkpoint,
        resume_job_id,
        job_id,
        dependencies,
        offline_only=offline_only,
    )
    notes = _plan_notes(plan)
    if not notes:
        raise RuntimeError("The persisted or generated plan contains no reading notes")
    if dependencies.semantic_reading:
        from backend.domains.llm_wiki.note_language import enforce_note_language

        language_reader = ContextualReader(
            dependencies, sources.chunks, sources.origins, source_title, language,
            brain_index, ai_dimensions, job_id, resume_job_id,
            granularity=dependencies.granularity,
        )
        notes = enforce_note_language(notes, language_reader, offline=offline_only)
        if not dependencies.concept_reading:
            from backend.domains.llm_wiki.claim_final import check_final_notes
            check_final_notes(notes, [], language)
            from backend.domains.llm_wiki.reading_units import missing_claims
            from backend.domains.llm_wiki.chunking import records
            omissions = missing_claims(records(plan.get("coverage")), notes, sources.chunks)
            sources.warnings.extend(sorted(set(omissions).difference(iterable_values(plan.get("warnings", [])))))
        plan["notes"] = notes
        models.extend(language_reader.models)
    from backend.domains.llm_wiki.writing import editorial_warnings
    editorial = editorial_warnings(notes, language)
    sources.warnings.extend(editorial)
    bind_note_structure(notes, sources.origins)
    plan["source_structure"] = structure_catalog(sources.origins)
    _persist_reduced_plan(
        plan,
        models,
        sources.origins,
        job_id,
        dependencies,
        reading_revision,
    )
    # Keep the original index until the estimate and replacement plan are
    # validated. A refused start or failed read must leave existing notes intact.
    if dependencies.before_publication is not None:
        if dependencies.check_write is not None:
            dependencies.check_write()
        dependencies.before_publication()
        brain_index = dependencies.load_brain_index(brain_table_id, source_page_id)
        if excluded := getattr(dependencies.before_publication, "excluded_ids", None):
            brain_index = [entry for entry in brain_index if entry.get("id") not in excluded]
            plan = {**plan, "_replacement_excluded_ids": sorted(excluded)}
    if dependencies.semantic_reading:
        from backend.domains.llm_wiki.reading_links import refresh_reading_links

        # Keep raw navigation proposals in the durable plan so a later
        # index change can restore links from the same reviewed content.
        notes = deepcopy(notes)
        refresh_reading_links(notes, brain_index)
        plan = {**plan, "notes": notes}

    def writing_progress(progress: int) -> None:
        dependencies.update_job(job_id, phase=dependencies.phases.writing, progress=progress)

    result = dependencies.apply_plan(
        plan,
        source_page_id,
        source_title,
        brain_table_id,
        source_table_id=resolved_table_id,
        source_config=resolved_config,
        config=config,
        source_dimensions=source_dimensions,
        on_progress=writing_progress if job_id else None,
        check_write=dependencies.check_write,
    )
    if dependencies.check_write is not None:
        dependencies.check_write()
    annotation_report = _sync_annotations(
        notes, sources.origins, source_page_id, sources.warnings, dependencies,
        partial=plan.get("published_with_warnings") is True,
    )
    sources.warnings.extend(str(w) for w in iterable_values(plan.get("warnings", [])) if isinstance(w, str))
    sources.warnings[:] = list(dict.fromkeys(sources.warnings))
    model = next((item for item in reversed(models) if item), "")
    report = _build_report(
        sources,
        result,
        plan,
        notes,
        model,
        annotation_report,
    )
    if dependencies.check_write is not None:
        dependencies.check_write()
    report["execution"] = dependencies.execution_metadata or {}
    _record_review(report, plan, result, sources, editorial)
    _save_manifest(
        resolved_table_id,
        source_page_id,
        source_title,
        job_id,
        model,
        sources,
        report,
        dependencies,
    )
    if dependencies.check_write is not None:
        dependencies.check_write()
    if job_id:
        writing_progress(90)
    return report


def _prepare_sources(
    source_table_id: str,
    source_page_id: str,
    metadata: dict[str, object],
    body: str,
    vault_root: Path,
    source_table: dict[str, object],
    source_config: dict[str, object],
    job_id: str,
    dependencies: IngestionDependencies,
) -> _PreparedSources:
    if job_id:
        dependencies.update_job(
            job_id,
            phase=dependencies.phases.reading,
            progress=3,
        )
    origins, warnings = dependencies.extract_sources(
        metadata,
        body,
        vault_root,
        source_table,
        source_config,
    )
    from backend.domains.llm_wiki.origins import import_warnings

    warnings = list(dict.fromkeys([*warnings, *import_warnings(origins)]))
    if not origins:
        details = "; ".join(warnings[:3])
        raise RuntimeError(f"No readable configured attachment or URL was found. {details}".strip())
    snapshots: list[dict[str, object]] = []
    for origin in origins:
        descriptor = dependencies.save_snapshot(
            source_table_id,
            source_page_id,
            origin,
        )
        origin["snapshot_id"] = descriptor["snapshot_id"]
        snapshots.append(descriptor)
    chunks = dependencies.chunk_origins(origins)
    if job_id:
        dependencies.update_job(
            job_id,
            phase=dependencies.phases.planning,
            progress=10,
            origins_total=len(origins),
            origins_done=len(origins),
            chunks_total=len(chunks),
            warnings=warnings,
        )
    return _PreparedSources(origins, warnings, snapshots, chunks)


def _resolve_plan(
    source_title: str,
    language: str,
    sources: _PreparedSources,
    brain_index: list[dict[str, object]],
    ai_dimensions: list[dict[str, object]],
    reading_revisions: tuple[str, str],
    resume_checkpoint: dict[str, object] | None,
    resume_job_id: str,
    job_id: str,
    dependencies: IngestionDependencies,
    *,
    offline_only: bool = False,
) -> tuple[dict[str, object], list[str]]:
    from backend.domains.llm_wiki.synthesis_grounding import supported_saved
    current_hashes = [str(origin.get("content_hash") or "") for origin in sources.origins]
    checkpoint_plan = _checkpoint_plan(resume_checkpoint)
    checkpoint_hashes = (
        [str(item) for item in iterable_values(resume_checkpoint.get("origin_hashes") or [])]
        if resume_checkpoint
        else []
    )
    if (checkpoint_plan and checkpoint_hashes == current_hashes
            and resume_checkpoint is not None
            and resume_checkpoint.get("granularity", "balanced") == getattr(dependencies, "granularity", "balanced")
            and resume_checkpoint.get("reading_revision") in reading_revisions
            and (checkpoint_plan.get("reviewed") is True or (offline_only and checkpoint_plan.get("operator_published") is True))
            and (not dependencies.semantic_reading or (checkpoint_plan.get("quality_review_version") == REVIEW_QUALITY_VERSION
                 and supported_saved(str(checkpoint_plan.get("summary") or ""), _plan_notes(checkpoint_plan))))):
        model = str(resume_checkpoint.get("model") or "") if resume_checkpoint else ""
        if job_id:
            dependencies.update_job(
                job_id,
                phase=dependencies.phases.writing,
                progress=75,
                chunks_done=len(sources.chunks),
                model=model or None,
            )
        return checkpoint_plan, [model]
    if offline_only:
        raise RuntimeError("Saved review changed before offline publication")
    return ContextualReader(
        dependencies, sources.chunks, sources.origins, source_title, language,
        brain_index, ai_dimensions, job_id, resume_job_id,
        granularity=dependencies.granularity,
    ).run()


def _persist_reduced_plan(
    plan: dict[str, object],
    models: list[str],
    origins: list[dict[str, object]],
    job_id: str,
    dependencies: IngestionDependencies,
    reading_revision: str,
) -> None:
    if not job_id:
        return
    dependencies.save_checkpoint(
        job_id,
        "reduced-plan",
        {
            "plan": plan,
            "reading_revision": reading_revision,
            "granularity": dependencies.granularity,
            "origin_hashes": [str(origin.get("content_hash") or "") for origin in origins],
            "model": next((item for item in reversed(models) if item), ""),
        },
    )
    dependencies.update_job(
        job_id,
        phase=dependencies.phases.writing,
        progress=75,
    )


def _sync_annotations(
    notes: list[dict[str, object]],
    origins: list[dict[str, object]],
    source_page_id: str,
    warnings: list[str],
    dependencies: IngestionDependencies,
    *,
    partial: bool,
) -> dict[str, object]:
    try:
        if partial:
            report = dependencies.sync_annotations(notes, origins, source_page_id, partial=True)
        else:
            report = dependencies.sync_annotations(notes, origins, source_page_id)
        warnings.extend(cast(Iterable[str], report.get("warnings") or []))
        return report
    except Exception as exc:
        dependencies.logger.warning(
            "llm_wiki managed PDF annotations failed: %s",
            exc,
        )
        warnings.append(f"Managed PDF annotations could not be synchronized: {exc}")
        return {
            "created": 0,
            "updated": 0,
            "removed": 0,
            "matched": 0,
            "requested": 0,
        }


def _build_report(
    sources: _PreparedSources,
    result: AppliedNotes,
    plan: dict[str, object],
    notes: list[dict[str, object]],
    model: str,
    annotation_report: dict[str, object],
) -> dict[str, object]:
    return {
        "source_kind": "+".join(
            dict.fromkeys(str(origin.get("kind")) for origin in sources.origins)
        ),
        "source_count": len(sources.origins),
        "snapshots": sources.snapshots,
        "created": result["created"],
        "created_ids": result.get("created_ids", []),
        **{key: result[key] for key in ("index_changed_ids", "index_resource_ids", "index_prior_groups") if key in result},
        "updated": result["updated"],
        "pages_touched": len(result["created"]) + len(result["updated"]),
        "model": model,
        "summary": plan["summary"],
        "warnings": sources.warnings,
        "managed_keys": [note["managed_key"] for note in notes],
        "pdf_annotations": annotation_report,
    }


def _save_manifest(
    source_table_id: str,
    source_page_id: str,
    source_title: str,
    job_id: str,
    model: str,
    sources: _PreparedSources,
    report: dict[str, object],
    dependencies: IngestionDependencies,
) -> None:
    manifest = dependencies.load_manifest(source_table_id, source_page_id)
    manifest.update(
        {
            "version": 2,
            "source_table_id": source_table_id,
            "resource_id": source_page_id,
            "resource_title": source_title,
            "updated_at": dependencies.clock(),
            "origins": sources.snapshots,
            "managed_keys": report["managed_keys"],
            "last_job_id": job_id,
            "model": model,
            "warnings": sources.warnings,
            "execution": report.get("execution", {}),
            "reviewed": report.get("reviewed", False),
            "review_completed": report.get("review_completed", False),
            "quality_review_version": report.get("quality_review_version"),
            "quality_status": report["quality_status"],
            "published_with_warnings": report.get("published_with_warnings", False),
            "pending_notes": report.get("pending_notes", 0),
            "omitted_notes": report.get("omitted_notes", 0),
            "coverage": report.get("coverage", []),
        }
    )
    dependencies.save_manifest(source_table_id, source_page_id, manifest)


def _checkpoint_plan(
    resume_checkpoint: dict[str, object] | None,
) -> dict[str, object] | None:
    raw_plan = resume_checkpoint.get("plan") if resume_checkpoint else None
    return cast(dict[str, object], raw_plan) if isinstance(raw_plan, dict) else None


def _plan_notes(plan: dict[str, object]) -> list[dict[str, object]]:
    raw_notes = plan.get("notes")
    return cast(list[dict[str, object]], raw_notes) if isinstance(raw_notes, list) else []


__all__ = ["IngestionDependencies", "IngestionPhases", "process_resource"]


def _record_review(report: dict[str, object], plan: dict[str, object], result: AppliedNotes,
                   sources: _PreparedSources, editorial: list[str]) -> None:
    report["coverage"] = plan.get("coverage", [])
    report["review_completed"] = plan.get("reviewed", False)
    report["quality_review_version"] = plan.get("quality_review_version")
    report["reviewed"] = bool(report["review_completed"] and not sources.warnings)
    report["quality_status"] = "validated" if report["reviewed"] else "needs_review"
    for field in ("published_with_warnings", "pending_notes", "omitted_notes"):
        if field in plan:
            report[field] = plan[field]
    if plan.get("published_with_warnings") is True and isinstance(result.get("pending_review_titles"), list):
        report["pending_notes"] = len(result["pending_review_titles"])
    elif editorial:
        # A completed reading with editorial observations is not a partial
        # publication. Do not offer a paid verification retry to resolve them.
        report["pending_notes"] = len(editorial)
        if report["review_completed"] and set(sources.warnings) == set(editorial):
            report["quality_status"] = "editorial_review"
    # Writing succeeded even when the operator skipped an independent audit.
    if plan.get("operator_published") is True and not report["review_completed"]:
        report["published_with_warnings"] = True
