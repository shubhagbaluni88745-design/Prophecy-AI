from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from backend.app.db.models import (
    AgentConversation,
    Alert,
    City,
    DataSource,
    EconomicIndicator,
    InfrastructureProject,
    Locality,
    MarketIndex,
    MarketObservation,
    Notification,
    State,
)
from backend.app.db.session import get_db
from ml_engine.forecasting.forecaster import generate_market_forecast

router = APIRouter(prefix="/market", tags=["Market Intelligence & Forecasting"])


@router.get("/states")
def get_geography_hierarchy(db: Session = Depends(get_db)):
    states = db.query(State).order_by(State.name.asc()).all()
    state_by_id = {s.id: s for s in states}
    cities = db.query(City).order_by(City.is_pilot.desc(), City.data_coverage_score.desc(), City.name.asc()).all()
    localities = db.query(Locality).order_by(Locality.name.asc()).all()
    loc_counts = dict(db.query(Locality.city_id, func.count(Locality.id)).group_by(Locality.city_id).all())
    return {
        "states": [{"id": s.id, "name": s.name, "code": s.code, "region": s.region} for s in states],
        "cities": [
            {
                "id": c.id,
                "state_id": c.state_id,
                "state_name": state_by_id[c.state_id].name if c.state_id in state_by_id else None,
                "state_code": state_by_id[c.state_id].code if c.state_id in state_by_id else None,
                "name": c.name,
                "region": c.region,
                "city_group": c.city_group,
                "tier": c.tier,
                "latitude": c.latitude,
                "longitude": c.longitude,
                "is_pilot": c.is_pilot,
                "data_availability_status": c.data_availability_status,
                "data_coverage_score": c.data_coverage_score,
                "forecast_available": c.forecast_available,
                "last_data_update_at": c.last_data_update_at.isoformat() if c.last_data_update_at else None,
                "boundary_geojson": c.boundary_geojson,
                "locality_count": int(loc_counts.get(c.id, 0)),
            }
            for c in cities
        ],
        "localities": [
            {
                "id": l.id,
                "city_id": l.city_id,
                "name": l.name,
                "zone": l.zone,
                "pin_code": l.pin_code,
                "latitude": l.latitude,
                "longitude": l.longitude,
                "data_availability_status": l.data_availability_status,
                "data_coverage_score": l.data_coverage_score,
                "median_price_sqft_inr": l.median_price_sqft_inr,
                "last_data_update_at": l.last_data_update_at.isoformat() if l.last_data_update_at else None,
                "boundary_geojson": l.boundary_geojson,
            }
            for l in localities
        ],
    }


