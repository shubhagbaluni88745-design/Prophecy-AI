"""
Phase A1 Automation Workflows — connects directly to existing PROPHECY AI services
for data source health, data quality monitoring, model drift reliability, market surveillance,
and system health checks without fabricating data or auto-promoting models.

Phase A1.5 Hardening:
- Distinguishes `SUCCESS`, `SUCCESS_WITH_WARNINGS`, `INSUFFICIENT_DATA`,
  `UNAVAILABLE_EXTERNAL_SOURCE`, `SKIPPED`, and `FAILED`.
- Never interprets unavailable external feeds or missing DB records as validated market data.
- Never reports `SUCCESS` when a critical check (e.g. DB connectivity) fails.
"""

from datetime import datetime, timezone
from typing import Any, Callable, Dict, List

from sqlalchemy import func, text
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.logging import redact_secrets
from backend.app.db.models import (
    Anomaly,
    AutomationJob,
    DataQualityResult,
    DataSource,
    MarketObservation,
    OfficialDataset,
    PropertyListing,
    QuarantinedRecord,
)
from data_engine.connectors.indian_sources import (
    DataGovInConnector,
    LicensedListingsConnector,
    MOSPIConnector,
    NHBResidexConnector,
    RBIDbieConnector,
    UPReraConnector,
)
from data_engine.pipeline.official_registry import ensure_official_source_and_dataset_registry
from data_engine.pipeline.trust_report import compute_data_trust_and_provenance_report
from ml_engine.anomaly.detector import run_anomaly_detection
from ml_engine.reliability.drift import run_drift_alert_scan


def run_data_source_health_check(db: Session, engine_ctx: Any = None) -> Dict[str, Any]:
    """
    Checks registered DataSource statuses, offline bulk/credential connector health
    (without making risky unrequested scrapes), and source freshness metadata.
    Never claims a source is live or verified without evidence.
    """
    now = datetime.now(timezone.utc)
    if db.query(DataSource).count() > 0:
        ensure_official_source_and_dataset_registry(db)
    connectors = {
        c.slug: c
        for c in (
            RBIDbieConnector(),
            NHBResidexConnector(),
            MOSPIConnector(),
            DataGovInConnector(),
            UPReraConnector(),
            LicensedListingsConnector(),
        )
    }

    sources = db.query(DataSource).order_by(DataSource.id.asc()).all()
    stale_or_unavailable: List[Dict[str, Any]] = []
    connector_errors: List[Dict[str, str]] = []
    verified_live_sources = 0

    for ds in sources:
        conn = connectors.get(ds.slug)
        if conn is not None:
            try:
                res = conn.check_health()
                ds.last_checked_at = res.retrieved_at
                ds.connection_status = res.connection_status
                ds.is_configured = res.connection_status in {"connected", "configured_ready"}
                if res.error_message:
                    ds.last_error = redact_secrets(res.error_message)[:500]
            except Exception as exc:
                safe_err = redact_secrets(str(exc))[:500]
                ds.last_checked_at = now
                ds.connection_status = "error"
                ds.is_configured = False
                ds.last_error = safe_err
                connector_errors.append({"slug": ds.slug, "error": safe_err})
        else:
            ds.last_checked_at = now

        if ds.connection_status == "connected" and ds.verification_status == "verified_official":
            verified_live_sources += 1
        elif ds.slug != "synthetic_demo_engine":
            stale_or_unavailable.append(
                {
                    "slug": ds.slug,
                    "name": ds.name,
                    "connection_status": ds.connection_status,
                    "verification_status": ds.verification_status,
                    "last_success_at": ds.last_success_at.isoformat() if ds.last_success_at else None,
                }
            )

    if sources and connector_errors and len(connector_errors) >= sum(1 for ds in sources if ds.slug in connectors):
        db.commit()
        raise RuntimeError(f"All external source connectors errored during health check ({len(connector_errors)} failures).")

    db.flush()
    trust = compute_data_trust_and_provenance_report(db)
    freshness = trust.get("freshness_summary", {})
    datasets = db.query(OfficialDataset).all()
    db.commit()

    warnings: List[str] = []
    if not sources:
        outcome_status = "INSUFFICIENT_DATA"
        data_availability = "INSUFFICIENT_DATA"
        warnings.append("No DataSource entries are registered in the database.")
    elif verified_live_sources == 0 and stale_or_unavailable:
        outcome_status = "UNAVAILABLE_EXTERNAL_SOURCE"
        data_availability = "UNAVAILABLE_EXTERNAL_SOURCE"
        warnings.append(
            "All external real-estate feeds are offline/adapter_only/auth_required (0 verified live sources); "
            "live market-data validation is unavailable."
        )
    elif stale_or_unavailable or connector_errors:
        outcome_status = "SUCCESS_WITH_WARNINGS"
        data_availability = "PARTIAL_EXTERNAL_AVAILABILITY"
        warnings.append(
            f"{len(stale_or_unavailable)} registered external sources are stale/unavailable "
            f"({len(connector_errors)} connector errors)."
        )
    else:
        outcome_status = "SUCCESS"
        data_availability = "VERIFIED_LIVE_AVAILABLE"

    return {
        "workflow": "data_source_health_check",
        "outcome_status": outcome_status,
        "data_availability": data_availability,
        "market_data_validated": verified_live_sources > 0,
        "warnings": warnings,
        "checked_at": now.isoformat(),
        "total_registered_sources": len(sources),
        "verified_live_sources": verified_live_sources,
        "stale_or_unavailable_count": len(stale_or_unavailable),
        "stale_or_unavailable_sources": stale_or_unavailable,
        "connector_errors": connector_errors,
        "fresh_series_cities": freshness.get("fresh_series_cities", 0),
        "stale_series_cities": freshness.get("stale_series_cities", 0),
        "latest_observation_period": freshness.get("latest_observation_period"),
        "official_datasets_total": len(datasets),
        "licence_verified_datasets": sum(1 for d in datasets if d.license_status == "verified"),
        "approved_for_ingestion_datasets": sum(1 for d in datasets if d.approved_for_ingestion),
        "checksum_verified_datasets": sum(1 for d in datasets if bool(d.sha256_checksum)),
        "blocked_or_restricted_datasets": sum(
            1 for d in datasets if d.acquisition_status in {"auth_required", "access_restricted", "unavailable"}
        ),
        "policy_note": "Offline/credential connector & D2 dataset licence checks only; unverified/restricted feeds remain blocked.",
    }


