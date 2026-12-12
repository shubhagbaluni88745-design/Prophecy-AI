"""
Phase A2 Intelligent Notification System.

Reuses the existing `Notification` and `UserPreference` SQLAlchemy models cleanly.
Explicitly separates:
  - in-app database persistence (`delivery_channel="in_app"`)
  - external email delivery (`disabled_not_configured` unless real SMTP settings exist)
Never claims an in-app notification was emailed.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from backend.app.automation.engine import sanitize_payload, sanitize_secret_text
from backend.app.core.config import get_settings
from backend.app.db.models import Notification, UserPreference

NOTIFICATION_CATEGORIES = (
    "critical_system_failure",
    "data_source_outage",
    "data_quality_warning",
    "model_reliability_warning",
    "market_surveillance_anomaly",
    "automation_failure",
    "automation_recovery",
    "system_recovery",
)

SEVERITY_RANK = {"info": 1, "warning": 2, "critical": 3}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def get_delivery_channel_status() -> Dict[str, Any]:
    """Reports honest runtime channel availability; email stays disabled without SMTP config."""
    settings = get_settings()
    smtp_host = getattr(settings, "SMTP_HOST", "") or ""
    email_configured = bool(str(smtp_host).strip())
    return {
        "in_app": {
            "enabled": True,
            "configured": True,
            "status": "active",
        },
        "email": {
            "enabled": False,
            "configured": email_configured,
            "status": "disabled_not_configured",
            "note": (
                "Email provider/SMTP settings are not configured; notifications are stored "
                "in-app only and are never reported as emailed."
            ),
        },
    }


def serialize_notification(n: Notification) -> Dict[str, Any]:
    meta = n.metadata_json or {}
    return {
        "id": n.id,
        "alert_id": n.alert_id,
        "user_id": n.user_id,
        "title": n.title,
        "message": n.message,
        "description": n.message,
        "severity": n.severity,
        "category": n.category or meta.get("category") or "automation_event",
        "source_event_id": n.source_event_id,
        "related_execution_id": n.related_execution_id,
        "city_id": n.city_id if n.city_id is not None else meta.get("city_id"),
        "locality_id": n.locality_id if n.locality_id is not None else meta.get("locality_id"),
        "dedup_key": n.dedup_key,
        "is_read": bool(n.is_read),
        "acknowledged": n.acknowledged_at is not None,
        "acknowledged_at": n.acknowledged_at.isoformat() if n.acknowledged_at else None,
        "acknowledged_by_user_id": n.acknowledged_by_user_id,
        "delivery_channel": n.delivery_channel or "in_app",
        "email_delivery_status": n.email_delivery_status or "disabled_not_configured",
        "is_demonstration": bool(
            meta.get("is_demonstration")
            or meta.get("is_synthetic")
            or meta.get("data_origin") == "synthetic_demo"
        ),
        "metadata": meta,
        "created_at": n.created_at.isoformat() if n.created_at else None,
    }


def serialize_notification_preferences(pref: Optional[UserPreference]) -> Dict[str, Any]:
    channels = get_delivery_channel_status()
    if pref is None:
        return {
            "in_app_notifications_enabled": True,
            "email_notifications_enabled": False,
            "email_delivery_available": channels["email"]["configured"],
            "email_delivery_status": channels["email"]["status"],
            "minimum_notification_severity": "info",
            "notify_price_alerts": True,
            "notify_drift_alerts": True,
            "notify_system_failures": True,
            "notify_data_quality": True,
            "notify_automation_events": True,
            "channels": channels,
            "updated_at": None,
        }
    return {
        "in_app_notifications_enabled": bool(pref.in_app_notifications_enabled),
        # Never claim email delivery is active if server SMTP is not configured
        "email_notifications_enabled": bool(pref.email_notifications_enabled) and channels["email"]["configured"],
        "email_delivery_available": channels["email"]["configured"],
        "email_delivery_status": channels["email"]["status"],
        "minimum_notification_severity": pref.minimum_notification_severity or "info",
        "notify_price_alerts": bool(pref.notify_price_alerts),
        "notify_drift_alerts": bool(pref.notify_drift_alerts),
        "notify_system_failures": bool(pref.notify_system_failures),
        "notify_data_quality": bool(pref.notify_data_quality),
        "notify_automation_events": bool(pref.notify_automation_events),
        "channels": channels,
        "updated_at": pref.updated_at.isoformat() if pref.updated_at else None,
    }


def create_notification(
    db: Session,
    *,
    title: str,
    message: str,
    severity: str = "info",
    category: str = "automation_failure",
    source_event_id: Optional[int] = None,
    related_execution_id: Optional[int] = None,
    user_id: Optional[int] = None,
    city_id: Optional[int] = None,
    locality_id: Optional[int] = None,
    dedup_key: Optional[str] = None,
    dedup_window_minutes: int = 120,
    metadata: Optional[Dict[str, Any]] = None,
) -> tuple[Optional[Notification], bool]:
    """
    Persists a deduplicated, secret-sanitized in-app Notification.
    Returns `(notification, created)`. If deduplicated, returns `(existing, False)`.
    """
    clean_sev = severity if severity in SEVERITY_RANK else "info"
    clean_cat = category if category in NOTIFICATION_CATEGORIES else category[:64]
    clean_title = sanitize_secret_text(title)[:220]
    clean_message = sanitize_secret_text(message)[:4000]
    clean_meta = sanitize_payload(dict(metadata or {}))
    clean_meta["category"] = clean_cat
    clean_meta["persisted_channel"] = "in_app"
    clean_meta["external_email_sent"] = False

    now = _utcnow()
    if dedup_key:
        cutoff = now - timedelta(minutes=max(1, dedup_window_minutes))
        recent = (
            db.query(Notification)
            .filter(Notification.dedup_key == dedup_key)
            .order_by(Notification.id.desc())
            .first()
        )
        if recent is not None:
            rec_ts = _ensure_utc(recent.created_at)
            if rec_ts is not None and rec_ts >= cutoff:
                return recent, False

    notif = Notification(
        user_id=user_id,
        category=clean_cat,
        source_event_id=source_event_id,
        related_execution_id=related_execution_id,
        city_id=city_id,
        locality_id=locality_id,
        dedup_key=dedup_key[:128] if dedup_key else None,
        title=clean_title,
        message=clean_message,
        severity=clean_sev,
        metadata_json=clean_meta,
        is_read=False,
        delivery_channel="in_app",
        email_delivery_status="disabled_not_configured",
    )
    db.add(notif)
    db.flush()
    return notif, True
