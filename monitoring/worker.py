from datetime import datetime, timedelta, timezone
import signal
import sys

from apscheduler.schedulers.blocking import BlockingScheduler
from sqlalchemy import desc

from backend.app.core.config import get_settings, validate_runtime_security
from backend.app.core.logging import logger
from backend.app.db.models import Alert, DataSource, MarketObservation, Notification
from backend.app.db.session import SessionLocal
from data_engine.pipeline.ingestion_service import run_connector_sync
from ml_engine.anomaly.detector import run_anomaly_detection
from ml_engine.reliability.monitor import evaluate_model_drift_and_health


def evaluate_alert_rules(db) -> int:
    """Evaluates active Alert rules against latest MarketObservations and creates Notifications."""
    alerts = db.query(Alert).filter(Alert.is_active.is_(True)).all()
    created = 0
    now = datetime.now(timezone.utc)

    for alert in alerts:
        q = db.query(MarketObservation).filter(MarketObservation.observation_type == "asking_price")
        if alert.locality_id:
            q = q.filter(MarketObservation.locality_id == alert.locality_id)
        elif alert.city_id:
            q = q.filter(MarketObservation.city_id == alert.city_id)

        latest = q.order_by(desc(MarketObservation.period_date)).first()
        if not latest:
            continue

        metric_val = getattr(latest, alert.condition_metric, None)
        if metric_val is None:
            continue

        triggered = False
        op = alert.condition_operator
        thr = alert.threshold_value
        if op == ">" and metric_val > thr:
            triggered = True
        elif op == ">=" and metric_val >= thr:
            triggered = True
        elif op == "<" and metric_val < thr:
            triggered = True
        elif op == "<=" and metric_val <= thr:
            triggered = True

        if not triggered:
            continue

        # Avoid duplicate unread notifications for the same alert within 24 hours
        recent = (
            db.query(Notification)
            .filter(
                Notification.alert_id == alert.id,
                Notification.created_at >= now - timedelta(hours=24),
            )
            .first()
        )
        if recent:
            continue

        demo_prefix = "[DEMO SIGNAL] " if latest.is_synthetic else ""
        db.add(
            Notification(
                alert_id=alert.id,
                user_id=alert.user_id,
                title=f"{demo_prefix}Alert Triggered: {alert.name}",
                message=(
                    f"{alert.condition_metric} reached {metric_val:.2f} (threshold {op} {thr:.2f}) "
                    f"as of {latest.period_date.isoformat()} (origin: {latest.data_origin})."
                ),
                severity="warning",
                metadata_json={
                    "metric": alert.condition_metric,
                    "observed_value": metric_val,
                    "threshold": thr,
                    "period_date": latest.period_date.isoformat(),
                    "data_origin": latest.data_origin,
                    "is_synthetic": bool(latest.is_synthetic),
                },
            )
        )
        created += 1

    db.commit()
    return created


def job_connector_sync():
    try:
        with SessionLocal() as db:
            res = run_connector_sync(db)
            logger.info("Scheduled connector sync completed", extra={"extra_data": {"results": res}})
    except Exception:
        logger.exception("Scheduled connector sync failed")


def job_freshness_and_alerts():
    try:
        with SessionLocal() as db:
            now = datetime.now(timezone.utc)
            stale_sources = 0
            for s in db.query(DataSource).all():
                if s.last_checked_at:
                    ts = s.last_checked_at if s.last_checked_at.tzinfo else s.last_checked_at.replace(tzinfo=timezone.utc)
                    if now - ts > timedelta(hours=24):
                        stale_sources += 1
            fired = evaluate_alert_rules(db)
            logger.info("Freshness & alert job finished", extra={"extra_data": {"stale_sources": stale_sources, "alerts_fired": fired}})
    except Exception:
        logger.exception("Scheduled freshness & alert job failed")


def job_anomaly_and_drift():
    try:
        with SessionLocal() as db:
            anom = run_anomaly_detection(db)
            drift = evaluate_model_drift_and_health(db)
            logger.info(
                "Scheduled anomaly & drift scan finished",
                extra={"extra_data": {"anomalies": anom, "models": drift["total_registered_models"]}},
            )
    except Exception:
        logger.exception("Scheduled anomaly & drift scan failed")


def main():
    settings = get_settings()
    for warning in validate_runtime_security(settings):
        logger.warning(warning)
    if not settings.ENABLE_SCHEDULER:
        logger.info("Worker scheduler disabled via ENABLE_SCHEDULER=false")
        return

    scheduler = BlockingScheduler(timezone="UTC")
    scheduler.add_job(job_connector_sync, "interval", minutes=settings.INGESTION_INTERVAL_MINUTES, id="connector_sync")
    scheduler.add_job(job_freshness_and_alerts, "interval", minutes=settings.FRESHNESS_CHECK_INTERVAL_MINUTES, id="freshness_alerts")
    scheduler.add_job(job_anomaly_and_drift, "interval", minutes=settings.ANOMALY_SCAN_INTERVAL_MINUTES, id="anomaly_drift")

    def _shutdown(signum, frame):
        logger.info("Shutting down APScheduler worker")
        scheduler.shutdown(wait=False)
        sys.exit(0)

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    logger.info("PROPHECY AI APScheduler worker started")
    job_freshness_and_alerts()
    scheduler.start()


if __name__ == "__main__":
    main()
