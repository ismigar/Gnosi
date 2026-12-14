"""Book spending, reservations and indicative projections."""
from pydantic import BaseModel

from backend.domains.configuration.ai.contracts import CurrencyInfoResponse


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


class ReadingCostProgress(BaseModel):
    models: list[ReadingModelSpend]
    currency: CurrencyInfoResponse | None = None
    forecast_total_usd: float | None = None
    forecast_remaining_usd: float | None = None
    forecast_warning: bool = False
