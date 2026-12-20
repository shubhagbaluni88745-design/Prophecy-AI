from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from backend.app.api.deps import get_optional_user, record_audit_log, require_roles
from backend.app.core.config import get_settings
from backend.app.db.models import (
    AcquisitionAttempt,
    AuditLog,
    DataQualityResult,
    DataSource,
    IngestionRun,
    MarketObservation,
    OfficialDataset,
    PropertyListing,
    QuarantinedRecord,
    Transaction,
    User,
)
from backend.app.db.session import get_db
from backend.app.schemas.api import AnomalyStatusUpdate
from data_engine.geography.inventory import build_location_inventory, export_missing_data_csv
from data_engine.pipeline.d3_readiness import (
    BackfillRequest,
    compute_d3_readiness_summary,
    run_controlled_backfill,
)
from data_engine.pipeline.ingestion_service import run_connector_sync
from data_engine.pipeline.manual_import import (
    PreviewSigningConfigurationError,
    execute_manual_official_import,
    preview_manual_dataset_import,
    save_uploaded_manual_file,
)
from data_engine.pipeline.official_registry import (
    attempt_lawful_dataset_acquisition,
    compute_geographic_coverage_matrix,
    ensure_official_source_and_dataset_registry,
    get_dataset_authorization_state,
    is_ingestion_permitted,
    list_dataset_authorization_reviews,
    register_authorized_dataset,
    review_dataset_authorization,
)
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
def get_data_health(
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    trust_report = compute_data_trust_and_provenance_report(db)
    include_raw = bool(current_user is not None and current_user.role in {"analyst", "admin"})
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
                "raw_payload": q.raw_payload_json if include_raw else None,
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
    if settings.is_production_like:
        scheme = (settings.MLFLOW_TRACKING_URI or "").split(":", 1)[0] or "configured"
        report["mlflow_tracking_uri"] = f"{scheme} (redacted)"
    else:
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


@router.get("/official-datasets")
def get_official_datasets(
    source_classification: Optional[str] = Query(default=None),
    license_status: Optional[str] = Query(default=None),
    acquisition_status: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    ensure_official_source_and_dataset_registry(db)
    include_sensitive = bool(current_user is not None and current_user.role in {"analyst", "admin"})
    q = db.query(OfficialDataset).order_by(OfficialDataset.id.asc())
    if source_classification:
        q = q.filter(OfficialDataset.source_classification == source_classification)
    if license_status:
        q = q.filter(OfficialDataset.license_status == license_status)
    if acquisition_status:
        q = q.filter(OfficialDataset.acquisition_status == acquisition_status)
    datasets = q.all()
    attempts = (
        db.query(AcquisitionAttempt)
        .order_by(desc(AcquisitionAttempt.attempted_at))
        .limit(25)
        .all()
    )
    ds_map = {d.id: d.dataset_key for d in db.query(OfficialDataset).all()}
    return {
        "total_datasets": len(datasets),
        "approved_for_ingestion_count": sum(1 for d in datasets if d.approved_for_ingestion),
        "licence_verified_count": sum(1 for d in datasets if d.license_status == "verified"),
        "datasets": [
            {
                "id": d.id,
                "dataset_key": d.dataset_key,
                "source_id": d.source_id,
                "title": d.title,
                "publisher": d.publisher,
                "source_classification": d.source_classification,
                "dataset_url": d.dataset_url,
                "resource_identifier": d.resource_identifier,
                "data_category": d.data_category,
                "geographic_resolution": d.geographic_resolution,
                "temporal_coverage": d.temporal_coverage,
                "update_frequency": d.update_frequency,
                "access_method": d.access_method,
                "available_formats": d.available_formats_json,
                "license_name": d.license_name,
                "license_status": d.license_status,
                "permitted_use": d.permitted_use,
                "attribution_text": d.attribution_text,
                "approved_for_ingestion": bool(d.approved_for_ingestion),
                "is_ingestion_permitted": get_dataset_authorization_state(d)["permitted"],
                "authorization_review_status": get_dataset_authorization_state(d)["authorization_review_status"],
                "approved_by_email": get_dataset_authorization_state(d)["approved_by_email"] if include_sensitive else None,
                "approved_at": get_dataset_authorization_state(d)["approved_at"],
                "allow_storage": get_dataset_authorization_state(d)["allow_storage"],
                "allow_commercial_use": get_dataset_authorization_state(d)["allow_commercial_use"],
                "license_expires_at": get_dataset_authorization_state(d)["license_expires_at"],
                "licensing_evidence": get_dataset_authorization_state(d)["licensing_evidence"],
                "acquisition_status": d.acquisition_status,
                "publication_date": d.publication_date.isoformat() if d.publication_date else None,
                "last_retrieved_at": d.last_retrieved_at.isoformat() if d.last_retrieved_at else None,
                "last_verified_at": d.last_verified_at.isoformat() if d.last_verified_at else None,
                "sha256_checksum": d.sha256_checksum,
                "local_file_path": d.local_file_path if include_sensitive else None,
                "file_size_bytes": d.file_size_bytes,
                "record_count": d.record_count,
                "covered_geo_count": d.covered_geo_count,
                "known_limitations": d.known_limitations,
            }
            for d in datasets
        ],
        "recent_attempts": [
            {
                "id": a.id,
                "dataset_id": a.dataset_id,
                "dataset_key": ds_map.get(a.dataset_id),
                "attempt_mode": a.attempt_mode,
                "status": a.status,
                "http_status_code": a.http_status_code,
                "sha256_checksum": a.sha256_checksum,
                "is_duplicate_download": bool(a.is_duplicate_download),
                "error_summary": a.error_summary,
                "attempted_at": a.attempted_at.isoformat() if a.attempted_at else None,
            }
            for a in attempts
        ],
    }


@router.post("/official-datasets/acquire")
def trigger_official_dataset_acquisition(
    request: Request,
    dataset_key: str = Query(..., min_length=2, max_length=100),
    probe_live_url: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("analyst", "admin")),
):
    try:
        outcome = attempt_lawful_dataset_acquisition(
            db,
            dataset_key=dataset_key,
            probe_live_url=probe_live_url,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    record_audit_log(
        db,
        request,
        action="official_dataset_acquire",
        resource="/system/official-datasets/acquire",
        user=current_user,
        details=f"dataset={dataset_key}, status={outcome.get('status')}, probe={probe_live_url}",
    )
    return outcome


@router.get("/geographic-coverage")
def get_geographic_coverage(
    state_id: Optional[int] = Query(default=None, ge=1),
    coverage_status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None, max_length=80),
    db: Session = Depends(get_db),
):
    report = compute_geographic_coverage_matrix(db)
    rows = report["cities"]
    if state_id is not None:
        rows = [r for r in rows if r["state_id"] == state_id]
    if coverage_status:
        rows = [r for r in rows if r["coverage_classification"] == coverage_status]
    if search and search.strip():
        q = search.strip().lower()
        rows = [r for r in rows if q in r["city_name"].lower() or q in r["state_name"].lower()]
    return {"summary": report["summary"], "filtered_count": len(rows), "cities": rows}


class D3BackfillPayload(BaseModel):
    dataset_key: str = Field(..., min_length=2, max_length=100)
    geographic_scope: str = Field(default="national", pattern="^(national|state|city)$")
    state_name: Optional[str] = Field(default=None, max_length=80)
    city_name: Optional[str] = Field(default=None, max_length=80)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    batch_size: int = Field(default=100, ge=1, le=500)
    max_batches: int = Field(default=10, ge=1, le=20)
    resume_from_run_id: Optional[int] = Field(default=None, ge=1)
    dry_run: bool = False


@router.get("/d3/readiness")
def get_d3_readiness(
    state_id: Optional[int] = Query(default=None, ge=1),
    coverage_classification: Optional[str] = Query(default=None, max_length=48),
    training_eligibility_status: Optional[str] = Query(default=None, max_length=64),
    search: Optional[str] = Query(default=None, max_length=80),
    db: Session = Depends(get_db),
):
    payload = compute_d3_readiness_summary(db)
    cities = payload["cities"]
    if state_id is not None:
        cities = [c for c in cities if c["state_id"] == state_id]
    if coverage_classification:
        cities = [c for c in cities if c["coverage_classification"] == coverage_classification]
    if training_eligibility_status:
        cities = [c for c in cities if c["training_eligibility_status"] == training_eligibility_status]
    if search and search.strip():
        q = search.strip().lower()
        cities = [c for c in cities if q in c["city_name"].lower() or q in c["state_name"].lower()]
    return {
        **payload,
        "filtered_cities_count": len(cities),
        "cities": cities,
    }


@router.post("/d3/backfill")
def trigger_d3_backfill(
    payload: D3BackfillPayload,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("analyst", "admin")),
):
    req = BackfillRequest(
        dataset_key=payload.dataset_key,
        geographic_scope=payload.geographic_scope,
        state_name=payload.state_name,
        city_name=payload.city_name,
        start_date=payload.start_date,
        end_date=payload.end_date,
        batch_size=payload.batch_size,
        max_batches=payload.max_batches,
        resume_from_run_id=payload.resume_from_run_id,
        dry_run=payload.dry_run,
    )
    try:
        outcome = run_controlled_backfill(db, req)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    record_audit_log(
        db,
        request,
        action="d3_controlled_backfill",
        resource="/system/d3/backfill",
        user=current_user,
        details=f"dataset={payload.dataset_key}, status={outcome.get('status')}, dry_run={payload.dry_run}",
    )
    return outcome


