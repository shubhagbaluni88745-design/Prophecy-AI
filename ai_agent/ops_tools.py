"""
Phase A3 Read-Only Operational Intelligence Backend Tools.

STRICT GUARANTEES:
- Strictly READ-ONLY: zero database mutations, job runs, retries, rule edits, or model retraining.
- All outputs are redacted (`redact_secrets` / `sanitize_untrusted_document`) and paginated/bounded.
- Preserves exact execution/event/model timestamps and distinguishes synthetic vs. verified sources.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from ai_agent.schemas import (
    DataTrustToolInput,
    OpsDriftInput,
    OpsEventDetailInput,
    OpsEventStatusInput,
    OpsExecutionDetailInput,
    OpsJobHistoryInput,
    OpsPeriodComparisonInput,
    OpsWorkflowRunInput,
    SurveillanceIntelligenceInput,
)
from backend.app.automation.engine import automation_engine, sanitize_payload, sanitize_secret_text
from backend.app.automation.events import event_processor
from backend.app.automation.notifications import get_delivery_channel_status
from backend.app.core.security import sanitize_untrusted_document
from backend.app.db.models import (
    Anomaly,
    AutomationEvent,
    AutomationEventRule,
    AutomationExecution,
    AutomationJob,
    AutomationWorkflow,
    AutomationWorkflowRun,
    City,
    DataQualityResult,
    DataSource,
    ModelRegistry,
    Notification,
    OfficialDataset,
    QuarantinedRecord,
)
from data_engine.pipeline.d3_readiness import (
    compute_d3_geographic_and_state_coverage,
    get_credential_requirements_status,
)
from data_engine.pipeline.trust_report import compute_data_trust_and_provenance_report
from ml_engine.forecasting.forecaster import get_city_forecast_coverage
from ml_engine.reliability.drift import evaluate_comprehensive_model_drift


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _safe_str(val: Optional[str], max_len: int = 240) -> Optional[str]:
    if val is None:
        return None
    return sanitize_secret_text(sanitize_untrusted_document(val, max_len=max_len))


def tool_get_automation_health(db: Session) -> Dict[str, Any]:
    now = _utcnow()
    jobs = db.query(AutomationJob).order_by(AutomationJob.id.asc()).all()
    sched = automation_engine.get_scheduler_status()
    evt_metrics = event_processor.get_observability_metrics(db)
    return sanitize_payload(
        {
            "checked_at": now.isoformat(),
            "data_classification": "verified_system_telemetry",
            "scheduler": sched,
            "registered_jobs": [
                {
                    "id": j.id,
                    "job_key": j.job_key,
                    "job_name": j.job_name,
                    "is_enabled": bool(j.is_enabled),
                    "last_execution_id": j.last_execution_id,
                    "last_execution_status": j.last_execution_status,
                    "last_execution_at": j.last_execution_at.isoformat() if j.last_execution_at else None,
                    "last_success_at": j.last_success_at.isoformat() if j.last_success_at else None,
                    "next_execution_at": j.next_execution_at.isoformat() if j.next_execution_at else None,
                }
                for j in jobs
            ],
            "event_metrics": evt_metrics,
        }
    )


def tool_get_automation_job_history(
    db: Session,
    job_key: Optional[str] = None,
    status: Optional[str] = None,
    hours: int = 72,
    limit: int = 15,
) -> Dict[str, Any]:
    validated = OpsJobHistoryInput(
        job_key=_safe_str(job_key, 80),
        status=status,
        hours=hours,
        limit=limit,
    )
    cutoff = _utcnow() - timedelta(hours=validated.hours)
    q = (
        db.query(AutomationExecution, AutomationJob)
        .join(AutomationJob, AutomationExecution.job_id == AutomationJob.id)
        .filter((AutomationExecution.started_at.is_(None)) | (AutomationExecution.started_at >= cutoff))
    )
    if validated.job_key:
        q = q.filter(AutomationJob.job_key == validated.job_key)
    if validated.status:
        q = q.filter(AutomationExecution.execution_status == validated.status)

    rows = q.order_by(desc(AutomationExecution.id)).limit(validated.limit).all()
    return sanitize_payload(
        {
            "checked_at": _utcnow().isoformat(),
            "window_hours": validated.hours,
            "data_classification": "verified_system_telemetry",
            "count": len(rows),
            "executions": [
                {
                    "execution_id": ex.id,
                    "job_id": j.id,
                    "job_key": j.job_key,
                    "job_name": j.job_name,
                    "execution_status": ex.execution_status,
                    "outcome_status": (ex.execution_summary_json or {}).get("outcome_status") or ex.execution_status,
                    "trigger_type": ex.trigger_type,
                    "attempt_number": ex.attempt_number,
                    "duration_ms": ex.duration_ms,
                    "correlation_id": ex.correlation_id,
                    "parent_workflow_run_id": ex.parent_workflow_run_id,
                    "error_message": _safe_str(ex.error_message, 400),
                    "warnings": (ex.execution_summary_json or {}).get("warnings") or [],
                    "started_at": ex.started_at.isoformat() if ex.started_at else None,
                    "completed_at": ex.completed_at.isoformat() if ex.completed_at else None,
                }
                for ex, j in rows
            ],
        }
    )


def tool_get_automation_execution_details(db: Session, execution_id: int) -> Dict[str, Any]:
    validated = OpsExecutionDetailInput(execution_id=execution_id)
    row = (
        db.query(AutomationExecution, AutomationJob)
        .join(AutomationJob, AutomationExecution.job_id == AutomationJob.id)
        .filter(AutomationExecution.id == validated.execution_id)
        .first()
    )
    if row is None:
        return {"found": False, "execution_id": validated.execution_id, "reason": "Execution record not found."}

    ex, job = row
    linked_events = (
        db.query(AutomationEvent)
        .filter(AutomationEvent.source_execution_id == ex.id)
        .order_by(desc(AutomationEvent.id))
        .limit(10)
        .all()
    )
    return sanitize_payload(
        {
            "found": True,
            "data_classification": "verified_system_telemetry",
            "execution": {
                "execution_id": ex.id,
                "job_key": job.job_key,
                "job_name": job.job_name,
                "execution_status": ex.execution_status,
                "trigger_type": ex.trigger_type,
                "attempt_number": ex.attempt_number,
                "max_retries": job.max_retries,
                "timeout_seconds": job.timeout_seconds,
                "started_at": ex.started_at.isoformat() if ex.started_at else None,
                "completed_at": ex.completed_at.isoformat() if ex.completed_at else None,
                "duration_ms": ex.duration_ms,
                "correlation_id": ex.correlation_id,
                "parent_workflow_run_id": ex.parent_workflow_run_id,
                "error_message": _safe_str(ex.error_message, 600),
                "execution_summary": ex.execution_summary_json or {},
            },
            "emitted_events": [
                {
                    "event_id": ev.id,
                    "event_type": ev.event_type,
                    "processing_status": ev.processing_status,
                    "retry_count": ev.retry_count,
                    "created_at": ev.created_at.isoformat() if ev.created_at else None,
                }
                for ev in linked_events
            ],
        }
    )


def tool_get_event_processing_status(
    db: Session,
    event_type: Optional[str] = None,
    processing_status: Optional[str] = None,
    hours: int = 72,
    limit: int = 15,
) -> Dict[str, Any]:
    validated = OpsEventStatusInput(
        event_type=_safe_str(event_type, 64),
        processing_status=processing_status,
        hours=hours,
        limit=limit,
    )
    cutoff = _utcnow() - timedelta(hours=validated.hours)
    q = db.query(AutomationEvent).filter(AutomationEvent.created_at >= cutoff)
    if validated.event_type:
        q = q.filter(AutomationEvent.event_type == validated.event_type)
    if validated.processing_status:
        q = q.filter(AutomationEvent.processing_status == validated.processing_status)

    events = q.order_by(desc(AutomationEvent.id)).limit(validated.limit).all()
    rules = db.query(AutomationEventRule).order_by(AutomationEventRule.id.asc()).all()
    return sanitize_payload(
        {
            "checked_at": _utcnow().isoformat(),
            "data_classification": "verified_system_telemetry",
            "metrics": event_processor.get_observability_metrics(db),
            "events": [
                {
                    "event_id": ev.id,
                    "event_uid": ev.event_uid,
                    "event_type": ev.event_type,
                    "event_source": ev.event_source,
                    "processing_status": ev.processing_status,
                    "retry_count": ev.retry_count,
                    "correlation_id": ev.correlation_id,
                    "source_execution_id": ev.source_execution_id,
                    "error_details": _safe_str(ev.error_details, 300),
                    "created_at": ev.created_at.isoformat() if ev.created_at else None,
                    "processed_at": ev.processed_at.isoformat() if ev.processed_at else None,
                }
                for ev in events
            ],
            "active_rules_count": sum(1 for r in rules if r.is_enabled),
        }
    )


def tool_get_event_details(db: Session, event_id: int) -> Dict[str, Any]:
    validated = OpsEventDetailInput(event_id=event_id)
    ev = db.query(AutomationEvent).filter(AutomationEvent.id == validated.event_id).first()
    if ev is None:
        return {"found": False, "event_id": validated.event_id, "reason": "Event record not found."}

    notifs = (
        db.query(Notification)
        .filter(Notification.source_event_id == ev.id)
        .order_by(desc(Notification.id))
        .limit(10)
        .all()
    )
    return sanitize_payload(
        {
            "found": True,
            "data_classification": "verified_system_telemetry",
            "event": {
                "event_id": ev.id,
                "event_uid": ev.event_uid,
                "event_type": ev.event_type,
                "event_source": ev.event_source,
                "correlation_id": ev.correlation_id,
                "processing_status": ev.processing_status,
                "retry_count": ev.retry_count,
                "max_retries": ev.max_retries,
                "error_details": _safe_str(ev.error_details, 500),
                "payload": ev.payload_json or {},
                "result_summary": ev.result_summary_json or {},
                "created_at": ev.created_at.isoformat() if ev.created_at else None,
                "processed_at": ev.processed_at.isoformat() if ev.processed_at else None,
            },
            "linked_notifications": [
                {
                    "notification_id": n.id,
                    "title": _safe_str(n.title, 180),
                    "severity": n.severity,
                    "is_read": bool(n.is_read),
                    "email_delivery_status": n.email_delivery_status,
                }
                for n in notifs
            ],
        }
    )


def tool_get_workflow_execution_details(
    db: Session,
    workflow_key: Optional[str] = None,
    run_id: Optional[int] = None,
    limit: int = 10,
) -> Dict[str, Any]:
    validated = OpsWorkflowRunInput(
        workflow_key=_safe_str(workflow_key, 80),
        run_id=run_id,
        limit=limit,
    )
    q = db.query(AutomationWorkflowRun, AutomationWorkflow).join(
        AutomationWorkflow, AutomationWorkflowRun.workflow_id == AutomationWorkflow.id
    )
    if validated.run_id is not None:
        q = q.filter(AutomationWorkflowRun.id == validated.run_id)
    if validated.workflow_key:
        q = q.filter(AutomationWorkflow.workflow_key == validated.workflow_key)

    runs = q.order_by(desc(AutomationWorkflowRun.id)).limit(validated.limit).all()
    return sanitize_payload(
        {
            "checked_at": _utcnow().isoformat(),
            "data_classification": "verified_system_telemetry",
            "count": len(runs),
            "workflow_runs": [
                {
                    "run_id": r.id,
                    "workflow_key": w.workflow_key,
                    "workflow_name": w.name,
                    "status": r.status,
                    "trigger_type": r.trigger_type,
                    "correlation_id": r.correlation_id,
                    "duration_ms": r.duration_ms,
                    "steps": r.step_results_json or [],
                    "summary": r.summary_json or {},
                    "error_message": _safe_str(r.error_message, 400),
                    "started_at": r.started_at.isoformat() if r.started_at else None,
                    "completed_at": r.completed_at.isoformat() if r.completed_at else None,
                }
                for r, w in runs
            ],
        }
    )


def tool_get_data_source_health(db: Session) -> Dict[str, Any]:
    sources = db.query(DataSource).order_by(DataSource.id.asc()).all()
    datasets = db.query(OfficialDataset).order_by(OfficialDataset.id.asc()).all()
    trust = compute_data_trust_and_provenance_report(db)
    d3_geo = compute_d3_geographic_and_state_coverage(db)
    verified_live = [
        s.slug for s in sources if s.connection_status == "connected" and s.verification_status == "verified_official"
    ]
    return sanitize_payload(
        {
            "checked_at": _utcnow().isoformat(),
            "data_classification": "verified_system_telemetry",
            "total_sources": len(sources),
            "verified_live_sources": verified_live,
            "verified_live_count": len(verified_live),
            "freshness_summary": trust.get("freshness_summary", {}),
            "official_datasets_summary": trust.get("official_datasets_summary", {}),
            "credential_requirements": get_credential_requirements_status(),
            "d3_geographic_summary": d3_geo.get("summary", {}),
            "sources": [
                {
                    "slug": s.slug,
                    "name": s.name,
                    "category": s.category,
                    "source_classification": getattr(s, "source_classification", "unknown"),
                    "license_status": getattr(s, "license_status", "unverified"),
                    "connection_status": s.connection_status,
                    "verification_status": s.verification_status,
                    "last_checked_at": s.last_checked_at.isoformat() if s.last_checked_at else None,
                    "last_success_at": s.last_success_at.isoformat() if s.last_success_at else None,
                    "last_error": _safe_str(s.last_error, 240),
                }
                for s in sources
            ],
            "official_datasets": [
                {
                    "dataset_key": d.dataset_key,
                    "publisher": d.publisher,
                    "data_category": d.data_category,
                    "geographic_resolution": d.geographic_resolution,
                    "license_status": d.license_status,
                    "approved_for_ingestion": bool(d.approved_for_ingestion),
                    "acquisition_status": d.acquisition_status,
                    "record_count": d.record_count,
                    "covered_geo_count": d.covered_geo_count,
                    "known_limitations": _safe_str(d.known_limitations, 200),
                }
                for d in datasets
            ],
        }
    )


def tool_get_quarantine_summary(db: Session) -> Dict[str, Any]:
    trust = compute_data_trust_and_provenance_report(db)
    recent_q = db.query(QuarantinedRecord).order_by(desc(QuarantinedRecord.id)).limit(10).all()
    q_dqr_count = (
        db.query(func.count(DataQualityResult.id))
        .filter(DataQualityResult.status == "quarantined")
        .scalar()
        or 0
    )
    inv = trust.get("inventory", {})
    return sanitize_payload(
        {
            "checked_at": _utcnow().isoformat(),
            "data_classification": "synthetic_demo" if inv.get("real_listings", 0) == 0 else "mixed",
            "quality_scorecard": trust.get("quality_scorecard", {}),
            "quality_checks": trust.get("quality_checks", []),
            "quarantined_table_count": db.query(func.count(QuarantinedRecord.id)).scalar() or 0,
            "quarantined_quality_results_count": q_dqr_count,
            "real_listings": inv.get("real_listings", 0),
            "synthetic_listings": inv.get("synthetic_listings", 0),
            "recent_quarantined_samples": [
                {
                    "id": q.id,
                    "entity_type": q.entity_type,
                    "reason": _safe_str(q.rejection_reason, 200),
                    "created_at": q.quarantined_at.isoformat() if q.quarantined_at else None,
                }
                for q in recent_q
            ],
        }
    )


def tool_get_model_drift_report(
    db: Session,
    city_name: Optional[str] = None,
    property_segment: Optional[str] = None,
) -> Dict[str, Any]:
    validated = OpsDriftInput(city_name=_safe_str(city_name, 80), property_segment=property_segment)
    city_id: Optional[int] = None
    if validated.city_name:
        city = db.query(City).filter(City.name.ilike(f"%{validated.city_name}%")).first()
        if city:
            city_id = city.id

    report = evaluate_comprehensive_model_drift(
        db=db,
        city_id=city_id,
        property_segment=validated.property_segment,
    )
    return sanitize_payload(
        {
            "checked_at": _utcnow().isoformat(),
            "data_classification": (
                "synthetic_demo" if (report.get("provenance_and_freshness") or {}).get("is_synthetic_demo") else "verified"
            ),
            "overall_status": report.get("overall_status"),
            "scope": report.get("scope"),
            "monitored_model": report.get("monitored_model"),
            "input_data_drift": report.get("input_data_drift"),
            "prediction_drift": report.get("prediction_drift"),
            "model_performance_drift": report.get("model_performance_drift"),
            "provenance_and_freshness": report.get("provenance_and_freshness"),
            "auto_retrain_enabled": False,
        }
    )


def tool_get_city_model_coverage(db: Session, city_name: Optional[str] = None) -> Dict[str, Any]:
    safe_city = _safe_str(city_name, 80)
    models = db.query(ModelRegistry).order_by(ModelRegistry.id.asc()).all()
    fc_raw = get_city_forecast_coverage(db)
    fc_cov = list(fc_raw.get("cities", [])) if isinstance(fc_raw, dict) else list(fc_raw or [])
    if safe_city:
        fc_cov = [c for c in fc_cov if safe_city.lower() in str(c.get("city_name", "")).lower()]

    cities = db.query(City).all()
    if safe_city:
        cities = [c for c in cities if safe_city.lower() in c.name.lower()]

    return sanitize_payload(
        {
            "checked_at": _utcnow().isoformat(),
            "data_classification": "verified_system_telemetry",
            "total_registered_cities": db.query(func.count(City.id)).scalar() or 0,
            "registered_models": [
                {
                    "id": m.id,
                    "model_name": m.model_name,
                    "engine_type": m.engine_type,
                    "version": m.version,
                    "status": m.status,
                    "training_data_origin": m.training_data_origin,
                    "training_rows": m.training_rows,
                    "is_operational_or_eligible": m.status in {"trained", "validated", "operational", "demo_only"},
                    "trained_at": m.trained_at.isoformat() if m.trained_at else None,
                }
                for m in models
            ],
            "forecast_coverage_sample": fc_cov[:20],
            "matched_cities_availability": [
                {
                    "city": c.name,
                    "data_availability_status": c.data_availability_status,
                    "forecast_available": bool(c.forecast_available),
                }
                for c in cities[:15]
            ],
        }
    )


def tool_get_notification_delivery_status(db: Session) -> Dict[str, Any]:
    channels = get_delivery_channel_status()
    recent = db.query(Notification).order_by(desc(Notification.id)).limit(10).all()
    total = db.query(func.count(Notification.id)).scalar() or 0
    unread = db.query(func.count(Notification.id)).filter(Notification.is_read.is_(False)).scalar() or 0
    critical_unack = (
        db.query(func.count(Notification.id))
        .filter(Notification.severity == "critical", Notification.acknowledged_at.is_(None))
        .scalar()
        or 0
    )
    return sanitize_payload(
        {
            "checked_at": _utcnow().isoformat(),
            "data_classification": "verified_system_telemetry",
            "total_persisted_in_app": total,
            "unread_count": unread,
            "unacknowledged_critical_count": critical_unack,
            "channels": channels,
            "recent_notifications": [
                {
                    "notification_id": n.id,
                    "title": _safe_str(n.title, 180),
                    "severity": n.severity,
                    "category": n.category,
                    "is_read": bool(n.is_read),
                    "acknowledged": n.acknowledged_at is not None,
                    "source_event_id": n.source_event_id,
                    "related_execution_id": n.related_execution_id,
                    "delivery_channel": n.delivery_channel,
                    "email_delivery_status": n.email_delivery_status,
                    "created_at": n.created_at.isoformat() if n.created_at else None,
                }
                for n in recent
            ],
        }
    )


def tool_get_operational_period_comparison(db: Session, hours: int = 24) -> Dict[str, Any]:
    validated = OpsPeriodComparisonInput(hours=hours)
    now = _utcnow()
    cur_start = now - timedelta(hours=validated.hours)
    prev_start = cur_start - timedelta(hours=validated.hours)

    def _window_stats(start_dt: datetime, end_dt: datetime) -> Dict[str, Any]:
        execs = (
            db.query(AutomationExecution)
            .filter(
                AutomationExecution.created_at >= start_dt,
                AutomationExecution.created_at < end_dt,
            )
            .all()
        )
        evts = (
            db.query(AutomationEvent)
            .filter(
                AutomationEvent.created_at >= start_dt,
                AutomationEvent.created_at < end_dt,
            )
            .all()
        )
        wf_runs = (
            db.query(AutomationWorkflowRun)
            .filter(
                AutomationWorkflowRun.created_at >= start_dt,
                AutomationWorkflowRun.created_at < end_dt,
            )
            .all()
        )
        anoms = (
            db.query(Anomaly)
            .filter(
                Anomaly.detected_at >= start_dt,
                Anomaly.detected_at < end_dt,
            )
            .all()
        )
        notifs = (
            db.query(Notification)
            .filter(
                Notification.created_at >= start_dt,
                Notification.created_at < end_dt,
            )
            .all()
        )
        return {
            "window_start": start_dt.isoformat(),
            "window_end": end_dt.isoformat(),
            "job_executions_total": len(execs),
            "job_executions_success": sum(1 for e in execs if e.execution_status == "SUCCESS"),
            "job_executions_failed": sum(1 for e in execs if e.execution_status == "FAILED"),
            "events_created": len(evts),
            "events_processed": sum(1 for ev in evts if ev.processing_status == "PROCESSED"),
            "events_failed": sum(1 for ev in evts if ev.processing_status == "FAILED"),
            "workflow_runs_total": len(wf_runs),
            "anomalies_detected": len(anoms),
            "notifications_created": len(notifs),
        }

    current_stats = _window_stats(cur_start, now)
    previous_stats = _window_stats(prev_start, cur_start)

    insufficient_baseline = (
        previous_stats["job_executions_total"] == 0
        and previous_stats["events_created"] == 0
        and previous_stats["workflow_runs_total"] == 0
    )

    return sanitize_payload(
        {
            "checked_at": now.isoformat(),
            "window_hours": validated.hours,
            "data_classification": "verified_system_telemetry",
            "current_period": current_stats,
            "previous_period": previous_stats,
            "previous_period_has_history": not insufficient_baseline,
            "deltas": {
                "job_executions_delta": current_stats["job_executions_total"] - previous_stats["job_executions_total"],
                "failed_jobs_delta": current_stats["job_executions_failed"] - previous_stats["job_executions_failed"],
                "events_delta": current_stats["events_created"] - previous_stats["events_created"],
                "anomalies_delta": current_stats["anomalies_detected"] - previous_stats["anomalies_detected"],
            },
        }
    )
