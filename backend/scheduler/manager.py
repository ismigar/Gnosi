"""Manage scheduled tasks using APScheduler."""

import json
import os
import threading
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from functools import partial
from typing import Any, Callable, TextIO, cast

from backend.utils.metadata_io import MetadataUnavailable, read_metadata_text
from backend.services import podcast_episode as episodes
from backend.config.app_config import load_params
from backend.data.management_db import get_mgmt_session
from backend.models.scheduler import TaskExecutionHistory
from backend.scheduler import task_handlers as scheduler_task_handlers
from backend.scheduler.bounded_executor import SchedulerExecutionRuntime
from backend.scheduler.contracts import ScheduledTask, TaskSpec
from backend.scheduler import execution
from backend.scheduler.startup_policy import wait_before_automatic_dispatch
from backend.services.agent_execution_models import ExecutionScope
from backend.services.agent_execution_scope import run_personal_schedule
from backend.utils.open_values import get_value, iterable_values

class SchedulerManager:
    """Manage persisted scheduled background tasks."""

    AVAILABLE_TASKS: dict[str, TaskSpec] = {
        "refresh_model_parameters": {
            "description": "Refresh verified model parameter counts from official sources",
            "default_interval": 1440, "default_enabled": True, "quiet": True,
        },
        "fetch_feeds": {
            "description": "Fetch RSS/YouTube feeds",
            "default_interval": 120,
        },
        "fetch_newsletters": {
            "description": "Fetch POP3 newsletters",
            "default_interval": 180,
        },
        "generate_podcast": {
            "description": "Generate daily podcast from unread articles",
            "default_interval": 1440,
        },
        "system_maintenance": {
            "description": "System maintenance (application log and memory cache)",
            "default_interval": 1440,
        },
        "llm_wiki_maintenance": {
            "description": "Rebuild LLM Wiki indexes and run deterministic checks",
            "default_interval": 1440,
            "quiet": True,
        },
        "academic_repository_sync": {
            "description": "Queue incremental academic repository synchronizations",
            "default_interval": 1440,
            "default_enabled": True,
            "quiet": True,
        },
        "academic_review_updates": {
            "description": "Queue due saved literature review searches",
            "default_interval": 1440,
            "default_enabled": True,
            "quiet": True,
        },
        "update_analytics": {
            "description": "Update statistics",
            "default_interval": 60,
        },
        "suggest_connections": {
            "description": "Analyze connections between notes",
            "default_interval": 300,
        },
        "fetch_calendar": {
            "description": "Calendar token verification",
            "default_interval": 60,
        },
        "fetch_mail": {
            "description": "Mail synchronization (Gmail, IMAP)",
            "default_interval": 30,
        },
        "fetch_contacts": {
            "description": "Account synchronization (Google, CardDAV)",
            "default_interval": 1440,
        },
        "update_memories": {
            "description": "General memory update (graph and connections)",
            "default_interval": 1440,
        },
        "purge_trash": {
            "description": "Empty the Vault trash (entries older than 90 days)",
            "default_interval": 1440,
        },
        "publish_scheduled_social": {
            "description": "Publish due scheduled social posts",
            "default_interval": 5,
        },
        "materialize_view_snapshots": {
            "description": "Materialize view snapshots into Markdown for portable migration",
            "default_interval": 1440,
        },
        "meeting_reminders": {
            "description": "Upcoming meeting reminders with an AI agenda",
            "default_interval": 1,  # every minute
            "quiet": True,
        },
        "calendar_appointment_alerts": {
            "description": "Explicit reminders for local calendar appointments",
            "default_interval": 1,
            "default_enabled": True,
            "quiet": True,
        },
        "task_reminders": {
            "description": "Upcoming Vault task due-date and reminder notifications",
            "default_interval": 5,
            "default_enabled": True,
            "quiet": True,
        },
        "run_capability_automations": {
            "description": "Run due governed capability automations",
            "default_interval": 1,
            "default_enabled": True,
            "quiet": True,
        },
    }

    TASK_PLUGIN_REQUIREMENTS: dict[str, tuple[str, ...]] = {
        "refresh_model_parameters": ("ai-platform",),
        "fetch_feeds": ("feeds-reader",),
        "fetch_newsletters": ("feeds-reader",),
        "generate_podcast": ("feeds-reader", "ai-platform"),
        "llm_wiki_maintenance": ("llm-wiki", "ai-platform"),
        "suggest_connections": ("ai-platform",),
        "fetch_calendar": ("calendar",),
        "fetch_mail": ("mail",),
        "fetch_contacts": ("contacts",),
        "update_memories": ("ai-platform",),
        "publish_scheduled_social": ("social-publishing",),
        "calendar_appointment_alerts": ("calendar",),
        "meeting_reminders": ("calendar", "ai-platform"),
        "run_capability_automations": ("automations", "ai-platform"),
    }
    def __init__(self) -> None:
        try:
            cfg = load_params(strict_env=False)
            paths = cfg.paths
            self._language = getattr(cfg, "settings", {}).get("language", "en")
        except MetadataUnavailable as error:
            self._language = "en"
            from backend.config.paths_config import get_paths
            vault = error.path.parent.parent if error.path and error.path.parent.name == ".gnosi" else None
            paths = get_paths({"vault": str(vault)} if vault else None)
        self.config_path = paths.get("SCHEDULER")
        self._podcast_vault = paths.get("VAULT")

        # The local mirror remains readable when a cloud-backed vault is dataless.
        local_data = paths.get("LOCAL_DATA")
        self.local_mirror_path = (
            local_data / "system" / "scheduler_config.local.json" if local_data else None
        )

        for p in (self.config_path, self.local_mirror_path):
            if p:
                try:
                    p.parent.mkdir(parents=True, exist_ok=True)
                except Exception:
                    pass

        self._tasks: dict[str, ScheduledTask] = {}
        self._running = False
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._execution = SchedulerExecutionRuntime()
        self._lifecycle_lock = threading.Lock()
        self._lock_file: TextIO | None = None
        self._degraded = False

        self._load_config()

    @staticmethod
    def _try_read_tasks(path: Path | None) -> dict[str, Any] | None:
        """Reads and parses a task config file.

        Returns the dict {name: task_data} if the file exists, is readable, and
        contains tasks; None in any other case (nonexistent, empty,
        dataless/online-only, corrupt JSON). Retries a few times
        because OneDrive often serves an online-only file only on the 2nd attempt.

        """
        if not path or not path.exists():
            return None
        import time as _time

        for attempt in range(3):
            try:
                data = json.loads(read_metadata_text(path))
                tasks = data.get("tasks", {})
                return tasks or None  # Valid JSON but no tasks -> empty
            except MetadataUnavailable:
                return None
            except Exception:
                _time.sleep(0.5 * (attempt + 1))  # short backoff for dataless
        return None
    def _reconcile_available_tasks(self) -> bool:
        """Removes obsolete tasks and adds new ones from AVAILABLE_TASKS.

        Returns True if any change occurred."""
        updated = False
        for task_name in list(self._tasks.keys()):
            if task_name not in self.AVAILABLE_TASKS:
                del self._tasks[task_name]
                updated = True
        for name, config in self.AVAILABLE_TASKS.items():
            if name not in self._tasks:
                self._tasks[name] = ScheduledTask(
                    name=name,
                    description=config["description"],
                    interval_minutes=config["default_interval"],
                    enabled=bool(config.get("default_enabled", False)),
                )
                updated = True
        return updated
    def _load_config(self) -> None:
        """Loads the scheduler config resiliently.

        Preference order:
          1. Vault file (`.gnosi/`, synced across machines).
          2. Local mirror (`local_data/`, always readable, immune to OneDrive).
          3. IN-MEMORY defaults — only if no source exists.

        CRITICAL: if the vault file EXISTS but currently cannot be read
        (online-only/dataless/corrupt), we NEVER initialize it with defaults or
        overwrite it. This way the user's config is never lost due to a
        transient OneDrive issue — previously, this was the path that used to empty the
        scheduler (see directive scheduler_config_resilience).

        """
        from backend.config.logger_config import get_logger

        log = get_logger(__name__)

        tasks = self._try_read_tasks(self.config_path)
        source = "vault"
        if tasks is None:
            tasks = self._try_read_tasks(self.local_mirror_path)
            source = "mirror local"

        if tasks is not None:
            if source == "mirror local" and self.config_path and self.config_path.exists():
                self._degraded = True
            for name, task_data in tasks.items():
                try:
                    self._tasks[name] = ScheduledTask(**task_data)
                except Exception:
                    pass  # ignores unknown keys / old formats
            self._reconcile_available_tasks()
            log.info(f"⏰ Scheduler: configuration loaded from {source} ({len(self._tasks)} tasks)")
            # We don't rewrite the vault at startup (avoids churn/conflicts from
            # OneDrive); we only refresh the local mirror with what we read.
            self._save_mirror()
            return

        vault_exists = bool(self.config_path and self.config_path.exists())
        mirror_exists = bool(self.local_mirror_path and self.local_mirror_path.exists())
        if vault_exists or mirror_exists:
            log.error(
                "❌ Scheduler: the configuration file exists but is unreadable "
                "(online-only or corrupted). Degraded mode: using in-memory defaults; "
                "no file will be overwritten."
            )
            self._degraded = True
            self._init_default_tasks(persist=False)
        else:
            log.info("⏰ Scheduler: no configuration found; creating defaults.")
            self._init_default_tasks(persist=True)
    def _init_default_tasks(self, persist: bool = True) -> None:
        """Initialize with default tasks (all disabled).

        `persist=False` leaves the defaults in memory only — used in degraded
        mode to avoid overwriting an existing but unreadable file.

        """
        for name, config in self.AVAILABLE_TASKS.items():
            self._tasks[name] = ScheduledTask(
                name=name,
                description=config["description"],
                interval_minutes=config["default_interval"],
                enabled=bool(config.get("default_enabled", False)),
            )
        if persist:
            self._save_config()

    def _save_config(self) -> None:
        """Persists the config to the vault and ALWAYS to the local mirror.

        In degraded mode we do NOT write to the vault (we preserve the existing file
        that we currently cannot read), but we do write the local mirror so the current
        session doesn't lose the changes.

        """
        from backend.utils.safe_io import safe_write_json

        data = {"tasks": {name: asdict(task) for name, task in self._tasks.items()}}

        if self.config_path and not self._degraded:
            try:
                safe_write_json(self.config_path, data, indent=2)
            except Exception as e:
                from backend.config.logger_config import get_logger

                get_logger(__name__).error(
                    f"Failed to save scheduler config to {self.config_path}: {e}"
                )

        self._save_mirror(data)

    def _save_mirror(self, data: dict[str, Any] | None = None) -> None:
        """Writes the local mirror (always readable; immune to OneDrive)."""
        if not self.local_mirror_path:
            return
        if data is None:
            data = {"tasks": {name: asdict(task) for name, task in self._tasks.items()}}
        try:
            from backend.utils.safe_io import safe_write_json

            safe_write_json(self.local_mirror_path, data, indent=2)
        except Exception as e:
            from backend.config.logger_config import get_logger

            get_logger(__name__).warning(
                f"Failed to save scheduler mirror to {self.local_mirror_path}: {e}"
            )

    def get_tasks(self, scope: ExecutionScope | None = None) -> list[dict[str, Any]]:
        """Get all scheduled tasks."""
        return [self._public_task(task, scope) for task in self._tasks.values()]

    def get_task(self, name: str, scope: ExecutionScope | None = None) -> dict[str, Any] | None:
        """Get a specific task."""
        task = self._tasks.get(name)
        return self._public_task(task, scope) if task else None

    def _public_task(self, task: ScheduledTask, scope: ExecutionScope | None = None) -> dict[str, Any]:
        data = asdict(task)
        if task.name == "generate_podcast":
            episode = episodes.for_scope(scope)
            if episode and (episode.status in {"waiting", "running"} or task.status != "idle"
                            or (episode.status == "error" and episode.wait_reason)):
                data.update(episode.public_status())
        return data

    def start(self) -> None:
        """Start the background scheduler thread."""
        from backend.config.logger_config import get_logger

        log = get_logger(__name__)

        with self._lifecycle_lock:
            if self._running:
                log.info("⏰ SchedulerManager is already running.")
                return

        # File-based mutex: prevent multiple scheduler instances on the same
        # host from racing on the same tasks (duplicate mail fetches, racing
        # filesystem cleanups, etc.). For a multi-host deployment this would
        # need to be replaced with a distributed lock (Redis, DB advisory).
        fcntl: Any
        try:
            import fcntl as fcntl_module

            fcntl = fcntl_module
        except ImportError:
            fcntl = None  # Non-POSIX; fall back to in-process singleton only.

        # The lock lives in local_data (NOT in the vault): a flock on a file on
        # OneDrive/virtiofs is not reliably released when the process dies,
        # and every --reload left a phantom lock behind -> the loop would
        # NEVER start ("Another scheduler already holds..."). On local disk it works fine.
        lock_dir = (
            self.local_mirror_path.parent
            if self.local_mirror_path
            else (self.config_path.parent if self.config_path else None)
        )
        if fcntl and lock_dir:
            lock_path = lock_dir / ".scheduler.lock"
            try:
                self._lock_file = open(lock_path, "w")
                fcntl.flock(self._lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except (BlockingIOError, OSError):
                log.warning(
                    f"⚠️  Another scheduler already holds {lock_path}. "
                    "Skipping startup to avoid duplicate task execution."
                )
                try:
                    if self._lock_file:
                        self._lock_file.close()
                except Exception:
                    pass
                self._lock_file = None
                return

        log.info("⏰ Starting SchedulerManager background loop...")

        worker_count = max(1, int(os.getenv("GNOSI_SCHEDULER_WORKERS", "2")))
        queue_size = max(worker_count, int(os.getenv("GNOSI_SCHEDULER_QUEUE_SIZE", "8")))
        self._execution.start(max_workers=worker_count, max_queue_size=queue_size)
        self._stop_event.clear()
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        log.info("✅ SchedulerManager thread started.")

    def _run_loop(self) -> None:
        """Main scheduler loop."""
        import time
        from backend.config.logger_config import get_logger

        log = get_logger(__name__)
        if wait_before_automatic_dispatch(self._stop_event): return
        execution.recover_podcast_history()
        while self._running:
            try:
                now = datetime.now()
                for reader_episode in episodes.recoverable_reader_episodes(datetime.now(timezone.utc)):
                    if self._podcast_vault and reader_episode.vault_path == str(self._podcast_vault.resolve()):
                        continue
                    self._execution.submit("reader-podcast-" + reader_episode.run_id,
                        partial(self._run_reader_recovery, reader_episode), max_workers=2, max_queue_size=8)
                for name, task in self._tasks.items():
                    if self._is_due(task, now):
                        log.info(f"⏰ Scheduler: Triggering task '{name}'")
                        if not self.submit_task(name, automatic=True):
                            log.info(
                                "Scheduler task '%s' is already pending or capacity is full",
                                name,
                            )

            except Exception as e:
                log.error(f"❌ Error in scheduler loop: {e}")

            self._stop_event.wait(60)  # Check every minute or stop promptly.

    def _is_due(self, task: ScheduledTask, now: datetime) -> bool:
        if task.name == "generate_podcast" and self._podcast_vault:
            episode = episodes.current(self._podcast_vault)
            if episode and episode.status in {"waiting", "running"}:
                if not task.enabled and episode.source == "scheduler":
                    return False
                return episode.due(now.astimezone(timezone.utc))
            if task.enabled and task.status == "running" and episode is None:
                return True  # An interrupted pre-occurrence scheduler installation.
        if not task.enabled:
            return False
        return not task.last_run or (
            now.timestamp() - datetime.fromisoformat(task.last_run).timestamp() >= 60 * task.interval_minutes
        )

    def submit_task(self, name: str, *, automatic: bool = False) -> bool:
        """Submit a task to the scheduler-owned bounded executor."""
        if name not in self._tasks:
            raise ValueError(f"Task '{name}' not found")
        workers = max(1, int(os.getenv("GNOSI_SCHEDULER_WORKERS", "2")))
        queue_size = max(workers, int(os.getenv("GNOSI_SCHEDULER_QUEUE_SIZE", "8")))
        return self._execution.submit(
            name,
            (lambda: self.run_task_now(name, automatic=True)) if automatic else (lambda: self.run_task_now(name)),
            max_workers=workers,
            max_queue_size=queue_size,
        )

    def stop(self, *, timeout: float = 5.0) -> bool:
        """Stop scheduling and release resources without hanging application exit."""
        with self._lifecycle_lock:
            self._running = False
            self._stop_event.set()
            scheduler_thread = self._thread
            self._thread = None
        if scheduler_thread is not None:
            scheduler_thread.join(min(max(timeout, 0.0), 1.0))
        workers_stopped = self._execution.shutdown(timeout=max(0.0, timeout - 1.0))
        if self._lock_file is not None:
            try:
                self._lock_file.close()
            finally:
                self._lock_file = None
        return (scheduler_thread is None or not scheduler_thread.is_alive()) and workers_stopped

    def update_task(self, name: str, interval_minutes: float, enabled: bool) -> dict[str, Any]:
        """Update a task's configuration."""
        if name not in self._tasks:
            raise ValueError(f"Task '{name}' not found")

        task = self._tasks[name]
        task.interval_minutes = interval_minutes
        task.enabled = enabled

        self._save_config()

        return {"success": True, "task": self._public_task(task)}

    def clear_all_history(self) -> dict[str, Any]:
        """Clear the execution history of all tasks."""
        for task in self._tasks.values():
            task.last_run = None
            task.status = "idle"

        self._save_config()

        try:
            with get_mgmt_session() as db:
                db.query(TaskExecutionHistory).delete()
                db.commit()
        except Exception as _e:
            from backend.config.logger_config import get_logger

            get_logger(__name__).warning(f"Could not clear task history: {_e}")

        return {"success": True, "message": "Scheduler history cleared"}

    def run_task_now(self, name: str, *, automatic: bool = False) -> dict[str, Any]:
        """Run a task immediately."""
        if name not in self._tasks:
            raise ValueError(f"Task '{name}' not found")

        task = self._tasks[name]
        if name != "generate_podcast" or not self._podcast_vault:
            return self._run_task(task)
        from backend.services.audio_summarizer import _episode

        try:
            episode = episodes.claim(self._podcast_vault, source="scheduler" if automatic else "control", retry_terminal=not automatic,
                legacy_started_at=task.last_run if task.status == "running" else None)
        except episodes.EpisodeBusy:
            return {"success": True, "result": {"status": "running"}}
        if episode.status in {"success", "error"}:
            # A retry after the parent closed (or another daily trigger) cannot publish again.
            task.status = episode.status
            task.last_run = datetime.now().isoformat()
            self._save_config()
            return {"success": episode.status == "success", "result": {"status": episode.status}}
        token = _episode.set(episode)
        try:
            return self._run_task(task, episode)
        except MetadataUnavailable as error:
            # Setup may need a cloud file before a history entry can even be created.
            episodes.cloud_failure(episode, error)
            return {"success": False, "status": episode.status, "error": f"cloud_file_{error.reason}"}
        except BaseException:
            if episode.worker:
                episodes.finish(episode, "running")
            raise
        finally:
            _episode.reset(token)

    def _run_reader_recovery(self, pending: episodes.Episode) -> None:
        from backend.services.agent_execution_models import ExecutionScope
        from backend.services.agent_execution_scope import execution_scope
        from backend.services.audio_summarizer import _episode

        try:
            episode = episodes.claim(pending.vault_path, source="reader",
                                     scope=ExecutionScope.model_validate(pending.scope), recover_only=pending.run_id)
        except episodes.EpisodeBusy:
            return
        token = _episode.set(episode)
        try:
            with execution_scope(ExecutionScope.model_validate(episode.scope), origin="button"):
                result = self._execute_task("generate_podcast")
                self._raise_for_task_failure(result)
                episodes.finish(episode, "error" if result.get("skipped") else "success")
        except MetadataUnavailable as error:
            episodes.cloud_failure(episode, error)
        except episodes.EpisodeBusy:
            episodes.finish(episode, "running")
        except Exception:
            episodes.finish(episode, "error")
        finally:
            _episode.reset(token)

    def _run_task(self, task: ScheduledTask, episode: episodes.Episode | None = None) -> dict[str, Any]:
        task_spec = self.AVAILABLE_TASKS.get(task.name)
        return execution.run_task(task, episode, execute=self._execute_task, save_config=self._save_config,
                                  quiet=bool(task_spec and task_spec.get("quiet")), language=self._language)

    _raise_for_task_failure = staticmethod(execution.raise_for_task_failure)

    def _task_publish_scheduled_social(self) -> dict[str, Any]:
        """Publishes scheduled social posts that are already due.

        Reuses the async endpoint `process_scheduled_posts`. The job runs in a
        scheduler thread without an event loop, so `asyncio.run` is safe; if
        one were exceptionally already running, we execute it in its own thread.

        """
        import asyncio
        from fastapi import BackgroundTasks
        from backend.api.social_routes import process_scheduled_posts

        def _runner() -> dict[str, Any]:
            result = asyncio.run(process_scheduled_posts(BackgroundTasks()))
            return result.model_dump()

        try:
            return _runner()
        except RuntimeError:
            import concurrent.futures

            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
                return ex.submit(_runner).result()

    def _task_run_capability_automations(self) -> dict[str, Any]:
        """Execute the bounded snapshot of due governed automations."""
        import asyncio

        from backend.services.capability_automations import run_due_automations

        return asyncio.run(run_due_automations())

    def _execute_task(self, name: str) -> dict[str, Any]:
        """Execute a specific task."""
        from backend.api.vault_routes import _load_plugins_state
        from backend.services import builtin_plugins

        return scheduler_task_handlers.execute_task(
            self,
            name,
            _load_plugins_state,
            builtin_plugins.is_enabled,
        )

    def _task_purge_trash(self) -> dict[str, Any]:
        """Purges Vault trash entries older than 90 days.

        The logic lives in `backend/api/vault_routes.py::purge_expired_trash`
        because it shares helpers with the HTTP endpoints.

        """
        from backend.api.vault_routes import purge_expired_trash

        callback = cast(Callable[[], dict[str, Any]], purge_expired_trash)
        return callback()

    def _task_materialize_view_snapshots(self) -> dict[str, Any]:
        """Materializes view snapshots into the markdown across the whole vault
        so the migration is real (views = tables/lists navigable without
        Gnosi). Only rewrites pages with a stale snapshot.

        The logic lives in `backend/api/vault_routes.py::refresh_view_snapshots`
        because it shares the snapshot helpers.

        """
        from backend.api.vault_routes import refresh_view_snapshots

        callback = cast(Callable[[], dict[str, Any]], refresh_view_snapshots)
        return callback()

    def _task_meeting_reminders(self) -> dict[str, Any]:
        """Scans upcoming meetings and sends alerts with an AI-generated agenda.

        The logic lives in `backend/services/meeting_reminders.py`. "quiet" task:
        runs every minute and does NOT emit start/finish notifications.

        """
        from backend.services.meeting_reminders import scan_and_notify

        return dict(run_personal_schedule(scan_and_notify))

    def _task_calendar_appointment_alerts(self) -> dict[str, Any]:
        from backend.services.calendar_appointment_alerts import scan_and_notify_appointments

        return dict(run_personal_schedule(scan_and_notify_appointments))

    def _task_task_reminders(self) -> dict[str, Any]:
        """Scan Vault tasks with timed due/reminder fields and notify once per occurrence."""
        from backend.services.task_reminders import scan_and_notify_tasks

        return dict(run_personal_schedule(scan_and_notify_tasks))

    def _task_fetch_mail(self) -> dict[str, Any]:
        """Sync mail from all configured accounts (Gmail + IMAP)."""
        return scheduler_task_handlers.fetch_mail()

    def _task_fetch_contacts(self) -> dict[str, Any]:
        """Fetch Contacts from all configured accounts."""
        return scheduler_task_handlers.fetch_contacts()

    def _task_fetch_feeds(self) -> dict[str, Any]:
        """Fetch RSS/YouTube feeds and store new articles."""
        from backend.services.feed_ingester import fetch_and_store_feeds

        count = fetch_and_store_feeds()
        return {"new_articles": int(count or 0)}

    def _task_fetch_newsletters(self) -> dict[str, Any]:
        """Fetch POP3 newsletters and store new articles."""
        from backend.services.mail_ingester import fetch_and_store_newsletters

        count = fetch_and_store_newsletters()
        return {"new_articles": int(count or 0)}

    def _task_generate_podcast(self) -> dict[str, Any]:
        """Generate the daily podcast from unread articles."""
        from backend.services.audio_summarizer import generate_scheduled_podcast

        return generate_scheduled_podcast()

    def _task_llm_wiki_maintenance(self) -> dict[str, Any]:
        """Rebuild managed Brain indexes without invoking an LLM."""
        from backend.api.vault_routes import _llm_wiki_enabled, _load_plugins_state
        from backend.services import llm_wiki_config, llm_wiki_index_jobs, llm_wiki_indices, llm_wiki_lint

        is_enabled = _llm_wiki_enabled
        load_plugins_state = _load_plugins_state
        if not is_enabled(load_plugins_state()):
            return {"skipped": True, "reason": "plugin_disabled"}
        config = llm_wiki_config.load_config()
        brain_table_id = str(config.get("brain_table_id") or "")
        if not brain_table_id:
            return {"skipped": True, "reason": "brain_not_configured"}
        pending_retry = llm_wiki_index_jobs.retry_pending_indexes(brain_table_id, config)
        if pending_retry is not None:
            return {"indexes": pending_retry, "lint": {"note_count": 0, "counts": {}, "index_retry_only": True}}
        source_ids = [
            str(get_value(item, "table_id") or "")
            for item in iterable_values(config.get("source_tables") or [])
            if get_value(item, "table_id")
        ]
        return {
            "indexes": llm_wiki_indices.rebuild_indexes(brain_table_id, config),
            "lint": llm_wiki_lint.run_lint(brain_table_id, source_ids),
        }

    def _task_academic_repository_sync(self) -> dict[str, Any]:
        """Queue due incremental OAI harvests without blocking the scheduler."""
        from backend.scheduler.literature_tasks import queue_due_repository_syncs

        return queue_due_repository_syncs()

    def _task_academic_review_updates(self) -> dict[str, Any]:
        """Queue due saved review strategies without blocking the scheduler."""
        from backend.scheduler.literature_tasks import queue_due_review_updates

        return queue_due_review_updates()

    def _task_system_maintenance(self) -> dict[str, Any]:
        """Clear the canonical application log and RAM cache, never source or user data."""
        return scheduler_task_handlers.system_maintenance()

    def _task_suggest_connections(self) -> dict[str, Any]:
        """Generate proposals in the canonical Brain connection queue."""

        from backend.api.vault_routes import _llm_wiki_enabled, _load_plugins_state
        from backend.services.llm_wiki_actions import run_maintenance

        is_enabled = _llm_wiki_enabled
        load_plugins_state = _load_plugins_state
        if not is_enabled(load_plugins_state()):
            return {
                "success": True,
                "skipped": True,
                "message": "LLM Wiki is disabled; connection analysis was skipped.",
            }
        report = run_personal_schedule(lambda: run_maintenance(semantic=True))
        return {
            "success": True,
            "message": "Brain connection analysis completed.",
            **report,
        }

    def _task_fetch_calendar(self) -> dict[str, Any]:
        """No-op: hybrid architecture queries the API directly, without syncing to the vault."""
        return {"new_events": 0, "message": "hybrid mode — no vault sync"}

    def _task_update_analytics(self) -> dict[str, Any]:
        """Update cached analytics."""
        from backend.agent.generated_tools.registry import registry

        stats = registry.get_stats()
        return {"stats": stats}

    def _task_update_memories(self) -> dict[str, Any]:
        """Refresh the graph response and analytics without invoking an LLM."""
        return scheduler_task_handlers.update_memories(self._task_update_analytics)

# Singleton
scheduler_manager = SchedulerManager()
