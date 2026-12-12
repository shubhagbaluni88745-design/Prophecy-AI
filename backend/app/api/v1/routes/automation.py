"""Versioned Automation Engine & Job Execution APIs (Phase A1 + A1.5)."""

from typing import Annotated, Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, status
from sqlalchemy import desc, func, text
from sqlalchemy.orm import Session

from backend.app.api.deps import get_current_user, record_audit_log, require_roles
from backend.app.automation.engine import AlreadyRunningError, automation_engine, sanitize_secret_text
from backend.app.db.models import AutomationExecution, AutomationJob, User
from backend.app.db.session import get_db

router = APIRouter(prefix="/automation", tags=["Automation Foundation"])

PositiveIntPath = Annotated[int, Path(ge=1)]


def _serialize_job(job: AutomationJob) -> Dict[str, Any]:
    effective_status = job.last_execution_status or ("PENDING" if job.is_enabled else "DISABLED")
    if not job.is_enabled and effective_status != "RUNNING":
        effective_status = "DISABLED"
    return {
        "id": job.id,
        "job_key": job.job_key,
        "job_name": job.job_name,
        "job_type": job.job_type,
        "description": job.description,
        "is_enabled": bool(job.is_enabled),
        "status": effective_status,
        "schedule_type": job.schedule_type,
        "schedule_config": job.schedule_config_json or {},
        "max_retries": job.max_retries,
        "timeout_seconds": job.timeout_seconds,
        "last_execution_id": job.last_execution_id,
        "last_execution_status": job.last_execution_status,
        "last_execution_at": job.last_execution_at.isoformat() if job.last_execution_at else None,
        "last_success_at": job.last_success_at.isoformat() if job.last_success_at else None,
        "next_execution_at": job.next_execution_at.isoformat() if job.next_execution_at else None,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "updated_at": job.updated_at.isoformat() if job.updated_at else None,
    }


def _serialize_execution(ex: AutomationExecution, job_name: Optional[str] = None, job_key: Optional[str] = None) -> Dict[str, Any]:
    summary = ex.execution_summary_json or {}
    return {
        "id": ex.id,
        "job_id": ex.job_id,
        "job_key": job_key or (ex.job.job_key if ex.job else None),
        "job_name": job_name or (ex.job.job_name if ex.job else None),
        "triggered_by_user_id": ex.triggered_by_user_id,
        "execution_status": ex.execution_status,
        "outcome_status": summary.get("outcome_status") or ex.execution_status,
        "warnings": summary.get("warnings") if isinstance(summary.get("warnings"), list) else [],
        "trigger_type": ex.trigger_type,
        "attempt_number": ex.attempt_number,
        "started_at": ex.started_at.isoformat() if ex.started_at else None,
        "completed_at": ex.completed_at.isoformat() if ex.completed_at else None,
        "duration_ms": ex.duration_ms,
        "error_message": sanitize_secret_text(ex.error_message) if ex.error_message else None,
        "execution_summary": summary,
        "created_at": ex.created_at.isoformat() if ex.created_at else None,
    }


