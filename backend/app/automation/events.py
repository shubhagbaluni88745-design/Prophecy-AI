"""
Phase A2 Event-Driven Automation Engine & Controlled Rule Evaluation.

Uses a PostgreSQL/SQLite transactional outbox (`automation_events`) and controlled
rule table (`automation_event_rules`) built cleanly on top of `AutomationEngine`
and `Notification` without introducing Kafka, Redis, or Celery.

Loop & Reliability Safeguards:
- Idempotent event enqueue via unique `idempotency_key`.
- Cooldown & deduplication windows prevent notification floods.
- Bounded retries with exponential backoff (`next_retry_at`).
- Stale `PROCESSING` recovery.
- Recursive loop guard (`MAX_EVENT_CHAIN_DEPTH = 1`): notifications never emit
  events, and event-triggered workflows cannot emit cyclic downstream events.
"""

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from datetime import datetime, timedelta, timezone
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple
import uuid

from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from backend.app.automation.engine import sanitize_payload, sanitize_secret_text
from backend.app.automation.notifications import create_notification
from backend.app.db.models import (
    AutomationEvent,
    AutomationEventRule,
    AutomationExecution,
    Notification,
)

EVENT_TYPES = (
    "DATA_SOURCE_UNAVAILABLE",
    "DATA_SOURCE_RECOVERED",
    "DATA_QUALITY_DEGRADED",
    "DATA_QUALITY_RECOVERED",
    "MODEL_DRIFT_WARNING",
    "MODEL_DRIFT_CRITICAL",
    "MARKET_ANOMALY_DETECTED",
    "AUTOMATION_JOB_FAILED",
    "AUTOMATION_JOB_RECOVERED",
    "SYSTEM_HEALTH_DEGRADED",
    "SYSTEM_HEALTH_RECOVERED",
)

MAX_EVENT_CHAIN_DEPTH = 1

