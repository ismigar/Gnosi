"""Durable jobs, provenance manifests, and evidence snapshots for LLM Wiki."""

from __future__ import annotations

from backend.utils.metadata_io import MetadataUnavailable, read_metadata_bytes, read_metadata_text

import hashlib
import json
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from contextvars import ContextVar, copy_context
from copy import deepcopy
from pathlib import Path
from typing import Optional

from backend.domains.llm_wiki import legacy_ports
from backend.domains.vault.pages.foundation_values import PageMetadata
from backend.domains.vault.registry.records import is_record
from backend.services import llm_wiki_page_cache
from backend.utils.open_values import float_value, get_value
from backend.utils.safe_io import safe_write_bytes, safe_write_json

_LOCK = threading.RLock()
_JOBS: dict[str, dict[str, object]] = {}
_RUNNING_BY_RESOURCE: dict[tuple[str, str], str] = {}
_PAGE_STATE_LOCKS = tuple(threading.RLock() for _ in range(64))
_PAGE_STATE_CACHE: dict[str, tuple[int, int, dict[str, object]]] = {}
_DEFER_PAGE_CACHE_FLUSH = ContextVar("llm_wiki_defer_page_cache_flush", default=False)

PAGE_STATE_VERSION = 1
MANAGED_METADATA_PREFIX = "llm_wiki_"


def _string_record(value: object) -> dict[str, object] | None:
    """Return a JSON object with textual keys without coercing malformed input."""
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        return None
    return {key: item for key, item in value.items() if isinstance(key, str)}


def _safe_component(value: object) -> str:
    raw = str(value or "").strip()
    cleaned = "".join(ch for ch in raw if ch.isalnum() or ch in {"-", "_"})
    return cleaned[:120] or "unknown"


def _vault_key() -> str:
    return hashlib.sha256(str(legacy_ports.path_for("VAULT")).encode("utf-8")).hexdigest()[:16]


def local_root() -> Path:
    root = legacy_ports.path_for("LOCAL_DATA") / "llm_wiki" / _vault_key()
    root.mkdir(parents=True, exist_ok=True)
    return root


def synced_root() -> Path:
    root = legacy_ports.path_for("GNOSI_CONFIG") / "llm_wiki"
    root.mkdir(parents=True, exist_ok=True)
    return root


def page_state_path(page_id: str) -> Path:
    """Return the synchronized sidecar path for one managed Brain page."""
    return synced_root() / "pages" / f"{_safe_component(page_id)}.json"


def _legacy_page_state(metadata: object) -> dict[str, object]:
    source = metadata if is_record(metadata) else {}
    state = {
        str(key): deepcopy(value)
        for key, value in source.items()
        if str(key).startswith(MANAGED_METADATA_PREFIX)
    }
    if state and "note_type" in source:
        state["note_type"] = deepcopy(source["note_type"])
    return state


def _page_cache_path() -> Path | None:
    try:
        return local_root() / llm_wiki_page_cache.CACHE_FILENAME
    except (KeyError, RuntimeError, TypeError, OSError):
        return None


def flush_page_state_cache() -> None:
    """Persist dirty sidecar cache entries to local storage for fast cold starts."""
    if _DEFER_PAGE_CACHE_FLUSH.get():
        return
    cache_path = _page_cache_path()
    if cache_path is None:
        return
    try:
        prefix = str(synced_root() / "pages")
    except (KeyError, RuntimeError, TypeError, OSError):
        prefix = ""
    llm_wiki_page_cache.flush(cache_path, _snapshot_page_state_cache, prefix=prefix)


def _snapshot_page_state_cache() -> dict[str, llm_wiki_page_cache.PageStateEntry]:
    with _LOCK:
        return dict(_PAGE_STATE_CACHE)


@contextmanager
def batch_page_state_cache() -> Iterator[None]:
    """Persist the derived cache once after a managed write or group of writes."""
    if _DEFER_PAGE_CACHE_FLUSH.get():
        yield
        return
    token = _DEFER_PAGE_CACHE_FLUSH.set(True)
    try:
        yield
    finally:
        _DEFER_PAGE_CACHE_FLUSH.reset(token)
        flush_page_state_cache()


