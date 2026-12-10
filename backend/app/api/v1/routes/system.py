from fastapi import APIRouter, Depends, Request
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
    Transaction,
    User,
)
from backend.app.db.session import get_db
from data_engine.pipeline.ingestion_service import run_connector_sync
from ml_engine.anomaly.detector import run_anomaly_detection
from ml_engine.reliability.monitor import evaluate_model_drift_and_health
from ml_engine.valuation.trainer import train_valuation_models

router = APIRouter(prefix="/system", tags=["System Health & Reliability"])


@router.get("/data-health")
def get_data_health(db: Session = Depends(get_db)):
    sources = db.query(DataSource).order_by(DataSource.id.asc()).all()
    runs = (
        db.query(IngestionRun, DataSource)
        .join(DataSource, IngestionRun.source_id == DataSource.id)
        .order_by(desc(IngestionRun.started_at))
        .limit(20)
        .all()
    )
    quarantined = (
        db.query(DataQualityResult)
        .filter(DataQualityResult.status == "quarantined")
        .order_by(desc(DataQualityResult.created_at))
        .limit(25)
        .all()
    )

    total_listings = db.query(func.count(PropertyListing.id)).scalar() or 0
    synthetic_listings = db.query(func.count(PropertyListing.id)).filter(PropertyListing.is_synthetic.is_(True)).scalar() or 0
    total_txns = db.query(func.count(Transaction.id)).scalar() or 0
    total_obs = db.query(func.count(MarketObservation.id)).scalar() or 0

    return {
        "inventory": {
            "total_listings": total_listings,
            "synthetic_listings": synthetic_listings,
            "real_listings": total_listings - synthetic_listings,
            "total_transactions": total_txns,
            "total_market_observations": total_obs,
            "quarantined_records_logged": db.query(func.count(DataQualityResult.id))
            .filter(DataQualityResult.status == "quarantined")
            .scalar()
            or 0,
        },
        "sources": [
            {
                "id": s.id,
                "name": s.name,
                "slug": s.slug,
                "category": s.category,
                "base_url": s.base_url,
                "connection_status": s.connection_status,
                "auth_required": s.auth_required,
                "is_configured": s.is_configured,
                "robots_respected": s.robots_respected,
                "license_notes": s.license_notes,
                "last_checked_at": s.last_checked_at.isoformat() if s.last_checked_at else None,
                "last_success_at": s.last_success_at.isoformat() if s.last_success_at else None,
                "last_error": s.last_error,
            }
            for s in sources
        ],
        "recent_ingestion_runs": [
            {
                "id": r.id,
                "source_name": ds.name,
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
def get_model_health(db: Session = Depends(get_db)):
    settings = get_settings()
    report = evaluate_model_drift_and_health(db)
    report["mlflow_tracking_uri"] = settings.MLFLOW_TRACKING_URI
    report["mlflow_experiment_name"] = settings.MLFLOW_EXPERIMENT_NAME
    return report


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
