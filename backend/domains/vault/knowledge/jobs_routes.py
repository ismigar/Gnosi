"""Typed Vault domain extracted from the historical route facade."""

import importlib as _legacy_importlib
from typing import TYPE_CHECKING, Literal, Never

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from backend.domains.vault.knowledge.reading_cost_contracts import (
    LlmWikiBudgetExtendRequest, LlmWikiBudgetResponse, ReadingCostProgress,
)
from backend.domains.llm_wiki.lint_contracts import LintReport
from backend.domains.vault.knowledge.jobs_contracts import (
    BrainSuggestionResponse as BrainSuggestionResponse,
    BrainSuggestionListResponse as BrainSuggestionListResponse,
    BrainSuggestionRejectedResponse as BrainSuggestionRejectedResponse,
    LlmWikiProcessRequest as LlmWikiProcessRequest,
    LlmWikiPublishSavedRequest as LlmWikiPublishSavedRequest,
    LlmWikiEstimateResponse as LlmWikiEstimateResponse,
    LlmWikiLintReportResponse as LlmWikiLintReportResponse,
    LlmWikiMaintenanceRequest as LlmWikiMaintenanceRequest,
    LlmWikiMaintenanceResponse as LlmWikiMaintenanceResponse,
    LlmWikiEvidenceSegmentResponse as LlmWikiEvidenceSegmentResponse,
    LlmWikiEvidenceResponse as LlmWikiEvidenceResponse,
    LlmWikiNoteFindingResponse as LlmWikiNoteFindingResponse,
    LlmWikiStaleFindingResponse as LlmWikiStaleFindingResponse,
    LlmWikiMissingCrossReferenceResponse as LlmWikiMissingCrossReferenceResponse,
    LlmWikiReprocessCandidateResponse as LlmWikiReprocessCandidateResponse,
    LlmWikiDuplicateManagedKeyResponse as LlmWikiDuplicateManagedKeyResponse,
    LlmWikiBrokenCitationResponse as LlmWikiBrokenCitationResponse,
    LlmWikiResourceIndexDriftResponse as LlmWikiResourceIndexDriftResponse,
    LlmWikiLintCountsResponse as LlmWikiLintCountsResponse,
    LlmWikiLintResponse as LlmWikiLintResponse,
    BrainSuggestionReadOnlyErrorResponse as BrainSuggestionReadOnlyErrorResponse,
    BrainSuggestionAcceptRequest as BrainSuggestionAcceptRequest,
    BrainSuggestionVariantResponse as BrainSuggestionVariantResponse,
    BrainSuggestionVariantsResponse as BrainSuggestionVariantsResponse,
    BrainDictationResponse as BrainDictationResponse,
    BrainGlossaryResponse as BrainGlossaryResponse,
    BrainGlossaryRequest as BrainGlossaryRequest,
)
from backend.domains.vault.knowledge.queue_routes import register_queue_routes
from backend.domains.vault.knowledge.native_calls import capture_append
from backend.domains.vault.pages.foundation_values import PageMetadata
from backend.domains.vault.registry.records import is_record
from backend.services.field_resolver import get_meta_value, set_meta_value
from backend.services.plugin_fields import bind, bindings, role_property
from backend.utils.open_values import get_value, iterable_values
from backend.utils.metadata_io import read_vault_text
from backend.services.workspace_service import WorkspaceContext

if TYPE_CHECKING:
    from backend.api import vault_routes as _legacy
else:
    _legacy = _legacy_importlib.import_module("backend.api.vault_routes")
router: APIRouter = _legacy.router
register_queue_routes(router, _legacy.require_role("editor"))
LLM_WIKI_PROCESSED_COL = "Processat pel Cervell"


class LlmWikiJobResponse(BaseModel):
    """Durable Brain-ingest state returned while a resource is processed."""

    model_config = ConfigDict(extra="allow")

    job_id: str | None = None
    source_table_id: str | None = None
    resource_id: str | None = None
    running: bool | None = None
    phase: str | None = None
    progress: int | None = None
    origins_total: int | None = None
    origins_done: int | None = None
    chunks_total: int | None = None
    chunks_done: int | None = None
    pending_passages: int | None = None
    reading_stop_reason: str | None = None
    review_total: int | None = None
    review_done: int | None = None
    reading_cost: ReadingCostProgress | None = None
    published_with_warnings: bool | None = None
    pending_notes: int | None = None
    omitted_notes: int | None = None
    pages_touched: int | None = None
    created: list[str] | None = None
    updated: list[str] | None = None
    model: str | None = None
    warnings: list[str] | None = None
    error: str | None = None
    started_at: float | None = None
    updated_at: float | None = None
    finished_at: float | None = None
    budget: LlmWikiBudgetResponse | None = None
    index_report: dict[str, object] | None = None


