"""Versioned Intelligent Notification Centre & User Preferences APIs (Phase A2)."""

from datetime import datetime, timezone
from typing import Annotated, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, or_
from sqlalchemy.orm import Session

from backend.app.api.deps import get_current_user, record_audit_log
from backend.app.automation.notifications import (
    get_delivery_channel_status,
    serialize_notification,
    serialize_notification_preferences,
)
from backend.app.db.models import Notification, User, UserPreference
from backend.app.db.session import get_db

router = APIRouter(prefix="/notifications", tags=["Notifications & Preferences"])

PositiveIntPath = Annotated[int, Path(ge=1)]


class NotificationPreferencesUpdateRequest(BaseModel):
    in_app_notifications_enabled: bool = True
    email_notifications_enabled: bool = False
    minimum_notification_severity: str = Field(default="info", pattern="^(info|warning|critical)$")
    notify_price_alerts: bool = True
    notify_drift_alerts: bool = True
    notify_system_failures: bool = True
    notify_data_quality: bool = True
    notify_automation_events: bool = True


class MarkNotificationReadRequest(BaseModel):
    acknowledge: bool = False


def _visible_filter(user: User):
    return or_(Notification.user_id.is_(None), Notification.user_id == user.id)


@router.get("")
def list_notifications(
    unread_only: bool = Query(default=False),
    severity: Optional[str] = Query(default=None, pattern="^(info|warning|critical)$"),
    category: Optional[str] = Query(default=None, max_length=64),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(Notification).filter(_visible_filter(current_user))
    if unread_only:
        q = q.filter(Notification.is_read.is_(False))
    if severity is not None:
        q = q.filter(Notification.severity == severity)
    if category is not None:
        q = q.filter(Notification.category == category)

    total = q.count()
    rows = (
        q.order_by(desc(Notification.id))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    unread_count = (
        db.query(func.count(Notification.id))
        .filter(_visible_filter(current_user), Notification.is_read.is_(False))
        .scalar()
        or 0
    )
    return {
        "total": total,
        "unread_count": unread_count,
        "page": page,
        "page_size": page_size,
        "channels": get_delivery_channel_status(),
        "items": [serialize_notification(n) for n in rows],
    }


@router.get("/unread-count")
def get_unread_notification_count(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    unread = (
        db.query(func.count(Notification.id))
        .filter(_visible_filter(current_user), Notification.is_read.is_(False))
        .scalar()
        or 0
    )
    critical_unread = (
        db.query(func.count(Notification.id))
        .filter(
            _visible_filter(current_user),
            Notification.is_read.is_(False),
            Notification.severity == "critical",
        )
        .scalar()
        or 0
    )
    return {
        "unread_count": unread,
        "critical_unread_count": critical_unread,
        "channels": get_delivery_channel_status(),
    }


@router.get("/preferences")
def get_notification_preferences(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    pref = db.query(UserPreference).filter(UserPreference.user_id == current_user.id).first()
    return serialize_notification_preferences(pref)


@router.put("/preferences")
def update_notification_preferences(
    payload: NotificationPreferencesUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    channels = get_delivery_channel_status()
    email_configured = bool(channels["email"]["configured"])

    pref = db.query(UserPreference).filter(UserPreference.user_id == current_user.id).first()
    if pref is None:
        pref = UserPreference(user_id=current_user.id)
        db.add(pref)

    pref.in_app_notifications_enabled = bool(payload.in_app_notifications_enabled)
    # Enforce honest email posture: cannot activate email delivery without configured SMTP provider
    pref.email_notifications_enabled = bool(payload.email_notifications_enabled) and email_configured
    pref.minimum_notification_severity = payload.minimum_notification_severity
    pref.notify_price_alerts = bool(payload.notify_price_alerts)
    pref.notify_drift_alerts = bool(payload.notify_drift_alerts)
    pref.notify_system_failures = bool(payload.notify_system_failures)
    pref.notify_data_quality = bool(payload.notify_data_quality)
    pref.notify_automation_events = bool(payload.notify_automation_events)

    db.commit()
    db.refresh(pref)
    record_audit_log(
        db,
        request,
        action="notification_preferences_updated",
        resource="/notifications/preferences",
        user=current_user,
        details=f"min_sev={pref.minimum_notification_severity} email_req={payload.email_notifications_enabled} email_active={pref.email_notifications_enabled}",
    )
    res = serialize_notification_preferences(pref)
    if payload.email_notifications_enabled and not email_configured:
        res["warning"] = "Email delivery remains disabled because SMTP/email credentials are not configured on this server."
    return res


@router.post("/{notification_id}/read")
def mark_notification_read(
    notification_id: PositiveIntPath,
    request: Request,
    payload: Optional[MarkNotificationReadRequest] = Body(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    n = db.query(Notification).filter(Notification.id == notification_id).first()
    if n is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Notification id={notification_id} not found.")
    if n.user_id is not None and n.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot access another user's notification.")

    n.is_read = True
    if payload and payload.acknowledge and n.acknowledged_at is None:
        if n.severity == "critical" and current_user.role not in {"admin", "analyst"} and n.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Acknowledging critical operational notifications requires Analyst or Admin role.",
            )
        n.acknowledged_at = datetime.now(timezone.utc)
        n.acknowledged_by_user_id = current_user.id

    db.commit()
    db.refresh(n)
    record_audit_log(
        db,
        request,
        action="notification_acknowledged" if (payload and payload.acknowledge) else "notification_read",
        resource=f"/notifications/{notification_id}/read",
        user=current_user,
    )
    return {"notification": serialize_notification(n)}


@router.post("/read-all")
def mark_all_notifications_read(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    unread = (
        db.query(Notification)
        .filter(_visible_filter(current_user), Notification.is_read.is_(False))
        .all()
    )
    for n in unread:
        n.is_read = True
    db.commit()
    record_audit_log(
        db,
        request,
        action="notifications_read_all",
        resource="/notifications/read-all",
        user=current_user,
        details=f"count={len(unread)}",
    )
    return {"marked_read": len(unread)}
