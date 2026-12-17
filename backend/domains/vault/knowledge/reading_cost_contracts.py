"""Book spending, reservations and indicative projections."""
from typing import Literal

from pydantic import BaseModel, Field

from backend.domains.configuration.ai.contracts import CurrencyInfoResponse


class PendingReadingVerification(BaseModel):
    fragment: str
    page: str | None = None
    paragraph: str | None = None
    section: str | None = None
    excerpt: str
    reason: str


class LlmWikiBudgetExtendRequest(BaseModel):
    resource_id: str = ""
    item_id: str = ""
    source_table_id: str = ""
    additional_usd: float = Field(gt=0, le=500, allow_inf_nan=False)
    operation_id: str = Field(pattern=r"^[a-f0-9-]{36}$")


class LlmWikiBudgetResponse(BaseModel):
    id: str
    limit_usd: float
    spent_usd: float
    reserved_usd: float
    remaining_usd: float
    authorized_limit_usd: float | None = None
    additional_remaining_usd: float | None = None


class ReadingModelSpend(BaseModel):
    model: str
    calls: int
    cost_usd: float


class ReadingPhaseCosts(BaseModel):
    reading_usd: float
    visual_usd: float
    corrections_usd: float
    audit_usd: float
    audit_samples: int
    contingency_usd: float = 0.0


class ReadingCostProgress(BaseModel):
    review_alert: Literal["cost", "evidence"] | None = None
    models: list[ReadingModelSpend]
    currency: CurrencyInfoResponse | None = None
    forecast_total_usd: float | None = None
    forecast_remaining_usd: float | None = None
    forecast_warning: bool = False