class LlmWikiProcessStartResponse(BaseModel):
    """Acknowledgement and initial state for a newly started Brain ingest."""

    status: str
    item_id: str
    resource_id: str
    source_table_id: str
    job_id: str | None
    job: LlmWikiJobResponse


def ensure_llm_wiki_column(reference_table_id: str, locale: str | None = None) -> bool:
    """Add the `Processat pel Cervell` system date column when missing.

    Return True when the column was added.
    """
    if not reference_table_id:
        return False
    with _legacy.registry_mutation():
        reg = _legacy.load_registry()
        table = next(
            (
                t
                for t in iterable_values(reg.get("tables", []) or [])
                if get_value(t, "id") == reference_table_id
            ),
            None,
        )
        if not table:
            return False
        from operator import methodcaller

        props: object = methodcaller("setdefault", "properties", [])(table)
        append_property = capture_append(props)
        from backend.services.plugin_field_migration import active_ui_locale

        names = {
            "ca": "Processat pel Cervell",
            "en": "Processed by Brain",
            "es": "Procesado por el Cerebro",
            "fr": "Traité par le Cerveau",
        }
        name = names[active_ui_locale(locale)]
        existing = next(
            (
                prop
                for prop in iterable_values(props)
                if is_record(prop) and bindings(prop).get("llm-wiki") == "resource_processed"
            ),
            None,
        )
        existing = existing or next(
            (
                prop
                for prop in iterable_values(props)
                if is_record(prop) and prop.get("name") in names.values()
            ),
            None,
        )
        if existing is not None:
            changed = bind(existing, "llm-wiki", "resource_processed")
            if changed:
                _legacy.save_registry(reg)
            return False
        prop: PageMetadata = {
            "id": str(_legacy.uuid.uuid4()),
            "name": name,
            "type": "date",
            "system": True,
            "aliases": [value for value in names.values() if value != name],
        }
        bind(prop, "llm-wiki", "resource_processed")
        append_property(prop)
        _legacy.save_registry(reg)
        _legacy.log.info(
            "🧠 Column «%s» added to the Resources table %s",
            LLM_WIKI_PROCESSED_COL,
            reference_table_id,
        )
        return True


def _resource_processed_value(metadata: PageMetadata) -> str:
    """The `Processat pel Cervell` value in a row's metadata, or ''."""
    table = _legacy._table_by_id(str(metadata.get("table_id") or "")) or {}
    prop = role_property(table, "llm-wiki", "resource_processed")
    if prop:
        return str(get_meta_value(metadata, table, str(prop["id"])) or "")
    for k in (LLM_WIKI_PROCESSED_COL, LLM_WIKI_PROCESSED_COL.lower()):
        v = (metadata or {}).get(k)
        if v not in (None, "", [], {}):
            return str(v)
    return ""


def _llm_wiki_title_value(value: object) -> str:
    """Return one displayable title without serializing structured metadata."""
    if isinstance(value, list):
        value = next((item for item in value if item not in (None, "")), "")
    if isinstance(value, dict):
        value = next(
            (
                value.get(key)
                for key in ("title", "name", "label", "value")
                if value.get(key) not in (None, "")
            ),
            "",
        )
    return str(value or "").strip()


def _llm_wiki_source_title(
    metadata: PageMetadata,
    path: _legacy.Path,
    source_table: PageMetadata,
    source_config: PageMetadata,
) -> str:
    """Resolve a source title from its configured title property before UID fallbacks."""
    title_property_id = str(source_config.get("title_property_id") or "")
    title_property = next(
        (
            prop
            for prop in iterable_values(source_table.get("properties") or [])
            if str(get_value(prop, "id") or "") == title_property_id
        ),
        None,
    )
    title_property_name = str(get_value(title_property or {}, "name") or "")
    candidates = [
        get_meta_value(metadata, source_table, title_property_id) if title_property_id else None,
        metadata.get("title"),
        metadata.get("Title"),
        path.stem,
    ]
    return next(
        (title for value in candidates if (title := _llm_wiki_title_value(value))), path.stem
    )


