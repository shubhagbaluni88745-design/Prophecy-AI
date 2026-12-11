from collections import defaultdict
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.api.deps import record_audit_log, require_roles
from backend.app.db.models import Anomaly, City, Locality, User
from backend.app.db.session import get_db
from backend.app.schemas.api import AnomalyStatusUpdate
from ml_engine.surveillance.intelligence import build_surveillance_intelligence

router = APIRouter(prefix="/surveillance", tags=["Market Surveillance"])


@router.get("/anomalies")
def list_anomalies(
    category: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    state_id: Optional[int] = Query(default=None),
    city_id: Optional[int] = Query(default=None),
    locality_id: Optional[int] = Query(default=None),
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
    if state_id:
        q = q.filter(City.state_id == state_id)
    if city_id:
        q = q.filter(Anomaly.city_id == city_id)
    if locality_id:
        q = q.filter(Anomaly.locality_id == locality_id)

    all_matching = q.order_by(desc(Anomaly.detected_at), desc(Anomaly.anomaly_score)).all()
    total = len(all_matching)
    page_rows = all_matching[(page - 1) * page_size : page * page_size]

    timeline_buckets: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {"market_shift": 0, "data_quality": 0, "total": 0}
    )
    synthetic_cnt = 0
    verified_cnt = 0
    for a, _, _ in all_matching:
        ev = a.evidence_json or {}
        raw_p = ev.get("period_date") or ev.get("observed_at")
        month_key = str(raw_p)[:7] if raw_p else a.detected_at.strftime("%Y-%m")
        timeline_buckets[month_key]["total"] += 1
        if a.anomaly_category == "market_shift":
            timeline_buckets[month_key]["market_shift"] += 1
        else:
            timeline_buckets[month_key]["data_quality"] += 1

        if ev.get("is_synthetic", True):
            synthetic_cnt += 1
        else:
            verified_cnt += 1

    timeline = [
        {"period": period, **counts}
        for period, counts in sorted(timeline_buckets.items())
    ]

    return {
        "total": total,
        "summary": {
            "market_shift": db.query(Anomaly).filter(Anomaly.anomaly_category == "market_shift").count(),
            "data_quality": db.query(Anomaly).filter(Anomaly.anomaly_category == "data_quality").count(),
            "open": db.query(Anomaly).filter(Anomaly.status == "open").count(),
            "reviewed": db.query(Anomaly).filter(Anomaly.status == "reviewed").count(),
            "dismissed": db.query(Anomaly).filter(Anomaly.status == "dismissed").count(),
            "synthetic_count": synthetic_cnt,
            "verified_count": verified_cnt,
        },
        "timeline": timeline,
        "items": [
            {
                "id": a.id,
                "locality_id": a.locality_id,
                "locality_name": l.name if l else None,
                "city_id": a.city_id,
                "city_name": c.name if c else None,
                "entity_type": a.entity_type,
                "anomaly_type": a.anomaly_type,
                "anomaly_category": a.anomaly_category,
                "severity": a.severity,
                "detector_name": a.detector_name,
                "anomaly_score": a.anomaly_score,
                "explanation": a.explanation,
                "evidence": a.evidence_json,
                "is_synthetic": bool((a.evidence_json or {}).get("is_synthetic", True)),
                "data_origin": (a.evidence_json or {}).get("data_origin", "synthetic_demo"),
                "status": a.status,
                "detected_at": a.detected_at.isoformat(),
            }
            for a, l, c in page_rows
        ],
    }


@router.get("/intelligence")
def get_surveillance_intelligence(
    city_id: Optional[int] = Query(default=None, ge=1),
    locality_id: Optional[int] = Query(default=None, ge=1),
    radius_km: float = Query(default=12.0, ge=1.0, le=50.0),
    db: Session = Depends(get_db),
):
    return build_surveillance_intelligence(
        db=db,
        city_id=city_id,
        locality_id=locality_id,
        radius_km=radius_km,
    )


@router.patch("/anomalies/{anomaly_id}")
def update_anomaly_status(
    anomaly_id: int,
    payload: AnomalyStatusUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("analyst", "admin")),
):
    item = db.query(Anomaly).filter(Anomaly.id == anomaly_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Anomaly not found.")
    item.status = payload.status
    db.commit()
    record_audit_log(
        db,
        request,
        action=f"anomaly_status_{payload.status}",
        resource=f"/surveillance/anomalies/{anomaly_id}",
        user=current_user,
        status_code=200,
    )
    return {
        "id": item.id,
        "status": item.status,
        "acknowledged_by": current_user.email,
        "audit_logged": True,
    }
