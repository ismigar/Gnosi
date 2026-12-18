"""Map reading errors to durable job states without restarting the ingest."""
from __future__ import annotations

import logging

from backend.services import llm_wiki_storage, reading_budget


def finish_ingest_failure(logger: logging.Logger, job_id: str, source_page_id: str, budget_id: str,
                          guard: reading_budget.ForecastGuard, exc: Exception, *,
                          partial_phase: str, error_phase: str) -> None:
    from backend.domains.llm_wiki.recovery import processing_error_message

    from backend.domains.llm_wiki.review_prefix import InterruptedReview
    if guard.paused_total is not None:
        llm_wiki_storage.finish_job(
            job_id, phase=partial_phase, error=reading_budget.FORECAST_PAUSE,
            paused_forecast_usd=guard.paused_total, budget=reading_budget.status(budget_id),
            progress=llm_wiki_storage.get_job_status(job_id).get("progress", 0),
        )
        return
    error_message = processing_error_message(exc)
    logger.exception("llm_wiki ingest failed for %s: %s", source_page_id, error_message)
    checkpoint = llm_wiki_storage.load_checkpoint(job_id, "reduced-plan")
    status = llm_wiki_storage.get_job_status(job_id)
    phase = partial_phase if isinstance(exc, reading_budget.ReadingBudgetError) or checkpoint or status.get("chunks_done") or status.get("pending_passages") else error_phase
    llm_wiki_storage.finish_job(
        job_id, phase=phase, error=error_message,
        reading_stop_reason="review_output_limit" if isinstance(exc, InterruptedReview) and exc.confirmed_limit else None,
        progress=status.get("progress", 0),
    )