def mark_resource_processed(
    page_id: str, date_str: str, *, source_table_id: str = "", thesis: tuple[str, ...] = (),
) -> bool:
    """Record successful ingestion and, when available, the resource abstract."""
    from backend.domains.llm_wiki.resource_thesis import extract_from_metadata, update_body
    from backend.domains.vault.pages.revision import read_page_revision

    path = _legacy.find_page_path(page_id)
    if not path or not path.exists():
        return False
    root = _legacy.get_active_vault_path()
    metadata, body, _, revision = read_page_revision(path, _legacy.parse_frontmatter, root=root)
    table_id = str(metadata.get("table_id") or "")
    original_metadata = dict(metadata)
    original_body = body
    existing_abstract = extract_from_metadata(metadata)
    effective_thesis = existing_abstract or thesis
    if effective_thesis and (not source_table_id or source_table_id == table_id) and str(metadata.get("id") or "") == page_id:
        body = update_body(body, effective_thesis)
    ensure_llm_wiki_column(table_id)
    table = _legacy._table_by_id(table_id) or {}
    prop = role_property(table, "llm-wiki", "resource_processed")
    if prop:
        set_meta_value(metadata, table, str(prop["id"]), date_str)
    else:
        metadata[LLM_WIKI_PROCESSED_COL] = date_str
    if original_metadata == metadata and original_body == body:
        return True
    if read_page_revision(path, _legacy.parse_frontmatter, root=root)[3] != revision:
        return False
    _legacy.save_page_md(path, metadata, body)
    _legacy.register_page_in_index(path)
    return True


@router.post(
    "/llm-wiki/process",
    dependencies=[_legacy.Depends(_legacy.require_role("editor"))],
    response_model=LlmWikiProcessStartResponse,
    response_model_exclude_unset=True,
)
async def llm_wiki_process(
    payload: LlmWikiProcessRequest = _legacy.Body(...),
) -> dict[str, object]:
    """Start a durable ingest for one row of a configured source table."""
    from backend.services.llm_wiki_actions import LlmWikiActionError, start_source_process

    try:
        return await _legacy.asyncio.to_thread(
            start_source_process,
            payload.resource_id or payload.item_id,
            source_table_id=payload.source_table_id,
            force=payload.force,
            language=payload.language,
            max_cost_usd=payload.max_cost_usd,
            batch_size=payload.batch_size,
            granularity=payload.granularity,
            estimate_id=payload.estimate_id,
            delete_existing_notes=payload.delete_existing_notes,
        )
    except LlmWikiActionError as exc:
        raise _legacy.HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post(
    "/llm-wiki/estimate",
    dependencies=[_legacy.Depends(_legacy.require_role("editor"))],
    response_model=LlmWikiEstimateResponse,
)
async def llm_wiki_estimate(payload: LlmWikiProcessRequest = _legacy.Body(...)) -> dict[str, object]:
    """Estimate all processing phases without inference or writes to the vault."""
    from backend.services.llm_wiki_actions import LlmWikiActionError, start_source_process
    try:
        return await _legacy.asyncio.to_thread(
            start_source_process, payload.resource_id or payload.item_id,
            source_table_id=payload.source_table_id, force=payload.force,
            language=payload.language, batch_size=payload.batch_size,
            granularity=payload.granularity, estimate_only=True,
        )
    except LlmWikiActionError as exc:
        raise _legacy.HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post(
    "/llm-wiki/budget/extend",
    dependencies=[_legacy.Depends(_legacy.require_role("editor"))],
    response_model=LlmWikiBudgetResponse,
)
async def llm_wiki_budget_extend(
    payload: LlmWikiBudgetExtendRequest = _legacy.Body(...),
) -> dict[str, object]:
    """Extend the authorized spending ceiling for an existing resumable book."""
    from backend.services.llm_wiki_actions import LlmWikiActionError, extend_source_budget

    try:
        return await _legacy.asyncio.to_thread(
            extend_source_budget,
            payload.resource_id or payload.item_id,
            source_table_id=payload.source_table_id,
            additional_usd=payload.additional_usd,
            operation_id=payload.operation_id,
        )
    except LlmWikiActionError as exc:
        raise _legacy.HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.get(
    "/llm-wiki/status/{item_id}",
    dependencies=[_legacy.Depends(_legacy.require_role("editor"))],
    response_model=LlmWikiJobResponse,
    response_model_exclude_unset=True,
)
async def llm_wiki_status(
    item_id: str, source_table_id: str = _legacy.Query(default="")
) -> dict[str, object]:
    """Non-blocking status of a resource's ongoing/last ingest (for polling)."""
    from backend.services.llm_wiki_actions import LlmWikiActionError, process_status

    try:
        return await _legacy.asyncio.to_thread(
            process_status, item_id, source_table_id=source_table_id
        )
    except LlmWikiActionError as exc:
        raise _legacy.HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


