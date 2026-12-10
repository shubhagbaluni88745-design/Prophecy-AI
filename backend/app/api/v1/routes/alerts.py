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
            {
                "id": n.id,
                "alert_id": n.alert_id,
                "title": n.title,
                "message": n.message,
                "severity": n.severity,
                "is_read": n.is_read,
                "metadata": n.metadata_json,
                "created_at": n.created_at.isoformat(),
            }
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
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("viewer", "analyst", "admin")),
):
    n = db.query(Notification).filter(Notification.id == notification_id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found.")
    n.is_read = True
    db.commit()
    return {"id": n.id, "is_read": True}
