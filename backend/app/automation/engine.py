"""
PROPHECY AI — Central Automation Engine (APScheduler + DB Execution Ledger).

Guarantees:
- Idempotent job registration via unique `job_key` (no duplicate jobs on restart).
- APScheduler (`BackgroundScheduler`) single-instance scheduling with `coalesce=True`
  and future initial `next_run_time` so repeated startups never replay missed jobs simultaneously.
- Thread-safe per-job locking + DB `RUNNING` check to prevent overlapping scheduled/manual runs.
- Configurable retry limits, isolated thread timeout enforcement, secret redaction, and safe shutdown.
"""

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from datetime import datetime, timedelta, timezone
import threading
import time
from typing import Any, Callable, Dict, Optional

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy.orm import Session, sessionmaker

from backend.app.automation.workflows import DEFAULT_AUTOMATION_JOBS, WORKFLOW_REGISTRY
from backend.app.core.config import get_settings
from backend.app.core.logging import logger, redact_secrets
from backend.app.db.models import AutomationExecution, AutomationJob


class AlreadyRunningError(RuntimeError):
    """Raised when attempting to start a job that already has an active execution."""


class JobDisabledError(ValueError):
    """Raised when trying to schedule-run a disabled job."""


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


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


class AutomationEngine:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._job_locks: Dict[str, threading.Lock] = {}
        self._active_job_keys: set[str] = set()
        self._scheduler: Optional[BackgroundScheduler] = None
        self._session_factory: Optional[sessionmaker] = None
        self._started = False

    def _get_job_lock(self, job_key: str) -> threading.Lock:
        with self._lock:
            if job_key not in self._job_locks:
                self._job_locks[job_key] = threading.Lock()
            return self._job_locks[job_key]

    def get_scheduler_status(self) -> Dict[str, Any]:
        settings = get_settings()
        with self._lock:
            running = bool(self._scheduler and self._scheduler.running)
            scheduled_ids = [j.id for j in self._scheduler.get_jobs()] if running and self._scheduler else []
            active_keys = sorted(self._active_job_keys)
        return {
            "scheduler_enabled": bool(settings.ENABLE_SCHEDULER),
            "running": running,
            "scheduled_job_count": len(scheduled_ids),
            "scheduled_job_keys": scheduled_ids,
            "currently_running_job_keys": active_keys,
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
                started = ex.started_at if ex.started_at.tzinfo else ex.started_at.replace(tzinfo=timezone.utc)
                ex.duration_ms = round((now - started).total_seconds() * 1000.0, 2)
            ex.error_message = "Execution interrupted by server shutdown or restart."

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
            jobs = db.query(AutomationJob).all()
            existing_aps_ids = {j.id for j in self._scheduler.get_jobs()}

            for job in jobs:
                if job.is_enabled:
                    trigger = _build_trigger(job)
                    next_run = _ensure_utc(job.next_execution_at)
                    now = _utcnow()
                    if next_run is None or next_run <= now:
                        # Always push initial next_run strictly into the future on startup to avoid restart burst runs
                        next_run = _compute_next_run(job, now)
                        job.next_execution_at = next_run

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

    def start(self, session_factory: sessionmaker, force_enable_scheduler: Optional[bool] = None) -> None:
        settings = get_settings()
        self._session_factory = session_factory

        with session_factory() as db:
            self.ensure_default_jobs(db)

        should_schedule = force_enable_scheduler if force_enable_scheduler is not None else settings.ENABLE_SCHEDULER
        with self._lock:
            if self._scheduler is not None and self._scheduler.running:
                return
            if should_schedule:
                self._scheduler = BackgroundScheduler(timezone=timezone.utc)
                self._scheduler.start()
                with session_factory() as db:
                    self.sync_scheduler_jobs(db)
            self._started = True
        logger.info(
            "AutomationEngine initialized",
            extra={"extra_data": {"scheduler_running": bool(self._scheduler and self._scheduler.running)}},
        )

    def shutdown(self) -> None:
        with self._lock:
            if self._scheduler is not None:
                try:
                    if self._scheduler.running:
                        self._scheduler.shutdown(wait=False)
                except Exception as exc:
                    logger.warning(f"AutomationEngine scheduler shutdown warning: {redact_secrets(str(exc))}")
                finally:
                    self._scheduler = None
            self._started = False
            self._active_job_keys.clear()
        logger.info("AutomationEngine stopped cleanly")

    def _scheduled_tick(self, job_id: int) -> None:
        if not self._session_factory:
            return
        with self._session_factory() as db:
            try:
                self.execute_job(db=db, job_id=job_id, trigger_type="scheduled")
            except (AlreadyRunningError, JobDisabledError) as exc:
                logger.info(f"Skipped scheduled automation tick for job_id={job_id}: {exc}")
            except Exception as exc:
                logger.exception(f"Unhandled scheduled automation error for job_id={job_id}: {redact_secrets(str(exc))}")

    def execute_job(
        self,
        db: Session,
        job_id: int,
        trigger_type: str = "manual",
        user_id: Optional[int] = None,
        workflow_override: Optional[Callable[[Session, Any], Dict[str, Any]]] = None,
        retry_backoff_seconds: float = 0.05,
    ) -> AutomationExecution:
        job = db.query(AutomationJob).filter(AutomationJob.id == job_id).first()
        if not job:
            raise ValueError(f"AutomationJob id={job_id} not found.")

        if trigger_type == "scheduled" and not job.is_enabled:
            raise JobDisabledError(f"Job '{job.job_key}' is disabled.")

        job_lock = self._get_job_lock(job.job_key)
        if not job_lock.acquire(blocking=False):
            raise AlreadyRunningError(f"Job '{job.job_key}' is already running.")

        try:
            with self._lock:
                if job.job_key in self._active_job_keys:
                    raise AlreadyRunningError(f"Job '{job.job_key}' is already active.")
                # Guard against another worker/session holding an active DB RUNNING record
                in_flight = (
                    db.query(AutomationExecution)
                    .filter(AutomationExecution.job_id == job.id, AutomationExecution.execution_status == "RUNNING")
                    .first()
                )
                if in_flight is not None:
                    raise AlreadyRunningError(f"Job '{job.job_key}' already has an in-progress execution #{in_flight.id}.")
                self._active_job_keys.add(job.job_key)

            workflow_fn = workflow_override or WORKFLOW_REGISTRY.get(job.job_type)
            if workflow_fn is None:
                raise ValueError(f"No workflow handler registered for job_type='{job.job_type}'.")

            started_at = _utcnow()
            execution = AutomationExecution(
                job_id=job.id,
                triggered_by_user_id=user_id,
                execution_status="RUNNING",
                trigger_type=trigger_type,
                attempt_number=1,
                started_at=started_at,
                execution_summary_json={},
            )
            db.add(execution)
            job.last_execution_status = "RUNNING"
            db.commit()
            db.refresh(execution)

            max_attempts = max(1, 1 + int(job.max_retries or 0))
            timeout_sec = max(1, int(job.timeout_seconds or 120))
            last_error: Optional[str] = None
            summary_payload: Optional[Dict[str, Any]] = None
            attempt_used = 1

            for attempt in range(1, max_attempts + 1):
                attempt_used = attempt
                try:
                    with ThreadPoolExecutor(max_workers=1) as pool:
                        fut = pool.submit(workflow_fn, db, self)
                        summary_payload = fut.result(timeout=timeout_sec)
                    last_error = None
                    break
                except FuturesTimeoutError:
                    db.rollback()
                    last_error = f"Attempt {attempt}/{max_attempts} timed out after {timeout_sec}s."
                    logger.warning(
                        "Automation workflow timeout",
                        extra={"extra_data": {"job_key": job.job_key, "attempt": attempt, "timeout_s": timeout_sec}},
                    )
                except Exception as exc:
                    db.rollback()
                    last_error = redact_secrets(f"Attempt {attempt}/{max_attempts} failed: {exc}")
                    logger.warning(
                        "Automation workflow attempt error",
                        extra={"extra_data": {"job_key": job.job_key, "attempt": attempt, "error": last_error}},
                    )

                if attempt < max_attempts and retry_backoff_seconds > 0:
                    time.sleep(min(2.0, retry_backoff_seconds * attempt))

            completed_at = _utcnow()
            duration_ms = round((completed_at - started_at).total_seconds() * 1000.0, 2)

            # Re-fetch ORM instances cleanly after any rollback
            execution = db.query(AutomationExecution).filter(AutomationExecution.id == execution.id).first()
            job = db.query(AutomationJob).filter(AutomationJob.id == job_id).first()
            execution.attempt_number = attempt_used
            execution.completed_at = completed_at
            execution.duration_ms = duration_ms

            if last_error is None:
                execution.execution_status = "SUCCESS"
                execution.error_message = None
                execution.execution_summary_json = summary_payload or {}
                job.last_execution_status = "SUCCESS" if job.is_enabled else "DISABLED"
                job.last_success_at = completed_at
            else:
                execution.execution_status = "FAILED"
                execution.error_message = last_error[:1000]
                execution.execution_summary_json = {"attempts": attempt_used, "failed": True}
                job.last_execution_status = "FAILED" if job.is_enabled else "DISABLED"

            job.last_execution_id = execution.id
            job.last_execution_at = completed_at
            job.next_execution_at = _compute_next_run(job, completed_at) if job.is_enabled else None

            db.commit()
            db.refresh(execution)

            with self._lock:
                if self._scheduler and self._scheduler.running and job.is_enabled:
                    aps_job = self._scheduler.get_job(job.job_key)
                    if aps_job and aps_job.next_run_time:
                        job.next_execution_at = aps_job.next_run_time
                        db.commit()

            logger.info(
                f"Automation job '{job.job_key}' finished: {execution.execution_status} ({duration_ms}ms)",
                extra={"extra_data": {"job_key": job.job_key, "execution_id": execution.id, "attempts": attempt_used}},
            )
            return execution
        finally:
            with self._lock:
                self._active_job_keys.discard(job.job_key)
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


automation_engine = AutomationEngine()
