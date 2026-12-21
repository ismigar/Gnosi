"""Application actions shared by LLM Wiki HTTP routes and agent tools.

The action layer keeps validation and durable-job orchestration in one place.
HTTP handlers translate :class:`LlmWikiActionError` into status codes while
agent tools return the same error as an auditable tool result.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Protocol, cast

from backend.domains.vault.registry.records import is_record
from backend.services.reading_replacement import Replacement, Signature, note_revision
from backend.utils.open_values import get_value, integer_value, iterable_values
from backend.utils.metadata_io import MetadataUnavailable, read_metadata_text


@dataclass
class LlmWikiActionError(ValueError):
    """A user-facing LLM Wiki action failure with an HTTP-compatible status."""

    status_code: int
    detail: str

    def __str__(self) -> str:
        return self.detail


class VaultActionsPort(Protocol):
    """Legacy Vault seams consumed by the LLM Wiki action boundary."""

    def _load_plugins_state(self) -> dict[str, object]: ...

    def _llm_wiki_enabled(self, state: dict[str, object]) -> bool: ...

    def _table_by_id(self, table_id: str) -> dict[str, object] | None: ...

    def find_page_path(self, page_id: str) -> Path | None: ...

    def parse_frontmatter(
        self,
        text: str,
        path: Path,
    ) -> tuple[dict[str, object], str]: ...

    def _resource_processed_value(self, metadata: dict[str, object]) -> str: ...

    def _llm_wiki_source_title(
        self,
        metadata: dict[str, object],
        path: Path,
        source_table: dict[str, object],
        source_config: dict[str, object],
    ) -> str: ...

    def get_p(self, key: str) -> Path: ...


def _source_page_path(vr: VaultActionsPort, item_id: str) -> Path | None:
    """Use a verified cold-cache hint without making stale data authoritative."""
    from backend.api import vault_routes as legacy

    vault = vr.get_p("VAULT").resolve()
    if not legacy._page_index_initialized.get(str(vault)):
        try:
            cached = json.loads(read_metadata_text(legacy.get_page_index_cache_path(str(vault)), encoding="utf-8"))
            target = legacy._canonicalize_id(item_id)
            if is_record(cached):
                for saved_path, entry in cached.items():
                    if not isinstance(saved_path, str) or not is_record(entry) or legacy._canonicalize_id(entry.get("id")) != target:
                        continue
                    candidate = Path(saved_path)
                    if not candidate.resolve().is_relative_to(vault):
                        continue
                    metadata, _ = vr.parse_frontmatter(read_metadata_text(candidate, encoding="utf-8"), candidate)
                    if legacy._canonicalize_id(metadata.get("id")) == target:
                        return candidate
        except MetadataUnavailable:
            raise
        except (OSError, ValueError, TypeError, RuntimeError):
            pass
    return vr.find_page_path(item_id)


def _source_language(language: str, source_config: dict[str, object], source_table: dict[str, object],
                     metadata: dict[str, object]) -> str:
    resolved_language = str(language or "").strip()
    if not resolved_language:
        language_property_id = str(source_config.get("language_property_id") or "")
        language_property = next(
            (
                prop
                for prop in iterable_values(source_table.get("properties") or [])
                if is_record(prop) and str(prop.get("id") or "") == language_property_id
            ),
            None,
        )
        if language_property:
            resolved_language = str(
                metadata.get(str(language_property.get("name") or ""))
                or metadata.get(language_property_id)
                or ""
            ).strip()
    resolved_language = resolved_language or "the main language detected in the source"
    return resolved_language


def linked_brain_notes(resource_id: str, brain_table_id: str) -> list[tuple[str, Path]]:
    """Return non-system Brain notes linked to one source resource."""
    from backend.domains.llm_wiki import brain_fields, legacy_ports
    from backend.services import llm_wiki_storage

    wanted = str(resource_id or "").strip()
    if not wanted or not brain_table_id:
        return []
    brain_table = legacy_ports.table_by_id(brain_table_id)
    matches: list[tuple[str, Path]] = []
    for page in legacy_ports.table_pages(brain_table_id):
        page_id = str(getattr(page, "id", "") or "").strip()
        file_path = getattr(page, "path", None)
        if not page_id or not isinstance(file_path, Path) or not file_path.exists():
            continue
        meta = llm_wiki_storage.page_metadata(page)
        if meta.get("llm_wiki_role"):
            continue
        source_owner = str(meta.get("llm_wiki_resource_id") or "").strip()
        linked = brain_fields.fonts_ids(meta, brain_table)
        if source_owner == wanted or (wanted in linked and len(linked) == 1):
            matches.append((page_id, file_path))
    return matches


def trash_linked_brain_notes(resource_id: str, brain_table_id: str, *,
                             confirmed: set[Signature] | None = None) -> list[str]:
    """Soft-delete existing Brain notes linked to one resource (moves to Trash)."""
    from backend.api import vault_routes as legacy_vault_routes
    from backend.domains.vault.files import route_composition

    if confirmed is not None and any(len(item) != 3 or not item[2] for item in confirmed):
        return []
    trashed: list[str] = []
    for page_id, file_path in linked_brain_notes(resource_id, brain_table_id):
        if not file_path.exists() or (confirmed is not None and (page_id, file_path, note_revision(page_id, file_path)) not in confirmed):
            continue
        legacy_vault_routes._move_page_to_trash(page_id, file_path)  # noqa: SLF001
        legacy_vault_routes.remove_from_link_index(page_id)
        route_composition._remove_page_from_index_cache(page_id, file_path)  # noqa: SLF001
        route_composition._emit_page_deleted_event(page_id)  # noqa: SLF001
        trashed.append(page_id)
    return trashed


def _configured_brain_table(vr: VaultActionsPort) -> str:
    from backend.services import llm_wiki_config

    config = llm_wiki_config.load_config()
    brain_table_id = str(config.get("brain_table_id") or "")
    if not brain_table_id:
        raise LlmWikiActionError(400, "No Brain table is configured")
    if not vr._table_by_id(brain_table_id):  # noqa: SLF001
        raise LlmWikiActionError(400, "The configured Brain table does not exist")
    return brain_table_id


def start_source_process(
    resource_id: str,
    *,
    source_table_id: str = "",
    force: bool = False,
    language: str = "",
    max_cost_usd: float = 5.0,
    batch_size: int = 4,
    granularity: str = "balanced",
    estimate_id: str = "",
    delete_existing_notes: bool = False,
    estimate_only: bool = False,
    _queue_token: str = "",
    _replacement_revision: str = "",
) -> Dict[str, object]:
    """Start one validated durable Brain ingest or reprocess job."""

    from backend.api import vault_routes as legacy_vault_routes
    from backend.services import llm_wiki, llm_wiki_config

    vr = cast(VaultActionsPort, legacy_vault_routes)

    if not vr._llm_wiki_enabled(vr._load_plugins_state()):  # noqa: SLF001
        raise LlmWikiActionError(409, "The LLM Wiki plugin is disabled")

    item_id = str(resource_id or "").strip()
    if not item_id:
        raise LlmWikiActionError(400, "resource_id is required")

    brain_table_id = _configured_brain_table(vr)

    path = _source_page_path(vr, item_id) if estimate_only or estimate_id else vr.find_page_path(item_id)
    if not path or not path.exists():
        raise LlmWikiActionError(404, f"Resource {item_id} was not found")
    metadata, body = vr.parse_frontmatter(read_metadata_text(path, encoding="utf-8"), path)
    resolved_source_table_id = str(source_table_id or metadata.get("table_id") or "").strip()
    source_config = llm_wiki_config.get_source_config(resolved_source_table_id)
    source_table = vr._table_by_id(resolved_source_table_id)  # noqa: SLF001
    if not source_config or not source_table:
        raise LlmWikiActionError(
            400,
            "This row is not in a configured source table",
        )
    metadata_table_id = str(metadata.get("table_id") or "")
    if metadata_table_id and metadata_table_id != resolved_source_table_id:
        raise LlmWikiActionError(
            400,
            "source_table_id does not match the resource row",
        )

    resolved_language = _source_language(language, source_config, source_table, metadata)

    if llm_wiki.is_running(item_id, resolved_source_table_id):
        raise LlmWikiActionError(
            409,
            "This resource is already being processed",
        )
    processed_value = vr._resource_processed_value(metadata)  # noqa: SLF001
    previous = llm_wiki.get_job_status(item_id, resolved_source_table_id)
    resumable = previous.get("phase") in {llm_wiki.PHASE_PARTIAL, llm_wiki.PHASE_ERROR}
    # Older saved publications wrote a processing date even with outstanding
    # checks. Allow inspection and the UI's estimate-bound verification retry.
    pending_review = (previous.get("phase") == llm_wiki.PHASE_DONE
                      and previous.get("published_with_warnings") is True
                      and (estimate_only or bool(estimate_id)))
    if not force and processed_value and not resumable and not pending_review:
        raise LlmWikiActionError(
            409,
            f"Already processed on {processed_value}; use force to reprocess",
        )

    if delete_existing_notes and not force:
        raise LlmWikiActionError(
            400,
            "delete_existing_notes requires force",
        )

    title = vr._llm_wiki_source_title(  # noqa: SLF001
        metadata,
        path,
        source_table,
        source_config,
    )
    snapshot = Replacement(item_id, brain_table_id) if force and (estimate_only or estimate_id or delete_existing_notes) else None
    replacement = snapshot if delete_existing_notes else None
    if _replacement_revision and (not replacement or replacement.revision != _replacement_revision):
        raise LlmWikiActionError(409, "reading_estimate_changed")
    preflight = _source_preflight(item_id, metadata, body, vr, source_table, source_config,
                                 brain_table_id, force=force, batch_size=batch_size, granularity=granularity,
                                 replacement_revision=snapshot.revision if snapshot else "",
                                 estimate_id=estimate_id, estimate_only=estimate_only, source_title=title, language=resolved_language)
    if estimate_only:
        preflight["existing_linked_notes"] = len(snapshot.confirmed) if snapshot else len(linked_brain_notes(item_id, brain_table_id))
        return preflight
    from backend.services import reading_queue

    def launch(token: str) -> dict[str, object]:
        if preflight.get("_editorial_refresh") is True and preflight.get("pending_review_steps") != ["synthesis"]:
            raise LlmWikiActionError(409, "reading_estimate_changed")
        expected_reading_identity = str(preflight["_reading_identity"])
        from backend.services.reading_budget import ReadingBudgetError
        try:
            job = llm_wiki.start_ingest(
                item_id,
                title,
                metadata,
                body,
                brain_table_id,
                vr.get_p("VAULT"),
                resolved_language,
                source_table_id=resolved_source_table_id,
                source_table=source_table,
                source_config=source_config,
                force=force,
                max_cost_usd=max_cost_usd,
                batch_size=batch_size,
                granularity=granularity,
                expected_reading_identity=expected_reading_identity,
                before_publication=replacement,
                queue_token=token, reading_plan=cast(dict[str, object], preflight.get("_plan", {})),
            )
        except ReadingBudgetError as error:
            raise LlmWikiActionError(409, str(error)) from error
        return {
            "status": "started",
            "item_id": item_id,
            "resource_id": item_id,
            "source_table_id": resolved_source_table_id,
            "job_id": job.get("job_id"),
            "job": job,
        }

    if _queue_token or not reading_queue.scoped():
        return launch(_queue_token)
    return reading_queue.submit(title, dict(
        resource_id=item_id, source_table_id=resolved_source_table_id, language=resolved_language,
        force=force, max_cost_usd=max_cost_usd, batch_size=batch_size, granularity=granularity,
        estimate_id=estimate_id, delete_existing_notes=delete_existing_notes,
        **({"_replacement_revision": replacement.revision} if replacement else {}),
    ), launch)


def process_status(item_id: str, *, source_table_id: str = "") -> Dict[str, object]:
    """Return the durable current or latest process status."""

    from backend.services import llm_wiki

    normalized = str(item_id or "").strip()
    if not normalized:
        raise LlmWikiActionError(400, "item_id is required")
    from backend.services import reading_queue, reading_progress
    if reading_queue.scoped():
        queued = reading_queue.pending(normalized, source_table_id.strip())
        if queued:
            return queued
    job = llm_wiki.get_job_status(normalized, str(source_table_id or "").strip())
    # Preserve the balance at refusal. The dialog obtains today's balance
    # separately from the estimate, including after closing and reopening.
    if (job.get("error") in ("reading_budget_exhausted", "reading_budget_pending_cost", "reading_budget_forecast_exceeded")
            and job.get("budget") and not job.get("running")):
        return reading_progress.enrich(job)
    if job.get("budget_id") or job.get("job_id"):
        from backend.services import reading_budget
        from backend.domains.llm_wiki import legacy_ports
        job["budget"] = reading_budget.book_status(str(job.get("budget_id") or ""), legacy_ports.path_for("VAULT"),
            str(job.get("source_table_id") or source_table_id), str(job.get("resource_id") or item_id))
    return reading_progress.enrich(job)


def run_maintenance(
    *, semantic: bool = False, focus_ids: list[str] | None = None,
) -> Dict[str, object]:
    """Rebuild Brain indexes/cache, lint, and optionally propose connections."""

    from backend.services import (
        llm_wiki_config,
        llm_wiki_indices,
        llm_wiki_index_jobs,
        llm_wiki_lint,
        llm_wiki_suggestions,
    )

    config = llm_wiki_config.load_config()
    brain_table_id = str(config.get("brain_table_id") or "")
    if not brain_table_id:
        raise LlmWikiActionError(400, "No Brain table is configured")
    if semantic:
        queued = llm_wiki_suggestions.generate_suggestions(
            brain_table_id, focus_ids=focus_ids or None,
        )
        return {
            "indexes": {},
            "lint": {"note_count": 0, "counts": {}},
            "suggestions_queued": queued,
            "suggestions_pending": len(llm_wiki_suggestions.load_queue()),
        }
    pending_retry = llm_wiki_index_jobs.retry_pending_indexes(brain_table_id, config)
    if pending_retry is not None:
        return {
            "indexes": pending_retry,
            "lint": {"note_count": 0, "counts": {}, "index_retry_only": True,
                     "index_pending": sum(integer_value(pending_retry.get(key) or 0) for key in ("pending_notes", "pending_indexes"))},
            "suggestions_queued": 0,
            "suggestions_pending": len(llm_wiki_suggestions.load_queue()),
        }
    index_report = llm_wiki_indices.rebuild_indexes(brain_table_id, config)
    source_ids = [
        str(get_value(item, "table_id") or "")
        for item in iterable_values(config.get("source_tables") or [])
        if get_value(item, "table_id")
    ]
    lint_report = llm_wiki_lint.run_lint(brain_table_id, source_ids)
    return {
        "indexes": index_report,
        "lint": lint_report,
        "suggestions_queued": 0,
        "suggestions_pending": len(llm_wiki_suggestions.load_queue()),
    }


async def run_maintenance_async(
    *, semantic: bool = False, focus_ids: list[str] | None = None,
) -> Dict[str, object]:
    """Async adapter that keeps blocking maintenance off the event loop."""

    return await asyncio.to_thread(run_maintenance, semantic=semantic, focus_ids=focus_ids)


def _source_preflight(item_id: str, metadata: dict[str, object], body: str, vr: VaultActionsPort, source_table: dict[str, object], source_config: dict[str, object], brain_table_id: str, *, force: bool, batch_size: int, granularity: str = "balanced", estimate_id: str, estimate_only: bool, replacement_revision: str = "", source_title: str = "", language: str = "") -> Dict[str, object]:
    expected_reading_identity = ""
    if estimate_only or estimate_id:
        from backend.services.reading_estimate import estimate
        try:
            preflight = estimate(item_id, metadata, body, vr.get_p("VAULT"), source_table,
                                 source_config, brain_table_id, force=force, batch_size=batch_size, granularity=granularity, source_title=source_title, language=language)
        except (ValueError, RuntimeError) as error:
            raise LlmWikiActionError(400, str(error)) from error
        if replacement_revision:
            preflight = dict(preflight)
            preflight["estimate_id"] = hashlib.sha256(
                f"{preflight['estimate_id']}:{replacement_revision}".encode()
            ).hexdigest()
        if estimate_only:
            return preflight
        if preflight["estimate_id"] != estimate_id:
            raise LlmWikiActionError(409, "reading_estimate_changed")
        if preflight.get("incompatible_saved_chunks"):
            raise LlmWikiActionError(409, "reading_checkpoint_incompatible")
        expected_reading_identity = str(preflight["_reading_identity"])
        if not preflight["priced"]:
            raise LlmWikiActionError(409, "reading_budget_unknown_price_or_output_limit")
        from backend.services.reading_progress import baseline
        return {"_reading_identity": expected_reading_identity, "_plan": {**baseline(preflight),
                "synthesis_only": preflight.get("pending_review_steps") == ["synthesis"]}}
    return {"_reading_identity": expected_reading_identity}


def extend_source_budget(
    resource_id: str,
    *,
    source_table_id: str = "",
    additional_usd: float,
    operation_id: str,
) -> Dict[str, object]:
    """Extend the authorized spending ceiling for an existing resumable book."""
    from decimal import Decimal
    from backend.api import vault_routes as legacy_vault_routes
    from backend.services import llm_wiki, llm_wiki_storage, reading_budget, reading_budget_grant

    vr = cast(VaultActionsPort, legacy_vault_routes)
    if not vr._llm_wiki_enabled(vr._load_plugins_state()):  # noqa: SLF001
        raise LlmWikiActionError(409, "The LLM Wiki plugin is disabled")
    item_id = str(resource_id or "").strip()
    if not item_id:
        raise LlmWikiActionError(400, "resource_id is required")
    resolved_table_id = str(source_table_id or "").strip()
    if llm_wiki.is_running(item_id, resolved_table_id):
        raise LlmWikiActionError(409, "Resource processing is currently running")
    previous = llm_wiki_storage.get_job_status(item_id, resolved_table_id)
    budget_id = str(previous.get("budget_id") or "").strip()
    if not budget_id or previous.get("phase") not in {llm_wiki.PHASE_PARTIAL, llm_wiki.PHASE_ERROR}:
        raise LlmWikiActionError(409, "No resumable reading budget was found for this resource")
    table_id = resolved_table_id or str(previous.get("source_table_id") or "")
    book = reading_budget.book_account(vr.get_p("VAULT"), table_id, item_id)
    try:
        return reading_budget_grant.extend(
            book, budget_id, additional_usd=Decimal(str(additional_usd)), operation_id=operation_id,
        )
    except (ValueError, reading_budget.ReadingBudgetError) as error:
        raise LlmWikiActionError(400, str(error)) from error
