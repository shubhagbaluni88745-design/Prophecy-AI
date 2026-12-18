from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from backend.app.api.v1.routes.localities import _haversine_km
from backend.app.db.models import (
    AgentConversation,
    Alert,
    City,
    DataSource,
    District,
    EconomicIndicator,
    InfrastructureProject,
    Locality,
    MarketIndex,
    MarketObservation,
    Notification,
    PropertyListing,
    QuarantinedRecord,
    RentalObservation,
    State,
    Transaction,
)
from backend.app.db.session import get_db
from ml_engine.forecasting.forecaster import generate_market_forecast, get_city_forecast_coverage

router = APIRouter(prefix="/market", tags=["Market Intelligence & Forecasting"])


def _build_capital_to_states(states: List[State]) -> Dict[str, List[str]]:
    """Maps lower-cased capital city names to all Indian States/UTs they serve (including shared capitals)."""
    mapping: Dict[str, List[str]] = {}
    for st in states:
        if st.capital:
            for part in st.capital.split("/"):
                cap_key = part.strip().lower()
                if cap_key:
                    mapping.setdefault(cap_key, []).append(st.name)
    return mapping


@router.get("/states")
def get_geography_hierarchy(db: Session = Depends(get_db)):
    states = db.query(State).order_by(State.name.asc()).all()
    state_by_id = {s.id: s for s in states}
    capital_to_states = _build_capital_to_states(states)
    districts = db.query(District).order_by(District.name.asc()).all()
    cities = db.query(City).order_by(City.is_pilot.desc(), City.data_coverage_score.desc(), City.name.asc()).all()
    localities = db.query(Locality).order_by(Locality.name.asc()).all()
    loc_counts = dict(db.query(Locality.city_id, func.count(Locality.id)).group_by(Locality.city_id).all())
    return {
        "states": [
            {
                "id": s.id,
                "name": s.name,
                "code": s.code,
                "region": s.region,
                "is_union_territory": bool(s.is_union_territory),
                "lgd_code": s.lgd_code,
                "census_2011_code": s.census_2011_code,
                "capital": s.capital,
                "census_2011_population": s.census_2011_population,
                "source_attribution": s.source_attribution,
            }
            for s in states
        ],
        "districts": [
            {
                "id": d.id,
                "state_id": d.state_id,
                "name": d.name,
                "lgd_code": d.lgd_code,
                "census_2011_code": d.census_2011_code,
                "headquarters": d.headquarters,
            }
            for d in districts
        ],
        "cities": [
            {
                "id": c.id,
                "state_id": c.state_id,
                "state_name": state_by_id[c.state_id].name if c.state_id in state_by_id else None,
                "state_code": state_by_id[c.state_id].code if c.state_id in state_by_id else None,
                "is_union_territory": bool(state_by_id[c.state_id].is_union_territory) if c.state_id in state_by_id else False,
                "district_id": c.district_id,
                "district_name": c.district_name,
                "metropolitan_region": c.metropolitan_region,
                "alternative_names": c.alternative_names or [],
                "capital_of_states": capital_to_states.get(c.name.lower(), []),
                "urban_classification": c.urban_classification,
                "census_population": c.census_population,
                "census_population_year": c.census_population_year,
                "nhb_residex_covered": bool(c.nhb_residex_covered),
                "rbi_hpi_covered": bool(c.rbi_hpi_covered),
                "smart_city": bool(c.smart_city),
                "name": c.name,
                "region": c.region,
                "city_group": c.city_group,
                "tier": c.tier,
                "latitude": c.latitude,
                "longitude": c.longitude,
                "is_pilot": c.is_pilot,
                "data_availability_status": c.data_availability_status,
                "data_coverage_score": c.data_coverage_score,
                "real_data_coverage_score": float(c.real_data_coverage_score or 0.0),
                "forecast_available": c.forecast_available,
                "last_data_update_at": c.last_data_update_at.isoformat() if c.last_data_update_at else None,
                "last_verified_date": c.last_verified_date.isoformat() if c.last_verified_date else None,
                "source_attribution": c.source_attribution,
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
                "urban_area_name": l.urban_area_name,
                "zone": l.zone,
                "pin_code": l.pin_code,
                "latitude": l.latitude,
                "longitude": l.longitude,
                "data_availability_status": l.data_availability_status,
                "data_coverage_score": l.data_coverage_score,
                "median_price_sqft_inr": l.median_price_sqft_inr,
                "source_attribution": l.source_attribution,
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
    state_code: Optional[str] = Query(default=None),
    region: Optional[str] = Query(default=None),
    city_group: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    query = db.query(City, State).join(State, City.state_id == State.id)
    if state_id:
        query = query.filter(City.state_id == state_id)
    if state_code:
        query = query.filter(func.upper(State.code) == state_code.strip().upper())
    if region:
        query = query.filter(City.region.ilike(region))
    if city_group:
        query = query.filter(City.city_group == city_group)
    if status:
        query = query.filter(City.data_availability_status == status)
    if q:
        query = query.filter(
            City.name.ilike(f"%{q}%")
            | State.name.ilike(f"%{q}%")
            | City.district_name.ilike(f"%{q}%")
            | City.metropolitan_region.ilike(f"%{q}%")
            | State.capital.ilike(f"%{q}%")
        )

    loc_counts = dict(db.query(Locality.city_id, func.count(Locality.id)).group_by(Locality.city_id).all())
    capital_to_states = _build_capital_to_states(db.query(State).all())
    rows = query.order_by(City.is_pilot.desc(), City.data_coverage_score.desc(), City.name.asc()).all()
    return {
        "total": len(rows),
        "items": [
            {
                "id": c.id,
                "state_id": c.state_id,
                "state_name": s.name,
                "state_code": s.code,
                "is_union_territory": bool(s.is_union_territory),
                "district_name": c.district_name,
                "metropolitan_region": c.metropolitan_region,
                "alternative_names": c.alternative_names or [],
                "capital_of_states": capital_to_states.get(c.name.lower(), []),
                "urban_classification": c.urban_classification,
                "census_population": c.census_population,
                "census_population_year": c.census_population_year,
                "nhb_residex_covered": bool(c.nhb_residex_covered),
                "rbi_hpi_covered": bool(c.rbi_hpi_covered),
                "smart_city": bool(c.smart_city),
                "name": c.name,
                "region": c.region,
                "city_group": c.city_group,
                "tier": c.tier,
                "latitude": c.latitude,
                "longitude": c.longitude,
                "is_pilot": c.is_pilot,
                "data_availability_status": c.data_availability_status,
                "data_coverage_score": c.data_coverage_score,
                "real_data_coverage_score": float(c.real_data_coverage_score or 0.0),
                "forecast_available": c.forecast_available,
                "last_data_update_at": c.last_data_update_at.isoformat() if c.last_data_update_at else None,
                "last_verified_date": c.last_verified_date.isoformat() if c.last_verified_date else None,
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

    # Latest national economic indicators (official non-synthetic first, then synthetic reference)
    econ_rows = (
        db.query(EconomicIndicator)
        .order_by(EconomicIndicator.is_synthetic.asc(), desc(EconomicIndicator.period_date))
        .limit(100)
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
            if len(national_indicators) >= 6:
                break

    # Latest city-level indices (official RBI HPI non-synthetic first, then synthetic reference)
    idx_rows = (
        db.query(MarketIndex, City)
        .outerjoin(City, MarketIndex.city_id == City.id)
        .order_by(MarketIndex.is_synthetic.asc(), desc(MarketIndex.period_date))
        .limit(150)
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
            if len(city_indices) >= 18:
                break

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
            "city_id": c.id,
            "locality_id": l.id,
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

    agg_indices = db.query(func.count(MarketIndex.id)).filter(MarketIndex.is_synthetic.is_(False)).scalar() or 0
    agg_cpi = (
        db.query(func.count(EconomicIndicator.id))
        .filter(EconomicIndicator.is_synthetic.is_(False), EconomicIndicator.indicator_code.like("MOSPI_CPI_%"))
        .scalar()
        or 0
    )
    v_listings = db.query(func.count(PropertyListing.id)).filter(PropertyListing.is_synthetic.is_(False), PropertyListing.is_duplicate.is_(False)).scalar() or 0
    v_txns = db.query(func.count(Transaction.id)).filter(Transaction.is_synthetic.is_(False)).scalar() or 0
    v_mobs = db.query(func.count(MarketObservation.id)).filter(MarketObservation.is_synthetic.is_(False)).scalar() or 0
    v_rents = db.query(func.count(RentalObservation.id)).filter(RentalObservation.is_synthetic.is_(False)).scalar() or 0
    s_rows = (
        (db.query(func.count(PropertyListing.id)).filter(PropertyListing.is_synthetic.is_(True)).scalar() or 0)
        + (db.query(func.count(Transaction.id)).filter(Transaction.is_synthetic.is_(True)).scalar() or 0)
        + (db.query(func.count(MarketObservation.id)).filter(MarketObservation.is_synthetic.is_(True)).scalar() or 0)
    )
    q_rows = db.query(func.count(QuarantinedRecord.id)).scalar() or 0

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
        "data_separation": {
            "official_aggregate_indicators": int(agg_indices + agg_cpi),
            "verified_property_listings": int(v_listings),
            "verified_transactions": int(v_txns),
            "verified_market_observations": int(v_mobs),
            "verified_rental_observations": int(v_rents),
            "synthetic_demo_rows": int(s_rows),
            "quarantined_rows": int(q_rows),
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
    if state_id is not None and city_id is not None:
        city_chk = db.query(City).filter(City.id == city_id).first()
        if city_chk and city_chk.state_id != state_id:
            raise HTTPException(
                status_code=422,
                detail=f"City '{city_chk.name}' (state_id={city_chk.state_id}) does not belong to state_id={state_id}.",
            )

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

    # Also return official/reference market indices strictly scoped to selected city or state
    idx_q = db.query(MarketIndex).outerjoin(City, MarketIndex.city_id == City.id)
    if city_id:
        idx_q = idx_q.filter(MarketIndex.city_id == city_id)
    elif state_id:
        idx_q = idx_q.filter(City.state_id == state_id)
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

    latest_obs_period = max((o.period_date.isoformat() for o, _, _ in rows), default=None)
    latest_collect_ts = max((o.collection_timestamp for o, _, _ in rows if o.collection_timestamp), default=None)

    sources = [
        {
            "name": s.name,
            "slug": s.slug,
            "status": s.connection_status,
            "verification_status": s.verification_status,
            "source_attribution": s.source_attribution,
            "last_success_at": s.last_success_at.isoformat() if s.last_success_at else None,
            "license_notes": s.license_notes,
        }
        for s in db.query(DataSource).all()
    ]

    return {
        "filters": {
            "state_id": state_id,
            "city_id": city_id,
            "locality_id": locality_id,
            "property_category": property_category,
        },
        "freshness": {
            "latest_observation_period": latest_obs_period,
            "latest_collection_timestamp": latest_collect_ts.isoformat() if latest_collect_ts else None,
            "months_available": len(series),
        },
        "series": series,
        "market_indices": indices,
        "sources": sources,
    }


@router.get("/forecast/coverage")
def get_forecast_coverage(db: Session = Depends(get_db)):
    return get_city_forecast_coverage(db)


@router.get("/forecast")
def get_market_forecast(
    city_id: Optional[int] = Query(default=None),
    locality_id: Optional[int] = Query(default=None),
    property_category: str = Query(default="apartment"),
    property_segment: str = Query(default="residential", pattern="^(residential|commercial)$"),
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
            property_segment=property_segment,
            observation_type=observation_type,
            horizon_months=horizon_months,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get("/compare")
def compare_localities(
    locality_ids: List[int] = Query(..., min_length=1, max_length=3),
    property_category: str = Query(default="apartment"),
    db: Session = Depends(get_db),
):
    if len(set(locality_ids)) != len(locality_ids):
        raise HTTPException(status_code=422, detail="Duplicate locality_ids are not allowed in comparison.")

    results: List[Dict[str, Any]] = []
    aligned_periods: Dict[str, Dict[str, Any]] = {}
    comparability_warnings: List[str] = []

    for lid in locality_ids:
        loc = db.query(Locality).filter(Locality.id == lid).first()
        if not loc:
            raise HTTPException(status_code=404, detail=f"Locality id={lid} not found.")
        city = db.query(City).filter(City.id == loc.city_id).first()
        state = db.query(State).filter(State.id == city.state_id).first() if city else None

        ask_series = (
            db.query(MarketObservation)
            .filter(
                MarketObservation.locality_id == lid,
                MarketObservation.property_category == property_category,
                MarketObservation.observation_type == "asking_price",
                MarketObservation.validation_status == "validated",
            )
            .order_by(MarketObservation.period_date.asc())
            .all()
        )
        reg_series = (
            db.query(MarketObservation)
            .filter(
                MarketObservation.locality_id == lid,
                MarketObservation.property_category == property_category,
                MarketObservation.observation_type == "registered_transaction",
                MarketObservation.validation_status == "validated",
            )
            .order_by(MarketObservation.period_date.asc())
            .all()
        )

        ask = ask_series[-1] if ask_series else None
        reg = reg_series[-1] if reg_series else None

        reg_by_period = {r.period_date.isoformat(): r.median_price_sqft_inr for r in reg_series}
        hist_series = []
        source_ids = set()
        latest_ts = None

        for a in ask_series:
            source_ids.add(a.source_id)
            p_str = a.period_date.isoformat()
            latest_ts = max(latest_ts, a.collection_timestamp) if latest_ts else a.collection_timestamp
            reg_val = reg_by_period.get(p_str)
            hist_series.append(
                {
                    "period_date": p_str,
                    "asking_psf_inr": a.median_price_sqft_inr,
                    "registered_psf_inr": reg_val,
                    "data_origin": a.data_origin,
                }
            )
            row_chart = aligned_periods.setdefault(p_str, {"period_date": p_str})
            row_chart[f"loc_{lid}_asking"] = a.median_price_sqft_inr
            if reg_val is not None:
                row_chart[f"loc_{lid}_registered"] = reg_val

        # Individual validated property listing metrics (asking ticket + sqft)
        listing_q = db.query(PropertyListing).filter(
            PropertyListing.locality_id == lid,
            PropertyListing.validation_status == "validated",
            PropertyListing.is_duplicate.is_(False),
        )
        if property_category in {"apartment", "builder_floor", "independent_house", "villa"}:
            cat_listing_q = listing_q.filter(PropertyListing.property_type == property_category)
        else:
            cat_listing_q = listing_q

        avail_count = cat_listing_q.count()
        avg_ticket = (
            db.query(func.avg(PropertyListing.asking_price_inr))
            .filter(
                PropertyListing.locality_id == lid,
                PropertyListing.property_type == property_category,
                PropertyListing.validation_status == "validated",
                PropertyListing.is_duplicate.is_(False),
            )
            .scalar()
        )
        avg_psf = (
            db.query(func.avg(PropertyListing.price_per_sqft_inr))
            .filter(
                PropertyListing.locality_id == lid,
                PropertyListing.property_type == property_category,
                PropertyListing.validation_status == "validated",
                PropertyListing.is_duplicate.is_(False),
            )
            .scalar()
        )
        for s_id, in cat_listing_q.with_entities(PropertyListing.source_id).distinct().all():
            source_ids.add(s_id)

        txn_count = (
            db.query(func.count(Transaction.id))
            .filter(
                Transaction.locality_id == lid,
                Transaction.property_type == property_category,
                Transaction.validation_status == "validated",
            )
            .scalar()
            or 0
        )

        # Infrastructure & connectivity
        city_infra = (
            db.query(InfrastructureProject)
            .filter(
                (InfrastructureProject.locality_id == lid)
                | (InfrastructureProject.city_id == loc.city_id)
            )
            .all()
        )
        nearest_km: Optional[float] = None
        nearest_name: Optional[str] = None
        for p in city_infra:
            if p.latitude is not None and p.longitude is not None:
                dist = round(_haversine_km(loc.latitude, loc.longitude, p.latitude, p.longitude), 2)
                if nearest_km is None or dist < nearest_km:
                    nearest_km = dist
                    nearest_name = p.name

        sources = (
            db.query(DataSource).filter(DataSource.id.in_(list(source_ids))).all()
            if source_ids
            else []
        )

        is_synth = bool(ask.is_synthetic) if ask else (loc.data_availability_status == "demonstration_data_only")
        limitations: List[str] = []
        if is_synth:
            limitations.append("Observation series uses synthetic_demo demonstration data.")
        if len(ask_series) < 12:
            limitations.append(
                f"Limited observation depth ({len(ask_series)} months); 12-month YoY and long-horizon comparisons are unavailable."
            )
        if avail_count == 0:
            limitations.append(f"No validated individual '{property_category}' listings available.")
        if txn_count == 0:
            limitations.append(f"No validated individual '{property_category}' registered transactions available.")
        limitations.append("Rental yield is unavailable (no verified rental feed integrated).")

        results.append(
            {
                "locality_id": loc.id,
                "locality": loc.name,
                "city_id": city.id if city else None,
                "city": city.name if city else "",
                "state": state.name if state else "",
                "region": city.region if city else "",
                "zone": loc.zone,
                "pin_code": loc.pin_code,
                "asking_psf_inr": ask.median_price_sqft_inr if ask else loc.median_price_sqft_inr,
                "avg_listing_psf_inr": round(float(avg_psf), 2) if avg_psf is not None else None,
                "avg_listing_price_inr": round(float(avg_ticket), 2) if avg_ticket is not None else None,
                "registered_psf_inr": reg.median_price_sqft_inr if reg else None,
                "yoy_change_pct": ask.yoy_change_pct if ask else None,
                "qoq_change_pct": ask.qoq_change_pct if ask else None,
                "available_property_count": int(avail_count),
                "registered_transaction_count": int(txn_count),
                "data_coverage_score": loc.data_coverage_score,
                "data_availability_status": loc.data_availability_status,
                "observation_months_count": len(ask_series),
                "latest_observation_period": ask.period_date.isoformat() if ask else None,
                "last_data_update_at": (
                    latest_ts.isoformat()
                    if latest_ts
                    else (loc.last_data_update_at.isoformat() if loc.last_data_update_at else None)
                ),
                "is_synthetic": is_synth,
                "data_origin": ask.data_origin if ask else loc.data_availability_status,
                "infrastructure_projects_count": len(city_infra),
                "infrastructure": {
                    "projects_count": len(city_infra),
                    "nearest_km": nearest_km,
                    "nearest_name": nearest_name,
                    "project_names": [p.name for p in city_infra[:4]],
                },
                "rental_yield": {
                    "available": False,
                    "yield_pct": None,
                    "note": "No verified rental yield feed integrated.",
                },
                "sources": [
                    {"name": s.name, "slug": s.slug, "connection_status": s.connection_status}
                    for s in sources
                ],
                "historical_series": hist_series[-24:],
                "limitations": limitations,
            }
        )

    # Cross-locality comparability warnings (never hide incompatibilities)
    month_counts = {r["locality"]: r["observation_months_count"] for r in results}
    if len(set(month_counts.values())) > 1:
        summary_depths = ", ".join(f"{name}: {cnt}m" for name, cnt in month_counts.items())
        comparability_warnings.append(
            f"Observation depth mismatch across selected localities ({summary_depths}); shorter series lack full-year YoY metrics."
        )
    origins = {r["data_origin"] for r in results}
    if len(origins) > 1:
        comparability_warnings.append(
            f"Mixed data origins compared ({', '.join(sorted(origins))}); interpret cross-locality spreads cautiously."
        )
    statuses = {r["data_availability_status"] for r in results}
    if len(statuses) > 1:
        comparability_warnings.append(
            f"Mixed coverage tiers compared ({', '.join(sorted(statuses))}); partial-data localities carry higher uncertainty."
        )
    if any(r["available_property_count"] == 0 for r in results):
        missing_names = [r["locality"] for r in results if r["available_property_count"] == 0]
        comparability_warnings.append(
            f"Individual property listing counts and average ticket prices are unavailable for: {', '.join(missing_names)}."
        )
    comparability_warnings.append("Rental yields are unavailable across all selected localities and are not estimated.")

    # Evidence-based metric differences (explicitly NOT an overall ranking)
    metric_differences: List[str] = []
    priced = [r for r in results if r["asking_psf_inr"] is not None]
    if len(priced) >= 2:
        hi = max(priced, key=lambda x: x["asking_psf_inr"])
        lo = min(priced, key=lambda x: x["asking_psf_inr"])
        diff = hi["asking_psf_inr"] - lo["asking_psf_inr"]
        pct = (diff / lo["asking_psf_inr"] * 100.0) if lo["asking_psf_inr"] else 0.0
        metric_differences.append(
            f"Asking Price/sqft Spread: {hi['locality']} ({hi['city']}) at ₹{hi['asking_psf_inr']:,.0f}/sqft vs "
            f"{lo['locality']} ({lo['city']}) at ₹{lo['asking_psf_inr']:,.0f}/sqft (+₹{diff:,.0f}/sqft, +{pct:.1f}%)."
        )

    yoy_items = [r for r in results if r["yoy_change_pct"] is not None]
    if len(yoy_items) >= 2:
        hi_g = max(yoy_items, key=lambda x: x["yoy_change_pct"])
        lo_g = min(yoy_items, key=lambda x: x["yoy_change_pct"])
        metric_differences.append(
            f"Validated Asking YoY Growth: {hi_g['locality']} ({hi_g['yoy_change_pct']:+.2f}%) vs "
            f"{lo_g['locality']} ({lo_g['yoy_change_pct']:+.2f}%)."
        )

    if len(results) >= 2:
        avail_summary = ", ".join(
            f"{r['locality']}: {r['available_property_count']} listings" for r in results
        )
        metric_differences.append(f"Property Availability ({property_category}): {avail_summary}.")

    infra_items = [r for r in results if r["infrastructure"]["nearest_km"] is not None]
    if infra_items:
        closest = min(infra_items, key=lambda x: x["infrastructure"]["nearest_km"])
        metric_differences.append(
            f"Recorded Infra Proximity: {closest['locality']} is {closest['infrastructure']['nearest_km']} km from {closest['infrastructure']['nearest_name']}."
        )

    metric_differences.append(
        "No overall locality rank or composite score is assigned; metrics are presented individually with source and coverage disclosures."
    )

    chart_rows = [aligned_periods[k] for k in sorted(aligned_periods.keys())][-24:]
    return {
        "property_category": property_category,
        "comparisons": results,
        "aligned_historical_chart": chart_rows,
        "comparability_warnings": comparability_warnings,
        "metric_differences": metric_differences,
        "overall_ranking_applied": False,
    }
