"""Incremental Zettelkasten ingestion for Gnosi's built-in LLM Wiki.

The model reads complete ordered source segments and returns a write plan.
Application code validates citations, owns stable note ids, persists job
checkpoints, and updates deterministic index pages.  The LLM never writes
files directly.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from backend.services.llm_wiki_reading_runtime import ReadingRuntime

import datetime as dt
import re
import threading
import time
import uuid
from collections.abc import Callable, Iterable, Mapping
from functools import partial, wraps
from pathlib import Path
from typing import Dict, List, Optional, ParamSpec, TypeVar

from backend.config.logger_config import get_logger
from backend.domains.llm_wiki import dimensions as llm_wiki_dimensions
from backend.domains.llm_wiki import ingestion as llm_wiki_ingestion
from backend.domains.llm_wiki import legacy_ports
from backend.domains.llm_wiki import planning as llm_wiki_planning
from backend.domains.llm_wiki import writing as llm_wiki_writing
from backend.domains.llm_wiki.brain_fields import fonts_ids
from backend.domains.llm_wiki.citation_rendering import (
    locator_label as _locator_label,
)
from backend.domains.llm_wiki.citation_rendering import (
    render_citations as _render_citations,
)
from backend.domains.vault.pages.foundation_values import PageMetadata
from backend.domains.vault.registry.records import RecordReader
from backend.domains.vault.registry.state import RegistryData
from backend.services import (
    llm_wiki_config as llm_wiki_config,
)
from backend.services import (
    llm_wiki_extractors as llm_wiki_extractors,
)
from backend.services import (
    llm_wiki_indices as llm_wiki_indices,
)
from backend.services import (
    llm_wiki_pdf_annotations as llm_wiki_pdf_annotations,
)
from backend.services import (
    llm_wiki_storage as llm_wiki_storage,
)
from backend.utils.open_values import iterable_values, length_value

logger = get_logger(__name__)

_fonts_ids = fonts_ids

PHASE_IDLE = "idle"
PHASE_READING = "reading"
PHASE_PLANNING = "planning"
PHASE_WRITING = "writing"
PHASE_INDEXING = "indexing"
PHASE_DONE = "done"
PHASE_PARTIAL = "partial"
PHASE_ERROR = "error"

NOTE_TYPES = ("entitat", "concepte", "resum", "síntesi")
GENERATED_NOTE_TYPE = "lectura"
PROCESSED_COLUMN = "Processat pel Cervell"
_MANAGED_NOTE_START = "<!-- gnosi:llm-wiki:start note:{key} -->"
_MANAGED_NOTE_END = "<!-- gnosi:llm-wiki:end note:{key} -->"


def get_job_status(identifier: str, source_table_id: str = "") -> Dict[str, object]:
    return llm_wiki_storage.get_job_status(identifier, source_table_id)


def is_running(page_id: str, source_table_id: str = "") -> bool:
    """Compatibility helper for the former one-argument route guard."""
    if source_table_id:
        return bool(llm_wiki_storage.is_running(source_table_id, page_id))
    return any(
        bool(llm_wiki_storage.is_running(table_id, page_id))
        for table_id in llm_wiki_config.get_source_table_ids()
    )


# ---------------------------------------------------------------------------
# Source compatibility helpers
# ---------------------------------------------------------------------------


def read_source(
    metadata: dict[str, object],
    body: str,
    vault_root: str | Path,
) -> tuple[str, str]:
    """Compatibility wrapper returning all detected source text, untruncated."""
    properties: list[dict[str, str]] = []
    for name, value in (metadata or {}).items():
        if name in {"title", "id", "table_id"}:
            continue
        lowered = str(name).casefold()
        if "url" in lowered:
            ptype = "url"
        elif any(token in lowered for token in ("file", "fitxer", "arxiu", "adjunt")):
            ptype = "files"
        else:
            ptype = "text"
        properties.append({"id": name, "name": name, "type": ptype})
    table: dict[str, object] = {
        "id": str(metadata.get("table_id") or "legacy"),
        "properties": properties,
    }
    config = llm_wiki_config.auto_detect_source(table)
    config["include_body"] = True
    origins, _warnings = llm_wiki_extractors.extract_resource_sources(
        metadata,
        body,
        Path(vault_root),
        table,
        config,
    )
    text = "\n\n".join(
        str(segment.get("text") or "")
        for origin in origins
        for segment in iterable_values(origin.get("segments") or [])
        if isinstance(segment, dict)
    )
    kinds = "+".join(dict.fromkeys(str(origin.get("kind") or "") for origin in origins))
    return text, kinds or "empty"


def _first_value(metadata: dict[str, object], keys: tuple[str, ...]) -> object:
    for key in keys:
        value = (metadata or {}).get(key)
        if value not in (None, "", [], {}):
            return value
    return None


def _load_brain_index(brain_table_id: str, source_page_id: str = "") -> List[Dict[str, object]]:
    """Compact, bounded context packet for cross-links and connection proposals."""
    out = []
    try:
        from backend.domains.llm_wiki.brain_fields import role_value

        table = legacy_ports.table_by_id(brain_table_id) or {}
        config = llm_wiki_config.load_config()
        pages = list(legacy_ports.table_pages(brain_table_id))
        for page, meta in zip(pages, llm_wiki_storage.page_metadata_batch(pages), strict=True):
            if meta.get("is_template") or meta.get("llm_wiki_stale"):
                continue
            if source_page_id and str(meta.get("llm_wiki_resource_id") or "") == source_page_id:
                # Generated output is not independent evidence for its own
                # revision, and must not evict prior context from the 300 rows.
                continue
            out.append(
                {
                    "id": str(getattr(page, "id", "") or meta.get("id") or ""),
                    "title": str(getattr(page, "title", "") or meta.get("title") or ""),
                    "type": str(
                        role_value(meta, table, config, "idea_type") or meta.get("note_type") or ""
                    ),
                    "same_source": bool(source_page_id)
                    and (
                        str(meta.get("llm_wiki_resource_id") or "") == source_page_id
                        or source_page_id in _fonts_ids(meta, table)
                    ),
                }
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning("llm_wiki could not load the Brain index: %s", exc)
    return sorted(out, key=lambda row: (str(row["id"]), str(row["title"])))[:300]


# ---------------------------------------------------------------------------
# Planning and grounding
# ---------------------------------------------------------------------------


def _build_chunk_prompt(
    chunk: dict[str, object],
    source_title: str,
    brain_index: List[Dict[str, object]],
    language: str,
    ai_dimensions: list[dict[str, object]],
) -> str:
    return llm_wiki_planning.build_chunk_prompt(
        chunk,
        source_title,
        brain_index,
        language,
        ai_dimensions,
        locator_label=_locator_label,
    )


def _parse_plan(text: str) -> Dict[str, object]:
    return llm_wiki_planning.parse_plan(text, logger=logger)


def _validate_and_reduce_plans(
    plans: list[tuple[dict[str, object], dict[str, object]]],
    origins: list[dict[str, object]],
    ai_dimensions: list[dict[str, object]],
) -> tuple[list[dict[str, object]], list[str]]:
    """Validate evidence, classify dimensions, and assign stable managed keys."""
    return llm_wiki_planning.validate_and_reduce_plans(
        plans,
        origins,
        ai_dimensions,
        normalized_text=_normalized_text,
        validate_dimensions=_validate_ai_dimensions,
    )


def _validate_ai_dimensions(
    raw: object,
    allowed_by_field: dict[str, dict[str, object]],
) -> dict[str, object]:
    return llm_wiki_planning.validate_ai_dimensions(raw, allowed_by_field)


# ---------------------------------------------------------------------------
# Deterministic writes
# ---------------------------------------------------------------------------


def _today() -> str:
    return dt.date.today().isoformat()


def _base_note_metadata(
    note: dict[str, object],
    source_title: str,
    source_id: str,
    position: Optional[int] = None,
) -> PageMetadata:
    """Build metadata shared by every generated reading note."""
    tags = note.get("tags")
    tags = [str(tag).strip() for tag in tags if str(tag).strip()] if isinstance(tags, list) else []
    metadata: PageMetadata = {
        "title": str(note.get("title") or "").strip(),
        "note_type": GENERATED_NOTE_TYPE,
        "Tags": tags,
    }
    if position is not None:
        metadata["Posició"] = position
    return metadata


def _apply_plan(
    plan: dict[str, object],
    source_page_id: str,
    source_title: str,
    brain_table_id: str,
    *,
    source_table_id: str = "",
    source_config: Optional[dict[str, object]] = None,
    config: Optional[dict[str, object]] = None,
    source_dimensions: Optional[dict[str, object]] = None,
    on_progress: Callable[[int], None] | None = None,
    check_write: Callable[[], None] | None = None,
) -> llm_wiki_writing.AppliedNotes:
    """Apply validated reading notes idempotently using stable managed keys."""
    from backend.api.vault_routes import (
        _get_pages_for_table,
        _get_unique_filepath,
        _resolve_table_folder_from_metadata,
        _table_by_id,
        parse_frontmatter,
        register_page_in_index,
        save_page_md,
    )

    active_config = config if config is not None else llm_wiki_config.load_config()
    if active_config.get("brain_table_id") == brain_table_id:
        from backend.domains.vault.knowledge.schema_service import ensure_brain_page_schema

        if check_write is not None:
            check_write()
        ensure_brain_page_schema(brain_table_id, str(active_config.get("ui_locale") or "en"))

    dependencies = llm_wiki_writing.WritingDependencies(
        get_pages_for_table=_get_pages_for_table,
        get_unique_filepath=_get_unique_filepath,
        resolve_table_folder=_resolve_table_folder_from_metadata,
        table_by_id=_table_by_id,
        parse_frontmatter=parse_frontmatter,
        register_page_in_index=register_page_in_index,
        save_page_md=save_page_md,
        load_config=llm_wiki_config.load_config,
        note_type_value=lambda kind, config, prop=None: llm_wiki_config.note_type_value(
            kind, config, prop
        ),
        page_metadata=llm_wiki_storage.page_metadata,
        merge_page_metadata=llm_wiki_storage.merge_page_metadata,
        prepare_managed_markdown=llm_wiki_storage.prepare_managed_markdown,
        managed_markdown_write=llm_wiki_storage.managed_markdown_write,
        base_note_metadata=_base_note_metadata,
        fonts_ids=_fonts_ids,
        page_path=_page_path,
        apply_dimensions=_apply_dimensions_to_metadata,
        effective_dimensions=_effective_dimensions,
        render_citations=_render_citations,
        replace_note_block=_replace_note_block,
        today=_today,
        uuid_factory=lambda: str(uuid.uuid4()),
        generated_note_type=GENERATED_NOTE_TYPE,
    )
    from backend.domains.vault.links.runtime import batch_page_index_updates

    with batch_page_index_updates(), llm_wiki_storage.batch_page_state_cache():
        return llm_wiki_writing.apply_plan(
            plan,
            source_page_id,
            source_title,
            brain_table_id,
            source_table_id=source_table_id,
            source_config=source_config,
            config=config,
            source_dimensions=source_dimensions,
            dependencies=dependencies,
            on_progress=on_progress,
            check_write=check_write,
        )


def _replace_note_block(body: str, managed_key: str, content: str) -> str:
    start = _MANAGED_NOTE_START.format(key=managed_key)
    end = _MANAGED_NOTE_END.format(key=managed_key)
    block = f"{start}\n{content.strip()}\n{end}"
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end), re.DOTALL)
    if pattern.search(body or ""):
        return pattern.sub(lambda _match: block, body).rstrip() + "\n"
    prefix = str(body or "").rstrip()
    return ((prefix + "\n\n") if prefix else "") + block + "\n"


def _apply_dimensions_to_metadata(
    metadata: PageMetadata,
    dimensions: dict[str, object],
    props_by_id: dict[str, RegistryData],
) -> None:
    for field_id, value in dimensions.items():
        prop = props_by_id.get(str(field_id))
        if not prop:
            continue
        metadata[str(prop.get("name") or field_id)] = value


def _effective_dimensions(
    generated: object,
    source_mapped: object,
) -> dict[str, object]:
    """Merge dimensions while keeping explicit source mappings authoritative."""
    generated_values = generated if isinstance(generated, dict) else {}
    source_values = source_mapped if isinstance(source_mapped, dict) else {}
    return {**generated_values, **source_values}


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------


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
    source_table: Optional[dict[str, object]] = None,
    source_config: Optional[dict[str, object]] = None,
    job_id: str = "",
    resume_checkpoint: Optional[dict[str, object]] = None,
    resume_job_id: str = "",
    batch_size: int = 4,
    granularity: str = "balanced",
    expected_reading_identity: str = "",
    reuse_results: bool = True, draft_source: object = None,
    review_runtime: ReadingRuntime | None = None,
    check_write: Callable[[], None] | None = None,
    synthesis_only: bool = False,
    offline_only: bool = False,
) -> Dict[str, object]:
    """Run a complete blocking ingest. Call from :func:`start_ingest`."""
    from backend.domains.llm_wiki.chunking import reading_chunk_budget, reading_chunks
    from backend.services.llm_wiki_reading_runtime import prepare_reading_runtime, token_bound

    runtime = prepare_reading_runtime(vault_root)
    runtime.reuse_results = reuse_results
    if review_runtime is None and getattr(runtime, "reading_engine", "legacy") == "semantic":
        from backend.services.llm_wiki_reading_runtime import prepare_review_runtime
        review_runtime = prepare_review_runtime(vault_root, runtime.snapshot)
    if review_runtime:
        review_runtime.reuse_results = reuse_results
    if synthesis_only:
        if not review_runtime:
            raise RuntimeError("reading_estimate_changed")
        runtime.synthesis_only = review_runtime.synthesis_only = True
    execution = dict(runtime.metadata)
    if review_runtime:
        execution["reviewer"] = review_runtime.metadata
    if job_id:
        llm_wiki_storage.update_job(job_id, execution=execution)

    dependencies = llm_wiki_ingestion.IngestionDependencies(
        load_config=llm_wiki_config.load_config,
        source_config=llm_wiki_config.get_source_config,
        table_by_id=legacy_ports.table_by_id,
        update_job=llm_wiki_storage.update_job,
        extract_sources=llm_wiki_extractors.extract_resource_sources,
        save_snapshot=llm_wiki_storage.save_snapshot,
        chunk_origins=partial(
            reading_chunks,
            budget=reading_chunk_budget(min(runtime.input_budget, review_runtime.input_budget) if review_runtime else runtime.input_budget),
            count=getattr(runtime, "count_tokens", token_bound),
        ),
        load_brain_index=_load_brain_index,
        dimension_context=_dimension_context,
        build_prompt=_build_chunk_prompt,
        generate_text=runtime.generate,
        generate_structured=getattr(runtime, "generate_structured", None),
        generate_prose=getattr(runtime, "generate_prose", None),
        batch_size=batch_size,
        granularity=granularity,
        expected_reading_identity=expected_reading_identity,
        execution_revision=runtime.identity, draft_source=draft_source,
        semantic_reading=bool(
            getattr(runtime, "snapshot", None) and runtime.snapshot.behavior_resources
        ),
        execution_metadata=execution,
        reviewer=review_runtime,
        legacy_reader_revision=getattr(runtime, "compatible_legacy_revision", None),
        input_budget=runtime.input_budget,
        count_tokens=getattr(runtime, "count_tokens", token_bound),
        parse_plan=_parse_plan,
        save_checkpoint=llm_wiki_storage.save_checkpoint,
        load_checkpoint=llm_wiki_storage.load_checkpoint,
        resume_candidates=llm_wiki_storage.resume_checkpoint_jobs,
        resume_job_status=llm_wiki_storage.get_job_status,
        reduce_plans=_validate_and_reduce_plans,
        apply_plan=_apply_plan,
        check_write=check_write,
        sync_annotations=llm_wiki_pdf_annotations.sync_generated_pdf_annotations,
        citation_issues=llm_wiki_pdf_annotations.reading_citation_issues,
        pdf_quote_excerpts=llm_wiki_pdf_annotations.reading_pdf_quote_excerpts,
        load_manifest=llm_wiki_storage.load_manifest,
        save_manifest=llm_wiki_storage.save_manifest,
        clock=time.time,
        logger=logger,
        phases=llm_wiki_ingestion.IngestionPhases(
            reading=PHASE_READING,
            planning=PHASE_PLANNING,
            writing=PHASE_WRITING,
        ),
    )
    return llm_wiki_ingestion.process_resource(
        source_page_id,
        source_title,
        metadata,
        body,
        brain_table_id,
        vault_root,
        language,
        source_table_id=source_table_id,
        source_table=source_table,
        source_config=source_config,
        job_id=job_id,
        resume_checkpoint=resume_checkpoint,
        resume_job_id=resume_job_id,
        offline_only=offline_only,
        dependencies=dependencies,
    )


_START_LOCK = threading.RLock()
_StartArgs = ParamSpec("_StartArgs")
_StartResult = TypeVar("_StartResult")


def _serialized_start(function: Callable[_StartArgs, _StartResult]) -> Callable[_StartArgs, _StartResult]:
    @wraps(function)
    def invoke(*args: _StartArgs.args, **kwargs: _StartArgs.kwargs) -> _StartResult:
        # Keep the running check, budget ownership and worker launch atomic.
        with _START_LOCK:
            return function(*args, **kwargs)
    return invoke


MAX_PENDING_PASSAGE_RETRIES = 10


def _process_resource_with_pending_retries(
    run_pass: Callable[[dict[str, object] | None, str], dict[str, object]],
    *,
    job_id: str,
    source_page_id: str,
    resume_checkpoint: dict[str, object] | None,
    resume_job_id: str,
    max_retries: int = MAX_PENDING_PASSAGE_RETRIES,
) -> dict[str, object]:
    """Retry pending-passage stops within one job while count strictly drops."""
    from backend.domains.llm_wiki.reading_batch_recovery import PendingPassagesRemaining

    current_checkpoint = resume_checkpoint
    current_resume_job_id = resume_job_id
    previous_pending: int | None = None
    retries = 0
    while True:
        try:
            return run_pass(current_checkpoint, current_resume_job_id)
        except PendingPassagesRemaining as pending_exc:
            remaining = pending_exc.count
            made_progress = previous_pending is None or remaining < previous_pending
            if retries >= max_retries or not made_progress:
                raise
            retries += 1
            previous_pending = remaining
            current_resume_job_id = job_id
            loaded = llm_wiki_storage.load_checkpoint(job_id, "reduced-plan")
            if isinstance(loaded, dict):
                current_checkpoint = {str(key): value for key, value in loaded.items()}
            logger.info(
                "llm_wiki auto-retrying %d pending passage(s) for %s (pass %d/%d)",
                remaining,
                source_page_id,
                retries,
                max_retries,
            )


@_serialized_start
def start_ingest(
    source_page_id: str,
    source_title: str,
    metadata: dict[str, object],
    body: str,
    brain_table_id: str,
    vault_root: str | Path,
    language: str = "English",
    *,
    source_table_id: str = "",
    source_table: Optional[dict[str, object]] = None,
    source_config: Optional[dict[str, object]] = None,
    force: bool = False,
    max_cost_usd: float = 5.0,
    batch_size: int = 4,
    granularity: str = "balanced",
    expected_reading_identity: str = "",
    queue_token: str = "", reading_plan: dict[str, object] | None = None,
) -> dict[str, object]:
    """Start a durable background job and return its initial state."""
    from backend.services import context_vars as cv

    source_table_id = source_table_id or str(metadata.get("table_id") or "")
    existing = (
        llm_wiki_storage.get_job_status(source_page_id, source_table_id)
        if llm_wiki_storage.is_running(source_table_id, source_page_id)
        else None
    )
    if existing:
        if queue_token:
            raise RuntimeError("Resource already running")
        return existing
    previous = llm_wiki_storage.get_job_status(source_page_id, source_table_id)
    resume_checkpoint: dict[str, object] | None = None
    resume_job_id = ""
    if (
        not force
        and (previous.get("phase") in {PHASE_PARTIAL, PHASE_ERROR} or previous.get("published_with_warnings") is True)
        and previous.get("job_id")
    ):
        resume_job_id = str(previous["job_id"])
        loaded_checkpoint = llm_wiki_storage.load_checkpoint(
            resume_job_id,
            "reduced-plan",
        )
        if isinstance(loaded_checkpoint, dict):
            resume_checkpoint = {str(key): value for key, value in loaded_checkpoint.items()}
    from backend.domains.llm_wiki.reading_skill import SKILL_ID
    from backend.services import agent_execution_store, reading_budget, reading_queue
    from backend.services.agent_cancellation import AgentTurnCancelled
    from backend.services.agent_execution import create_job_run, operation_session, prepare_snapshot

    snapshot = prepare_snapshot(SKILL_ID)
    if Path(snapshot.scope.vault_path).resolve() != Path(vault_root).resolve():
        raise PermissionError("agent_execution_vault_mismatch")
    from backend.services.llm_wiki_reading_runtime import prepare_review_runtime
    review_runtime = prepare_review_runtime(vault_root, snapshot) if snapshot.behavior_resources else None
    account = reading_budget.book_account(vault_root, source_table_id, source_page_id)
    if resume_job_id and previous.get("error") == reading_budget.FORECAST_PAUSE:
        balance = reading_budget.status(str(previous["budget_id"]))
        required = float(str(previous["paused_forecast_usd"]))
        if min(balance["limit_usd"], max_cost_usd) + 1e-12 < required:
            raise reading_budget.ReadingBudgetError(reading_budget.FORECAST_PAUSE)
    budget_id = reading_budget.configure(max_cost_usd, str(previous.get("budget_id") or "") if resume_job_id else "", book=account)
    job = llm_wiki_storage.create_job(source_table_id, source_page_id, queue_token=queue_token)
    job_id = str(job["job_id"])
    # Preserve legacy lineage on a resume; a fresh run creates its own boundary.
    llm_wiki_storage.update_job(
        job_id, budget_id=budget_id, reading_plan=reading_plan or {}, batch_size=batch_size, granularity=granularity, resume_lineage=previous.get("resume_lineage") if resume_job_id else job_id,
    )
    guard = reading_budget.ForecastGuard(job_id)
    snapshot = create_job_run(snapshot, job_id, "knowledge.process-source")
    if review_runtime:
        review_runtime.snapshot = review_runtime.snapshot.model_copy(update={"parent_run_id": job_id})
    active_vault = cv.get_active_vault_path()

    def check_write() -> None:
        if agent_execution_store.cancelled(snapshot.scope, job_id):
            raise AgentTurnCancelled("agent_run_cancelled")

    def _worker() -> None:
        token = None
        try:
            if active_vault is not None:
                token = cv.active_vault_path.set(active_vault)
            report = _process_resource_with_pending_retries(
                lambda checkpoint, resume_id: process_resource(
                    source_page_id,
                    source_title,
                    metadata,
                    body,
                    brain_table_id,
                    vault_root,
                    language,
                    source_table_id=source_table_id,
                    source_table=source_table,
                    source_config=source_config,
                    job_id=job_id,
                    resume_checkpoint=checkpoint,
                    resume_job_id=resume_id,
                    batch_size=batch_size,
                    granularity=granularity,
                    expected_reading_identity=expected_reading_identity,
                    reuse_results=not force, draft_source=(reading_plan or {}).get("draft_source"),
                    review_runtime=review_runtime,
                    synthesis_only=(reading_plan or {}).get("synthesis_only") is True,
                    check_write=check_write,
                ),
                job_id=job_id,
                source_page_id=source_page_id,
                resume_checkpoint=resume_checkpoint,
                resume_job_id=resume_job_id,
            )
            if guard.paused_total is not None:
                raise reading_budget.ReadingBudgetError(reading_budget.FORECAST_PAUSE)
            check_write()
            llm_wiki_storage.update_job(job_id, phase=PHASE_INDEXING, progress=90)
            from backend.services import llm_wiki_index_jobs

            index_report = llm_wiki_index_jobs.index_publication(
                brain_table_id, llm_wiki_config.load_config(), source_table_id, source_page_id, source_title, report,
            )
            report["index_report"] = index_report
            check_write()
            _on_ingest_success(source_page_id, source_table_id, report)
            llm_wiki_storage.finish_job(
                job_id, phase=PHASE_DONE,
                pending_notes=report.get("pending_notes", 0),
                pages_touched=report["pages_touched"],
                created=report["created"],
                updated=report["updated"],
                model=report["model"],
                warnings=report["warnings"],
                reviewed=report.get("reviewed", False),
                review_completed=report.get("review_completed", False),
                quality_review_version=report.get("quality_review_version"),
                quality_status=report.get("quality_status", "needs_review"),
                coverage=report.get("coverage", []),
                index_report=index_report,
            )
        except Exception as exc:  # noqa: BLE001
            from backend.domains.llm_wiki.recovery import processing_error_message

            from backend.domains.llm_wiki.review_prefix import InterruptedReview
            if guard.paused_total is not None:
                llm_wiki_storage.finish_job(
                    job_id, phase=PHASE_PARTIAL, error=reading_budget.FORECAST_PAUSE,
                    paused_forecast_usd=guard.paused_total, budget=reading_budget.status(budget_id),
                    progress=llm_wiki_storage.get_job_status(job_id).get("progress", 0),
                )
                return
            error_message = processing_error_message(exc)
            logger.exception("llm_wiki ingest failed for %s: %s", source_page_id, error_message)
            checkpoint = llm_wiki_storage.load_checkpoint(job_id, "reduced-plan")
            status = llm_wiki_storage.get_job_status(job_id)
            phase = PHASE_PARTIAL if isinstance(exc, reading_budget.ReadingBudgetError) or checkpoint or status.get("chunks_done") or status.get("pending_passages") else PHASE_ERROR
            llm_wiki_storage.finish_job(
                job_id, phase=phase, error=error_message,
                reading_stop_reason="review_output_limit" if isinstance(exc, InterruptedReview) and exc.confirmed_limit else None,
                progress=status.get("progress", 0),
            )
        finally:
            llm_wiki_storage.update_job(job_id, budget=reading_budget.status(budget_id))
            if token is not None:
                cv.active_vault_path.reset(token)

    def _run(owner: str) -> None:
        with operation_session(snapshot), reading_budget.session(budget_id, queue_owner=owner, forecast=guard):
            agent_execution_store.update(snapshot.scope, job_id, status="running")
            _worker()
            status = llm_wiki_storage.get_job_status(job_id)
            run_status = "completed" if status.get("phase") == PHASE_DONE else "failed"
            if run_status == "failed" and agent_execution_store.cancelled(snapshot.scope, job_id):
                run_status = "cancelled"
            agent_execution_store.update(
                snapshot.scope,
                job_id,
                status=run_status,
                error=str(status.get("error") or ""),
            )
            notify_resource_processing_outcome(
                job_id,
                source_title,
                status,
                cancelled=run_status == "cancelled",
                workspace_id=snapshot.scope.workspace_id,
            )

    from contextvars import copy_context

    worker_context = copy_context()
    threading.Thread(
        target=lambda: worker_context.run(reading_queue.run_worker, queue_token, _run),
        name=f"llm-wiki-{source_page_id[:8]}",
        daemon=True,
    ).start()
    return job


def _on_ingest_success(
    source_page_id: str,
    source_table_id: str,
    report: Dict[str, object],
) -> None:
    try:
        legacy_ports.mark_resource_processed(source_page_id, _today())
    except Exception as exc:  # noqa: BLE001
        logger.warning("llm_wiki could not update the optional processed field: %s", exc)
    try:
        from backend.services import plugin_events

        plugin_events.emit(
            "llm-wiki:ingested",
            {
                "page_id": source_page_id,
                "source_table_id": source_table_id,
                "pages_touched": report.get("pages_touched", 0),
                "created": length_value(report.get("created", [])),
                "updated": length_value(report.get("updated", [])),
            },
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("llm_wiki could not emit the ingest event: %s", exc)


# ---------------------------------------------------------------------------
# Dimension mapping
# ---------------------------------------------------------------------------


def _dimension_context(
    config: dict[str, object],
    source_table: dict[str, object],
    source_config: dict[str, object],
    metadata: RecordReader,
) -> tuple[dict[str, object], list[dict[str, object]]]:
    from backend.api.vault_routes import _get_pages_for_table, _table_by_id

    dependencies = llm_wiki_dimensions.DimensionDependencies(
        table_by_id=_table_by_id,
        pages_for_table=_get_pages_for_table,
        canonical_value=_canonical_dimension_value,
        dimension_options=_dimension_options,
        metadata_value=_metadata_property_value,
    )
    return llm_wiki_dimensions.build_dimension_context(
        config,
        source_table,
        source_config,
        metadata,
        dependencies=dependencies,
    )


def _canonical_dimension_value(
    prop: dict[str, object],
    raw: object,
    options: list[dict[str, object]],
) -> object:
    """Map source/fixed values only to options that already exist."""
    return llm_wiki_dimensions.canonical_dimension_value(prop, raw, options)


def _dimension_options(
    prop: dict[str, object],
    pages_for_table: Callable[[str], Iterable[object]],
) -> list[dict[str, object]]:
    return llm_wiki_dimensions.dimension_options(prop, pages_for_table)


def _metadata_property_value(
    metadata: RecordReader,
    prop: dict[str, object],
) -> object:
    return llm_wiki_dimensions.metadata_property_value(metadata, prop)


def _normalized_text(value: object) -> str:
    return " ".join(str(value or "").casefold().split())


def _page_path(page: object) -> Optional[Path]:
    value = page.get("path") if isinstance(page, dict) else getattr(page, "path", None)
    return Path(value) if value else None


_BUDGET_ATTENTION_ERRORS = frozenset({
    "reading_budget_forecast_exceeded",
    "reading_budget_exhausted",
    "reading_budget_pending_cost",
})


def notify_resource_processing_outcome(
    job_id: str,
    title: str,
    status: Mapping[str, object],
    *,
    cancelled: bool = False,
    language: str | None = None,
    workspace_id: str | None = None,
) -> None:
    """Emit a localized OS + in-app notification when processing finishes or needs attention."""
    if cancelled:
        return
    phase = str(status.get("phase") or "")
    error = str(status.get("error") or "")
    warnings = status.get("warnings")
    has_warnings = bool(
        status.get("published_with_warnings") is True
        or (isinstance(warnings, list) and len(warnings) > 0)
    )
    if phase == PHASE_DONE:
        if has_warnings:
            level, title_key, body_key = "WARNING", "llm_wiki.warnings.title", "llm_wiki.warnings.body"
        else:
            level, title_key, body_key = "INFO", "llm_wiki.done.title", "llm_wiki.done.body"
    elif phase in {PHASE_PARTIAL, PHASE_ERROR}:
        if error in _BUDGET_ATTENTION_ERRORS:
            level, title_key, body_key = "WARNING", "llm_wiki.budget_paused.title", "llm_wiki.budget_paused.body"
        else:
            level = "WARNING" if phase == PHASE_PARTIAL else "ERROR"
            title_key, body_key = "llm_wiki.attention.title", "llm_wiki.attention.body"
    else:
        return

    try:
        from backend.platform import notifications
        from backend.platform.notification_i18n import notification_text

        display_title = str(title or "").strip() or notification_text(
            "llm_wiki.default_resource", language=language
        )
        notifications.notify(
            notification_text(title_key, language=language, title=display_title),
            notification_text(body_key, language=language, title=display_title),
            level=level,
            workspace_id=workspace_id or "default",
            category="agent",
            deliver_os=True,
            action_target={"view": "vault"},
            dedup_key=f"llm-wiki:{job_id}:{phase}:{error or 'ok'}",
        )
    except Exception:  # noqa: BLE001 - notification delivery never breaks ingestion
        logger.debug("Skipping resource processing notification for %s", job_id, exc_info=True)
