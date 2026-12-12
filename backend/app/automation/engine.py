"""
PROPHECY AI — Central Automation Engine (APScheduler + DB Execution Ledger).

Hardened guarantees (Phase A1 + A1.5):
- Idempotent job registration via unique `job_key` (no duplicate jobs on restart).
- APScheduler 3.11.3 single-owner scheduling (`in_process` for single-process dev,
  or `dedicated` standalone scheduler process for multi-worker production).
- Deployment guard (WEB_CONCURRENCY check + OS file lock / Postgres advisory lock)
  preventing multiple APScheduler instances from running against the same DB.
- Future initial `next_run_time`, `coalesce=True`, and `misfire_grace_time=30` to avoid
  restart burst replays, plus startup/shutdown recovery of interrupted RUNNING rows.
- Per-job non-blocking `threading.Lock` + `_active_job_keys` + DB `RUNNING` guard.
- Retryable vs. non-retryable exception classification with bounded exponential backoff.
- Non-blocking timeout handling (`pool.shutdown(wait=False, cancel_futures=True)` +
  cooperative `cancel_event`), isolated attempt DB sessions, DB-failure fallback session
  recovery, recursive secret redaction, and safe history retention pruning.
"""

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import socket
import tempfile
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import desc, text
from sqlalchemy.orm import Session, sessionmaker

from backend.app.automation.workflows import DEFAULT_AUTOMATION_JOBS, WORKFLOW_REGISTRY
from backend.app.core.config import get_settings
from backend.app.core.logging import logger, redact_secrets
from backend.app.db.models import (
    AutomationEvent,
    AutomationExecution,
    AutomationJob,
    AutomationWorkflowRun,
)


class AlreadyRunningError(RuntimeError):
    """Raised when attempting to start a job that already has an active execution."""


class JobDisabledError(ValueError):
    """Raised when trying to schedule-run a disabled job."""


class NonRetryableWorkflowError(RuntimeError):
    """Raised by a workflow for permanent configuration/input errors that must not retry."""


class WorkflowSkippedError(RuntimeError):
    """Raised by a workflow when preconditions dictate skipping rather than succeeding/failing."""