def run_data_quality_monitoring(db: Session, engine_ctx: Any = None) -> Dict[str, Any]:
    """
    Executes existing Data Trust & Provenance quality checks, tracks quarantined/duplicate
    records, and persists a summary snapshot without altering verified source records.
    """
    trust = compute_data_trust_and_provenance_report(db)
    scorecard = trust.get("quality_scorecard", {})
    inventory = trust.get("inventory", {})
    checks = trust.get("quality_checks", [])

    quarantined_rows = db.query(func.count(QuarantinedRecord.id)).scalar() or 0
    quarantined_dqr = (
        db.query(func.count(DataQualityResult.id))
        .filter(DataQualityResult.status == "quarantined")
        .scalar()
        or 0
    )

    failing_checks = [
        {"check_id": c["check_id"], "label": c["label"], "violations": c["violations"], "pass_rate_pct": c["pass_rate_pct"]}
        for c in checks
        if c.get("violations", 0) > 0
    ]

    synthetic_listings = inventory.get("synthetic_listings", 0)
    real_listings = inventory.get("real_listings", 0)
    total_obs = inventory.get("total_market_observations", 0)

    warnings: List[str] = []
    if real_listings == 0 and synthetic_listings == 0 and total_obs == 0:
        outcome_status = "INSUFFICIENT_DATA"
        data_availability = "INSUFFICIENT_DATA"
        warnings.append("Insufficient listings or market observations to evaluate pipeline data quality.")
    else:
        if real_listings == 0:
            warnings.append("Zero verified real listings ingested; quality checks evaluated demonstration/available records only.")
        if failing_checks:
            warnings.append(f"{len(failing_checks)} data-quality check(s) reported violations.")
        if quarantined_rows > 0 or quarantined_dqr > 0:
            warnings.append(f"Quarantined records detected (table={quarantined_rows}, quality_results={quarantined_dqr}).")
        outcome_status = "SUCCESS_WITH_WARNINGS" if warnings else "SUCCESS"
        data_availability = "SYNTHETIC_DEMO_ONLY" if real_listings == 0 else "VERIFIED_AND_DEMO_PRESENT"

    return {
        "workflow": "data_quality_monitoring",
        "outcome_status": outcome_status,
        "data_availability": data_availability,
        "warnings": warnings,
        "overall_data_trust_score": scorecard.get("overall_data_trust_score"),
        "pipeline_hygiene_score": scorecard.get("pipeline_hygiene_score"),
        "trust_tier": scorecard.get("trust_tier"),
        "quarantined_table_records": quarantined_rows,
        "quarantined_quality_results": quarantined_dqr,
        "duplicate_listings_flagged": inventory.get("duplicate_listings_flagged", 0),
        "stale_listings_flagged": inventory.get("stale_listings_flagged", 0),
        "failing_checks_count": len(failing_checks),
        "failing_checks": failing_checks,
        "synthetic_listings": synthetic_listings,
        "real_listings": real_listings,
    }