def _read_page_state(path: Path) -> dict[str, object]:
    cache_path = _page_cache_path()
    if cache_path is not None:
        with _LOCK:
            llm_wiki_page_cache.load_into(cache_path, _PAGE_STATE_CACHE)
    try:
        stat = path.stat()
    except OSError:
        with _LOCK:
            removed = _PAGE_STATE_CACHE.pop(str(path), None)
        if removed is not None and cache_path is not None:
            llm_wiki_page_cache.mark_dirty(cache_path)
        return {}
    cache_key = str(path)
    signature = (stat.st_mtime_ns, stat.st_size)
    with _LOCK:
        cached = _PAGE_STATE_CACHE.get(cache_key)
    if cached and cached[:2] == signature:
        return deepcopy(cached[2])
    payload = _read_json(path)
    raw_state = payload.get("metadata") if isinstance(payload, dict) else None
    state: dict[str, object] = raw_state if isinstance(raw_state, dict) else {}
    clean_state = {str(key): deepcopy(value) for key, value in state.items()}
    with _LOCK:
        _PAGE_STATE_CACHE[cache_key] = (*signature, clean_state)
    if cache_path is not None and llm_wiki_page_cache.mark_dirty(cache_path):
        flush_page_state_cache()
    return deepcopy(clean_state)


def load_page_state(
    page_id: str,
    legacy_metadata: object = None,
    *,
    state_directory: Path | None = None,
) -> dict[str, object]:
    """Load managed metadata, falling back to legacy Markdown frontmatter."""
    try:
        path = (
            state_directory / "pages" / f"{_safe_component(page_id)}.json"
            if state_directory is not None else page_state_path(page_id)
        ) if page_id else None
        stored = _read_page_state(path) if path is not None else {}
    except (KeyError, RuntimeError, TypeError):
        stored = {}
    return {**_legacy_page_state(legacy_metadata), **stored}


def merge_page_metadata(
    metadata: object,
    page_id: str = "",
    *,
    state_directory: Path | None = None,
) -> PageMetadata:
    """Overlay synchronized managed state onto portable page metadata."""
    merged = deepcopy(metadata) if is_record(metadata) else {}
    resolved_id = str(page_id or merged.get("id") or "")
    if resolved_id:
        merged.update(load_page_state(resolved_id, merged, state_directory=state_directory))
    return merged


def page_metadata(page: object) -> PageMetadata:
    """Return one page's visible metadata plus its managed sidecar state."""
    raw: object = (
        page.get("metadata") if is_record(page) else getattr(page, "metadata", None)
    ) or {}
    page_id = (page.get("id") if is_record(page) else getattr(page, "id", "")) or get_value(
        raw, "id"
    )
    return merge_page_metadata(raw, str(page_id or ""))


def index_page_metadata(page: object) -> PageMetadata:
    """Return registry metadata plus local/cached managed state, without cloud reads."""
    from backend.platform.files.coordinated import is_cloud_placeholder

    raw = (get_value(page, "metadata") if is_record(page) else getattr(page, "metadata", None)) or {}
    metadata = deepcopy(raw) if is_record(raw) else {}
    page_id = str((get_value(page, "id") if is_record(page) else getattr(page, "id", "")) or metadata.get("id") or "")
    if not page_id:
        return metadata
    path = page_state_path(page_id)
    try:
        info = path.stat()
    except FileNotFoundError:
        return metadata
    except OSError as exc:
        raise MetadataUnavailable.from_oserror(path, exc) from exc
    if is_cloud_placeholder(path, info):
        cache_path = _page_cache_path()
        with _LOCK:
            if cache_path is not None:
                llm_wiki_page_cache.load_into(cache_path, _PAGE_STATE_CACHE)
            cached = _PAGE_STATE_CACHE.get(str(path))
            if cached and cached[:2] == (info.st_mtime_ns, info.st_size):
                metadata.update(deepcopy(cached[2]))
                return metadata
        raise MetadataUnavailable(path=path)
    metadata.update(_read_page_state(path))
    return metadata


