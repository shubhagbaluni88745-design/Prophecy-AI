from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from backend.app.api.deps import record_audit_log, require_roles
from backend.app.core.config import get_settings
from backend.app.db.models import (
    AuditLog,
    DataQualityResult,
    DataSource,
    IngestionRun,
    MarketObservation,
    PropertyListing,
    QuarantinedRecord,
    Transaction,
    User,
)
from backend.app.db.session import get_db
from backend.app.schemas.api import AnomalyStatusUpdate
from data_engine.geography.inventory import build_location_inventory, export_missing_data_csv
from data_engine.pipeline.ingestion_service import run_connector_sync
from data_engine.pipeline.trust_report import compute_data_trust_and_provenance_report
from ml_engine.anomaly.detector import run_anomaly_detection
from ml_engine.reliability.drift import (
    evaluate_comprehensive_model_drift,
    run_drift_alert_scan,
    update_drift_alert_status,
)
from ml_engine.reliability.monitor import evaluate_model_drift_and_health
from ml_engine.valuation.trainer import train_valuation_models

router = APIRouter(prefix="/system", tags=["System Health & Reliability"])


@router.get("/data-health")
def get_data_health(db: Session = Depends(get_db)):
    trust_report = compute_data_trust_and_provenance_report(db)
    runs = (
        db.query(IngestionRun, DataSource)
        .join(DataSource, IngestionRun.source_id == DataSource.id)
        .order_by(desc(IngestionRun.started_at))
        .limit(25)
        .all()
    )
    quarantined = (
        db.query(DataQualityResult)
        .filter(DataQualityResult.status == "quarantined")
        .order_by(desc(DataQualityResult.created_at))
        .limit(30)
        .all()
    )

    return {
        **trust_report,
        "recent_ingestion_runs": [
            {
                "id": r.id,
                "source_name": ds.name,
                "source_slug": ds.slug,
                "verification_status": ds.verification_status,
                "status": r.status,
                "started_at": r.started_at.isoformat(),
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
                "records_fetched": r.records_fetched,
                "records_accepted": r.records_accepted,
                "records_quarantined": r.records_quarantined,
                "records_deduplicated": r.records_deduplicated,
                "error_message": r.error_message,
            }
            for r, ds in runs
        ],
        "quarantined_records": [
            {
                "id": q.id,
                "entity_type": q.entity_type,
                "record_ref": q.record_ref,
                "check_name": q.check_name,
                "severity": q.severity,
                "details": q.details,
                "raw_payload": q.raw_payload_json,
                "created_at": q.created_at.isoformat(),
            }
            for q in quarantined
        ],
    }


@router.get("/model-health")
def get_model_health(
    engine_type: Optional[str] = Query(default=None, pattern="^(valuation|forecasting|anomaly)$"),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    report = evaluate_model_drift_and_health(db, engine_type_filter=engine_type)
    report["mlflow_tracking_uri"] = settings.MLFLOW_TRACKING_URI
    report["mlflow_experiment_name"] = settings.MLFLOW_EXPERIMENT_NAME
    return report


@router.get("/model-drift")
def get_model_drift(
    model_id: Optional[int] = Query(default=None, ge=1),
    city_id: Optional[int] = Query(default=None, ge=1),
    property_segment: Optional[str] = Query(default=None, pattern="^(residential|commercial)$"),
    engine_type: Optional[str] = Query(default=None, pattern="^(valuation|forecasting|anomaly)$"),
    db: Session = Depends(get_db),
):
    return evaluate_comprehensive_model_drift(
        db=db,
        model_id=model_id,
        city_id=city_id,
        property_segment=property_segment,
        engine_type=engine_type,
    )


@router.post("/drift-scan")
def trigger_drift_scan(
    request: Request,
    model_id: Optional[int] = Query(default=None, ge=1),
    city_id: Optional[int] = Query(default=None, ge=1),
    property_segment: Optional[str] = Query(default=None, pattern="^(residential|commercial)$"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("analyst", "admin")),
):
    res = run_drift_alert_scan(db, model_id=model_id, city_id=city_id, property_segment=property_segment)
    record_audit_log(
        db,
        request,
        action="drift_scan",
        resource="/system/drift-scan",
        user=current_user,
        details=f"created={res['alerts_created']}, dedup={res['alerts_deduplicated']}",
    )
    return res


@router.patch("/drift-alerts/{alert_id}")
def patch_drift_alert(
    alert_id: int,
    payload: AnomalyStatusUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("analyst", "admin")),
):
    try:
        updated = update_drift_alert_status(db, alert_id=alert_id, new_status=payload.status)
        record_audit_log(
            db,
            request,
            action="acknowledge_drift_alert",
            resource=f"/system/drift-alerts/{alert_id}",
            user=current_user,
            details=f"status={payload.status}",
        )
        return updated
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/sync")
def trigger_connector_sync(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("analyst", "admin")),
):
    sync_results = run_connector_sync(db)
    record_audit_log(db, request, action="connector_sync", resource="/system/sync", user=current_user)
    return {"sync_results": sync_results}


@router.post("/anomaly-scan")
def trigger_anomaly_scan(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("analyst", "admin")),
):
    res = run_anomaly_detection(db)
    record_audit_log(db, request, action="anomaly_scan", resource="/system/anomaly-scan", user=current_user)
    return res


@router.post("/train")
def trigger_model_training(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    res = train_valuation_models(db)
    record_audit_log(db, request, action="train_models", resource="/system/train", user=current_user)
    return res


@router.get("/audit-logs")
def get_audit_logs(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
):
    rows = db.query(AuditLog).order_by(desc(AuditLog.created_at)).limit(50).all()
    return {
        "items": [
            {
                "id": a.id,
                "user_id": a.user_id,
                "action": a.action,
                "resource": a.resource,
                "status_code": a.status_code,
                "ip_address": a.ip_address,
                "details": a.details,
                "created_at": a.created_at.isoformat(),
            }
            for a in rows
        ]
    }


@router.get("/quarantine")
def get_quarantined_records(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("analyst", "admin")),
):
    rows = db.query(QuarantinedRecord).order_by(desc(QuarantinedRecord.quarantined_at)).limit(100).all()
    return {
        "total": len(rows),
        "items": [
            {
                "id": q.id,
                "ingestion_run_id": q.ingestion_run_id,
                "source_id": q.source_id,
                "entity_type": q.entity_type,
                "source_record_id": q.source_record_id,
                "city_id": q.city_id,
                "locality_id": q.locality_id,
                "rejection_reason": q.rejection_reason,
                "validation_issues": q.validation_issues_json,
                "quarantined_at": q.quarantined_at.isoformat(),
            }
            for q in rows
        ],
    }


@router.get("/location-inventory")
def get_location_inventory(
    format: str = Query(default="json", pattern="^(json|csv)$"),
    db: Session = Depends(get_db),
):
    report = build_location_inventory(db)
    if format == "csv":
        csv_body = export_missing_data_csv(report)
        return Response(
            content=csv_body,
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=prophecy_missing_data_report.csv"},
        )
    return report
