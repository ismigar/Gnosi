"""Public request and response models for Brain jobs and suggestions."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from backend.domains.configuration.ai.contracts import CurrencyInfoResponse
from backend.domains.vault.knowledge.reading_cost_contracts import (
    LlmWikiBudgetResponse, PendingReadingVerification, ReadingPhaseCosts,
)
from backend.domains.llm_wiki.lint_contracts import LintReport
from backend.domains.llm_wiki.reading_granularity import ReadingGranularity


class BrainSuggestionResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    title: str | None = None
    kind: str | None = None
    why: str | None = None
    evidence: list[str] | None = None
    member_ids: list[str] | None = None
    member_titles: list[str] | None = None



class BrainSuggestionListResponse(BaseModel):
    suggestions: list[BrainSuggestionResponse]



class BrainSuggestionRejectedResponse(BaseModel):
    rejected: str



class LlmWikiProcessRequest(BaseModel):
    """Compatible request body for starting one durable Brain ingest."""

    model_config = ConfigDict(extra="allow")

    resource_id: str = ""
    item_id: str = ""
    source_table_id: str = ""
    force: bool = False
    language: str = ""
    max_cost_usd: float = Field(default=5.0, gt=0, allow_inf_nan=False)
    batch_size: int = Field(default=4, ge=1, le=4)
    granularity: ReadingGranularity = "balanced"
    estimate_id: str = ""
    delete_existing_notes: bool = False



class LlmWikiPublishSavedRequest(BaseModel):
    resource_id: str = ""
    item_id: str = ""
    source_table_id: str = ""
    language: str = ""
    allow_unverified: bool = Field(default=False, strict=True)
    review_checkpoint_job_id: str | None = None



class LlmWikiEstimateResponse(BaseModel):
    pending_review_steps: list[Literal["overview", "joint_map", "review", "audit", "synthesis", "publication"]] | None = None
    pending_verifications: list[PendingReadingVerification] = Field(default_factory=list)
    agent_id: str | None = None
    agent_name: str | None = None
    agent_managed_by: str | None = None
    review_agent_id: str | None = None
    review_agent_name: str | None = None
    review_agent_managed_by: str | None = None
    review_provider: str | None = None
    review_model: str | None = None
    review_cost_in_per_million_usd: float | None = None
    review_cost_out_per_million_usd: float | None = None
    estimate_id: str
    granularity: ReadingGranularity = "balanced"
    provider: str
    model: str
    processing_tier: Literal["default", "flex"] = "default"
    currency: str
    display_currency: CurrencyInfoResponse | None = None
    cost_in_per_million_usd: float | None = None
    cost_out_per_million_usd: float | None = None
    priced: bool
    chunks_total: int
    saved_chunks: int
    incompatible_saved_chunks: int = 0
    existing_linked_notes: int = 0
    remaining_chunks: int
    batch_size: int
    planned_calls: int
    memory_restore_calls: int
    source_token_bound: int
    token_count_method: str | None = None
    can_publish_saved_review: bool | None = None
    can_publish_with_warnings: bool | None = None
    review_checkpoint_job_id: str | None = None
    input_token_bound: int
    output_tokens_assumed: int
    output_token_bound: int
    cost_usd: float | None
    cost_with_repairs_usd: float | None
    phase_costs: ReadingPhaseCosts | None = None
    budget: LlmWikiBudgetResponse | None
    warnings: list[str]



class LlmWikiLintReportResponse(BaseModel):
    """Deterministic Brain lint report with forward-compatible findings."""

    model_config = ConfigDict(extra="allow")

    note_count: int
    counts: dict[str, int]



class LlmWikiMaintenanceRequest(BaseModel):
    """Optional note-id focus for semantic connection proposals."""

    focus_ids: list[str] | None = None



class LlmWikiMaintenanceResponse(BaseModel):
    """Index, lint and suggestion totals returned by Brain maintenance."""

    indexes: dict[str, object]
    lint: LlmWikiLintReportResponse
    suggestions_queued: int
    suggestions_pending: int



class _ForwardCompatibleResponse(BaseModel):
    """Preserve future JSON fields while publishing today's known contract."""

    model_config = ConfigDict(extra="allow")



class LlmWikiEvidenceSegmentResponse(_ForwardCompatibleResponse):
    """One immutable normalized segment and its source locator."""

    id: JsonValue
    order: JsonValue | None = None
    text: JsonValue | None = None
    locator: JsonValue | None = None



class LlmWikiEvidenceResponse(_ForwardCompatibleResponse):
    """Persisted citation evidence resolved without exposing filesystem paths."""

    snapshot_id: JsonValue
    resource_id: JsonValue
    kind: JsonValue
    label: JsonValue
    source_url: JsonValue
    segment: LlmWikiEvidenceSegmentResponse



class LlmWikiNoteFindingResponse(_ForwardCompatibleResponse):
    id: str
    title: str



class LlmWikiStaleFindingResponse(LlmWikiNoteFindingResponse):
    review: str | None
    days: int | None



class LlmWikiMissingCrossReferenceResponse(LlmWikiNoteFindingResponse):
    should_link: str
    target_id: str



class LlmWikiReprocessCandidateResponse(LlmWikiNoteFindingResponse):
    processed: str
    modified: str



class LlmWikiDuplicateManagedKeyResponse(_ForwardCompatibleResponse):
    key: str
    notes: list[LlmWikiNoteFindingResponse]



class LlmWikiBrokenCitationResponse(LlmWikiNoteFindingResponse):
    resource_id: str
    snapshot_id: str
    segment_id: str



class LlmWikiResourceIndexDriftResponse(_ForwardCompatibleResponse):
    source_table_id: str
    resource_id: str



class LlmWikiLintCountsResponse(_ForwardCompatibleResponse):
    orphans: int
    stale: int
    missing_xref: int
    reprocess: int
    duplicate_keys: int
    stale_managed: int
    broken_cites: int
    index_drift: int



class LlmWikiLintResponse(_ForwardCompatibleResponse):
    """Complete deterministic Brain lint report and optional suggestion totals."""

    note_count: int
    orphans: list[LlmWikiNoteFindingResponse]
    stale: list[LlmWikiStaleFindingResponse]
    missing_xref: list[LlmWikiMissingCrossReferenceResponse]
    reprocess: list[LlmWikiReprocessCandidateResponse]
    duplicate_keys: list[LlmWikiDuplicateManagedKeyResponse]
    stale_managed: list[LlmWikiNoteFindingResponse]
    broken_cites: list[LlmWikiBrokenCitationResponse]
    index_drift: list[LlmWikiResourceIndexDriftResponse]
    counts: LlmWikiLintCountsResponse
    truncated_missing_xref: bool
    suggestions_queued: int | None = None
    suggestions_pending: int | None = None



class BrainSuggestionReadOnlyErrorResponse(BaseModel):
    """Permanent-note creation refusal returned by the retired accept route."""

    detail: str



class BrainSuggestionAcceptRequest(BaseModel):
    """Ignored legacy payload retained for the permanently read-only route."""

    model_config = ConfigDict(extra="allow")



class BrainSuggestionVariantResponse(BaseModel):
    label: str
    text: str



class BrainSuggestionVariantsResponse(BaseModel):
    variants: list[BrainSuggestionVariantResponse]



class BrainDictationResponse(BaseModel):
    transcript: str
    proposed: str
    corrected: bool



class BrainGlossaryResponse(BaseModel):
    pairs: int



class BrainGlossaryRequest(BaseModel):
    """User-confirmed correction pair with legacy endpoint coercion."""

    heard: object | None = None
    meant: object | None = None
