"""Versioned Automation Engine, Event Queue & Workflow Orchestration APIs (Phase A1 + A1.5 + A2)."""

from typing import Annotated, Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, text
from sqlalchemy.orm import Session

from backend.app.api.deps import get_current_user, record_audit_log, require_roles
from backend.app.automation.engine import AlreadyRunningError, automation_engine, sanitize_secret_text
from backend.app.automation.events import event_processor
from backend.app.automation.orchestrator import workflow_orchestrator
from backend.app.db.models import (
    AutomationEvent,
    AutomationEventRule,
    AutomationExecution,
    AutomationJob,
    AutomationWorkflow,
    AutomationWorkflowRun,
    Notification,
    User,
)
from backend.app.db.session import get_db

router = APIRouter(prefix="/automation", tags=["Automation Foundation & Event Orchestration"])

PositiveIntPath = Annotated[int, Path(ge=1)]


class EventRuleUpdateRequest(BaseModel):
    is_enabled: Optional[bool] = None
    severity: Optional[str] = Field(default=None, pattern="^(info|warning|critical)$")
    cooldown_minutes: Optional[int] = Field(default=None, ge=0, le=10080)
    dedup_window_minutes: Optional[int] = Field(default=None, ge=1, le=10080)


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
        "correlation_id": ex.correlation_id,
        "parent_workflow_run_id": ex.parent_workflow_run_id,
        "trigger_event_id": ex.trigger_event_id,
        "attempt_number": ex.attempt_number,
        "started_at": ex.started_at.isoformat() if ex.started_at else None,
        "completed_at": ex.completed_at.isoformat() if ex.completed_at else None,
        "duration_ms": ex.duration_ms,
        "error_message": sanitize_secret_text(ex.error_message) if ex.error_message else None,
        "execution_summary": summary,
        "created_at": ex.created_at.isoformat() if ex.created_at else None,
    }


def _serialize_event(ev: AutomationEvent) -> Dict[str, Any]:
    return {
        "id": ev.id,
        "event_uid": ev.event_uid,
        "event_type": ev.event_type,
        "event_source": ev.event_source,
        "correlation_id": ev.correlation_id,
        "idempotency_key": ev.idempotency_key,
        "payload": ev.payload_json or {},
        "processing_status": ev.processing_status,
        "retry_count": ev.retry_count,
        "max_retries": ev.max_retries,
        "next_retry_at": ev.next_retry_at.isoformat() if ev.next_retry_at else None,
        "processed_at": ev.processed_at.isoformat() if ev.processed_at else None,
        "processing_duration_ms": ev.processing_duration_ms,
        "error_details": sanitize_secret_text(ev.error_details) if ev.error_details else None,
        "result_summary": ev.result_summary_json or {},
        "source_execution_id": ev.source_execution_id,
        "created_at": ev.created_at.isoformat() if ev.created_at else None,
        "updated_at": ev.updated_at.isoformat() if ev.updated_at else None,
    }


def _serialize_rule(rule: AutomationEventRule) -> Dict[str, Any]:
    return {
        "id": rule.id,
        "rule_key": rule.rule_key,
        "name": rule.name,
        "event_type": rule.event_type,
        "severity": rule.severity,
        "is_enabled": bool(rule.is_enabled),
        "cooldown_minutes": rule.cooldown_minutes,
        "dedup_window_minutes": rule.dedup_window_minutes,
        "action_type": rule.action_type,
        "target_workflow_key": rule.target_workflow_key,
        "notification_category": rule.notification_category,
        "threshold_note": rule.threshold_note,
        "last_triggered_at": rule.last_triggered_at.isoformat() if rule.last_triggered_at else None,
    }


def _serialize_workflow(wf: AutomationWorkflow) -> Dict[str, Any]:
    return {
        "id": wf.id,
        "workflow_key": wf.workflow_key,
        "name": wf.name,
        "description": wf.description,
        "is_enabled": bool(wf.is_enabled),
        "steps": wf.steps_json or [],
        "last_run_id": wf.last_run_id,
        "last_run_status": wf.last_run_status or "PENDING",
        "last_run_at": wf.last_run_at.isoformat() if wf.last_run_at else None,
        "created_at": wf.created_at.isoformat() if wf.created_at else None,
        "updated_at": wf.updated_at.isoformat() if wf.updated_at else None,
    }