class D3ManualImportPayload(BaseModel):
    source_slug: str = Field(..., min_length=2, max_length=80)
    dataset_key: str = Field(..., min_length=2, max_length=100)
    dataset_type: Optional[str] = Field(default=None, max_length=40)
    file_path: Optional[str] = Field(default=None, max_length=300)
    file_name: Optional[str] = Field(default=None, max_length=180)
    file_content: Optional[str] = None
    mime_type: Optional[str] = Field(default=None, max_length=128)
    is_base64: bool = False
    state_name: Optional[str] = Field(default=None, max_length=80)
    city_name: Optional[str] = Field(default=None, max_length=80)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    dry_run: bool = False
    confirmed: bool = False
    preview_token: Optional[str] = Field(default=None, max_length=1024)


class RegisterAuthorizedDatasetPayload(BaseModel):
    source_slug: str = Field(..., min_length=2, max_length=80)
    dataset_key: str = Field(..., min_length=3, max_length=100)
    title: str = Field(..., min_length=3, max_length=220)
    publisher: str = Field(..., min_length=2, max_length=180)
    data_category: str = Field(..., min_length=3, max_length=64)
    geographic_resolution: str = Field(default="locality", max_length=32)
    license_name: str = Field(..., min_length=3, max_length=160)
    permitted_use: str = Field(..., min_length=5, max_length=1000)
    attribution_text: str = Field(..., min_length=3, max_length=300)
    dataset_url: str = Field(default="https://partner-feed.authorized.local", max_length=500)
    license_status: str = Field(default="verified", max_length=32)
    approved_for_ingestion: bool = True
    licensing_evidence: Optional[str] = Field(default=None, max_length=400)
    allow_storage: bool = True
    allow_commercial_use: bool = False
    license_expires_at: Optional[str] = Field(default=None, max_length=64)
    revocation_reason: Optional[str] = Field(default=None, max_length=240)