def page_metadata_batch(pages: list[object]) -> list[PageMetadata]:
    """Load page metadata concurrently while preserving caller contextvars."""
    if len(pages) <= 4:
        return [page_metadata(page) for page in pages]
    with ThreadPoolExecutor(max_workers=min(16, len(pages))) as pool:
        futures = [
            pool.submit(copy_context().run, page_metadata, page)
            for page in pages
        ]
        return [future.result() for future in futures]


def prepare_managed_markdown(metadata: PageMetadata) -> PageMetadata:
    """Persist managed state before returning portable frontmatter."""
    return _prepare_managed_markdown(metadata)


def _page_state_lock(page_id: str) -> threading.RLock:
    return _PAGE_STATE_LOCKS[hash(_safe_component(page_id)) % len(_PAGE_STATE_LOCKS)]


def _prepare_managed_markdown(
    metadata: PageMetadata,
    before_write: Callable[[Path, dict[str, object]], None] | None = None,
) -> PageMetadata:
    portable = deepcopy(metadata)
    page_id = str(portable.get("id") or "")
    if not page_id:
        return portable
    legacy_state = _legacy_page_state(portable)
    with _page_state_lock(page_id):
        stored_state = load_page_state(page_id)
        if not legacy_state and not stored_state:
            return portable
        state = {**stored_state, **legacy_state}
        if state != stored_state or json.dumps(state) != json.dumps(stored_state):
            path = page_state_path(page_id)
            payload = {"version": PAGE_STATE_VERSION, "page_id": page_id, "metadata": state}
            if before_write is not None:
                before_write(path, payload)
            _persist_page_state(path, state, payload)

    for key in list(portable):
        if str(key).startswith(MANAGED_METADATA_PREFIX):
            portable.pop(key, None)
    portable.pop("note_type", None)
    return portable


def _file_revision(path: Path) -> tuple[int, int, int, int, int] | None:
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    return stat.st_dev, stat.st_ino, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size


@contextmanager
def managed_markdown_write(path: Path, metadata: PageMetadata) -> Iterator[PageMetadata]:
    """Stage the sidecar durably first and undo it if Markdown did not commit."""
    page_id = str(metadata.get("id") or "")
    if not page_id:
        yield _prepare_managed_markdown(metadata)
        return
    sidecar: Path | None = None
    before_markdown = before_sidecar = None
    original: bytes | None = None
    attempted: dict[str, object] = {}

    def snapshot(candidate: Path, payload: dict[str, object]) -> None:
        nonlocal sidecar, before_markdown, before_sidecar, original, attempted
        before_markdown = _file_revision(path)
        before_sidecar = _file_revision(candidate)
        original = read_metadata_bytes(candidate) if before_sidecar is not None else None
        sidecar = candidate
        attempted = payload

    with batch_page_state_cache(), _page_state_lock(page_id):
        try:
            yield _prepare_managed_markdown(metadata, snapshot)
        except BaseException as error:
            try:
                # The Markdown writer replaces atomically. If a cancellation or
                # exception follows that replace, its new sidecar is still valid.
                if sidecar is not None and _file_revision(path) == before_markdown:
                    changed = _file_revision(sidecar)
                    if changed is not None and changed != before_sidecar:
                        expected = json.dumps(attempted, indent=2, ensure_ascii=False).encode("utf-8")
                        # A sync client may already have installed another version.
                        if read_metadata_bytes(sidecar) == expected:
                            try:
                                if original is None:
                                    sidecar.unlink()
                                else:
                                    safe_write_bytes(sidecar, original)
                            finally:
                                with _LOCK:
                                    _PAGE_STATE_CACHE.pop(str(sidecar), None)
                                _page_state_changed()
            except Exception as rollback_error:
                error.add_note(f"Could not restore managed state for {path}: {rollback_error}")
            raise