@router.get("/jobs")
def list_automation_jobs(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    automation_engine.ensure_default_jobs(db)
    jobs = db.query(AutomationJob).order_by(AutomationJob.id.asc()).all()
    total_success = (
        db.query(func.count(AutomationExecution.id))
        .filter(AutomationExecution.execution_status == "SUCCESS")
        .scalar()
        or 0
    )
    total_failed = (
        db.query(func.count(AutomationExecution.id))
        .filter(AutomationExecution.execution_status == "FAILED")
        .scalar()
        or 0
    )
    running_now = (
        db.query(func.count(AutomationExecution.id))
        .filter(AutomationExecution.execution_status == "RUNNING")
        .scalar()
        or 0
    )
    return {
        "summary": {
            "total_jobs": len(jobs),
            "enabled_jobs": sum(1 for j in jobs if j.is_enabled),
            "disabled_jobs": sum(1 for j in jobs if not j.is_enabled),
            "running_jobs": running_now,
            "successful_executions": total_success,
            "failed_executions": total_failed,
        },
        "scheduler": automation_engine.get_scheduler_status(),
        "items": [_serialize_job(j) for j in jobs],
    }


@router.get("/jobs/{job_id}")
def get_automation_job(
    job_id: PositiveIntPath,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    job = db.query(AutomationJob).filter(AutomationJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Automation job id={job_id} not found.")
    recent_execs = (
        db.query(AutomationExecution)
        .filter(AutomationExecution.job_id == job_id)
        .order_by(desc(AutomationExecution.id))
        .limit(10)
        .all()
    )
    return {
        "job": _serialize_job(job),
        "recent_executions": [_serialize_execution(ex, job_name=job.job_name, job_key=job.job_key) for ex in recent_execs],
    }


@router.post("/jobs/{job_id}/run")
def trigger_automation_job(
    job_id: PositiveIntPath,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    job = db.query(AutomationJob).filter(AutomationJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Automation job id={job_id} not found.")
    try:
        execution = automation_engine.execute_job(
            db=db,
            job_id=job_id,
            trigger_type="manual",
            user_id=current_user.id,
        )
    except AlreadyRunningError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    db.refresh(job)
    record_audit_log(
        db,
        request,
        action="automation_job_manual_run",
        resource=f"/automation/jobs/{job_id}/run",
        user=current_user,
        details=sanitize_secret_text(f"job_key={job.job_key} status={execution.execution_status} exec_id={execution.id}"),
    )
    return {
        "job": _serialize_job(job),
        "execution": _serialize_execution(execution, job_name=job.job_name, job_key=job.job_key),
    }


@router.post("/jobs/{job_id}/enable")
def enable_automation_job(
    job_id: PositiveIntPath,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    try:
        job = automation_engine.set_job_enabled(db=db, job_id=job_id, enabled=True)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    record_audit_log(
        db,
        request,
        action="automation_job_enabled",
        resource=f"/automation/jobs/{job_id}/enable",
        user=current_user,
        details=sanitize_secret_text(f"job_key={job.job_key}"),
    )
    return {"job": _serialize_job(job)}


@router.post("/jobs/{job_id}/disable")
def disable_automation_job(
    job_id: PositiveIntPath,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    try:
        job = automation_engine.set_job_enabled(db=db, job_id=job_id, enabled=False)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    record_audit_log(
        db,
        request,
        action="automation_job_disabled",
        resource=f"/automation/jobs/{job_id}/disable",
        user=current_user,
        details=sanitize_secret_text(f"job_key={job.job_key}"),
    )
    return {"job": _serialize_job(job)}


@router.get("/executions")
def list_automation_executions(
    job_id: Optional[int] = Query(default=None, ge=1),
    execution_status: Optional[str] = Query(default=None, pattern="^(PENDING|RUNNING|SUCCESS|SKIPPED|FAILED)$"),
    trigger_type: Optional[str] = Query(default=None, pattern="^(scheduled|manual)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(AutomationExecution, AutomationJob).join(
        AutomationJob, AutomationExecution.job_id == AutomationJob.id
    )
    if job_id is not None:
        q = q.filter(AutomationExecution.job_id == job_id)
    if execution_status is not None:
        q = q.filter(AutomationExecution.execution_status == execution_status)
    if trigger_type is not None:
        q = q.filter(AutomationExecution.trigger_type == trigger_type)

    total = q.count()
    rows = (
        q.order_by(desc(AutomationExecution.id))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_serialize_execution(ex, job_name=job.job_name, job_key=job.job_key) for ex, job in rows],
    }


@router.get("/executions/{execution_id}")
def get_automation_execution(
    execution_id: PositiveIntPath,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    row = (
        db.query(AutomationExecution, AutomationJob)
        .join(AutomationJob, AutomationExecution.job_id == AutomationJob.id)
        .filter(AutomationExecution.id == execution_id)
        .first()
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Automation execution id={execution_id} not found.",
        )
    ex, job = row
    return _serialize_execution(ex, job_name=job.job_name, job_key=job.job_key)


@router.get("/health")
def get_automation_health(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    db_ok = False
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    jobs = db.query(AutomationJob).all() if db_ok else []
    failed_recent = (
        db.query(func.count(AutomationExecution.id))
        .filter(AutomationExecution.execution_status == "FAILED")
        .scalar()
        or 0
        if db_ok
        else 0
    )
    sched = automation_engine.get_scheduler_status()
    guard_blocked = sched.get("scheduler_state") in {"blocked_multi_worker", "blocked_lock_held"}
    return {
        "status": "degraded" if (not db_ok or guard_blocked) else "healthy",
        "database_connected": db_ok,
        "registered_jobs": len(jobs),
        "enabled_jobs": sum(1 for j in jobs if j.is_enabled),
        "disabled_jobs": sum(1 for j in jobs if not j.is_enabled),
        "failed_executions_total": failed_recent,
        "scheduler": sched,
    }
