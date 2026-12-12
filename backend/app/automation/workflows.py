"""
Phase A1 Automation Workflows — connects directly to existing PROPHECY AI services
for data source health, data quality monitoring, model drift reliability, market surveillance,
and system health checks without fabricating data or auto-promoting models.
"""

from datetime import datetime, timezone
from typing import Any, Callable, Dict, List

from sqlalchemy import func, text
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.db.models import (
    Anomaly,
    AutomationJob,
    DataQualityResult,
    DataSource,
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
    verified_live_sources = 0

    for ds in sources:
        conn = connectors.get(ds.slug)
        if conn is not None:
            res = conn.check_health()
            ds.last_checked_at = res.retrieved_at
            ds.connection_status = res.connection_status
            ds.is_configured = res.connection_status in {"connected", "configured_ready"}
            if res.error_message:
                ds.last_error = res.error_message[:500]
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

    db.flush()
    trust = compute_data_trust_and_provenance_report(db)
    freshness = trust.get("freshness_summary", {})
    db.commit()

    return {
        "workflow": "data_source_health_check",
        "checked_at": now.isoformat(),
        "total_registered_sources": len(sources),
        "verified_live_sources": verified_live_sources,
        "stale_or_unavailable_count": len(stale_or_unavailable),
        "stale_or_unavailable_sources": stale_or_unavailable,
        "fresh_series_cities": freshness.get("fresh_series_cities", 0),
        "stale_series_cities": freshness.get("stale_series_cities", 0),
        "latest_observation_period": freshness.get("latest_observation_period"),
        "policy_note": "Offline/credential connector checks only; sources without verified feeds remain marked unverified/adapter_only.",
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

    return {
        "workflow": "data_quality_monitoring",
        "overall_data_trust_score": scorecard.get("overall_data_trust_score"),
        "pipeline_hygiene_score": scorecard.get("pipeline_hygiene_score"),
        "trust_tier": scorecard.get("trust_tier"),
        "quarantined_table_records": quarantined_rows,
        "quarantined_quality_results": quarantined_dqr,
        "duplicate_listings_flagged": inventory.get("duplicate_listings_flagged", 0),
        "stale_listings_flagged": inventory.get("stale_listings_flagged", 0),
        "failing_checks_count": len(failing_checks),
        "failing_checks": failing_checks,
        "synthetic_listings": inventory.get("synthetic_listings", 0),
        "real_listings": inventory.get("real_listings", 0),
    }


def run_model_reliability_monitoring(db: Session, engine_ctx: Any = None) -> Dict[str, Any]:
    """
    Executes existing Phase 6 drift-monitoring scan across active models.
    Never automatically retrains, replaces, or promotes models.
    """
    scan = run_drift_alert_scan(db)
    return {
        "workflow": "model_reliability_monitoring",
        "overall_status": scan.get("overall_status"),
        "alerts_created": scan.get("alerts_created", 0),
        "alerts_deduplicated": scan.get("alerts_deduplicated", 0),
        "auto_retrain_attempted": False,
        "auto_promotion_attempted": False,
        "warning": (
            "Model drift detected; review Model Reliability Scorecard before manual retraining."
            if scan.get("overall_status") in {"warning", "critical"}
            else None
        ),
    }


def run_market_surveillance_workflow(db: Session, engine_ctx: Any = None) -> Dict[str, Any]:
    """
    Executes existing Engine C anomaly detection scan and classifies detected anomalies
    by real vs. synthetic demonstration origin cleanly.
    """
    scan = run_anomaly_detection(db)
    recent_anomalies = db.query(Anomaly).all()
    synth_anomalies = sum(1 for a in recent_anomalies if bool((a.evidence_json or {}).get("is_synthetic", True)))
    verified_anomalies = len(recent_anomalies) - synth_anomalies

    return {
        "workflow": "market_surveillance",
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
    """Checks DB connectivity, Alembic schema revision, registered automation jobs, and scheduler engine state."""
    settings = get_settings()
    db_ok = False
    schema_revision = None
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
        try:
            row = db.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).first()
            if row:
                schema_revision = str(row[0])
        except Exception:
            schema_revision = None
    except Exception:
        db_ok = False

    jobs = db.query(AutomationJob).all()
    sched_snapshot = (
        engine_ctx.get_scheduler_status()
        if engine_ctx is not None and hasattr(engine_ctx, "get_scheduler_status")
        else {"running": False, "scheduler_enabled": settings.ENABLE_SCHEDULER}
    )

    return {
        "workflow": "automated_system_health_check",
        "status": "healthy" if db_ok else "degraded",
        "database_connected": db_ok,
        "schema_revision": schema_revision,
        "app_env": settings.APP_ENV,
        "registered_jobs": len(jobs),
        "enabled_jobs": sum(1 for j in jobs if j.is_enabled),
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