DEFAULT_EVENT_RULES: List[Dict[str, Any]] = [
    {
        "rule_key": "rule_data_source_unavailable",
        "name": "External Data Source Unavailable",
        "event_type": "DATA_SOURCE_UNAVAILABLE",
        "severity": "warning",
        "cooldown_minutes": 180,
        "dedup_window_minutes": 180,
        "action_type": "notify",
        "target_workflow_key": None,
        "notification_category": "data_source_outage",
        "threshold_note": "Emitted by Data Source Health Check when verified_live_sources == 0 and adapter/credential feeds remain unavailable.",
    },
    {
        "rule_key": "rule_data_source_recovered",
        "name": "External Data Source Recovered",
        "event_type": "DATA_SOURCE_RECOVERED",
        "severity": "info",
        "cooldown_minutes": 60,
        "dedup_window_minutes": 60,
        "action_type": "notify",
        "target_workflow_key": None,
        "notification_category": "automation_recovery",
        "threshold_note": "Emitted when Data Source Health Check transitions from 0 verified live sources to >=1 connected verified source.",
    },
    {
        "rule_key": "rule_data_quality_degraded",
        "name": "Data Quality Checks Degraded",
        "event_type": "DATA_QUALITY_DEGRADED",
        "severity": "warning",
        "cooldown_minutes": 120,
        "dedup_window_minutes": 120,
        "action_type": "notify",
        "target_workflow_key": None,
        "notification_category": "data_quality_warning",
        "threshold_note": "Uses existing Phase 1 validator & trust scorecard checks; discloses when synthetic demo cohorts are evaluated.",
    },
    {
        "rule_key": "rule_data_quality_recovered",
        "name": "Data Quality Checks Recovered",
        "event_type": "DATA_QUALITY_RECOVERED",
        "severity": "info",
        "cooldown_minutes": 60,
        "dedup_window_minutes": 60,
        "action_type": "notify",
        "target_workflow_key": None,
        "notification_category": "automation_recovery",
        "threshold_note": "Emitted when Data Quality Monitoring passes with 0 failing checks after a prior warning state.",
    },
    {
        "rule_key": "rule_model_drift_warning",
        "name": "Model Drift Warning",
        "event_type": "MODEL_DRIFT_WARNING",
        "severity": "warning",
        "cooldown_minutes": 180,
        "dedup_window_minutes": 180,
        "action_type": "notify",
        "target_workflow_key": None,
        "notification_category": "model_reliability_warning",
        "threshold_note": "Triggered strictly by Phase 6 PSI/KS warning thresholds (PSI >= 0.10); insufficient-data cohorts are never flagged as drift.",
    },
    {
        "rule_key": "rule_model_drift_critical",
        "name": "Model Drift Critical",
        "event_type": "MODEL_DRIFT_CRITICAL",
        "severity": "critical",
        "cooldown_minutes": 120,
        "dedup_window_minutes": 120,
        "action_type": "notify",
        "target_workflow_key": None,
        "notification_category": "model_reliability_warning",
        "threshold_note": "Triggered strictly by Phase 6 PSI/KS critical thresholds (PSI >= 0.25); manual review required (no auto-retraining).",
    },
    {
        "rule_key": "rule_market_anomaly_detected",
        "name": "Market Surveillance Anomaly Detected",
        "event_type": "MARKET_ANOMALY_DETECTED",
        "severity": "warning",
        "cooldown_minutes": 120,
        "dedup_window_minutes": 120,
        "action_type": "notify",
        "target_workflow_key": None,
        "notification_category": "market_surveillance_anomaly",
        "threshold_note": "Uses Engine C IsolationForest/MAD/ChangePoint anomaly scan; synthetic demonstration anomalies remain explicitly labeled.",
    },
    {
        "rule_key": "rule_automation_job_failed",
        "name": "Automation Job Execution Failed",
        "event_type": "AUTOMATION_JOB_FAILED",
        "severity": "warning",
        "cooldown_minutes": 30,
        "dedup_window_minutes": 60,
        "action_type": "notify",
        "target_workflow_key": None,
        "notification_category": "automation_failure",
        "threshold_note": "Emitted when an AutomationJob ends with terminal FAILED status after exhausting retry policy.",
    },
    {
        "rule_key": "rule_automation_job_recovered",
        "name": "Automation Job Execution Recovered",
        "event_type": "AUTOMATION_JOB_RECOVERED",
        "severity": "info",
        "cooldown_minutes": 30,
        "dedup_window_minutes": 60,
        "action_type": "notify",
        "target_workflow_key": None,
        "notification_category": "automation_recovery",
        "threshold_note": "Emitted when a previously FAILED AutomationJob completes a subsequent execution with SUCCESS.",
    },
    {
        "rule_key": "rule_system_health_degraded",
        "name": "System Health Degraded",
        "event_type": "SYSTEM_HEALTH_DEGRADED",
        "severity": "critical",
        "cooldown_minutes": 30,
        "dedup_window_minutes": 60,
        "action_type": "notify",
        "target_workflow_key": None,
        "notification_category": "critical_system_failure",
        "threshold_note": "Emitted when DB connectivity fails or multi-worker deployment guard blocks scheduling.",
    },
    {
        "rule_key": "rule_system_health_recovered",
        "name": "System Health Recovered",
        "event_type": "SYSTEM_HEALTH_RECOVERED",
        "severity": "info",
        "cooldown_minutes": 30,
        "dedup_window_minutes": 60,
        "action_type": "notify",
        "target_workflow_key": None,
        "notification_category": "system_recovery",
        "threshold_note": "Emitted when Automated System Health Check recovers from a prior degraded/failed state.",
    },
]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