def _persist_page_state(path: Path, state: dict[str, object], payload: dict[str, object]) -> None:
    safe_write_json(path, payload, indent=2, ensure_ascii=False)
    try:
        stat = path.stat()
        with _LOCK:
            _PAGE_STATE_CACHE[str(path)] = (stat.st_mtime_ns, stat.st_size, deepcopy(state))
    except OSError:
        with _LOCK:
            _PAGE_STATE_CACHE.pop(str(path), None)
    _page_state_changed()


def _page_state_changed() -> None:
    cache_path = _page_cache_path()
    if cache_path is not None:
        llm_wiki_page_cache.mark_dirty(cache_path)
        flush_page_state_cache()


def _job_path(job_id: str) -> Path:
    return local_root() / "jobs" / f"{_safe_component(job_id)}.json"


def _latest_path(source_table_id: str, resource_id: str) -> Path:
    return (
        local_root()
        / "latest"
        / _safe_component(source_table_id)
        / f"{_safe_component(resource_id)}.json"
    )


def create_job(source_table_id: str, resource_id: str, *, queue_token: str = "") -> dict[str, object]:
    """Create and persist a running job, enforcing one worker per resource."""
    key = (str(source_table_id), str(resource_id))
    with _LOCK:
        running_id = _RUNNING_BY_RESOURCE.get(key)
        if running_id:
            return deepcopy(_JOBS[running_id])
        now = time.time()
        job: dict[str, object] = {
            "job_id": queue_token or str(uuid.uuid4()),
            "source_table_id": key[0],
            "resource_id": key[1],
            "running": True,
            "phase": "reading",
            "progress": 0,
            "origins_total": 0,
            "origins_done": 0,
            "chunks_total": 0,
            "chunks_done": 0,
            "pages_touched": 0,
            "created": [],
            "updated": [],
            "model": None,
            "warnings": [],
            "error": None,
            "started_at": now,
            "updated_at": now,
            "finished_at": None,
        }
        job_id = str(job["job_id"])
        _JOBS[job_id] = job
        _RUNNING_BY_RESOURCE[key] = job_id
        _persist_job(job)
        return deepcopy(job)


def _persist_job(job: dict[str, object]) -> None:
    job_path = _job_path(str(job["job_id"]))
    job_path.parent.mkdir(parents=True, exist_ok=True)
    safe_write_json(job_path, job, indent=2, ensure_ascii=False)
    latest = _latest_path(str(job["source_table_id"]), str(job["resource_id"]))
    latest.parent.mkdir(parents=True, exist_ok=True)
    safe_write_json(
        latest,
        {"job_id": job["job_id"], "updated_at": job.get("updated_at")},
        indent=2,
        ensure_ascii=False,
    )


def update_job(job_id: str, **fields: object) -> dict[str, object]:
    with _LOCK:
        job = _JOBS.get(job_id) or _read_json(_job_path(job_id))
        if not isinstance(job, dict) or not job.get("job_id"):
            raise KeyError(job_id)
        job.update(fields)
        job["updated_at"] = time.time()
        _JOBS[job_id] = job
        _persist_job(job)
        return deepcopy(job)


def finish_job(
    job_id: str, *, phase: str, error: Optional[str] = None, **fields: object
) -> dict[str, object]:
    fields.update(
        {
            "running": False,
            "phase": phase,
            "error": error,
            "finished_at": time.time(),
            "progress": 100 if phase == "done" else fields.get("progress", 100),
        }
    )
    job = update_job(job_id, **fields)
    key = (str(job.get("source_table_id")), str(job.get("resource_id")))
    with _LOCK:
        if _RUNNING_BY_RESOURCE.get(key) == job_id:
            _RUNNING_BY_RESOURCE.pop(key, None)
    return job


def is_running(source_table_id: str, resource_id: str) -> bool:
    with _LOCK:
        return (str(source_table_id), str(resource_id)) in _RUNNING_BY_RESOURCE