NON_RETRYABLE_EXCEPTIONS: Tuple[type, ...] = (
    NonRetryableWorkflowError,
    WorkflowSkippedError,
    ValueError,
    TypeError,
    KeyError,
    PermissionError,
    JobDisabledError,
    FuturesTimeoutError,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def sanitize_secret_text(text_val: str) -> str:
    """Redacts token/URL patterns as well as literal configured runtime secrets."""
    cleaned = redact_secrets(text_val)
    try:
        settings = get_settings()
        for raw_secret in (
            settings.SECRET_KEY,
            settings.DATA_GOV_IN_API_KEY,
            settings.LICENSED_LISTINGS_API_KEY,
            settings.LLM_API_KEY,
        ):
            val = (raw_secret or "").strip()
            if len(val) >= 6 and val in cleaned:
                cleaned = cleaned.replace(val, "[REDACTED]")
    except Exception:
        pass
    return cleaned


def sanitize_payload(obj: Any) -> Any:
    """Recursively redacts sensitive strings inside persisted JSON summaries."""
    if isinstance(obj, str):
        return sanitize_secret_text(obj)
    if isinstance(obj, list):
        return [sanitize_payload(v) for v in obj]
    if isinstance(obj, dict):
        return {str(k): sanitize_payload(v) for k, v in obj.items()}
    return obj


def _compute_next_run(job: AutomationJob, base_time: Optional[datetime] = None) -> Optional[datetime]:
    if not job.is_enabled:
        return None
    ref = base_time or _utcnow()
    cfg = job.schedule_config_json or {}
    if job.schedule_type == "cron" and cfg.get("cron"):
        try:
            trig = CronTrigger.from_crontab(str(cfg["cron"]), timezone=timezone.utc)
            return trig.get_next_fire_time(None, ref)
        except Exception:
            return ref + timedelta(minutes=60)
    minutes = int(cfg.get("interval_minutes") or 60)
    return ref + timedelta(minutes=max(1, minutes))


def _build_trigger(job: AutomationJob):
    cfg = job.schedule_config_json or {}
    if job.schedule_type == "cron" and cfg.get("cron"):
        return CronTrigger.from_crontab(str(cfg["cron"]), timezone=timezone.utc)
    minutes = max(1, int(cfg.get("interval_minutes") or 60))
    return IntervalTrigger(minutes=minutes, timezone=timezone.utc)


@dataclass
class ExecutionContext:
    """Context passed to each workflow invocation."""

    engine: "AutomationEngine"
    cancel_event: threading.Event
    job_key: str
    attempt_number: int

    def is_cancelled(self) -> bool:
        return self.cancel_event.is_set()

    def get_scheduler_status(self) -> Dict[str, Any]:
        return self.engine.get_scheduler_status()


class SchedulerOwnershipLock:
    """
    Cross-platform exclusive single-owner lock preventing multiple APScheduler 3.x instances
    from scheduling against the same database simultaneously.

    - Local / SQLite: non-blocking OS file lock (`msvcrt` on Windows, `fcntl` on POSIX).
    - PostgreSQL: cluster-wide session-level `pg_try_advisory_lock` + OS lock when shared.
    """

    def __init__(self, database_url: str, lock_dir: Optional[str] = None) -> None:
        self.database_url = database_url
        digest = hashlib.sha256(database_url.encode("utf-8")).hexdigest()[:16]
        base_dir = Path(lock_dir) if lock_dir else (Path(tempfile.gettempdir()) / "prophecy_ai_scheduler_locks")
        base_dir.mkdir(parents=True, exist_ok=True)
        self.lock_path = base_dir / f"scheduler_{digest}.lock"
        self.meta_path = base_dir / f"scheduler_{digest}.owner.json"
        self._fh: Any = None
        self._pg_conn: Any = None
        self._advisory_key = int(digest[:8], 16)
        self.acquired = False

    def acquire(self, mode: str, session_factory: Optional[sessionmaker] = None) -> Tuple[bool, Optional[Dict[str, Any]]]:
        if self.acquired:
            return True, self.read_owner_metadata()

        fh = open(self.lock_path, "a+b")
        try:
            fh.seek(0)
            if os.name == "nt":
                import msvcrt

                fh.write(b"1")
                fh.flush()
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fh.close()
            return False, self.read_owner_metadata()

        # Optional cluster-wide advisory lock on PostgreSQL
        if self.database_url.startswith("postgresql") and session_factory is not None:
            try:
                engine_bind = session_factory.kw.get("bind")
                if engine_bind is not None:
                    pg_conn = engine_bind.connect()
                    got_lock = pg_conn.execute(
                        text("SELECT pg_try_advisory_lock(:lock_id)"),
                        {"lock_id": self._advisory_key},
                    ).scalar()
                    # Commit immediately so the connection does not remain `idle in transaction`
                    # while keeping the session-level advisory lock held on pg_conn.
                    pg_conn.commit()
                    if not got_lock:
                        pg_conn.close()
                        self._unlock_file(fh)
                        return False, self.read_owner_metadata()
                    self._pg_conn = pg_conn
            except Exception as exc:
                logger.error(f"PostgreSQL advisory lock verification failed; refusing duplicate scheduler start: {sanitize_secret_text(str(exc))}")
                self._unlock_file(fh)
                return False, {"error": "postgresql_advisory_lock_failed"}

        self._fh = fh
        self.acquired = True
        owner = {
            "pid": os.getpid(),
            "mode": mode,
            "hostname": socket.gethostname(),
            "acquired_at": _utcnow().isoformat(),
        }
        try:
            self.meta_path.write_text(json.dumps(owner), encoding="utf-8")
        except Exception:
            pass
        return True, owner

    def _unlock_file(self, fh: Any) -> None:
        try:
            if os.name == "nt":
                import msvcrt

                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        except Exception:
            pass
        try:
            fh.close()
        except Exception:
            pass

    def release(self) -> None:
        if self._pg_conn is not None:
            try:
                self._pg_conn.execute(
                    text("SELECT pg_advisory_unlock(:lock_id)"),
                    {"lock_id": self._advisory_key},
                )
                self._pg_conn.commit()
            except Exception:
                pass
            try:
                self._pg_conn.close()
            except Exception:
                pass
            self._pg_conn = None

        if self._fh is not None:
            self._unlock_file(self._fh)
            self._fh = None

        if self.acquired:
            try:
                if self.meta_path.exists():
                    self.meta_path.unlink()
            except Exception:
                pass
        self.acquired = False

    def read_owner_metadata(self) -> Optional[Dict[str, Any]]:
        try:
            if self.meta_path.exists():
                return json.loads(self.meta_path.read_text(encoding="utf-8"))
        except Exception:
            return None
        return None


def _detect_multi_worker_count() -> int:
    for var in ("WEB_CONCURRENCY", "UVICORN_WORKERS"):
        raw = os.environ.get(var)
        if raw and raw.strip().isdigit():
            val = int(raw.strip())
            if val > 1:
                return val
    return 1


class AutomationEngine:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._job_locks: Dict[str, threading.Lock] = {}
        self._active_job_keys: set[str] = set()
        self._active_executions: Dict[str, Tuple[int, threading.Event]] = {}
        self._shutdown_event = threading.Event()
        self._scheduler: Optional[BackgroundScheduler] = None
        self._session_factory: Optional[sessionmaker] = None
        self._owner_lock: Optional[SchedulerOwnershipLock] = None
        self._started = False
        self._scheduler_state = "not_started"
        self._status_message = "Automation engine has not been initialized."
        self._last_sync_at: Optional[datetime] = None

    def _get_job_lock(self, job_key: str) -> threading.Lock:
        with self._lock:
            if job_key not in self._job_locks:
                self._job_locks[job_key] = threading.Lock()
            return self._job_locks[job_key]

    def get_scheduler_status(self) -> Dict[str, Any]:
        settings = get_settings()
        configured_mode = (settings.AUTOMATION_SCHEDULER_MODE or "in_process").strip().lower()
        if not settings.ENABLE_SCHEDULER or configured_mode == "disabled":
            effective_mode = "disabled"
        elif configured_mode in {"dedicated", "worker"}:
            effective_mode = "dedicated"
        else:
            effective_mode = "in_process"

        with self._lock:
            running = bool(self._scheduler and self._scheduler.running)
            scheduled_ids = (
                [j.id for j in self._scheduler.get_jobs() if not j.id.startswith("_internal_")]
                if running and self._scheduler
                else []
            )
            active_keys = sorted(self._active_job_keys)
            owns_lock = bool(self._owner_lock and self._owner_lock.acquired)
            owner_meta = self._owner_lock.read_owner_metadata() if self._owner_lock else None
            state = self._scheduler_state
            msg = self._status_message

        if not owns_lock and effective_mode in {"in_process", "dedicated"}:
            probe = SchedulerOwnershipLock(settings.DATABASE_URL, settings.AUTOMATION_SCHEDULER_LOCK_DIR)
            owner_meta = owner_meta or probe.read_owner_metadata()

        return {
            "scheduler_enabled": bool(settings.ENABLE_SCHEDULER) and effective_mode != "disabled",
            "scheduler_mode": effective_mode,
            "scheduler_state": state,
            "running": running,
            "owns_scheduler_lock": owns_lock,
            "lock_owner": owner_meta,
            "scheduled_job_count": len(scheduled_ids),
            "scheduled_job_keys": scheduled_ids,
            "currently_running_job_keys": active_keys,
            "status_message": msg,
        }

    def ensure_default_jobs(self, db: Session) -> int:
        """Idempotently registers default automation jobs and recovers any interrupted RUNNING states."""
        now = _utcnow()
        created_or_updated = 0

        # Recover stale RUNNING executions interrupted by an ungraceful process termination
        stale_execs = (
            db.query(AutomationExecution)
            .filter(AutomationExecution.execution_status == "RUNNING")
            .all()
        )
        for ex in stale_execs:
            ex.execution_status = "FAILED"
            ex.completed_at = now
            if ex.started_at:
                started = _ensure_utc(ex.started_at)
                ex.duration_ms = round(max(0.0, (now - started).total_seconds() * 1000.0), 2)
            ex.error_message = "Execution interrupted by server shutdown or restart (recovered on startup)."
            summary = dict(ex.execution_summary_json or {})
            summary["interrupted_recovery"] = True
            ex.execution_summary_json = summary

        # Recover stale RUNNING workflow pipeline runs and PROCESSING events
        stale_wfs = (
            db.query(AutomationWorkflowRun)
            .filter(AutomationWorkflowRun.status == "RUNNING")
            .all()
        )
        for wf_run in stale_wfs:
            wf_run.status = "FAILED"
            wf_run.completed_at = now
            if wf_run.started_at:
                started = _ensure_utc(wf_run.started_at)
                wf_run.duration_ms = round(max(0.0, (now - started).total_seconds() * 1000.0), 2)
            wf_run.error_message = "Workflow run interrupted by server shutdown or restart (recovered on startup)."

        stale_events = (
            db.query(AutomationEvent)
            .filter(AutomationEvent.processing_status == "PROCESSING")
            .all()
        )
        for ev in stale_events:
            ev.retry_count = int(ev.retry_count or 0) + 1
            if ev.retry_count >= int(ev.max_retries or 3):
                ev.processing_status = "FAILED"
                ev.processed_at = now
                ev.error_details = "Event interrupted during processing on shutdown/restart and exhausted retries."
            else:
                ev.processing_status = "PENDING"
                ev.next_retry_at = now
                ev.error_details = "Event recovered back to PENDING after shutdown/restart interruption."

        for spec in DEFAULT_AUTOMATION_JOBS:
            existing = db.query(AutomationJob).filter(AutomationJob.job_key == spec["job_key"]).first()
            if existing is None:
                job = AutomationJob(
                    job_key=spec["job_key"],
                    job_name=spec["job_name"],
                    job_type=spec["job_type"],
                    description=spec["description"],
                    is_enabled=True,
                    schedule_type=spec["schedule_type"],
                    schedule_config_json=spec["schedule_config_json"],
                    max_retries=spec["max_retries"],
                    timeout_seconds=spec["timeout_seconds"],
                    last_execution_status="PENDING",
                    next_execution_at=_utcnow() + timedelta(minutes=int(spec["schedule_config_json"].get("interval_minutes", 60))),
                )
                db.add(job)
                created_or_updated += 1
            else:
                if existing.last_execution_status == "RUNNING":
                    existing.last_execution_status = "FAILED"
                if existing.is_enabled and existing.next_execution_at is None:
                    existing.next_execution_at = _compute_next_run(existing, now)

        db.commit()
        return created_or_updated

    def sync_scheduler_jobs(self, db: Session) -> None:
        """Synchronizes enabled DB jobs with the running APScheduler instance cleanly without duplicate triggers."""
        with self._lock:
            if not self._scheduler or not self._scheduler.running:
                return
            db.expire_all()
            jobs = db.query(AutomationJob).all()
            existing_aps_ids = {j.id for j in self._scheduler.get_jobs()}

            for job in jobs:
                if job.is_enabled:
                    trigger = _build_trigger(job)
                    next_run = _ensure_utc(job.next_execution_at)
                    now = _utcnow()
                    if next_run is None or next_run <= now:
                        next_run = _compute_next_run(job, now)
                        job.next_execution_at = next_run

                    aps_job = self._scheduler.get_job(job.job_key)
                    # Only reschedule if missing or existing schedule expired/mismatched
                    if aps_job is None:
                        self._scheduler.add_job(
                            self._scheduled_tick,
                            trigger=trigger,
                            args=[job.id],
                            id=job.job_key,
                            name=job.job_name,
                            replace_existing=True,
                            max_instances=1,
                            coalesce=True,
                            misfire_grace_time=30,
                            next_run_time=next_run,
                        )
                elif job.job_key in existing_aps_ids:
                    self._scheduler.remove_job(job.job_key)

            db.commit()
            self._last_sync_at = _utcnow()

    def _sync_tick(self) -> None:
        if not self._started or self._shutdown_event.is_set() or not self._session_factory:
            return
        try:
            with self._session_factory() as db:
                self.sync_scheduler_jobs(db)
        except Exception as exc:
            logger.warning(f"AutomationEngine background sync tick error: {sanitize_secret_text(str(exc))}")

    def _event_tick(self) -> None:
        if not self._started or self._shutdown_event.is_set() or not self._session_factory:
            return
        try:
            from backend.app.automation.events import event_processor
            from backend.app.automation.orchestrator import workflow_orchestrator

            with self._session_factory() as db:
                def _run_wf_from_event(session: Session, wf_key: str, corr_id: str, evt_id: int, loop_depth: int):
                    run = workflow_orchestrator.run_workflow_by_key(
                        db=session,
                        workflow_key=wf_key,
                        trigger_type="event",
                        correlation_id=corr_id,
                        trigger_event_id=evt_id,
                        loop_depth=loop_depth,
                    )
                    return {"id": run.id, "status": run.status}

                event_processor.process_pending_events(db, limit=15, workflow_runner=_run_wf_from_event)
        except Exception as exc:
            logger.warning(f"AutomationEngine background event tick error: {sanitize_secret_text(str(exc))}")

    def start(
        self,
        session_factory: sessionmaker,
        force_enable_scheduler: Optional[bool] = None,
        scheduler_role: Optional[str] = None,
        acquire_owner_lock: bool = True,
    ) -> None:
        """
        Initializes DB jobs and conditionally starts APScheduler according to deployment mode:
        - `scheduler_role="dedicated"`: forces dedicated single-owner scheduler mode (blocking if lock held).
        - `force_enable_scheduler=False`: initializes DB jobs only (API-only worker mode).
        - `AUTOMATION_SCHEDULER_MODE="in_process"`: enforces single-worker guard + exclusive owner lock.
        """
        settings = get_settings()
        self._session_factory = session_factory
        self._shutdown_event.clear()

        with session_factory() as db:
            self.ensure_default_jobs(db)
            from backend.app.automation.events import event_processor
            from backend.app.automation.orchestrator import workflow_orchestrator

            event_processor.ensure_default_rules(db)
            workflow_orchestrator.ensure_default_workflows(db)

        configured_mode = (scheduler_role or settings.AUTOMATION_SCHEDULER_MODE or "in_process").strip().lower()
        should_schedule = force_enable_scheduler if force_enable_scheduler is not None else settings.ENABLE_SCHEDULER

        with self._lock:
            if self._scheduler is not None and self._scheduler.running:
                return

            if not should_schedule or configured_mode == "disabled":
                self._started = True
                self._scheduler_state = "disabled"
                self._status_message = (
                    "Scheduler is disabled (ENABLE_SCHEDULER=False or AUTOMATION_SCHEDULER_MODE=disabled); "
                    "manual API triggers and telemetry remain operational."
                )
                logger.info("AutomationEngine started with scheduler disabled")
                return

            if configured_mode in {"dedicated", "worker"} and scheduler_role != "dedicated":
                self._started = True
                self._scheduler_state = "delegated_to_dedicated_worker"
                self._status_message = (
                    "API worker running with scheduler delegated to the dedicated scheduler process "
                    "(AUTOMATION_SCHEDULER_MODE=dedicated)."
                )
                logger.info("AutomationEngine started in API-only mode (scheduler delegated to dedicated worker)")
                return

            worker_count = _detect_multi_worker_count()
            if configured_mode == "in_process" and worker_count > 1 and scheduler_role != "dedicated":
                self._started = True
                self._scheduler_state = "blocked_multi_worker"
                self._status_message = (
                    f"Multi-worker environment detected (workers={worker_count}) with AUTOMATION_SCHEDULER_MODE=in_process. "
                    "In-process APScheduler was blocked to prevent duplicate triggers. Set AUTOMATION_SCHEDULER_MODE=dedicated "
                    "and run a single dedicated scheduler (`python -m backend.app.automation.scheduler`)."
                )
                logger.error(self._status_message)
                return

            if acquire_owner_lock:
                lock = SchedulerOwnershipLock(settings.DATABASE_URL, settings.AUTOMATION_SCHEDULER_LOCK_DIR)
                acquired, owner_meta = lock.acquire(
                    mode=("dedicated" if scheduler_role == "dedicated" else "in_process"),
                    session_factory=session_factory,
                )
                if not acquired:
                    self._started = True
                    self._owner_lock = lock
                    self._scheduler_state = "blocked_lock_held"
                    self._status_message = (
                        "Another scheduler process already holds the single-owner lock "
                        f"({owner_meta or 'owner unknown'}); duplicate APScheduler startup prevented."
                    )
                    logger.warning(self._status_message)
                    return
                self._owner_lock = lock

            self._scheduler = BackgroundScheduler(timezone=timezone.utc)
            self._scheduler.start()
            with session_factory() as db:
                self.sync_scheduler_jobs(db)
            self._scheduler.add_job(
                self._sync_tick,
                trigger=IntervalTrigger(seconds=15, timezone=timezone.utc),
                id="_internal_job_sync",
                name="Internal Job Sync",
                replace_existing=True,
                max_instances=1,
                coalesce=True,
            )
            self._scheduler.add_job(
                self._event_tick,
                trigger=IntervalTrigger(seconds=5, timezone=timezone.utc),
                id="_internal_event_processor",
                name="Internal Event Outbox Processor",
                replace_existing=True,
                max_instances=1,
                coalesce=True,
            )
            self._started = True
            self._scheduler_state = "active"
            self._status_message = (
                "APScheduler active as dedicated single-owner scheduler."
                if scheduler_role == "dedicated"
                else "APScheduler active in single-process development mode."
            )

        logger.info(
            "AutomationEngine initialized",
            extra={"extra_data": {"scheduler_running": bool(self._scheduler and self._scheduler.running), "state": self._scheduler_state}},
        )

    def shutdown(self, wait_seconds: float = 1.0) -> None:
        self._shutdown_event.set()
        with self._lock:
            for _, cancel_ev in list(self._active_executions.values()):
                cancel_ev.set()

        # Briefly wait for cooperative running executions to finalize cleanly
        deadline = time.monotonic() + max(0.0, wait_seconds)
        while time.monotonic() < deadline:
            with self._lock:
                if not self._active_job_keys:
                    break
            time.sleep(0.05)

        with self._lock:
            interrupted_exec_ids = [exec_id for _, (exec_id, _) in self._active_executions.items()]
            if self._scheduler is not None:
                try:
                    if self._scheduler.running:
                        self._scheduler.shutdown(wait=False)
                except Exception as exc:
                    logger.warning(f"AutomationEngine scheduler shutdown warning: {sanitize_secret_text(str(exc))}")
                finally:
                    self._scheduler = None
            if self._owner_lock is not None:
                self._owner_lock.release()
                self._owner_lock = None
            self._started = False
            self._scheduler_state = "not_started"
            self._status_message = "Automation engine stopped."
            self._active_job_keys.clear()
            self._active_executions.clear()

        # Best-effort mark any active executions owned by this process as interrupted
        if interrupted_exec_ids and self._session_factory is not None:
            try:
                now = _utcnow()
                with self._session_factory() as db:
                    rows = (
                        db.query(AutomationExecution)
                        .filter(
                            AutomationExecution.id.in_(interrupted_exec_ids),
                            AutomationExecution.execution_status == "RUNNING",
                        )
                        .all()
                    )
                    for ex in rows:
                        ex.execution_status = "FAILED"
                        ex.completed_at = now
                        if ex.started_at:
                            started = _ensure_utc(ex.started_at)
                            ex.duration_ms = round(max(0.0, (now - started).total_seconds() * 1000.0), 2)
                        ex.error_message = "Execution interrupted during graceful application shutdown."
                        if ex.job:
                            ex.job.last_execution_status = "FAILED" if ex.job.is_enabled else "DISABLED"
                    db.commit()
            except Exception as exc:
                logger.warning(f"Shutdown RUNNING cleanup warning: {sanitize_secret_text(str(exc))}")

        self._shutdown_event.clear()
        logger.info("AutomationEngine stopped cleanly")

    def _scheduled_tick(self, job_id: int) -> None:
        if not self._started or self._shutdown_event.is_set() or not self._session_factory:
            return
        with self._session_factory() as db:
            try:
                self.execute_job(db=db, job_id=job_id, trigger_type="scheduled")
            except (AlreadyRunningError, JobDisabledError) as exc:
                logger.info(f"Skipped scheduled automation tick for job_id={job_id}: {exc}")
            except Exception as exc:
                logger.exception(f"Unhandled scheduled automation error for job_id={job_id}: {sanitize_secret_text(str(exc))}")

    def _persist_terminal_state(
        self,
        db: Session,
        execution_id: int,
        job_id: int,
        started_at: datetime,
        attempt_used: int,
        last_error: Optional[str],
        skipped_reason: Optional[str],
        timed_out: bool,
        attempt_errors: List[Dict[str, Any]],
        summary_payload: Optional[Dict[str, Any]],
    ) -> AutomationExecution:
        completed_at = _utcnow()
        duration_ms = round(max(0.0, (completed_at - started_at).total_seconds() * 1000.0), 2)

        def _apply(target_db: Session) -> AutomationExecution:
            ex = target_db.query(AutomationExecution).filter(AutomationExecution.id == execution_id).first()
            jb = target_db.query(AutomationJob).filter(AutomationJob.id == job_id).first()
            if ex is None or jb is None:
                raise RuntimeError(f"Execution #{execution_id} or Job #{job_id} missing during final persistence.")

            ex.attempt_number = attempt_used
            ex.completed_at = completed_at
            ex.duration_ms = duration_ms

            if skipped_reason is not None:
                ex.execution_status = "SKIPPED"
                ex.error_message = sanitize_secret_text(skipped_reason)[:1000]
                ex.execution_summary_json = sanitize_payload(
                    {
                        "outcome_status": "SKIPPED",
                        "skipped": True,
                        "skip_reason": skipped_reason,
                        "attempts": attempt_used,
                    }
                )
                jb.last_execution_status = "SKIPPED" if jb.is_enabled else "DISABLED"
            elif last_error is None:
                payload = dict(summary_payload or {})
                if attempt_errors:
                    payload["recovered_after_attempts"] = attempt_used
                    payload["prior_attempt_errors"] = attempt_errors
                ex.execution_status = "SUCCESS"
                ex.error_message = None
                ex.execution_summary_json = sanitize_payload(payload)
                jb.last_execution_status = "SUCCESS" if jb.is_enabled else "DISABLED"
                jb.last_success_at = completed_at
            else:
                ex.execution_status = "FAILED"
                ex.error_message = sanitize_secret_text(last_error)[:1000]
                fail_payload: Dict[str, Any] = {
                    "outcome_status": "FAILED",
                    "attempts": attempt_used,
                    "failed": True,
                    "timed_out": timed_out,
                    "attempt_errors": attempt_errors,
                }
                if timed_out:
                    fail_payload["hard_thread_kill_supported"] = False
                    fail_payload["timeout_limitation"] = (
                        "Python threads cannot be preemptively hard-killed; cooperative cancel_event was set "
                        "and executor shut down with wait=False."
                    )
                ex.execution_summary_json = sanitize_payload(fail_payload)
                jb.last_execution_status = "FAILED" if jb.is_enabled else "DISABLED"

            jb.last_execution_id = ex.id
            jb.last_execution_at = completed_at
            jb.next_execution_at = _compute_next_run(jb, completed_at) if jb.is_enabled else None

            with self._lock:
                if self._scheduler and self._scheduler.running and jb.is_enabled:
                    aps_job = self._scheduler.get_job(jb.job_key)
                    if aps_job and aps_job.next_run_time:
                        jb.next_execution_at = aps_job.next_run_time

            target_db.commit()
            target_db.refresh(ex)
            return ex

        try:
            return _apply(db)
        except Exception as primary_exc:
            try:
                db.rollback()
            except Exception:
                pass
            recovery_factory = self._session_factory
            if recovery_factory is None:
                try:
                    bind = db.get_bind()
                    if bind is not None:
                        recovery_factory = sessionmaker(autocommit=False, autoflush=False, bind=bind, future=True)
                except Exception:
                    recovery_factory = None
            if recovery_factory is not None:
                logger.warning(
                    "Primary DB session failed persisting terminal execution status; retrying on fresh recovery session: "
                    + sanitize_secret_text(str(primary_exc))
                )
                with recovery_factory() as recovery_db:
                    return _apply(recovery_db)
            raise

    def _emit_post_execution_events(
        self,
        db: Session,
        job_key: str,
        job_name: str,
        prior_status: Optional[str],
        execution: AutomationExecution,
        correlation_id: Optional[str],
    ) -> None:
        """
        Emits condition-backed automation events into the transactional outbox after a standalone
        job finishes. Uses per-execution/hourly deterministic idempotency keys and never fabricates
        events without observed DB/workflow evidence.
        """
        from backend.app.automation.events import event_processor

        summary = execution.execution_summary_json or {}
        hour_bucket = _utcnow().strftime("%Y%m%d%H")
        corr = correlation_id or execution.correlation_id or f"job_{job_key}_{execution.id}"

        def _emit(evt_type: str, idem_suffix: str, extra: Dict[str, Any]) -> None:
            event_processor.enqueue_event(
                db,
                event_type=evt_type,
                event_source=f"automation:{job_key}",
                correlation_id=corr,
                source_execution_id=execution.id,
                idempotency_key=f"{evt_type}:{job_key}:{idem_suffix}",
                payload={
                    "job_key": job_key,
                    "job_name": job_name,
                    "execution_id": execution.id,
                    "execution_status": execution.execution_status,
                    "outcome_status": summary.get("outcome_status") or execution.execution_status,
                    "warnings": summary.get("warnings") or [],
                    **extra,
                },
            )

        if execution.execution_status == "FAILED":
            _emit(
                "AUTOMATION_JOB_FAILED",
                f"exec:{execution.id}",
                {
                    "scope_key": job_key,
                    "error": execution.error_message or "Workflow execution failed.",
                    "summary": f"Job '{job_name}' failed on attempt {execution.attempt_number}.",
                },
            )
            if job_key == "automated_system_health_check":
                _emit(
                    "SYSTEM_HEALTH_DEGRADED",
                    f"exec:{execution.id}",
                    {
                        "scope_key": "system_health",
                        "error": execution.error_message or "System health check failed.",
                    },
                )
            return

        if execution.execution_status != "SUCCESS":
            return

        if prior_status == "FAILED":
            _emit(
                "AUTOMATION_JOB_RECOVERED",
                f"exec:{execution.id}",
                {
                    "scope_key": job_key,
                    "summary": f"Job '{job_name}' recovered to SUCCESS.",
                },
            )
            if job_key == "automated_system_health_check":
                _emit(
                    "SYSTEM_HEALTH_RECOVERED",
                    f"exec:{execution.id}",
                    {
                        "scope_key": "system_health",
                        "summary": "System health check recovered to healthy.",
                    },
                )

        if job_key == "data_source_health_check":
            if summary.get("outcome_status") == "UNAVAILABLE_EXTERNAL_SOURCE":
                _emit(
                    "DATA_SOURCE_UNAVAILABLE",
                    f"hour:{hour_bucket}",
                    {
                        "scope_key": "external_sources",
                        "verified_live_sources": summary.get("verified_live_sources", 0),
                        "stale_or_unavailable_count": summary.get("stale_or_unavailable_count", 0),
                        "summary": "No verified live external real-estate feeds currently connected.",
                    },
                )
            elif int(summary.get("verified_live_sources", 0) or 0) > 0:
                prev = (
                    db.query(AutomationExecution)
                    .filter(
                        AutomationExecution.job_id == execution.job_id,
                        AutomationExecution.id < execution.id,
                        AutomationExecution.execution_status == "SUCCESS",
                    )
                    .order_by(desc(AutomationExecution.id))
                    .first()
                )
                if prev and int((prev.execution_summary_json or {}).get("verified_live_sources", 0) or 0) == 0:
                    _emit(
                        "DATA_SOURCE_RECOVERED",
                        f"exec:{execution.id}",
                        {
                            "scope_key": "external_sources",
                            "verified_live_sources": summary.get("verified_live_sources"),
                            "summary": "Verified live external data source connectivity restored.",
                        },
                    )
        elif job_key == "data_quality_monitoring":
            failing = int(summary.get("failing_checks_count", 0) or 0)
            q_rows = int(summary.get("quarantined_table_records", 0) or 0)
            if failing > 0 or q_rows > 0:
                _emit(
                    "DATA_QUALITY_DEGRADED",
                    f"hour:{hour_bucket}",
                    {
                        "scope_key": "data_quality",
                        "failing_checks_count": failing,
                        "quarantined_table_records": q_rows,
                        "is_synthetic_demo": int(summary.get("real_listings", 0) or 0) == 0,
                        "summary": f"Data quality check reported {failing} failing rule(s) and {q_rows} quarantined row(s).",
                    },
                )
        elif job_key == "model_reliability_monitoring":
            ov = summary.get("overall_status")
            if ov == "critical":
                _emit(
                    "MODEL_DRIFT_CRITICAL",
                    f"hour:{hour_bucket}",
                    {
                        "scope_key": "model_drift",
                        "alerts_created": summary.get("alerts_created", 0),
                        "summary": "Critical model drift detected; manual scorecard inspection required.",
                    },
                )
            elif ov == "warning":
                _emit(
                    "MODEL_DRIFT_WARNING",
                    f"hour:{hour_bucket}",
                    {
                        "scope_key": "model_drift",
                        "alerts_created": summary.get("alerts_created", 0),
                        "summary": "Model drift warning detected; review Model Reliability Scorecard.",
                    },
                )
        elif job_key == "market_surveillance":
            if int(summary.get("stored_count", 0) or 0) > 0:
                _emit(
                    "MARKET_ANOMALY_DETECTED",
                    f"hour:{hour_bucket}",
                    {
                        "scope_key": "market_surveillance",
                        "stored_count": summary.get("stored_count", 0),
                        "verified_anomaly_records": summary.get("verified_anomaly_records", 0),
                        "synthetic_anomaly_records": summary.get("synthetic_anomaly_records", 0),
                        "is_synthetic_demo": int(summary.get("verified_anomaly_records", 0) or 0) == 0,
                        "summary": f"Market surveillance stored {summary.get('stored_count', 0)} anomaly signal(s).",
                    },
                )

    def execute_job(
        self,
        db: Session,
        job_id: int,
        trigger_type: str = "manual",
        user_id: Optional[int] = None,
        workflow_override: Optional[Callable[[Session, Any], Dict[str, Any]]] = None,
        retry_backoff_seconds: float = 0.05,
        timeout_override_seconds: Optional[float] = None,
        isolate_attempt_session: Optional[bool] = None,
        correlation_id: Optional[str] = None,
        parent_workflow_run_id: Optional[int] = None,
        trigger_event_id: Optional[int] = None,
        emit_events: bool = True,
    ) -> AutomationExecution:
        job = db.query(AutomationJob).filter(AutomationJob.id == job_id).first()
        if not job:
            raise ValueError(f"AutomationJob id={job_id} not found.")

        job_key = job.job_key
        job_name = job.job_name
        job_type = job.job_type
        prior_status = job.last_execution_status
        is_enabled = bool(job.is_enabled)
        max_retries = int(job.max_retries or 0)
        timeout_sec = float(timeout_override_seconds if timeout_override_seconds is not None else max(1, int(job.timeout_seconds or 120)))

        if trigger_type == "scheduled" and not is_enabled:
            raise JobDisabledError(f"Job '{job_key}' is disabled.")

        job_lock = self._get_job_lock(job_key)
        if not job_lock.acquire(blocking=False):
            raise AlreadyRunningError(f"Job '{job_key}' is already running.")

        exec_id: Optional[int] = None
        cancel_event = threading.Event()
        try:
            with self._lock:
                if job_key in self._active_job_keys:
                    raise AlreadyRunningError(f"Job '{job_key}' is already active.")
                in_flight = (
                    db.query(AutomationExecution)
                    .filter(AutomationExecution.job_id == job.id, AutomationExecution.execution_status == "RUNNING")
                    .first()
                )
                if in_flight is not None:
                    raise AlreadyRunningError(f"Job '{job_key}' already has an in-progress execution #{in_flight.id}.")
                self._active_job_keys.add(job_key)

            workflow_fn = workflow_override or WORKFLOW_REGISTRY.get(job_type)
            if workflow_fn is None:
                raise ValueError(f"No workflow handler registered for job_type='{job_type}'.")

            started_at = _utcnow()
            execution = AutomationExecution(
                job_id=job.id,
                triggered_by_user_id=user_id,
                execution_status="RUNNING",
                trigger_type=trigger_type,
                correlation_id=correlation_id,
                parent_workflow_run_id=parent_workflow_run_id,
                trigger_event_id=trigger_event_id,
                attempt_number=1,
                started_at=started_at,
                execution_summary_json={},
            )
            db.add(execution)
            job.last_execution_status = "RUNNING"
            db.commit()
            db.refresh(execution)
            exec_id = execution.id

            with self._lock:
                self._active_executions[job_key] = (exec_id, cancel_event)

            max_attempts = max(1, 1 + max_retries)
            last_error: Optional[str] = None
            skipped_reason: Optional[str] = None
            timed_out = False
            summary_payload: Optional[Dict[str, Any]] = None
            attempt_errors: List[Dict[str, Any]] = []
            attempt_used = 1

            use_isolated_session = (
                isolate_attempt_session
                if isolate_attempt_session is not None
                else (workflow_override is None and self._session_factory is not None)
            )

            for attempt in range(1, max_attempts + 1):
                attempt_used = attempt
                if self._shutdown_event.is_set() or cancel_event.is_set():
                    last_error = "Execution cancelled due to shutdown signal."
                    break

                exec_ctx = ExecutionContext(
                    engine=self,
                    cancel_event=cancel_event,
                    job_key=job_key,
                    attempt_number=attempt,
                )

                def _invoke() -> Dict[str, Any]:
                    if use_isolated_session and self._session_factory is not None:
                        with self._session_factory() as attempt_db:
                            return workflow_fn(attempt_db, exec_ctx)
                    return workflow_fn(db, exec_ctx)

                pool = ThreadPoolExecutor(max_workers=1)
                fut = pool.submit(_invoke)
                try:
                    summary_payload = fut.result(timeout=timeout_sec)
                    last_error = None
                    pool.shutdown(wait=False)
                    break
                except FuturesTimeoutError:
                    cancel_event.set()
                    pool.shutdown(wait=False, cancel_futures=True)
                    if not use_isolated_session:
                        try:
                            db.rollback()
                        except Exception:
                            pass
                    timed_out = True
                    msg = f"Attempt {attempt}/{max_attempts} timed out after {timeout_sec}s (non-retryable)."
                    last_error = msg
                    attempt_errors.append({"attempt": attempt, "retryable": False, "error": msg})
                    logger.warning(
                        "Automation workflow timeout",
                        extra={"extra_data": {"job_key": job_key, "attempt": attempt, "timeout_s": timeout_sec}},
                    )
                    break
                except WorkflowSkippedError as exc:
                    pool.shutdown(wait=False)
                    if not use_isolated_session:
                        try:
                            db.rollback()
                        except Exception:
                            pass
                    skipped_reason = sanitize_secret_text(str(exc))
                    last_error = None
                    break
                except NON_RETRYABLE_EXCEPTIONS as exc:
                    pool.shutdown(wait=False)
                    if not use_isolated_session:
                        try:
                            db.rollback()
                        except Exception:
                            pass
                    msg = sanitize_secret_text(f"Attempt {attempt}/{max_attempts} permanent error: {exc}")
                    last_error = msg
                    attempt_errors.append({"attempt": attempt, "retryable": False, "error": msg})
                    logger.warning(
                        "Automation workflow non-retryable error",
                        extra={"extra_data": {"job_key": job_key, "attempt": attempt, "error": msg}},
                    )
                    break
                except Exception as exc:
                    pool.shutdown(wait=False)
                    if not use_isolated_session:
                        try:
                            db.rollback()
                        except Exception:
                            pass
                    msg = sanitize_secret_text(f"Attempt {attempt}/{max_attempts} failed: {exc}")
                    last_error = msg
                    attempt_errors.append({"attempt": attempt, "retryable": True, "error": msg})
                    logger.warning(
                        "Automation workflow attempt error",
                        extra={"extra_data": {"job_key": job_key, "attempt": attempt, "error": msg}},
                    )

                if attempt < max_attempts and retry_backoff_seconds > 0:
                    backoff = min(2.0, retry_backoff_seconds * (2 ** (attempt - 1)))
                    time.sleep(backoff)

            final_exec = self._persist_terminal_state(
                db=db,
                execution_id=exec_id,
                job_id=job_id,
                started_at=started_at,
                attempt_used=attempt_used,
                last_error=last_error,
                skipped_reason=skipped_reason,
                timed_out=timed_out,
                attempt_errors=attempt_errors,
                summary_payload=summary_payload,
            )

            if emit_events:
                try:
                    self._emit_post_execution_events(
                        db=db,
                        job_key=job_key,
                        job_name=job_name,
                        prior_status=prior_status,
                        execution=final_exec,
                        correlation_id=correlation_id,
                    )
                except Exception as evt_exc:
                    logger.warning(f"Post-execution event emission skipped: {sanitize_secret_text(str(evt_exc))}")

            logger.info(
                f"Automation job '{job_key}' finished: {final_exec.execution_status} ({final_exec.duration_ms}ms)",
                extra={"extra_data": {"job_key": job_key, "execution_id": final_exec.id, "attempts": attempt_used}},
            )
            return final_exec
        finally:
            with self._lock:
                self._active_job_keys.discard(job_key)
                self._active_executions.pop(job_key, None)
            job_lock.release()

    def set_job_enabled(self, db: Session, job_id: int, enabled: bool) -> AutomationJob:
        job = db.query(AutomationJob).filter(AutomationJob.id == job_id).first()
        if not job:
            raise ValueError(f"AutomationJob id={job_id} not found.")

        job.is_enabled = enabled
        if enabled:
            job.next_execution_at = _compute_next_run(job)
            if job.last_execution_status == "DISABLED" or job.last_execution_status is None:
                job.last_execution_status = "PENDING"
        else:
            job.next_execution_at = None
            job.last_execution_status = "DISABLED"

        db.commit()
        self.sync_scheduler_jobs(db)
        db.refresh(job)
        return job

    def prune_execution_history(
        self,
        db: Session,
        retention_days: Optional[int] = None,
        max_rows_per_job: Optional[int] = None,
    ) -> Dict[str, int]:
        """
        Bounded retention helper: deletes terminal execution records older than `retention_days`
        or beyond `max_rows_per_job` newest rows per job, while preserving RUNNING rows and
        every job's `last_execution_id`.
        """
        settings = get_settings()
        keep_days = max(1, retention_days if retention_days is not None else settings.AUTOMATION_HISTORY_RETENTION_DAYS)
        keep_rows = max(5, max_rows_per_job if max_rows_per_job is not None else settings.AUTOMATION_HISTORY_MAX_ROWS_PER_JOB)
        cutoff = _utcnow() - timedelta(days=keep_days)

        protected_ids = {
            r[0]
            for r in db.query(AutomationJob.last_execution_id).filter(AutomationJob.last_execution_id.isnot(None)).all()
        }

        deleted_by_age = 0
        deleted_by_cap = 0

        old_rows = (
            db.query(AutomationExecution)
            .filter(
                AutomationExecution.execution_status != "RUNNING",
                AutomationExecution.created_at < cutoff,
            )
            .all()
        )
        for row in old_rows:
            if row.id not in protected_ids:
                db.delete(row)
                deleted_by_age += 1
        if deleted_by_age:
            db.flush()

        for (jid,) in db.query(AutomationJob.id).all():
            excess = (
                db.query(AutomationExecution)
                .filter(
                    AutomationExecution.job_id == jid,
                    AutomationExecution.execution_status != "RUNNING",
                )
                .order_by(desc(AutomationExecution.id))
                .offset(keep_rows)
                .all()
            )
            for row in excess:
                if row.id not in protected_ids:
                    db.delete(row)
                    deleted_by_cap += 1

        if deleted_by_age or deleted_by_cap:
            db.commit()

        return {
            "deleted_by_age": deleted_by_age,
            "deleted_by_cap": deleted_by_cap,
            "total_pruned": deleted_by_age + deleted_by_cap,
        }


automation_engine = AutomationEngine()