class EventProcessor:
    """In-DB transactional outbox + bounded-retry rule processor."""

    def __init__(self) -> None:
        self._proc_lock = threading.Lock()
        self._active_event_ids: set[int] = set()

    def ensure_default_rules(self, db: Session) -> int:
        created = 0
        for spec in DEFAULT_EVENT_RULES:
            existing = db.query(AutomationEventRule).filter(AutomationEventRule.rule_key == spec["rule_key"]).first()
            if existing is None:
                db.add(AutomationEventRule(**spec))
                created += 1
        if created:
            db.commit()
        return created

    def enqueue_event(
        self,
        db: Session,
        *,
        event_type: str,
        event_source: str,
        payload: Dict[str, Any],
        idempotency_key: str,
        correlation_id: Optional[str] = None,
        source_execution_id: Optional[int] = None,
        max_retries: int = 3,
    ) -> Tuple[AutomationEvent, bool]:
        """
        Idempotently inserts an event into `automation_events`.
        Returns `(event, created)`. Duplicate `idempotency_key` returns existing row cleanly.
        """
        existing = db.query(AutomationEvent).filter(AutomationEvent.idempotency_key == idempotency_key[:128]).first()
        if existing is not None:
            return existing, False

        clean_payload = sanitize_payload(dict(payload or {}))
        loop_depth = int(clean_payload.get("loop_depth", 0) or 0)
        clean_payload["loop_depth"] = loop_depth

        ev = AutomationEvent(
            event_uid=f"evt_{uuid.uuid4().hex[:20]}",
            event_type=event_type[:64],
            event_source=event_source[:80],
            correlation_id=(correlation_id or f"corr_{uuid.uuid4().hex[:16]}")[:64],
            idempotency_key=idempotency_key[:128],
            payload_json=clean_payload,
            processing_status="PENDING",
            retry_count=0,
            max_retries=max(1, int(max_retries)),
            next_retry_at=_utcnow(),
            source_execution_id=source_execution_id,
            result_summary_json={},
        )
        db.add(ev)
        db.commit()
        db.refresh(ev)
        return ev, True

    def recover_stale_events(self, db: Session, stale_seconds: int = 180) -> int:
        """Recovers events stuck in `PROCESSING` due to worker interruption."""
        now = _utcnow()
        cutoff = now - timedelta(seconds=max(10, stale_seconds))
        stuck = (
            db.query(AutomationEvent)
            .filter(AutomationEvent.processing_status == "PROCESSING")
            .all()
        )
        recovered = 0
        for ev in stuck:
            ts = _ensure_utc(ev.updated_at or ev.created_at)
            if ts is not None and ts <= cutoff:
                ev.retry_count = int(ev.retry_count or 0) + 1
                if ev.retry_count >= int(ev.max_retries or 3):
                    ev.processing_status = "FAILED"
                    ev.processed_at = now
                    ev.error_details = "Stale PROCESSING event exceeded retry budget on recovery."
                else:
                    ev.processing_status = "PENDING"
                    ev.next_retry_at = now
                    ev.error_details = "Recovered stale PROCESSING event on restart/tick."
                recovered += 1
        if recovered:
            db.commit()
        return recovered

    def _build_notification_copy(self, ev: AutomationEvent, rule: AutomationEventRule) -> Tuple[str, str]:
        p = ev.payload_json or {}
        job_name = p.get("job_name") or p.get("job_key") or ev.event_source
        detail_parts: List[str] = []
        if p.get("summary"):
            detail_parts.append(str(p["summary"]))
        elif p.get("error"):
            detail_parts.append(str(p["error"]))
        if p.get("warnings"):
            detail_parts.append("; ".join(str(w) for w in p["warnings"][:3]))
        if p.get("is_synthetic_demo"):
            detail_parts.append("Note: signal derived from synthetic demonstration cohorts, not live market feeds.")

        title = f"{rule.name}: {job_name}"
        msg = " ".join(detail_parts).strip() or f"Event {ev.event_type} emitted by {ev.event_source} (correlation={ev.correlation_id})."
        return title, msg

    def process_event(
        self,
        db: Session,
        event_id: int,
        workflow_runner: Optional[Callable[[Session, str, str, int, int], Dict[str, Any]]] = None,
        timeout_seconds: float = 15.0,
        backoff_base_seconds: float = 15.0,
        action_override: Optional[Callable[[Session, AutomationEvent, AutomationEventRule], Dict[str, Any]]] = None,
    ) -> AutomationEvent:
        """
        Safely processes a single AutomationEvent with deduplication, cooldown enforcement,
        loop-depth prevention, timeout isolation, and exponential retry scheduling.
        """
        with self._proc_lock:
            if event_id in self._active_event_ids:
                ev_cur = db.query(AutomationEvent).filter(AutomationEvent.id == event_id).first()
                if ev_cur is not None:
                    return ev_cur
                raise ValueError(f"AutomationEvent id={event_id} not found.")
            self._active_event_ids.add(event_id)

        try:
            self.ensure_default_rules(db)
            ev = db.query(AutomationEvent).filter(AutomationEvent.id == event_id).first()
            if ev is None:
                raise ValueError(f"AutomationEvent id={event_id} not found.")
            if ev.processing_status == "PROCESSED":
                return ev

            now = _utcnow()
            ev.processing_status = "PROCESSING"
            ev.error_details = None
            db.commit()
            db.refresh(ev)

            t0 = time.perf_counter()
            payload = ev.payload_json or {}
            loop_depth = int(payload.get("loop_depth", 0) or 0)

            rules = (
                db.query(AutomationEventRule)
                .filter(AutomationEventRule.event_type == ev.event_type, AutomationEventRule.is_enabled.is_(True))
                .order_by(AutomationEventRule.id.asc())
                .all()
            )

            notifications_created = 0
            notifications_deduped = 0
            workflows_triggered: List[Dict[str, Any]] = []
            cooldown_skipped = 0
            loop_blocked = 0

            try:
                for rule in rules:
                    last_trig = _ensure_utc(rule.last_triggered_at)
                    cooldown_mins = int(rule.cooldown_minutes or 0)
                    if last_trig is not None and cooldown_mins > 0 and (now - last_trig) < timedelta(minutes=cooldown_mins):
                        cooldown_skipped += 1
                        continue

                    if action_override is not None:
                        pool = ThreadPoolExecutor(max_workers=1)
                        fut = pool.submit(action_override, db, ev, rule)
                        try:
                            out = fut.result(timeout=timeout_seconds)
                            pool.shutdown(wait=False)
                        except FuturesTimeoutError as exc:
                            pool.shutdown(wait=False, cancel_futures=True)
                            raise TimeoutError(f"Event action timed out after {timeout_seconds}s") from exc
                        if out.get("notification_created"):
                            notifications_created += 1
                        rule.last_triggered_at = now
                        continue

                    if rule.action_type in {"notify", "notify_and_workflow"}:
                        title, msg = self._build_notification_copy(ev, rule)
                        dedup_key = f"{rule.rule_key}:{ev.event_type}:{payload.get('scope_key', ev.event_source)}"
                        _, created = create_notification(
                            db,
                            title=title,
                            message=msg,
                            severity=rule.severity,
                            category=rule.notification_category,
                            source_event_id=ev.id,
                            related_execution_id=ev.source_execution_id,
                            city_id=payload.get("city_id"),
                            locality_id=payload.get("locality_id"),
                            dedup_key=dedup_key,
                            dedup_window_minutes=int(rule.dedup_window_minutes or 120),
                            metadata={
                                "event_uid": ev.event_uid,
                                "event_type": ev.event_type,
                                "event_source": ev.event_source,
                                "correlation_id": ev.correlation_id,
                                "rule_key": rule.rule_key,
                                "threshold_note": rule.threshold_note,
                                "is_synthetic": bool(payload.get("is_synthetic_demo", False)),
                                "is_demonstration": bool(payload.get("is_synthetic_demo", False)),
                            },
                        )
                        if created:
                            notifications_created += 1
                        else:
                            notifications_deduped += 1

                    if rule.action_type in {"trigger_workflow", "notify_and_workflow"} and rule.target_workflow_key:
                        if loop_depth >= MAX_EVENT_CHAIN_DEPTH or ev.event_source.endswith(f":{rule.target_workflow_key}"):
                            loop_blocked += 1
                        elif workflow_runner is not None:
                            wf_res = workflow_runner(
                                db,
                                rule.target_workflow_key,
                                ev.correlation_id,
                                ev.id,
                                loop_depth + 1,
                            )
                            workflows_triggered.append(
                                {
                                    "workflow_key": rule.target_workflow_key,
                                    "status": wf_res.get("status"),
                                    "run_id": wf_res.get("id"),
                                }
                            )

                    rule.last_triggered_at = now

                elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                done_at = _utcnow()
                ev.processing_status = "PROCESSED"
                ev.processed_at = done_at
                ev.processing_duration_ms = elapsed_ms
                ev.next_retry_at = None
                ev.error_details = None
                ev.result_summary_json = sanitize_payload(
                    {
                        "event_created": True,
                        "event_processed": True,
                        "matched_rules": len(rules),
                        "notifications_persisted": notifications_created,
                        "notifications_deduplicated": notifications_deduped,
                        "notifications_delivered_externally": 0,
                        "email_delivery_status": "disabled_not_configured",
                        "workflows_triggered": workflows_triggered,
                        "cooldown_skipped": cooldown_skipped,
                        "loop_guard_blocked": loop_blocked,
                    }
                )
                db.commit()
                db.refresh(ev)
                return ev

            except Exception as exc:
                db.rollback()
                elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                ev = db.query(AutomationEvent).filter(AutomationEvent.id == event_id).first()
                ev.retry_count = int(ev.retry_count or 0) + 1
                ev.processing_duration_ms = elapsed_ms
                ev.error_details = sanitize_secret_text(f"Event attempt {ev.retry_count}/{ev.max_retries} failed: {exc}")[:1000]
                if ev.retry_count >= int(ev.max_retries or 3):
                    ev.processing_status = "FAILED"
                    ev.processed_at = _utcnow()
                    ev.next_retry_at = None
                else:
                    ev.processing_status = "PENDING"
                    backoff_sec = min(300.0, float(backoff_base_seconds) * (2 ** (ev.retry_count - 1)))
                    ev.next_retry_at = _utcnow() + timedelta(seconds=backoff_sec)
                ev.result_summary_json = sanitize_payload(
                    {
                        "event_created": True,
                        "event_processed": False,
                        "retry_count": ev.retry_count,
                        "max_retries": ev.max_retries,
                    }
                )
                db.commit()
                db.refresh(ev)
                return ev
        finally:
            with self._proc_lock:
                self._active_event_ids.discard(event_id)

    def process_pending_events(
        self,
        db: Session,
        limit: int = 20,
        workflow_runner: Optional[Callable[[Session, str, str, int, int], Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        self.recover_stale_events(db)
        now = _utcnow()
        candidates = (
            db.query(AutomationEvent)
            .filter(AutomationEvent.processing_status == "PENDING")
            .order_by(AutomationEvent.id.asc())
            .limit(limit)
            .all()
        )
        processed = 0
        failed = 0
        requeued = 0
        for ev in candidates:
            nrt = _ensure_utc(ev.next_retry_at)
            if nrt is not None and nrt > now:
                continue
            res = self.process_event(db, ev.id, workflow_runner=workflow_runner)
            if res.processing_status == "PROCESSED":
                processed += 1
            elif res.processing_status == "FAILED":
                failed += 1
            else:
                requeued += 1
        return {
            "checked": len(candidates),
            "processed": processed,
            "failed": failed,
            "requeued": requeued,
        }

    def get_observability_metrics(self, db: Session) -> Dict[str, Any]:
        now = _utcnow()
        pending_count = db.query(func.count(AutomationEvent.id)).filter(AutomationEvent.processing_status == "PENDING").scalar() or 0
        processing_count = db.query(func.count(AutomationEvent.id)).filter(AutomationEvent.processing_status == "PROCESSING").scalar() or 0
        processed_count = db.query(func.count(AutomationEvent.id)).filter(AutomationEvent.processing_status == "PROCESSED").scalar() or 0
        failed_count = db.query(func.count(AutomationEvent.id)).filter(AutomationEvent.processing_status == "FAILED").scalar() or 0
        retried_count = db.query(func.count(AutomationEvent.id)).filter(AutomationEvent.retry_count > 0).scalar() or 0
        avg_ms = (
            db.query(func.avg(AutomationEvent.processing_duration_ms))
            .filter(AutomationEvent.processing_duration_ms.isnot(None))
            .scalar()
        )
        oldest_pending = (
            db.query(AutomationEvent)
            .filter(AutomationEvent.processing_status == "PENDING")
            .order_by(AutomationEvent.created_at.asc(), AutomationEvent.id.asc())
            .first()
        )
        oldest_age_sec: Optional[float] = None
        if oldest_pending and oldest_pending.created_at:
            oldest_age_sec = round(max(0.0, (now - _ensure_utc(oldest_pending.created_at)).total_seconds()), 2)

        notif_persisted = db.query(func.count(Notification.id)).scalar() or 0
        notif_unread = db.query(func.count(Notification.id)).filter(Notification.is_read.is_(False)).scalar() or 0

        return {
            "pending_event_count": pending_count,
            "processing_event_count": processing_count,
            "processed_event_count": processed_count,
            "failed_event_count": failed_count,
            "retried_event_count": retried_count,
            "average_processing_ms": round(float(avg_ms), 2) if avg_ms is not None else None,
            "oldest_pending_age_seconds": oldest_age_sec,
            "notification_delivery": {
                "persisted_in_app_total": notif_persisted,
                "unread_total": notif_unread,
                "external_email_delivered_total": 0,
                "email_delivery_status": "disabled_not_configured",
            },
        }


event_processor = EventProcessor()