def run_model_reliability_monitoring(db: Session, engine_ctx: Any = None) -> Dict[str, Any]:
    """
    Executes existing Phase 6 drift-monitoring scan across active models.
    Never automatically retrains, replaces, or promotes models.
    """
    scan = run_drift_alert_scan(db)
    overall_status = scan.get("overall_status")
    warnings: List[str] = []

    if overall_status in {"insufficient_data", "unavailable", None}:
        outcome_status = "INSUFFICIENT_DATA"
        warnings.append("Insufficient production/outcome records for full model drift statistical evaluation.")
    elif overall_status in {"warning", "critical"}:
        outcome_status = "SUCCESS_WITH_WARNINGS"
        warnings.append("Model drift detected; review Model Reliability Scorecard before manual retraining.")
    else:
        outcome_status = "SUCCESS"

    return {
        "workflow": "model_reliability_monitoring",
        "outcome_status": outcome_status,
        "overall_status": overall_status,
        "alerts_created": scan.get("alerts_created", 0),
        "alerts_deduplicated": scan.get("alerts_deduplicated", 0),
        "auto_retrain_attempted": False,
        "auto_promotion_attempted": False,
        "warnings": warnings,
        "warning": warnings[0] if warnings else None,
    }


def run_market_surveillance_workflow(db: Session, engine_ctx: Any = None) -> Dict[str, Any]:
    """
    Executes existing Engine C anomaly detection scan and classifies detected anomalies
    by real vs. synthetic demonstration origin cleanly.
    """
    listing_count = db.query(func.count(PropertyListing.id)).scalar() or 0
    obs_count = db.query(func.count(MarketObservation.id)).scalar() or 0

    scan = run_anomaly_detection(db)
    recent_anomalies = db.query(Anomaly).all()
    synth_anomalies = sum(1 for a in recent_anomalies if bool((a.evidence_json or {}).get("is_synthetic", True)))
    verified_anomalies = len(recent_anomalies) - synth_anomalies

    warnings: List[str] = []
    if listing_count == 0 and obs_count == 0:
        outcome_status = "INSUFFICIENT_DATA"
        data_availability = "INSUFFICIENT_DATA"
        warnings.append("No listings or market observations available for anomaly surveillance.")
    elif verified_anomalies == 0:
        outcome_status = "SUCCESS_WITH_WARNINGS"
        data_availability = "SYNTHETIC_DEMO_ONLY"
        warnings.append("Anomalies reflect synthetic demonstration cohorts (`is_synthetic=True`), not verified live market feeds.")
    else:
        outcome_status = "SUCCESS"
        data_availability = "VERIFIED_SIGNALS_PRESENT"

    return {
        "workflow": "market_surveillance",
        "outcome_status": outcome_status,
        "data_availability": data_availability,
        "warnings": warnings,
        "total_detected": scan.get("total_detected", 0),
        "stored_count": scan.get("stored_count", 0),
        "market_shift_count": scan.get("market_shift_count", 0),
        "data_quality_count": scan.get("data_quality_count", 0),
        "detectors_executed": scan.get("detectors_executed", []),
        "synthetic_anomaly_records": synth_anomalies,
        "verified_anomaly_records": verified_anomalies,
        "demonstration_disclosure": "Anomalies tagged is_synthetic=True reflect demonstration cohorts, not live verified market feeds.",
    }


