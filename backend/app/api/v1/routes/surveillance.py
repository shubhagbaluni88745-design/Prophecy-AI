from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.api.deps import require_roles
from backend.app.db.models import Anomaly, City, Locality, User
from backend.app.db.session import get_db
from backend.app.schemas.api import AnomalyStatusUpdate

router = APIRouter(prefix="/surveillance", tags=["Market Surveillance"])


@router.get("/anomalies")
def list_anomalies(
    category: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    city_id: Optional[int] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
):
    q = (
        db.query(Anomaly, Locality, City)
        .outerjoin(Locality, Anomaly.locality_id == Locality.id)
        .outerjoin(City, Anomaly.city_id == City.id)
    )
    if category:
        q = q.filter(Anomaly.anomaly_category == category)
    if severity:
        q = q.filter(Anomaly.severity == severity)
    if status:
        q = q.filter(Anomaly.status == status)
    if city_id:
        q = q.filter(Anomaly.city_id == city_id)

    total = q.count()
    items = q.order_by(desc(Anomaly.detected_at), desc(Anomaly.anomaly_score)).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total,
        "summary": {
            "market_shift": db.query(Anomaly).filter(Anomaly.anomaly_category == "market_shift").count(),
            "data_quality": db.query(Anomaly).filter(Anomaly.anomaly_category == "data_quality").count(),
        },
        "items": [
            {
                "id": a.id,
                "locality_id": a.locality_id,
                "locality_name": l.name if l else None,
                "city_name": c.name if c else None,
                "entity_type": a.entity_type,
                "anomaly_type": a.anomaly_type,
                "anomaly_category": a.anomaly_category,
                "severity": a.severity,
                "detector_name": a.detector_name,
                "anomaly_score": a.anomaly_score,
                "explanation": a.explanation,
                "evidence": a.evidence_json,
                "status": a.status,
                "detected_at": a.detected_at.isoformat(),
            }
            for a, l, c in items
        ],
    }


@router.patch("/anomalies/{anomaly_id}")
def update_anomaly_status(
    anomaly_id: int,
    payload: AnomalyStatusUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("analyst", "admin")),
):
    item = db.query(Anomaly).filter(Anomaly.id == anomaly_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Anomaly not found.")
    item.status = payload.status
    db.commit()
    return {"id": item.id, "status": item.status}