class ReviewDatasetAuthorizationPayload(BaseModel):
    decision: str = Field(..., pattern="^(approve|reject|revoke)$")
    allow_storage: bool = False
    allow_commercial_use: bool = False
    evidence_reference: str = Field(..., min_length=8, max_length=400)
    review_notes: str = Field(..., min_length=10, max_length=1000)
    license_expires_at: Optional[str] = Field(default=None, max_length=64)


@router.post("/official-datasets/register-authorized")
def register_authorized_official_dataset(
    payload: RegisterAuthorizedDatasetPayload,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    try:
        outcome = register_authorized_dataset(
            db,
            source_slug=payload.source_slug,
            dataset_key=payload.dataset_key,
            title=payload.title,
            publisher=payload.publisher,
            data_category=payload.data_category,
            geographic_resolution=payload.geographic_resolution,
            license_name=payload.license_name,
            permitted_use=payload.permitted_use,
            attribution_text=payload.attribution_text,
            dataset_url=payload.dataset_url,
            license_status=payload.license_status,
            approved_for_ingestion=payload.approved_for_ingestion,
            licensing_evidence=payload.licensing_evidence,
            allow_storage=payload.allow_storage,
            allow_commercial_use=payload.allow_commercial_use,
            license_expires_at=payload.license_expires_at,
            revocation_reason=payload.revocation_reason,
            submitted_by_email=current_user.email,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    record_audit_log(
        db,
        request,
        action="register_authorized_dataset",
        resource="/system/official-datasets/register-authorized",
        user=current_user,
        details=f"source={payload.source_slug}, dataset={payload.dataset_key}, review={outcome['authorization_review_status']}",
    )
    return outcome


@router.post("/official-datasets/{dataset_key}/review-authorization")
def review_official_dataset_authorization(
    dataset_key: str,
    payload: ReviewDatasetAuthorizationPayload,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    try:
        outcome = review_dataset_authorization(
            db,
            dataset_key=dataset_key,
            reviewer_user_id=current_user.id,
            reviewer_email=current_user.email,
            decision=payload.decision,
            allow_storage=payload.allow_storage,
            allow_commercial_use=payload.allow_commercial_use,
            evidence_reference=payload.evidence_reference,
            review_notes=payload.review_notes,
            license_expires_at=payload.license_expires_at,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    record_audit_log(
        db,
        request,
        action="review_dataset_authorization",
        resource=f"/system/official-datasets/{dataset_key}/review-authorization",
        user=current_user,
        details=f"decision={payload.decision}, storage={outcome['allow_storage']}, commercial={outcome['allow_commercial_use']}",
    )
    return outcome


@router.get("/official-datasets/{dataset_key}/authorization-reviews")
def get_official_dataset_authorization_reviews(
    dataset_key: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("analyst", "admin")),
):
    try:
        return {"dataset_key": dataset_key, "reviews": list_dataset_authorization_reviews(db, dataset_key)}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/d3/manual-import/preview")
def preview_d3_manual_import(
    payload: D3ManualImportPayload,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("analyst", "admin")),
):
    target_path = payload.file_path
    if not target_path:
        if not payload.file_name or payload.file_content is None:
            raise HTTPException(status_code=400, detail="Provide either file_path or (file_name and file_content).")
        try:
            if payload.is_base64:
                import base64 as _b64
                raw_bytes = _b64.b64decode(payload.file_content.encode("ascii"), validate=True)
            else:
                raw_bytes = payload.file_content.encode("utf-8")
            saved = save_uploaded_manual_file(
                payload.file_name,
                raw_bytes,
                payload.source_slug,
                mime_type=payload.mime_type,
            )
            target_path = str(saved)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    try:
        outcome = preview_manual_dataset_import(
            db,
            source_slug=payload.source_slug,
            dataset_key=payload.dataset_key,
            dataset_type=payload.dataset_type,
            file_path=target_path,
            state_name=payload.state_name,
            city_name=payload.city_name,
            start_date=payload.start_date,
            end_date=payload.end_date,
            user_id=current_user.id,
        )
    except PreviewSigningConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    record_audit_log(
        db,
        request,
        action="d3_manual_import_preview",
        resource="/system/d3/manual-import/preview",
        user=current_user,
        details=f"source={payload.source_slug}, dataset={payload.dataset_key}, outcome={outcome.get('outcome_status')}",
    )
    return outcome


@router.post("/d3/manual-import/confirm")
def confirm_d3_manual_import(
    payload: D3ManualImportPayload,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("analyst", "admin")),
):
    if not payload.confirmed or not payload.preview_token:
        raise HTTPException(status_code=400, detail="confirmed=true and preview_token are required before ingestion.")
    if not payload.file_path:
        raise HTTPException(status_code=400, detail="file_path from preview response is required.")
    try:
        outcome = execute_manual_official_import(
            db,
            source_slug=payload.source_slug,
            dataset_key=payload.dataset_key,
            dataset_type=payload.dataset_type,
            file_path=payload.file_path,
            state_name=payload.state_name,
            city_name=payload.city_name,
            start_date=payload.start_date,
            end_date=payload.end_date,
            dry_run=False,
            confirmed=True,
            preview_token=payload.preview_token,
            require_confirmation=True,
            user_id=current_user.id,
        )
    except PreviewSigningConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    if outcome.get("outcome_status") == "confirmation_required":
        raise HTTPException(status_code=400, detail=outcome.get("error") or "Invalid preview confirmation token.")
    record_audit_log(
        db,
        request,
        action="d3_manual_import_confirm",
        resource="/system/d3/manual-import/confirm",
        user=current_user,
        details=f"source={payload.source_slug}, dataset={payload.dataset_key}, accepted={outcome.get('records_accepted')}",
    )
    return outcome


@router.post("/d3/manual-import")
def trigger_d3_manual_import(
    payload: D3ManualImportPayload,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("analyst", "admin")),
):
    if not payload.file_path:
        raise HTTPException(status_code=400, detail="file_path is required.")
    try:
        outcome = execute_manual_official_import(
            db,
            source_slug=payload.source_slug,
            dataset_key=payload.dataset_key,
            dataset_type=payload.dataset_type,
            file_path=payload.file_path,
            state_name=payload.state_name,
            city_name=payload.city_name,
            start_date=payload.start_date,
            end_date=payload.end_date,
            dry_run=payload.dry_run,
            confirmed=payload.confirmed,
            preview_token=payload.preview_token,
            require_confirmation=not payload.dry_run,
            user_id=current_user.id,
        )
    except PreviewSigningConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    if outcome.get("outcome_status") == "confirmation_required":
        raise HTTPException(status_code=400, detail=outcome.get("error") or "Preview confirmation required for non-dry-run HTTP imports.")
    record_audit_log(
        db,
        request,
        action="d3_manual_official_import",
        resource="/system/d3/manual-import",
        user=current_user,
        details=f"source={payload.source_slug}, dataset={payload.dataset_key}, outcome={outcome.get('outcome_status')}",
    )
    return outcome
