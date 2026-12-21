"""Resume eligibility, book budget admission and outcome reporting for resource jobs."""
from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING

from backend.config.logger_config import get_logger

if TYPE_CHECKING:
    from backend.services.reading_budget import BookAccount

logger = get_logger(__name__)


def resume_state(previous: Mapping[str, object], force: bool) -> tuple[str, dict[str, object] | None]:
    from backend.services import llm_wiki_storage
    from backend.services.llm_wiki import PHASE_ERROR, PHASE_PARTIAL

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
    return resume_job_id, resume_checkpoint


def configure_budget(previous: Mapping[str, object], resume_job_id: str, max_cost_usd: float,
                     account: BookAccount) -> str:
    from backend.services import reading_budget

    if resume_job_id and previous.get("error") == reading_budget.FORECAST_PAUSE:
        balance = reading_budget.status(str(previous["budget_id"]))
        required = float(str(previous["paused_forecast_usd"]))
        if min(balance["limit_usd"], max_cost_usd) + 1e-12 < required:
            raise reading_budget.ReadingBudgetError(reading_budget.FORECAST_PAUSE)
    return reading_budget.configure(max_cost_usd, str(previous.get("budget_id") or "") if resume_job_id else "", book=account)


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
    from backend.services.llm_wiki import PHASE_DONE, PHASE_ERROR, PHASE_PARTIAL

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


def finish_publication(job_id: str, report: Mapping[str, object]) -> None:
    from backend.services import llm_wiki_storage
    from backend.services.llm_wiki import PHASE_DONE

    from backend.services.reading_calibration import publication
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
        index_report=report["index_report"],
        **publication(job_id, report),
    )