class EditorialReference(BaseModel):
    page: str | None = None
    paragraph: str | None = None


class EditorialNotePreview(BaseModel):
    id: str
    title: str
    body: str
    references: list[EditorialReference]


class EditorialExcludedNote(EditorialNotePreview):
    reason: Literal["note_pending", "passage_pending", "evidence_unavailable"]


class EditorialPassagePreview(EditorialReference):
    excerpt: str
    reason: str


class EditorialGroupPreview(BaseModel):
    kind: Literal["exact", "example", "compare"]
    notes: list[EditorialNotePreview]


class LlmWikiEditorialPreview(BaseModel):
    published: int
    keep: list[EditorialNotePreview]
    groups: list[EditorialGroupPreview]
    excluded: list[EditorialExcludedNote]
    pending_passages: list[EditorialPassagePreview]


class EditorialIndexContext(BaseModel):
    resource_id: str | None = None
    source_table_id: str | None = None


@router.get(
    "/llm-wiki/editorial-index-context/{item_id}",
    dependencies=[_legacy.Depends(_legacy.require_role("editor"))],
    response_model=EditorialIndexContext,
)
async def llm_wiki_editorial_index_context(item_id: str) -> dict[str, object]:
    """Resolve the source of a managed index without opening the source document."""
    from backend.services.llm_wiki_editorial_selection import index_source_context

    return await _legacy.asyncio.to_thread(index_source_context, item_id)


class ReviewedEditorialPlacement(BaseModel):
    id: str
    etag: str = Field(min_length=8)
    kind: Literal["principal", "support", "review"]
    primary_id: str = ""


class ReviewedEditorialLayout(BaseModel):
    choices: list[ReviewedEditorialPlacement] = Field(min_length=1, max_length=400)


class ReviewedEditorialLayoutResult(BaseModel):
    updated: int
    total: int
    pending_indexes: int


@router.post("/llm-wiki/editorial-layout/{item_id}", response_model=ReviewedEditorialLayoutResult)
async def llm_wiki_apply_reviewed_editorial_layout(
    item_id: str,
    payload: ReviewedEditorialLayout,
    source_table_id: str = _legacy.Query(min_length=1),
    context: WorkspaceContext = _legacy.Depends(_legacy.require_role("editor")),
) -> dict[str, int]:
    """Store an already-reviewed complete layout; do not invoke AI or source reading."""
    from backend.services.llm_wiki_actions import LlmWikiActionError
    from backend.services.llm_wiki_editorial_selection import apply_reviewed_layout

    try:
        return await apply_reviewed_layout(item_id, source_table_id, [row.model_dump() for row in payload.choices], context)
    except LlmWikiActionError as exc:
        raise _legacy.HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


class EditorialRetryStatus(BaseModel):
    running: bool
    remaining: int
    completed: int
    available: bool
    error: str | None = None