def _serialize_workflow_run(run: AutomationWorkflowRun, wf_key: Optional[str] = None, wf_name: Optional[str] = None) -> Dict[str, Any]:
    return {
        "id": run.id,
        "workflow_id": run.workflow_id,
        "workflow_key": wf_key or (run.workflow.workflow_key if run.workflow else None),
        "workflow_name": wf_name or (run.workflow.name if run.workflow else None),
        "triggered_by_user_id": run.triggered_by_user_id,
        "trigger_type": run.trigger_type,
        "correlation_id": run.correlation_id,
        "trigger_event_id": run.trigger_event_id,
        "status": run.status,
        "steps": run.step_results_json or [],
        "summary": run.summary_json or {},
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
        "duration_ms": run.duration_ms,
        "error_message": sanitize_secret_text(run.error_message) if run.error_message else None,
        "created_at": run.created_at.isoformat() if run.created_at else None,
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
    trigger_type: Optional[str] = Query(default=None, pattern="^(scheduled|manual|event)$"),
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


# ---------------------------------------------------------------------------
# Phase A2: Event Outbox, Controlled Rules & Workflow Orchestration Endpoints
# ---------------------------------------------------------------------------


@router.get("/events")
def list_automation_events(
    event_type: Optional[str] = Query(default=None, max_length=64),
    processing_status: Optional[str] = Query(default=None, pattern="^(PENDING|PROCESSING|PROCESSED|FAILED)$"),
    correlation_id: Optional[str] = Query(default=None, max_length=64),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(AutomationEvent)
    if event_type is not None:
        q = q.filter(AutomationEvent.event_type == event_type)
    if processing_status is not None:
        q = q.filter(AutomationEvent.processing_status == processing_status)
    if correlation_id is not None:
        q = q.filter(AutomationEvent.correlation_id == correlation_id)

    total = q.count()
    rows = q.order_by(desc(AutomationEvent.id)).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "metrics": event_processor.get_observability_metrics(db),
        "items": [_serialize_event(ev) for ev in rows],
    }


@router.get("/events/{event_id}")
def get_automation_event(
    event_id: PositiveIntPath,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    ev = db.query(AutomationEvent).filter(AutomationEvent.id == event_id).first()
    if ev is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Automation event id={event_id} not found.")
    linked_notifs = (
        db.query(Notification)
        .filter(Notification.source_event_id == ev.id)
        .order_by(desc(Notification.id))
        .all()
    )
    linked_runs = (
        db.query(AutomationWorkflowRun)
        .filter(AutomationWorkflowRun.trigger_event_id == ev.id)
        .order_by(desc(AutomationWorkflowRun.id))
        .all()
    )
    return {
        "event": _serialize_event(ev),
        "notifications": [{"id": n.id, "title": n.title, "severity": n.severity, "is_read": bool(n.is_read)} for n in linked_notifs],
        "workflow_runs": [_serialize_workflow_run(r) for r in linked_runs],
    }


@router.post("/events/{event_id}/retry")
def retry_automation_event(
    event_id: PositiveIntPath,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    ev = db.query(AutomationEvent).filter(AutomationEvent.id == event_id).first()
    if ev is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Automation event id={event_id} not found.")
    if ev.processing_status == "PROCESSED":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Event has already been processed.")

    if ev.processing_status == "FAILED":
        ev.processing_status = "PENDING"
        ev.retry_count = 0
        ev.next_retry_at = None
        db.commit()

    updated = event_processor.process_event(db, ev.id)
    record_audit_log(
        db,
        request,
        action="automation_event_manual_retry",
        resource=f"/automation/events/{event_id}/retry",
        user=current_user,
        details=sanitize_secret_text(f"event_type={ev.event_type} status={updated.processing_status}"),
    )
    return {"event": _serialize_event(updated)}


@router.get("/rules")
def list_event_rules(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    event_processor.ensure_default_rules(db)
    rules = db.query(AutomationEventRule).order_by(AutomationEventRule.id.asc()).all()
    return {"items": [_serialize_rule(r) for r in rules]}


@router.put("/rules/{rule_id}")
def update_event_rule(
    rule_id: PositiveIntPath,
    payload: EventRuleUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    event_processor.ensure_default_rules(db)
    rule = db.query(AutomationEventRule).filter(AutomationEventRule.id == rule_id).first()
    if rule is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Event rule id={rule_id} not found.")

    if payload.is_enabled is not None:
        rule.is_enabled = bool(payload.is_enabled)
    if payload.severity is not None:
        rule.severity = payload.severity
    if payload.cooldown_minutes is not None:
        rule.cooldown_minutes = int(payload.cooldown_minutes)
    if payload.dedup_window_minutes is not None:
        rule.dedup_window_minutes = int(payload.dedup_window_minutes)

    db.commit()
    db.refresh(rule)
    record_audit_log(
        db,
        request,
        action="automation_event_rule_updated",
        resource=f"/automation/rules/{rule_id}",
        user=current_user,
        details=f"rule_key={rule.rule_key} enabled={rule.is_enabled} severity={rule.severity} cooldown={rule.cooldown_minutes}m",
    )
    return {"rule": _serialize_rule(rule)}


@router.get("/workflows")
def list_automation_workflows(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    workflow_orchestrator.ensure_default_workflows(db)
    workflows = db.query(AutomationWorkflow).order_by(AutomationWorkflow.id.asc()).all()
    return {"items": [_serialize_workflow(w) for w in workflows]}


@router.get("/workflows/executions")
def list_workflow_executions(
    workflow_id: Optional[int] = Query(default=None, ge=1),
    workflow_status: Optional[str] = Query(default=None, alias="status", pattern="^(RUNNING|SUCCESS|PARTIAL_SUCCESS|FAILED)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(AutomationWorkflowRun, AutomationWorkflow).join(
        AutomationWorkflow, AutomationWorkflowRun.workflow_id == AutomationWorkflow.id
    )
    if workflow_id is not None:
        q = q.filter(AutomationWorkflowRun.workflow_id == workflow_id)
    if workflow_status is not None:
        q = q.filter(AutomationWorkflowRun.status == workflow_status)

    total = q.count()
    rows = q.order_by(desc(AutomationWorkflowRun.id)).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_serialize_workflow_run(r, wf_key=w.workflow_key, wf_name=w.name) for r, w in rows],
    }


@router.get("/workflows/{workflow_id}")
def get_automation_workflow(
    workflow_id: PositiveIntPath,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    workflow_orchestrator.ensure_default_workflows(db)
    wf = db.query(AutomationWorkflow).filter(AutomationWorkflow.id == workflow_id).first()
    if wf is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Automation workflow id={workflow_id} not found.")
    runs = (
        db.query(AutomationWorkflowRun)
        .filter(AutomationWorkflowRun.workflow_id == workflow_id)
        .order_by(desc(AutomationWorkflowRun.id))
        .limit(10)
        .all()
    )
    return {
        "workflow": _serialize_workflow(wf),
        "recent_runs": [_serialize_workflow_run(r, wf_key=wf.workflow_key, wf_name=wf.name) for r in runs],
    }


@router.post("/workflows/{workflow_id}/run")
def trigger_automation_workflow(
    workflow_id: PositiveIntPath,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    workflow_orchestrator.ensure_default_workflows(db)
    wf = db.query(AutomationWorkflow).filter(AutomationWorkflow.id == workflow_id).first()
    if wf is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Automation workflow id={workflow_id} not found.")
    try:
        wf_run = workflow_orchestrator.run_workflow(
            db=db,
            workflow_id=workflow_id,
            trigger_type="manual",
            user_id=current_user.id,
        )
    except AlreadyRunningError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    db.refresh(wf)
    child_execs = (
        db.query(AutomationExecution)
        .filter(AutomationExecution.parent_workflow_run_id == wf_run.id)
        .order_by(AutomationExecution.id.asc())
        .all()
    )
    record_audit_log(
        db,
        request,
        action="automation_workflow_manual_run",
        resource=f"/automation/workflows/{workflow_id}/run",
        user=current_user,
        details=f"workflow_key={wf.workflow_key} status={wf_run.status} run_id={wf_run.id}",
    )
    return {
        "workflow": _serialize_workflow(wf),
        "run": _serialize_workflow_run(wf_run, wf_key=wf.workflow_key, wf_name=wf.name),
        "child_executions": [_serialize_execution(ex) for ex in child_execs],
    }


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
    wf_success = (
        db.query(func.count(AutomationWorkflowRun.id))
        .filter(AutomationWorkflowRun.status == "SUCCESS")
        .scalar()
        or 0
        if db_ok
        else 0
    )
    wf_partial = (
        db.query(func.count(AutomationWorkflowRun.id))
        .filter(AutomationWorkflowRun.status == "PARTIAL_SUCCESS")
        .scalar()
        or 0
        if db_ok
        else 0
    )
    wf_failed = (
        db.query(func.count(AutomationWorkflowRun.id))
        .filter(AutomationWorkflowRun.status == "FAILED")
        .scalar()
        or 0
        if db_ok
        else 0
    )
    evt_metrics = event_processor.get_observability_metrics(db) if db_ok else {}
    sched = automation_engine.get_scheduler_status()
    guard_blocked = sched.get("scheduler_state") in {"blocked_multi_worker", "blocked_lock_held"}
    return {
        "status": "degraded" if (not db_ok or guard_blocked) else "healthy",
        "database_connected": db_ok,
        "registered_jobs": len(jobs),
        "enabled_jobs": sum(1 for j in jobs if j.is_enabled),
        "disabled_jobs": sum(1 for j in jobs if not j.is_enabled),
        "failed_executions_total": failed_recent,
        "workflows": {
            "runs_success": wf_success,
            "runs_partial_success": wf_partial,
            "runs_failed": wf_failed,
        },
        "events": evt_metrics,
        "scheduler": sched,
    }