def get_job_status(identifier: str, source_table_id: str = "") -> dict[str, object]:
    """Return a job by id or the latest job for a resource id.

    A persisted job left as ``running`` by a previous backend process is
    exposed as ``partial`` so the UI can explicitly resume/reprocess it.
    """
    wanted = str(identifier or "").strip()
    with _LOCK:
        job = deepcopy(_JOBS.get(wanted)) if wanted in _JOBS else None
        if job is None and wanted:
            # Pollers retain the job id across backend restarts. The in-memory
            # cache is empty then, but the durable job still owns its status.
            persisted = _string_record(_read_json(_job_path(wanted)))
            if (
                persisted is not None
                and persisted.get("job_id") == wanted
                and (
                    not source_table_id
                    or persisted.get("source_table_id") == source_table_id
                )
            ):
                job = persisted
        if job is None and source_table_id:
            latest = _read_json(_latest_path(source_table_id, wanted))
            job_id = str(latest.get("job_id") or "") if is_record(latest) else ""
            job = (
                deepcopy(_JOBS[job_id])
                if job_id in _JOBS
                else _string_record(_read_json(_job_path(job_id)))
            )
        if job is None:
            # Compatibility lookup for the old status/{resource_id} endpoint.
            latest_dir = local_root() / "latest"
            if latest_dir.exists():
                for candidate in latest_dir.glob(f"*/{_safe_component(wanted)}.json"):
                    latest = _read_json(candidate)
                    job_id = str(latest.get("job_id") or "") if is_record(latest) else ""
                    candidate_job = _string_record(_read_json(_job_path(job_id)))
                    if candidate_job is not None and (
                        job is None
                        or float_value(candidate_job.get("updated_at") or 0)
                        > float_value(job.get("updated_at") or 0)
                    ):
                        job = candidate_job
        if not job:
            return {"resource_id": wanted, "running": False, "phase": "idle", "progress": 0}
        key = (str(job.get("source_table_id")), str(job.get("resource_id")))
        if job.get("running") and _RUNNING_BY_RESOURCE.get(key) != job.get("job_id"):
            job = {
                **job,
                "running": False,
                "phase": "partial",
                "error": job.get("error")
                or "The previous backend process stopped before the job finished.",
            }
        from backend.domains.llm_wiki.reading_quality import REVIEW_QUALITY_VERSION
        # A failed synthesis-only retry does not undo the earlier publication.
        # Keep its failure visible while reusing the original retry safeguards.
        reading_plan = _string_record(job.get("reading_plan"))
        if job.get("phase") in {"partial", "error"} and (
            (reading_plan and reading_plan.get("synthesis_only") is True)
            or _has_prior_partial_publication(job)
        ):
            job = {**job, "published_with_warnings": True, "reviewed": False}
        stale_review = (job.get("reading_engine") == "semantic"
                        and job.get("quality_review_version") != REVIEW_QUALITY_VERSION)
        if (job.get("phase") == "done" and job.get("published_with_warnings") is not True
                and (job.get("quality_status") == "needs_review" or stale_review)):
            # Older offline publications recorded the explicit decision only in
            # the writing checkpoint. Preserve their audit and pending review.
            checkpoint = _string_record(load_checkpoint(str(job["job_id"]), "reduced-plan"))
            plan = _string_record(checkpoint.get("plan")) if checkpoint else None
            if plan and plan.get("operator_published") is True and plan.get("reviewed") is False:
                return deepcopy({**job, "published_with_warnings": True, "reviewed": False})
            # Older jobs finished writing but still failed acceptance. Expose
            # the existing resumable state everywhere (UI, estimate and worker)
            # without rewriting their audit record or creating a fresh budget.
            job = {**job, "phase": "partial", "quality_status": "needs_review", "reviewed": False}
        return deepcopy(job)