@router.get(
    "/llm-wiki/editorial-retry/{item_id}",
    response_model=EditorialRetryStatus,
)
async def llm_wiki_editorial_retry_status(
    item_id: str, source_table_id: str = _legacy.Query(min_length=1),
    context: WorkspaceContext = _legacy.Depends(_legacy.require_role("editor")),
) -> dict[str, object]:
    from backend.services.llm_wiki_actions import LlmWikiActionError
    from backend.services.llm_wiki_editorial_retry import status

    try:
        return await _legacy.asyncio.to_thread(status, item_id, source_table_id, context)
    except LlmWikiActionError as exc:
        raise _legacy.HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post(
    "/llm-wiki/editorial-retry/{item_id}",
    response_model=EditorialRetryStatus,
    status_code=202,
)
async def llm_wiki_start_editorial_retry(
    item_id: str, source_table_id: str = _legacy.Query(min_length=1),
    context: WorkspaceContext = _legacy.Depends(_legacy.require_role("editor")),
) -> dict[str, object]:
    from backend.services.llm_wiki_actions import LlmWikiActionError
    from backend.services.llm_wiki_editorial_retry import start

    try:
        return await start(item_id, source_table_id, context)
    except LlmWikiActionError as exc:
        raise _legacy.HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


class EditorialSelectionRow(BaseModel):
    id: str
    title: str
    kind: Literal["principal", "support", "review", "unselected"]
    parent: str
    section: str
    page: int
    position: int
    origin: int


@router.get(
    "/llm-wiki/editorial-selection/{item_id}",
    dependencies=[_legacy.Depends(_legacy.require_role("viewer"))],
    response_model=list[EditorialSelectionRow],
)
async def llm_wiki_editorial_selection(
    item_id: str, source_table_id: str = _legacy.Query(min_length=1)
) -> list[EditorialSelectionRow]:
    """Read the editorial fields of one resource; no PDF or model calls."""
    from backend.services.llm_wiki_editorial_selection import load_editorial_rows
    from backend.utils.metadata_io import MetadataUnavailable

    try:
        rows = await _legacy.asyncio.to_thread(load_editorial_rows, item_id, source_table_id)
    except MetadataUnavailable as exc:
        raise _legacy.HTTPException(status_code=503, detail="editorial_metadata_unavailable") from exc
    return [EditorialSelectionRow.model_validate(row) for row in rows]


@router.get(
    "/llm-wiki/editorial-preview/{item_id}",
    dependencies=[_legacy.Depends(_legacy.require_role("editor"))],
    response_model=LlmWikiEditorialPreview,
)
async def llm_wiki_editorial_preview(
    item_id: str, source_table_id: str = _legacy.Query(default="")
) -> dict[str, object]:
    """Preview comparisons on saved, source-bound notes. Does not read the PDF again or publish."""
    from backend.services.llm_wiki_actions import LlmWikiActionError
    from backend.services.llm_wiki_editorial_preview import load_editorial_preview

    try:
        return await _legacy.asyncio.to_thread(load_editorial_preview, item_id, source_table_id)
    except LlmWikiActionError as exc:
        raise _legacy.HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.get(
    "/llm-wiki/evidence/{resource_id}/{snapshot_id}/{segment_id}",
    dependencies=[_legacy.Depends(_legacy.require_role("editor"))],
    response_model=LlmWikiEvidenceResponse,
    response_model_exclude_unset=True,
)
async def llm_wiki_evidence(
    resource_id: str, snapshot_id: str, segment_id: str
) -> dict[str, object]:
    """Return one persisted normalized source segment for a citation drawer."""
    from backend.services import llm_wiki_storage

    evidence = await _legacy.asyncio.to_thread(
        llm_wiki_storage.load_evidence, resource_id, snapshot_id, segment_id
    )
    if not evidence:
        raise _legacy.HTTPException(status_code=404, detail="Citation evidence was not found")
    return evidence