@router.get("/cities")
def list_cities(
    q: Optional[str] = Query(default=None),
    state_id: Optional[int] = Query(default=None),
    region: Optional[str] = Query(default=None),
    city_group: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    query = db.query(City, State).join(State, City.state_id == State.id)
    if state_id:
        query = query.filter(City.state_id == state_id)
    if region:
        query = query.filter(City.region.ilike(region))
    if city_group:
        query = query.filter(City.city_group == city_group)
    if status:
        query = query.filter(City.data_availability_status == status)
    if q:
        query = query.filter(City.name.ilike(f"%{q}%") | State.name.ilike(f"%{q}%"))

    loc_counts = dict(db.query(Locality.city_id, func.count(Locality.id)).group_by(Locality.city_id).all())
    rows = query.order_by(City.is_pilot.desc(), City.data_coverage_score.desc(), City.name.asc()).all()
    return {
        "total": len(rows),
        "items": [
            {
                "id": c.id,
                "state_id": c.state_id,
                "state_name": s.name,
                "state_code": s.code,
                "name": c.name,
                "region": c.region,
                "city_group": c.city_group,
                "tier": c.tier,
                "latitude": c.latitude,
                "longitude": c.longitude,
                "is_pilot": c.is_pilot,
                "data_availability_status": c.data_availability_status,
                "data_coverage_score": c.data_coverage_score,
                "forecast_available": c.forecast_available,
                "last_data_update_at": c.last_data_update_at.isoformat() if c.last_data_update_at else None,
                "locality_count": int(loc_counts.get(c.id, 0)),
            }
            for c, s in rows
        ],
    }


@router.get("/overview")
def get_market_overview(db: Session = Depends(get_db)):
    tracked_localities = db.query(func.count(Locality.id)).scalar() or 0
    pilot_localities = (
        db.query(func.count(Locality.id))
        .join(City, Locality.city_id == City.id)
        .filter(City.is_pilot.is_(True))
        .scalar()
        or 0
    )
    sources = db.query(DataSource).all()
    verified_live_sources = sum(1 for s in sources if s.connection_status == "connected")
    configured_sources = sum(1 for s in sources if s.is_configured)
    active_alerts = db.query(func.count(Alert.id)).filter(Alert.is_active.is_(True)).scalar() or 0
    unread_notifications = db.query(func.count(Notification.id)).filter(Notification.is_read.is_(False)).scalar() or 0

    # Latest national economic indicators
    econ_rows = (
        db.query(EconomicIndicator)
        .order_by(desc(EconomicIndicator.period_date))
        .limit(6)
        .all()
    )
    national_indicators = []
    seen_codes = set()
    for e in econ_rows:
        if e.indicator_code not in seen_codes:
            seen_codes.add(e.indicator_code)
            national_indicators.append(
                {
                    "name": e.indicator_name,
                    "code": e.indicator_code,
                    "value": e.value,
                    "unit": e.unit,
                    "period_date": e.period_date.isoformat(),
                    "is_synthetic": e.is_synthetic,
                    "data_origin": e.data_origin,
                }
            )

    # Latest city-level indices
    idx_rows = (
        db.query(MarketIndex, City)
        .outerjoin(City, MarketIndex.city_id == City.id)
        .order_by(desc(MarketIndex.period_date))
        .limit(20)
        .all()
    )
    city_indices = []
    seen_series = set()
    for idx, city in idx_rows:
        if idx.index_series not in seen_series:
            seen_series.add(idx.index_series)
            city_indices.append(
                {
                    "city": city.name if city else "All-India",
                    "index_name": idx.index_name,
                    "series": idx.index_series,
                    "period_date": idx.period_date.isoformat(),
                    "index_value": idx.index_value,
                    "yoy_change_pct": idx.yoy_change_pct,
                    "base_period": idx.base_period,
                    "is_synthetic": idx.is_synthetic,
                    "data_origin": idx.data_origin,
                }
            )

    # Recent market observations (asking vs registered separately)
    recent_obs_rows = (
        db.query(MarketObservation, Locality, City)
        .join(Locality, MarketObservation.locality_id == Locality.id)
        .join(City, MarketObservation.city_id == City.id)
        .filter(MarketObservation.property_category == "apartment")
        .order_by(desc(MarketObservation.period_date), desc(MarketObservation.id))
        .limit(12)
        .all()
    )
    recent_observations = [
        {
            "id": o.id,
            "city": c.name,
            "locality": l.name,
            "observation_type": o.observation_type,
            "period_date": o.period_date.isoformat(),
            "median_price_sqft_inr": o.median_price_sqft_inr,
            "yoy_change_pct": o.yoy_change_pct,
            "qoq_change_pct": o.qoq_change_pct,
            "is_synthetic": o.is_synthetic,
            "data_origin": o.data_origin,
        }
        for o, l, c in recent_obs_rows
    ]

    # Aggregated NCR historical trend (last 24 months)
    trend_rows = (
        db.query(
            MarketObservation.period_date,
            MarketObservation.observation_type,
            func.avg(MarketObservation.median_price_sqft_inr).label("avg_psf"),
            func.max(MarketObservation.is_synthetic).label("has_synth"),
        )
        .join(City, MarketObservation.city_id == City.id)
        .filter(City.is_pilot.is_(True), MarketObservation.property_category == "apartment")
        .group_by(MarketObservation.period_date, MarketObservation.observation_type)
        .order_by(MarketObservation.period_date.asc())
        .all()
    )
    trend_map = {}
    for p_date, obs_type, avg_psf, has_synth in trend_rows:
        k = p_date.isoformat()
        trend_map.setdefault(k, {"period_date": k, "asking_price_psf": None, "registered_txn_psf": None, "is_synthetic": bool(has_synth)})
        if obs_type == "asking_price":
            trend_map[k]["asking_price_psf"] = round(float(avg_psf), 2)
        elif obs_type == "registered_transaction":
            trend_map[k]["registered_txn_psf"] = round(float(avg_psf), 2)

    latest_obs_ts = db.query(func.max(MarketObservation.collection_timestamp)).scalar()
    recent_ai = (
        db.query(AgentConversation)
        .order_by(desc(AgentConversation.created_at))
        .limit(3)
        .all()
    )

    return {
        "kpis": {
            "tracked_localities": tracked_localities,
            "pilot_ncr_localities": pilot_localities,
            "verified_live_sources": verified_live_sources,
            "configured_sources_total": configured_sources,
            "registered_external_connectors": len(sources),
            "active_alerts": active_alerts,
            "unread_notifications": unread_notifications,
            "latest_data_collection_at": latest_obs_ts.isoformat() if latest_obs_ts else None,
            "demonstration_mode": True,
        },
        "national_indicators": national_indicators,
        "city_indices": city_indices,
        "historical_trend": list(trend_map.values())[-24:],
        "recent_observations": recent_observations,
        "recent_ai_summaries": [
            {
                "id": a.id,
                "query": a.user_query,
                "intent": a.intent,
                "data_freshness": a.data_freshness_note,
                "created_at": a.created_at.isoformat(),
            }
            for a in recent_ai
        ],
    }


@router.get("/trends")
def get_market_trends(
    state_id: Optional[int] = Query(default=None),
    city_id: Optional[int] = Query(default=None),
    locality_id: Optional[int] = Query(default=None),
    property_category: str = Query(default="apartment"),
    db: Session = Depends(get_db),
):
    q = (
        db.query(MarketObservation, Locality, City)
        .join(Locality, MarketObservation.locality_id == Locality.id)
        .join(City, MarketObservation.city_id == City.id)
        .filter(MarketObservation.property_category == property_category)
    )
    if state_id:
        q = q.filter(City.state_id == state_id)
    if city_id:
        q = q.filter(MarketObservation.city_id == city_id)
    if locality_id:
        q = q.filter(MarketObservation.locality_id == locality_id)

    rows = q.order_by(MarketObservation.period_date.asc()).all()

    by_period = {}
    for o, l, c in rows:
        p = o.period_date.isoformat()
        entry = by_period.setdefault(
            p,
            {
                "period_date": p,
                "asking_prices": [],
                "registered_prices": [],
                "listing_count": 0,
                "transaction_count": 0,
                "data_origin": o.data_origin,
                "is_synthetic": o.is_synthetic,
            },
        )
        if o.observation_type == "asking_price":
            entry["asking_prices"].append(o.median_price_sqft_inr)
            entry["listing_count"] += o.listing_count
        elif o.observation_type == "registered_transaction":
            entry["registered_prices"].append(o.median_price_sqft_inr)
            entry["transaction_count"] += o.transaction_count

    series = []
    for p in sorted(by_period.keys()):
        e = by_period[p]
        ask_avg = round(sum(e["asking_prices"]) / len(e["asking_prices"]), 2) if e["asking_prices"] else None
        reg_avg = round(sum(e["registered_prices"]) / len(e["registered_prices"]), 2) if e["registered_prices"] else None
        series.append(
            {
                "period_date": p,
                "asking_median_psf_inr": ask_avg,
                "registered_median_psf_inr": reg_avg,
                "listing_count": e["listing_count"],
                "transaction_count": e["transaction_count"],
                "data_origin": e["data_origin"],
                "is_synthetic": e["is_synthetic"],
            }
        )

    # Also return official/reference market indices for city if available
    idx_q = db.query(MarketIndex)
    if city_id:
        idx_q = idx_q.filter(MarketIndex.city_id == city_id)
    indices = [
        {
            "index_name": i.index_name,
            "series": i.index_series,
            "period_date": i.period_date.isoformat(),
            "index_value": i.index_value,
            "yoy_change_pct": i.yoy_change_pct,
            "is_synthetic": i.is_synthetic,
            "data_origin": i.data_origin,
        }
        for i in idx_q.order_by(MarketIndex.period_date.asc()).all()
    ]

    sources = [
        {"name": s.name, "slug": s.slug, "status": s.connection_status, "license_notes": s.license_notes}
        for s in db.query(DataSource).all()
    ]

    return {
        "filters": {
            "state_id": state_id,
            "city_id": city_id,
            "locality_id": locality_id,
            "property_category": property_category,
        },
        "series": series,
        "market_indices": indices,
        "sources": sources,
    }


@router.get("/forecast")
def get_market_forecast(
    city_id: Optional[int] = Query(default=None),
    locality_id: Optional[int] = Query(default=None),
    property_category: str = Query(default="apartment"),
    observation_type: str = Query(default="asking_price"),
    horizon_months: int = Query(default=12),
    db: Session = Depends(get_db),
):
    if city_id is None and locality_id is None:
        noida = db.query(City).filter(City.name == "Noida").first()
        city_id = noida.id if noida else None
    try:
        return generate_market_forecast(
            db,
            city_id=city_id,
            locality_id=locality_id,
            property_category=property_category,
            observation_type=observation_type,
            horizon_months=horizon_months,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get("/compare")
def compare_localities(
    locality_ids: List[int] = Query(..., min_length=1, max_length=5),
    property_category: str = Query(default="apartment"),
    db: Session = Depends(get_db),
):
    results = []
    for lid in locality_ids:
        loc = db.query(Locality).filter(Locality.id == lid).first()
        if not loc:
            continue
        city = db.query(City).filter(City.id == loc.city_id).first()
        ask = (
            db.query(MarketObservation)
            .filter(
                MarketObservation.locality_id == lid,
                MarketObservation.property_category == property_category,
                MarketObservation.observation_type == "asking_price",
            )
            .order_by(desc(MarketObservation.period_date))
            .first()
        )
        reg = (
            db.query(MarketObservation)
            .filter(
                MarketObservation.locality_id == lid,
                MarketObservation.property_category == property_category,
                MarketObservation.observation_type == "registered_transaction",
            )
            .order_by(desc(MarketObservation.period_date))
            .first()
        )
        infra_cnt = db.query(func.count(InfrastructureProject.id)).filter(
            (InfrastructureProject.locality_id == lid) | (InfrastructureProject.city_id == loc.city_id)
        ).scalar() or 0
        results.append(
            {
                "locality_id": loc.id,
                "locality": loc.name,
                "city": city.name if city else "",
                "asking_psf_inr": ask.median_price_sqft_inr if ask else loc.median_price_sqft_inr,
                "registered_psf_inr": reg.median_price_sqft_inr if reg else None,
                "yoy_change_pct": ask.yoy_change_pct if ask else None,
                "qoq_change_pct": ask.qoq_change_pct if ask else None,
                "data_coverage_score": loc.data_coverage_score,
                "data_availability_status": loc.data_availability_status,
                "infrastructure_projects_count": infra_cnt,
                "data_origin": ask.data_origin if ask else loc.data_availability_status,
            }
        )
    return {"comparisons": results}