def _has_prior_partial_publication(job: dict[str, object]) -> bool:
    """The failed attempt does not erase a publication in the same lineage."""
    lineage = job.get("resume_lineage")
    table, resource = job.get("source_table_id"), job.get("resource_id")
    if not lineage or not isinstance(table, str) or not isinstance(resource, str):
        return False
    manifest = load_manifest(table, resource)
    published_id = manifest.get("last_job_id")
    if (manifest.get("published_with_warnings") is not True
            or not isinstance(published_id, str) or not published_id
            or published_id == job.get("job_id")):
        return False
    publication = _string_record(_read_json(_job_path(published_id)))
    return bool(
        publication
        and publication.get("job_id") == published_id
        and publication.get("source_table_id") == table
        and publication.get("resource_id") == resource
        and publication.get("resume_lineage") == lineage
        and publication.get("phase") == "done"
        and 0 < float_value(publication.get("finished_at") or 0) <= float_value(job.get("started_at") or 0)
    )


def resource_budget_ids(source_table_id: str, resource_id: str) -> tuple[str, ...]:
    """Include earlier independent processing lineages of this row in its vault."""
    budgets: set[str] = set()
    for path in (local_root() / "jobs").glob("*.json"):
        job = _string_record(_read_json(path))
        if job and job.get("source_table_id") == source_table_id and job.get("resource_id") == resource_id:
            if isinstance(identifier := job.get("budget_id"), str) and identifier:
                budgets.add(identifier)
    return tuple(sorted(budgets))


def resume_checkpoint_jobs(job_id: str) -> list[str]:
    """Find interrupted checkpoints in the same resource and restart lineage.

    Legacy jobs have no lineage, so compatible historical checkpoints remain
    eligible. New forced restarts establish a boundary that resumes cannot cross.
    The reader additionally checks the exact source/runtime identity.
    """
    previous = get_job_status(job_id)
    lineage = previous.get("resume_lineage")
    candidates = [job_id]
    for path in (local_root() / "jobs").glob("*.json"):
        candidate = get_job_status(path.stem)
        if (candidate.get("source_table_id") == previous.get("source_table_id")
                and candidate.get("resource_id") == previous.get("resource_id")
                and candidate.get("phase") in {"partial", "error"}
                and candidate.get("resume_lineage") == lineage
                and path.stem != job_id):
            candidates.append(path.stem)
    return candidates


def save_checkpoint(job_id: str, name: str, payload: object) -> Path:
    path = local_root() / "checkpoints" / _safe_component(job_id) / f"{_safe_component(name)}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if name == "semantic-state":
        from backend.services.reading_checkpoint_codec import pack
        safe_write_json(path, pack(payload), indent=None, separators=(",", ":"), ensure_ascii=False)
    else:
        safe_write_json(path, payload, indent=2, ensure_ascii=False)
    return path


def load_checkpoint(job_id: str, name: str) -> object:
    payload = _read_json(
        local_root() / "checkpoints" / _safe_component(job_id) / f"{_safe_component(name)}.json"
    )
    if name == "semantic-state":
        from backend.services.reading_checkpoint_codec import unpack
        return unpack(payload)
    return payload