@router.post(
    "/llm-wiki/maintenance",
    dependencies=[_legacy.Depends(_legacy.require_role("editor"))],
    response_model=LlmWikiMaintenanceResponse,
    response_model_exclude_unset=True,
)
async def llm_wiki_maintenance(
    semantic: bool = _legacy.Query(default=False),
    payload: LlmWikiMaintenanceRequest | None = _legacy.Body(default=None),
) -> dict[str, object]:
    """Rebuild managed indexes/cache and run deterministic lint.

    ``semantic=true`` additionally runs the connection/contradiction proposal
    pass. Scheduled maintenance always uses the deterministic default.
    """
    from backend.services.llm_wiki_actions import LlmWikiActionError, run_maintenance_async

    focus_ids = (
        [str(item).strip() for item in payload.focus_ids if str(item).strip()]
        if payload and payload.focus_ids
        else None
    )
    try:
        return await run_maintenance_async(semantic=semantic, focus_ids=focus_ids)
    except LlmWikiActionError as exc:
        raise _legacy.HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.get(
    "/llm-wiki/lint",
    dependencies=[_legacy.Depends(_legacy.require_role("editor"))],
    response_model=LlmWikiLintResponse,
    response_model_exclude_unset=True,
)
async def llm_wiki_lint(suggest: bool = _legacy.Query(default=False)) -> LintReport:
    """Run deterministic lint and optionally request a manual semantic pass."""
    from backend.services import llm_wiki_config, llm_wiki_lint, llm_wiki_suggestions

    brain_table_id = llm_wiki_config.get_brain_table_id()
    if not brain_table_id:
        raise _legacy.HTTPException(status_code=400, detail="No Brain table has been designated")
    source_ids = llm_wiki_config.get_source_table_ids()
    report = await _legacy.asyncio.to_thread(llm_wiki_lint.run_lint, brain_table_id, source_ids)
    if suggest:
        report["suggestions_queued"] = await _legacy.asyncio.to_thread(
            llm_wiki_suggestions.generate_suggestions, brain_table_id
        )
    report["suggestions_pending"] = len(llm_wiki_suggestions.load_queue())
    return report


@router.get(
    "/llm-wiki/suggestions",
    dependencies=[_legacy.Depends(_legacy.require_role("editor"))],
    response_model=BrainSuggestionListResponse,
    response_model_exclude_unset=True,
)
async def llm_wiki_list_suggestions(locale: str | None = None) -> dict[str, list[dict[str, object]]]:
    """Return pending read-only connection proposals for the Brain inbox."""
    from backend.services import llm_wiki_suggestions

    if locale:
        return {"suggestions": await _legacy.asyncio.to_thread(llm_wiki_suggestions.localized_queue, locale)}
    return {"suggestions": await _legacy.asyncio.to_thread(llm_wiki_suggestions.load_queue)}


@router.post(
    "/llm-wiki/suggestions/{suggestion_id}/accept",
    dependencies=[_legacy.Depends(_legacy.require_role("editor"))],
    response_model=BrainSuggestionReadOnlyErrorResponse,
    response_model_exclude_unset=True,
    responses={410: {"model": BrainSuggestionReadOnlyErrorResponse}},
)
async def llm_wiki_accept_suggestion(
    suggestion_id: str,
    payload: BrainSuggestionAcceptRequest | None = _legacy.Body(default=None),
) -> Never:
    """Permanent-note creation was removed; proposals are read-only."""
    raise _legacy.HTTPException(
        status_code=410, detail="Connection proposals cannot create permanent notes"
    )


@router.post(
    "/llm-wiki/suggestions/{suggestion_id}/reject",
    dependencies=[_legacy.Depends(_legacy.require_role("editor"))],
    response_model=BrainSuggestionRejectedResponse,
)
async def llm_wiki_reject_suggestion(suggestion_id: str) -> dict[str, str]:
    """Discards a pending suggestion (no note is created)."""
    from backend.services import llm_wiki_suggestions

    sug = await _legacy.asyncio.to_thread(llm_wiki_suggestions.pop_suggestion, suggestion_id)
    if not sug:
        raise _legacy.HTTPException(
            status_code=404, detail="Suggestion not found; it may already be resolved"
        )
    return {"rejected": suggestion_id}


@router.post(
    "/llm-wiki/suggestions/{suggestion_id}/dismiss",
    dependencies=[_legacy.Depends(_legacy.require_role("editor"))],
    response_model=BrainSuggestionRejectedResponse,
)
async def llm_wiki_dismiss_suggestion(suggestion_id: str) -> dict[str, str]:
    """Dismiss a read-only connection proposal."""
    return await llm_wiki_reject_suggestion(suggestion_id)