def run_automated_system_health_check(db: Session, engine_ctx: Any = None) -> Dict[str, Any]:
    """
    Checks DB connectivity, Alembic schema revision, registered automation jobs,
    scheduler engine state, and bounded execution history retention.
    Raises on DB failure so a broken database never records a false SUCCESS.
    """
    settings = get_settings()
    try:
        db.execute(text("SELECT 1")).scalar()
    except Exception as exc:
        raise RuntimeError(f"Database connectivity check failed: {exc}") from exc

    schema_revision = None
    try:
        row = db.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).first()
        if row:
            schema_revision = str(row[0])
    except Exception:
        schema_revision = None

    jobs = db.query(AutomationJob).all()
    retention_pruned: Dict[str, int] = {"deleted_by_age": 0, "deleted_by_cap": 0, "total_pruned": 0}
    eng_obj = getattr(engine_ctx, "engine", engine_ctx)
    if eng_obj is not None and hasattr(eng_obj, "prune_execution_history"):
        retention_pruned = eng_obj.prune_execution_history(db)

    sched_snapshot = (
        engine_ctx.get_scheduler_status()
        if engine_ctx is not None and hasattr(engine_ctx, "get_scheduler_status")
        else {"running": False, "scheduler_enabled": settings.ENABLE_SCHEDULER}
    )

    warnings: List[str] = []
    sched_state = sched_snapshot.get("scheduler_state")
    if sched_state in {"blocked_multi_worker", "blocked_lock_held"}:
        warnings.append(str(sched_snapshot.get("status_message") or f"Scheduler state: {sched_state}"))
    elif not sched_snapshot.get("scheduler_enabled", True):
        warnings.append("Scheduler is disabled via configuration; manual API execution remains active.")
    elif sched_snapshot.get("scheduler_mode") == "dedicated" and not sched_snapshot.get("lock_owner"):
        warnings.append("Dedicated scheduler mode configured, but no active dedicated scheduler lock owner was detected.")

    outcome_status = "SUCCESS_WITH_WARNINGS" if warnings else "SUCCESS"

    return {
        "workflow": "automated_system_health_check",
        "outcome_status": outcome_status,
        "warnings": warnings,
        "status": "healthy" if not warnings else "healthy_with_warnings",
        "database_connected": True,
        "schema_revision": schema_revision,
        "app_env": settings.APP_ENV,
        "registered_jobs": len(jobs),
        "enabled_jobs": sum(1 for j in jobs if j.is_enabled),
        "retention_pruned": retention_pruned,
        "scheduler": sched_snapshot,
    }


WORKFLOW_REGISTRY: Dict[str, Callable[..., Dict[str, Any]]] = {
    "data_source_health_check": run_data_source_health_check,
    "data_quality_monitoring": run_data_quality_monitoring,
    "model_reliability_monitoring": run_model_reliability_monitoring,
    "market_surveillance": run_market_surveillance_workflow,
    "automated_system_health_check": run_automated_system_health_check,
}


def build_default_automation_jobs() -> List[Dict[str, Any]]:
    settings = get_settings()
    return [
        {
            "job_key": "data_source_health_check",
            "job_name": "Data Source Health Check",
            "job_type": "data_source_health_check",
            "description": "Checks registered external/bulk Indian source statuses, connection readiness, and freshness metadata without fabricating connectivity.",
            "schedule_type": "interval",
            "schedule_config_json": {"interval_minutes": max(5, settings.FRESHNESS_CHECK_INTERVAL_MINUTES)},
            "max_retries": 2,
            "timeout_seconds": 60,
        },
        {
            "job_key": "data_quality_monitoring",
            "job_name": "Data Quality Monitoring",
            "job_type": "data_quality_monitoring",
            "description": "Evaluates Phase 1 trust scorecard, duplicates, staleness flags, and quarantined records across data pipelines.",
            "schedule_type": "interval",
            "schedule_config_json": {"interval_minutes": 120},
            "max_retries": 2,
            "timeout_seconds": 90,
        },
        {
            "job_key": "model_reliability_monitoring",
            "job_name": "Model Reliability Monitoring",
            "job_type": "model_reliability_monitoring",
            "description": "Runs Phase 6 PSI/KS feature, prediction, and performance drift scans without auto-retraining or promoting models.",
            "schedule_type": "interval",
            "schedule_config_json": {"interval_minutes": 180},
            "max_retries": 1,
            "timeout_seconds": 120,
        },
        {
            "job_key": "market_surveillance",
            "job_name": "Market Surveillance Scan",
            "job_type": "market_surveillance",
            "description": "Executes Engine C multi-detector anomaly scan and tracks synthetic vs. verified market signals.",
            "schedule_type": "interval",
            "schedule_config_json": {"interval_minutes": max(15, settings.ANOMALY_SCAN_INTERVAL_MINUTES)},
            "max_retries": 1,
            "timeout_seconds": 120,
        },
        {
            "job_key": "automated_system_health_check",
            "job_name": "Automated System Health Check",
            "job_type": "automated_system_health_check",
            "description": "Verifies FastAPI backend readiness, database connectivity, Alembic schema revision, and APScheduler state.",
            "schedule_type": "interval",
            "schedule_config_json": {"interval_minutes": 15},
            "max_retries": 1,
            "timeout_seconds": 30,
        },
    ]


DEFAULT_AUTOMATION_JOBS = build_default_automation_jobs()