def save_snapshot(
    source_table_id: str,
    resource_id: str,
    origin: dict[str, object],
) -> dict[str, object]:
    """Persist normalized evidence and return its stable snapshot descriptor."""
    stable_payload = {
        "kind": origin.get("kind"),
        "source_identity": origin.get("source_identity"),
        "label": origin.get("label"),
        "source_url": origin.get("source_url"),
        "content_hash": origin.get("content_hash"),
        "segments": origin.get("segments") or [],
    }
    raw = json.dumps(stable_payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    snapshot_id = hashlib.sha256(raw).hexdigest()
    path = (
        synced_root()
        / "sources"
        / _safe_component(source_table_id)
        / _safe_component(resource_id)
        / f"{snapshot_id}.json"
    )
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        safe_write_json(
            path,
            {
                "snapshot_id": snapshot_id,
                "source_table_id": source_table_id,
                "resource_id": resource_id,
                "captured_at": time.time(),
                **stable_payload,
            },
            indent=2,
            ensure_ascii=False,
        )
    return {
        "snapshot_id": snapshot_id,
        "kind": origin.get("kind"),
        "label": origin.get("label"),
        "source_url": origin.get("source_url"),
        "content_hash": origin.get("content_hash"),
    }


def manifest_path(source_table_id: str, resource_id: str) -> Path:
    return (
        synced_root()
        / "manifests"
        / _safe_component(source_table_id)
        / f"{_safe_component(resource_id)}.json"
    )


def load_manifest(source_table_id: str, resource_id: str) -> dict[str, object]:
    data = _read_json(manifest_path(source_table_id, resource_id))
    return data if isinstance(data, dict) else {}


def processed_resources(source_table_ids: list[str]) -> dict[str, dict[str, object]]:
    """Return manifest-backed processed timestamps grouped by source table."""
    out: dict[str, dict[str, object]] = {}
    manifests_root = synced_root() / "manifests"
    for source_table_id in source_table_ids:
        table_items: dict[str, object] = {}
        table_root = manifests_root / _safe_component(source_table_id)
        for path in table_root.glob("*.json") if table_root.exists() else []:
            manifest = _read_json(path)
            resource_id = str(manifest.get("resource_id") or "") if is_record(manifest) else ""
            if resource_id:
                table_items[resource_id] = get_value(manifest, "updated_at")
        out[str(source_table_id)] = table_items
    return out


def resource_statuses(source_table_ids: list[str]) -> dict[str, dict[str, dict[str, object]]]:
    """Return the latest durable job summary for each configured resource."""
    out: dict[str, dict[str, dict[str, object]]] = {}
    latest_root = local_root() / "latest"
    for source_table_id in source_table_ids:
        table_items: dict[str, dict[str, object]] = {}
        table_root = latest_root / _safe_component(source_table_id)
        for path in table_root.glob("*.json") if table_root.exists() else []:
            latest = _read_json(path)
            job_id = str(latest.get("job_id") or "") if is_record(latest) else ""
            status = get_job_status(job_id) if job_id else {}
            resource_id = str(status.get("resource_id") or "")
            if resource_id:
                table_items[resource_id] = status
        out[str(source_table_id)] = table_items
    return out


def save_manifest(source_table_id: str, resource_id: str, manifest: dict[str, object]) -> None:
    path = manifest_path(source_table_id, resource_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    safe_write_json(path, manifest, indent=2, ensure_ascii=False)


def load_source_snapshot(source_table: str, resource: str, snapshot_id: str) -> dict[str, object]:
    """Read one resource-owned, immutable snapshot without enumerating other works."""
    path = (synced_root() / "sources" / _safe_component(source_table)
            / _safe_component(resource) / f"{_safe_component(snapshot_id)}.json")
    payload = _read_json(path)
    if (not isinstance(payload, dict) or payload.get("resource_id") != resource
            or payload.get("snapshot_id") != snapshot_id or payload.get("source_table_id") != source_table):
        return {}
    return payload


def load_evidence(
    resource_id: str, snapshot_id: str, segment_id: str
) -> Optional[dict[str, object]]:
    """Resolve a citation without trusting a client-supplied filesystem path."""
    wanted_resource = _safe_component(resource_id)
    wanted_snapshot = _safe_component(snapshot_id)
    base = synced_root() / "sources"
    if not base.exists():
        return None
    for path in base.glob(f"*/{wanted_resource}/{wanted_snapshot}.json"):
        payload = _read_json(path)
        if not isinstance(payload, dict):
            continue
        segment = next(
            (
                item
                for item in payload.get("segments") or []
                if isinstance(item, dict) and str(item.get("id") or "") == str(segment_id)
            ),
            None,
        )
        if segment:
            return {
                "snapshot_id": payload.get("snapshot_id"),
                "resource_id": payload.get("resource_id"),
                "kind": payload.get("kind"),
                "label": payload.get("label"),
                "source_url": payload.get("source_url"),
                "segment": segment,
            }
    return None


def _read_json(path: Path) -> object:
    if not path or not path.exists():
        return None
    try:
        return json.loads(read_metadata_text(path, encoding="utf-8"))
    except MetadataUnavailable:
        raise
    except Exception:
        return None
