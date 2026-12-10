from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.api.deps import record_audit_log, require_roles
from backend.app.core.security import sanitize_text
from backend.app.db.models import Alert, City, Locality, Notification, User
from backend.app.db.session import get_db
from backend.app.schemas.api import AlertCreateRequest

router = APIRouter(prefix="/alerts", tags=["Alerts & Notifications"])


@router.get("")
def list_alerts(db: Session = Depends(get_db)):
    alerts = (
        db.query(Alert, City, Locality)
        .outerjoin(City, Alert.city_id == City.id)
        .outerjoin(Locality, Alert.locality_id == Locality.id)
        .order_by(desc(Alert.created_at))
        .all()
    )
    alert_map = {a.id: a for a, _, _ in alerts}
    notifications = (
        db.query(Notification)
        .order_by(desc(Notification.created_at))
        .limit(30)
        .all()
    )
    return {
        "alerts": [
            {
                "id": a.id,
                "name": a.name,
                "city_id": a.city_id,
                "city_name": c.name if c else None,
                "locality_id": a.locality_id,
                "locality_name": l.name if l else None,
                "alert_type": a.alert_type,
                "condition_metric": a.condition_metric,
                "condition_operator": a.condition_operator,
                "threshold_value": a.threshold_value,
                "is_active": a.is_active,
                "created_at": a.created_at.isoformat(),
            }
            for a, c, l in alerts
        ],
        "notifications": [
            (lambda linked_alert, meta: {
                "id": n.id,
                "alert_id": n.alert_id,
                "title": n.title,
                "message": n.message,
                "severity": n.severity,
                "is_read": n.is_read,
                "city_id": meta.get("city_id") or (linked_alert.city_id if linked_alert else None),
                "locality_id": meta.get("locality_id") or (linked_alert.locality_id if linked_alert else None),
                "target_module": meta.get("target_module") or ("explorer" if (meta.get("locality_id") or (linked_alert and linked_alert.locality_id)) else "surveillance"),
                "is_demonstration": bool(meta.get("is_demonstration", meta.get("data_origin") == "synthetic_demo" or "synthetic" in n.title.lower() or "demo" in n.title.lower())),
                "metadata": meta,
                "created_at": n.created_at.isoformat(),
            })(alert_map.get(n.alert_id) if n.alert_id else None, n.metadata_json or {})
            for n in notifications
        ],
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_alert(
    payload: AlertCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("analyst", "admin")),
):
    if payload.locality_id is not None:
        loc = db.query(Locality).filter(Locality.id == payload.locality_id).first()
        if not loc:
            raise HTTPException(status_code=422, detail="Invalid locality_id.")
    if payload.city_id is not None:
        city = db.query(City).filter(City.id == payload.city_id).first()
        if not city:
            raise HTTPException(status_code=422, detail="Invalid city_id.")

    alert = Alert(
        user_id=current_user.id,
        city_id=payload.city_id,
        locality_id=payload.locality_id,
        name=sanitize_text(payload.name, 180),
        alert_type=sanitize_text(payload.alert_type, 64),
        condition_metric=sanitize_text(payload.condition_metric, 64),
        condition_operator=payload.condition_operator,
        threshold_value=payload.threshold_value,
        is_active=True,
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    record_audit_log(db, request, action="create_alert", resource="/alerts", user=current_user, status_code=201)
    return {
        "id": alert.id,
        "name": alert.name,
        "alert_type": alert.alert_type,
        "condition_metric": alert.condition_metric,
        "condition_operator": alert.condition_operator,
        "threshold_value": alert.threshold_value,
        "is_active": alert.is_active,
        "created_at": alert.created_at.isoformat(),
    }


@router.patch("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("viewer", "analyst", "admin")),
):
    n = db.query(Notification).filter(Notification.id == notification_id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found.")
    n.is_read = True
    db.commit()
    record_audit_log(db, request, action="mark_notification_read", resource=f"/alerts/notifications/{notification_id}", user=current_user)
    return {"id": n.id, "is_read": True}


@router.patch("/notifications/read-all")
def mark_all_notifications_read(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("viewer", "analyst", "admin")),
):
    unread = db.query(Notification).filter(Notification.is_read.is_(False)).all()
    for n in unread:
        n.is_read = True
    db.commit()
    record_audit_log(db, request, action="mark_all_notifications_read", resource="/alerts/notifications/read-all", user=current_user, details=f"count={len(unread)}")
    return {"marked_read": len(unread)}