@router.post(
    "/llm-wiki/suggestions/{suggestion_id}/reformulate",
    dependencies=[_legacy.Depends(_legacy.require_role("editor"))],
    response_model=BrainSuggestionVariantsResponse,
    response_model_exclude_unset=True,
)
async def llm_wiki_reformulate(suggestion_id: str) -> dict[str, list[dict[str, str]]]:
    """Labeled variants of a suggestion's draft, to pick with one click."""
    from backend.services import llm_wiki_assist, llm_wiki_suggestions

    sug = await _legacy.asyncio.to_thread(llm_wiki_suggestions.get_suggestion, suggestion_id)
    if not sug:
        raise _legacy.HTTPException(
            status_code=404, detail="Suggestion not found; it may be resolved"
        )
    try:
        variants = await _legacy.asyncio.to_thread(llm_wiki_assist.reformulate, sug)
    except Exception as exc:
        _legacy.log.warning(f"llm-wiki reformulate unavailable: {exc}")
        raise _legacy.HTTPException(
            status_code=503,
            detail="AI is unavailable for rewriting; check the API key in Settings → AI",
        )
    return {"variants": variants}


@router.post(
    "/llm-wiki/suggestions/{suggestion_id}/dictate",
    dependencies=[_legacy.Depends(_legacy.require_role("editor"))],
    response_model=BrainDictationResponse,
    response_model_exclude_unset=True,
)
async def llm_wiki_dictate(
    suggestion_id: str, audio: _legacy.UploadFile = _legacy.File(...)
) -> dict[str, object]:
    """Dictated edit for a suggestion: transcribe (faster-whisper) and
    reconstruct the intent with the note's context + personal glossary.
    The result is a PROPOSAL ("Did you mean…?") — the frontend never applies it
    without the user's confirmation."""
    import tempfile

    from backend.services import llm_wiki_assist, llm_wiki_suggestions, transcription

    sug = await _legacy.asyncio.to_thread(llm_wiki_suggestions.get_suggestion, suggestion_id)
    if not sug:
        raise _legacy.HTTPException(
            status_code=404, detail="Suggestion not found; it may be resolved"
        )
    if not transcription.is_available():
        raise _legacy.HTTPException(
            status_code=503, detail="Transcription is unavailable (faster-whisper is not installed)"
        )
    data = await audio.read()
    if not data:
        raise _legacy.HTTPException(status_code=400, detail="Empty audio")
    with tempfile.NamedTemporaryFile(suffix=".webm", delete=False) as tmp:
        tmp.write(data)
        tmp_path = tmp.name
    try:
        result = await _legacy.asyncio.to_thread(transcription.transcribe, tmp_path)
    finally:
        try:
            _legacy.Path(tmp_path).unlink(missing_ok=True)
        except OSError:
            pass
    transcript = (result or {}).get("text") or ""
    if not transcript.strip():
        raise _legacy.HTTPException(
            status_code=400, detail="No words were understood from the dictation; try again"
        )
    return await _legacy.asyncio.to_thread(llm_wiki_assist.correct_dictation, sug, transcript)


@router.post(
    "/llm-wiki/glossary",
    dependencies=[_legacy.Depends(_legacy.require_role("editor"))],
    response_model=BrainGlossaryResponse,
    response_model_exclude_unset=True,
)
async def llm_wiki_glossary_learn(
    payload: BrainGlossaryRequest = _legacy.Body(...),
) -> dict[str, int]:
    """Stores a user-confirmed correction pair (heard → meant): the personal
    glossary the dictation corrector learns from."""
    from backend.services import llm_wiki_assist

    heard = str(payload.heard or "")
    meant = str(payload.meant or "")
    count = await _legacy.asyncio.to_thread(llm_wiki_assist.learn_pair, heard, meant)
    return {"pairs": count}


@router.post(
    "/llm-wiki/publish-saved",
    dependencies=[_legacy.Depends(_legacy.require_role("editor"))],
    response_model=LlmWikiProcessStartResponse,
)
async def llm_wiki_publish_saved(
    payload: LlmWikiPublishSavedRequest = _legacy.Body(...),
) -> dict[str, object]:
    """Publish validated saved reading notes directly to the Brain without AI calls."""
    from backend.services.llm_wiki_actions import LlmWikiActionError
    from backend.services.llm_wiki_publish_saved import start_publish_saved_review

    try:
        return await _legacy.asyncio.to_thread(
            start_publish_saved_review,
            payload.resource_id or payload.item_id,
            source_table_id=payload.source_table_id,
            language=payload.language,
            allow_unverified=payload.allow_unverified,
            review_checkpoint_job_id=payload.review_checkpoint_job_id,
        )
    except LlmWikiActionError as exc:
        raise _legacy.HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
