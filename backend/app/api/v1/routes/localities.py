from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.db.models import (
    Anomaly,
    City,
    InfrastructureProject,
    Locality,
    MarketObservation,
    PropertyListing,
    State,
    Transaction,
)
from backend.app.db.session import get_db

router = APIRouter(prefix="/localities", tags=["Locality Explorer"])


@router.get("")
def list_localities(
    city_id: Optional[int] = Query(default=None),
    state_id: Optional[int] = Query(default=None),
    q: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
):
    query = (
        db.query(Locality, City, State)
        .join(City, Locality.city_id == City.id)
        .join(State, City.state_id == State.id)
    )
    if city_id:
        query = query.filter(Locality.city_id == city_id)
    if state_id:
        query = query.filter(City.state_id == state_id)
    if q:
        query = query.filter(
            Locality.name.ilike(f"%{q}%")
            | City.name.ilike(f"%{q}%")
            | Locality.pin_code.ilike(f"%{q}%")
        )

    total = query.count()
    items = query.order_by(City.is_pilot.desc(), Locality.name.asc()).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": l.id,
                "name": l.name,
                "city_id": c.id,
                "city_name": c.name,
                "state_name": s.name,
                "zone": l.zone,
                "pin_code": l.pin_code,
                "latitude": l.latitude,
                "longitude": l.longitude,
                "is_pilot": c.is_pilot,
                "data_availability_status": l.data_availability_status,
                "data_coverage_score": l.data_coverage_score,
                "median_price_sqft_inr": l.median_price_sqft_inr,
                "last_data_update_at": l.last_data_update_at.isoformat() if l.last_data_update_at else None,
                "boundary_geojson": l.boundary_geojson,
            }
            for l, c, s in items
        ],
    }


@router.get("/{locality_id}")
def get_locality_detail(locality_id: int, db: Session = Depends(get_db)):
    row = (
        db.query(Locality, City, State)
        .join(City, Locality.city_id == City.id)
        .join(State, City.state_id == State.id)
        .filter(Locality.id == locality_id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Locality not found.")
    loc, city, state = row

    obs = (
        db.query(MarketObservation)
        .filter(MarketObservation.locality_id == loc.id, MarketObservation.property_category == "apartment")
        .order_by(MarketObservation.period_date.asc())
        .all()
    )
    trend_map = {}
    latest_ts = None
    for o in obs:
        p = o.period_date.isoformat()
        latest_ts = max(latest_ts, o.collection_timestamp) if latest_ts else o.collection_timestamp
        entry = trend_map.setdefault(p, {"period_date": p, "asking_psf": None, "registered_psf": None, "data_origin": o.data_origin})
        if o.observation_type == "asking_price":
            entry["asking_psf"] = o.median_price_sqft_inr
        else:
            entry["registered_psf"] = o.median_price_sqft_inr

    infra = db.query(InfrastructureProject).filter(
        (InfrastructureProject.locality_id == loc.id) | (InfrastructureProject.city_id == city.id)
    ).all()

    listings = (
        db.query(PropertyListing)
        .filter(PropertyListing.locality_id == loc.id, PropertyListing.validation_status == "validated")
        .order_by(desc(PropertyListing.event_timestamp))
        .limit(8)
        .all()
    )
    txns = (
        db.query(Transaction)
        .filter(Transaction.locality_id == loc.id)
        .order_by(desc(Transaction.registration_date))
        .limit(6)
        .all()
    )
    anomalies = (
        db.query(Anomaly)
        .filter(Anomaly.locality_id == loc.id)
        .order_by(desc(Anomaly.detected_at))
        .limit(5)
        .all()
    )

    return {
        "locality": {
            "id": loc.id,
            "name": loc.name,
            "city": city.name,
            "state": state.name,
            "zone": loc.zone,
            "pin_code": loc.pin_code,
            "latitude": loc.latitude,
            "longitude": loc.longitude,
            "data_availability_status": loc.data_availability_status,
            "data_coverage_score": loc.data_coverage_score,
            "median_price_sqft_inr": loc.median_price_sqft_inr,
            "last_data_update_at": loc.last_data_update_at.isoformat() if loc.last_data_update_at else None,
            "boundary_geojson": loc.boundary_geojson,
            "latest_collection_timestamp": latest_ts.isoformat() if latest_ts else None,
        },
        "historical_trend": list(trend_map.values()),
        "infrastructure_projects": [
            {
                "id": p.id,
                "name": p.name,
                "category": p.category,
                "status": p.status,
                "expected_completion_year": p.expected_completion_year,
                "estimated_budget_cr": p.estimated_budget_cr,
                "verification_status": p.verification_status,
                "source_url": p.source_url,
            }
            for p in infra
        ],
        "recent_listings": [
            {
                "id": l.id,
                "title": l.title,
                "property_type": l.property_type,
                "asking_price_inr": l.asking_price_inr,
                "built_up_area_sqft": l.built_up_area_sqft,
                "price_per_sqft_inr": l.price_per_sqft_inr,
                "bedrooms": l.bedrooms,
                "event_date": l.event_timestamp.date().isoformat(),
                "is_synthetic": l.is_synthetic,
                "data_origin": l.data_origin,
            }
            for l in listings
        ],
        "recent_transactions": [
            {
                "id": t.id,
                "property_type": t.property_type,
                "registered_price_inr": t.registered_price_inr,
                "built_up_area_sqft": t.built_up_area_sqft,
                "price_per_sqft_inr": t.price_per_sqft_inr,
                "registration_date": t.registration_date.isoformat(),
                "is_synthetic": t.is_synthetic,
                "data_origin": t.data_origin,
            }
            for t in txns
        ],
        "anomalies": [
            {
                "id": a.id,
                "anomaly_type": a.anomaly_type,
                "category": a.anomaly_category,
                "severity": a.severity,
                "explanation": a.explanation,
                "detected_at": a.detected_at.isoformat(),
            }
            for a in anomalies
        ],
    }
