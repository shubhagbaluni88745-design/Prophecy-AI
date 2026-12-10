import math
from typing import Any, Dict, List, Optional

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query
from sklearn.cluster import DBSCAN
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from backend.app.db.models import (
    Anomaly,
    City,
    DataSource,
    InfrastructureProject,
    Locality,
    MarketObservation,
    PropertyListing,
    State,
    Transaction,
)
from backend.app.db.session import get_db

router = APIRouter(prefix="/localities", tags=["Locality Explorer"])


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.asin(math.sqrt(a))


def _classify_growth(yoy_pct: Optional[float], coverage: float) -> Optional[str]:
    if yoy_pct is None or coverage < 0.5:
        return None
    if yoy_pct >= 10.0:
        return "high_growth"
    if yoy_pct >= 5.0:
        return "moderate_growth"
    return "steady"


@router.get("")
def list_localities(
    city_id: Optional[int] = Query(default=None),
    state_id: Optional[int] = Query(default=None),
    region: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    property_segment: Optional[str] = Query(default=None),
    property_category: Optional[str] = Query(default=None),
    min_price_psf: Optional[float] = Query(default=None, ge=0),
    max_price_psf: Optional[float] = Query(default=None, ge=0),
    infra_proximity_km: Optional[float] = Query(default=None, gt=0, le=50),
    growth_category: Optional[str] = Query(default=None),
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
    if region:
        query = query.filter(City.region.ilike(region))
    if q:
        query = query.filter(
            Locality.name.ilike(f"%{q}%")
            | City.name.ilike(f"%{q}%")
            | Locality.pin_code.ilike(f"%{q}%")
        )
    if min_price_psf is not None:
        query = query.filter(Locality.median_price_sqft_inr >= min_price_psf)
    if max_price_psf is not None:
        query = query.filter(Locality.median_price_sqft_inr <= max_price_psf)

    rows = query.order_by(City.is_pilot.desc(), Locality.name.asc()).all()

    # Preload aggregates cleanly
    listing_q = db.query(PropertyListing.locality_id, func.count(PropertyListing.id)).filter(
        PropertyListing.validation_status == "validated",
        PropertyListing.is_duplicate.is_(False),
    )
    if property_segment:
        listing_q = listing_q.filter(PropertyListing.property_segment == property_segment)
    if property_category:
        listing_q = listing_q.filter(PropertyListing.property_type == property_category)
    listing_counts = dict(listing_q.group_by(PropertyListing.locality_id).all())

    txn_q = db.query(Transaction.locality_id, func.count(Transaction.id)).filter(
        Transaction.validation_status == "validated"
    )
    if property_segment:
        txn_q = txn_q.filter(Transaction.property_segment == property_segment)
    if property_category:
        txn_q = txn_q.filter(Transaction.property_type == property_category)
    txn_counts = dict(txn_q.group_by(Transaction.locality_id).all())

    # Latest validated YoY asking observation per locality
    obs_cat = property_category if property_category in {"apartment", "builder_floor"} else "apartment"
    obs_q = db.query(MarketObservation).filter(
        MarketObservation.observation_type == "asking_price",
        MarketObservation.property_category == obs_cat,
        MarketObservation.validation_status == "validated",
    )
    if property_segment:
        obs_q = obs_q.filter(MarketObservation.property_segment == property_segment)
    latest_obs_by_loc: Dict[int, MarketObservation] = {}
    for o in obs_q.order_by(MarketObservation.period_date.asc()).all():
        latest_obs_by_loc[o.locality_id] = o

    # Infrastructure proximity map
    infra_by_city: Dict[int, List[InfrastructureProject]] = {}
    for p in db.query(InfrastructureProject).all():
        infra_by_city.setdefault(p.city_id, []).append(p)

    filtered_items: List[Dict[str, Any]] = []
    for l, c, s in rows:
        prop_count = int(listing_counts.get(l.id, 0))
        txn_count = int(txn_counts.get(l.id, 0))
        latest_obs = latest_obs_by_loc.get(l.id)

        # If segment/category filter explicitly set, require matching listings or observations
        if property_segment and prop_count == 0 and latest_obs is None:
            continue
        if property_category and prop_count == 0 and latest_obs is None:
            continue

        nearest_km: Optional[float] = None
        nearest_name: Optional[str] = None
        for p in infra_by_city.get(c.id, []):
            if p.latitude is not None and p.longitude is not None:
                d = round(_haversine_km(l.latitude, l.longitude, p.latitude, p.longitude), 2)
                if nearest_km is None or d < nearest_km:
                    nearest_km = d
                    nearest_name = p.name

        if infra_proximity_km is not None and (nearest_km is None or nearest_km > infra_proximity_km):
            continue

        yoy_val = latest_obs.yoy_change_pct if latest_obs else None
        g_cat = _classify_growth(yoy_val, l.data_coverage_score)
        if growth_category and g_cat != growth_category:
            continue

        filtered_items.append(
            {
                "id": l.id,
                "name": l.name,
                "city_id": c.id,
                "city_name": c.name,
                "state_name": s.name,
                "region": c.region,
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
                "available_property_count": prop_count,
                "registered_txn_count": txn_count,
                "latest_asking_yoy_pct": yoy_val,
                "growth_category": g_cat,
                "nearest_infra_km": nearest_km,
                "nearest_infra_name": nearest_name,
            }
        )

    total = len(filtered_items)
    paged = filtered_items[(page - 1) * page_size : page * page_size]
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": paged,
    }


@router.get("/geospatial/analysis")
def get_geospatial_analysis(
    city_id: Optional[int] = Query(default=None, ge=1),
    state_id: Optional[int] = Query(default=None, ge=1),
    selected_locality_id: Optional[int] = Query(default=None, ge=1),
    property_category: Optional[str] = Query(default=None),
    property_segment: Optional[str] = Query(default=None),
    metric: str = Query(default="median_psf", pattern="^(median_psf|yoy_movement|listing_activity)$"),
    db: Session = Depends(get_db),
):
    q = (
        db.query(Locality, City, State)
        .join(City, Locality.city_id == City.id)
        .join(State, City.state_id == State.id)
    )
    if city_id is not None:
        q = q.filter(Locality.city_id == city_id)
    if state_id is not None:
        q = q.filter(City.state_id == state_id)
    rows = q.order_by(City.is_pilot.desc(), Locality.name.asc()).all()

    obs_cat = property_category if property_category in {"apartment", "builder_floor"} else "apartment"
    obs_seg = property_segment if property_segment in {"residential", "commercial"} else "residential"

    obs_rows = (
        db.query(MarketObservation)
        .filter(
            MarketObservation.property_category == obs_cat,
            MarketObservation.property_segment == obs_seg,
            MarketObservation.validation_status == "validated",
        )
        .order_by(MarketObservation.period_date.asc())
        .all()
    )
    ask_latest: Dict[int, MarketObservation] = {}
    reg_latest: Dict[int, MarketObservation] = {}
    ask_months: Dict[int, set] = {}
    for o in obs_rows:
        if o.observation_type == "asking_price":
            ask_latest[o.locality_id] = o
            ask_months.setdefault(o.locality_id, set()).add(o.period_date)
        elif o.observation_type == "registered_transaction":
            reg_latest[o.locality_id] = o

    lst_q = db.query(PropertyListing.locality_id, func.count(PropertyListing.id)).filter(
        PropertyListing.validation_status == "validated",
        PropertyListing.is_duplicate.is_(False),
    )
    if property_category:
        lst_q = lst_q.filter(PropertyListing.property_type == property_category)
    if property_segment:
        lst_q = lst_q.filter(PropertyListing.property_segment == property_segment)
    lst_counts = dict(lst_q.group_by(PropertyListing.locality_id).all())

    txn_q = db.query(Transaction.locality_id, func.count(Transaction.id)).filter(
        Transaction.validation_status == "validated"
    )
    if property_category:
        txn_q = txn_q.filter(Transaction.property_type == property_category)
    if property_segment:
        txn_q = txn_q.filter(Transaction.property_segment == property_segment)
    txn_counts = dict(txn_q.group_by(Transaction.locality_id).all())

    raw_points: List[Dict[str, Any]] = []
    source_ids = set()
    latest_obs_period = None
    latest_collect_ts = None

    for l, c, s in rows:
        ask = ask_latest.get(l.id)
        reg = reg_latest.get(l.id)
        m_cnt = len(ask_months.get(l.id, set()))
        ask_psf = ask.median_price_sqft_inr if ask else (l.median_price_sqft_inr if not property_segment or property_segment == "residential" else None)
        reg_psf = reg.median_price_sqft_inr if reg else None
        yoy_pct = ask.yoy_change_pct if (ask and m_cnt >= 12) else None
        act_cnt = int(lst_counts.get(l.id, 0)) + int(txn_counts.get(l.id, 0))
        if ask:
            source_ids.add(ask.source_id)
            if latest_obs_period is None or ask.period_date > latest_obs_period:
                latest_obs_period = ask.period_date
            if latest_collect_ts is None or ask.collection_timestamp > latest_collect_ts:
                latest_collect_ts = ask.collection_timestamp

        if metric == "median_psf":
            metric_val = ask_psf
        elif metric == "yoy_movement":
            metric_val = yoy_pct
        else:
            metric_val = float(act_cnt) if act_cnt > 0 else None

        if ask_psf is None:
            seg_band = "insufficient_data"
        elif ask_psf >= 15000:
            seg_band = "premium_tier"
        elif ask_psf >= 10000:
            seg_band = "upper_mid"
        else:
            seg_band = "mid_affordable"

        raw_points.append(
            {
                "locality_id": l.id,
                "locality_name": l.name,
                "city_id": c.id,
                "city_name": c.name,
                "state_name": s.name,
                "latitude": l.latitude,
                "longitude": l.longitude,
                "asking_psf_inr": ask_psf,
                "registered_psf_inr": reg_psf,
                "yoy_change_pct": yoy_pct,
                "activity_count": act_cnt,
                "observation_months": m_cnt,
                "metric_value": round(float(metric_val), 2) if metric_val is not None else None,
                "intensity": 0.0,
                "market_segment_band": seg_band,
                "spatial_cluster_id": None,
                "data_availability_status": l.data_availability_status,
                "is_synthetic": bool(ask.is_synthetic) if ask else ("demonstration" in l.data_availability_status or "partial" in l.data_availability_status),
                "data_origin": ask.data_origin if ask else l.data_availability_status,
                "has_geojson_boundary": l.boundary_geojson is not None,
            }
        )

    # Normalize heatmap intensities [0..1] only across points with non-null metric values
    valid_vals = [p["metric_value"] for p in raw_points if p["metric_value"] is not None]
    if valid_vals:
        vmin, vmax = min(valid_vals), max(valid_vals)
        span = vmax - vmin
        for p in raw_points:
            if p["metric_value"] is not None:
                p["intensity"] = round((p["metric_value"] - vmin) / span, 3) if span > 1e-6 else 0.6

    # Spatial Clustering (DBSCAN) where >= 5 priced points exist
    cluster_candidates = [p for p in raw_points if p["latitude"] is not None and p["longitude"] is not None and p["asking_psf_inr"] is not None]
    clustering_status = "insufficient_points"
    cluster_summary: Dict[str, int] = {}
    if len(cluster_candidates) >= 5:
        feats = np.array(
            [
                [p["latitude"] / 0.12, p["longitude"] / 0.12, p["asking_psf_inr"] / 3500.0]
                for p in cluster_candidates
            ],
            dtype=np.float64,
        )
        labels = DBSCAN(eps=1.35, min_samples=3).fit_predict(feats)
        clustering_status = "computed"
        for pt, lbl in zip(cluster_candidates, labels):
            lbl_int = int(lbl)
            pt["spatial_cluster_id"] = lbl_int
            key = "spatial_outlier" if lbl_int == -1 else f"cluster_{lbl_int}"
            cluster_summary[key] = cluster_summary.get(key, 0) + 1

    # Anchor locality for infrastructure proximity & neighbouring comparison
    anchor = None
    if selected_locality_id is not None:
        anchor = db.query(Locality).filter(Locality.id == selected_locality_id).first()
    elif rows:
        anchor = rows[0][0]

    infra_q = db.query(InfrastructureProject)
    if city_id is not None:
        infra_q = infra_q.filter(InfrastructureProject.city_id == city_id)
    elif anchor is not None:
        infra_q = infra_q.filter(InfrastructureProject.city_id == anchor.city_id)
    infra_rows = infra_q.order_by(InfrastructureProject.expected_completion_year.asc()).all()

    infra_proximity: List[Dict[str, Any]] = []
    for p in infra_rows:
        dist_km = None
        if anchor and p.latitude is not None and p.longitude is not None:
            dist_km = round(_haversine_km(anchor.latitude, anchor.longitude, p.latitude, p.longitude), 2)
        infra_proximity.append(
            {
                "id": p.id,
                "name": p.name,
                "category": p.category,
                "status": p.status,
                "corridor_or_line": p.corridor_or_line,
                "expected_completion_year": p.expected_completion_year,
                "impact_radius_km": p.impact_radius_km,
                "distance_km": dist_km,
                "within_impact_radius": bool(dist_km is not None and dist_km <= (p.impact_radius_km or 3.0)),
                "verification_status": p.verification_status,
                "source_url": p.source_url,
                "retrieved_at": p.retrieved_at.isoformat() if p.retrieved_at else None,
            }
        )
    infra_proximity.sort(key=lambda x: (x["distance_km"] is None, x["distance_km"] or 9999.0))

    # Neighbouring locality comparison (within 15 km verified Haversine)
    neighbours: List[Dict[str, Any]] = []
    if anchor:
        all_locs = db.query(Locality, City).join(City, Locality.city_id == City.id).all()
        anchor_psf = ask_latest[anchor.id].median_price_sqft_inr if anchor.id in ask_latest else anchor.median_price_sqft_inr
        for other_l, other_c in all_locs:
            if other_l.id == anchor.id:
                continue
            dist = round(_haversine_km(anchor.latitude, anchor.longitude, other_l.latitude, other_l.longitude), 2)
            if dist <= 15.0:
                o_ask = ask_latest[other_l.id].median_price_sqft_inr if other_l.id in ask_latest else other_l.median_price_sqft_inr
                o_reg = reg_latest[other_l.id].median_price_sqft_inr if other_l.id in reg_latest else None
                gap_inr = round(o_ask - anchor_psf, 1) if (o_ask is not None and anchor_psf is not None) else None
                gap_pct = round(gap_inr / anchor_psf * 100.0, 2) if (gap_inr is not None and anchor_psf) else None
                neighbours.append(
                    {
                        "locality_id": other_l.id,
                        "locality_name": other_l.name,
                        "city_name": other_c.name,
                        "distance_km": dist,
                        "asking_psf_inr": o_ask,
                        "registered_psf_inr": o_reg,
                        "price_gap_inr": gap_inr,
                        "price_gap_pct": gap_pct,
                        "is_synthetic": "demonstration" in other_l.data_availability_status or "partial" in other_l.data_availability_status,
                    }
                )
        neighbours.sort(key=lambda x: x["distance_km"])

    sources = (
        db.query(DataSource).filter(DataSource.id.in_(list(source_ids))).all()
        if source_ids
        else db.query(DataSource).filter(DataSource.slug == "synthetic_demo_engine").all()
    )
    polygon_count = sum(1 for p in raw_points if p["has_geojson_boundary"])

    return {
        "metric": metric,
        "filters": {
            "city_id": city_id,
            "state_id": state_id,
            "property_category": property_category,
            "property_segment": property_segment,
        },
        "anchor_locality": (
            {"id": anchor.id, "name": anchor.name, "latitude": anchor.latitude, "longitude": anchor.longitude}
            if anchor
            else None
        ),
        "heatmap_points": raw_points,
        "clustering": {
            "status": clustering_status,
            "algorithm": "DBSCAN(eps=1.35, min_samples=3)",
            "summary": cluster_summary,
        },
        "infrastructure_proximity": infra_proximity,
        "neighbouring_localities": neighbours,
        "provenance": {
            "boundary_polygons_available": polygon_count,
            "boundary_status": (
                "geojson_polygons_loaded" if polygon_count > 0 else "point_coordinates_only_no_polygons_ingested"
            ),
            "amenities_status": "verified_infrastructure_corridors_only_no_unverified_pois",
            "latest_observation_period": latest_obs_period.isoformat() if latest_obs_period else None,
            "latest_collection_timestamp": latest_collect_ts.isoformat() if latest_collect_ts else None,
            "sources": [
                {
                    "name": s.name,
                    "slug": s.slug,
                    "connection_status": s.connection_status,
                    "verification_status": s.verification_status,
                    "source_attribution": s.source_attribution,
                    "last_success_at": s.last_success_at.isoformat() if s.last_success_at else None,
                }
                for s in sources
            ],
            "limitations": [
                "Locality polygons (GeoJSON) are not fabricated; markers and thermal buffers anchor to verified centroid coordinates.",
                "Amenities & transit proximity use curated public InfrastructureProject records only (no synthetic third-party POIs).",
                "Pilot asking/registered PSF heat values originate from synthetic_demo baselines.",
            ],
        },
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
    trend_map: Dict[str, Dict[str, Any]] = {}
    latest_ts = None
    latest_ask_obs = None
    latest_reg_obs = None
    source_ids = set()

    for o in obs:
        source_ids.add(o.source_id)
        p = o.period_date.isoformat()
        latest_ts = max(latest_ts, o.collection_timestamp) if latest_ts else o.collection_timestamp
        entry = trend_map.setdefault(
            p,
            {"period_date": p, "asking_psf": None, "registered_psf": None, "data_origin": o.data_origin},
        )
        if o.observation_type == "asking_price":
            entry["asking_psf"] = o.median_price_sqft_inr
            latest_ask_obs = o
        else:
            entry["registered_psf"] = o.median_price_sqft_inr
            latest_reg_obs = o

    infra = db.query(InfrastructureProject).filter(
        (InfrastructureProject.locality_id == loc.id) | (InfrastructureProject.city_id == city.id)
    ).all()

    listings_q = db.query(PropertyListing).filter(
        PropertyListing.locality_id == loc.id,
        PropertyListing.validation_status == "validated",
        PropertyListing.is_duplicate.is_(False),
    )
    available_property_count = listings_q.count()
    avg_listing_psf = (
        db.query(func.avg(PropertyListing.price_per_sqft_inr))
        .filter(
            PropertyListing.locality_id == loc.id,
            PropertyListing.validation_status == "validated",
            PropertyListing.is_duplicate.is_(False),
        )
        .scalar()
    )
    listings = listings_q.order_by(desc(PropertyListing.event_timestamp)).limit(8).all()
    for l in listings:
        source_ids.add(l.source_id)

    txns_q = db.query(Transaction).filter(
        Transaction.locality_id == loc.id,
        Transaction.validation_status == "validated",
    )
    registered_txn_count = txns_q.count()
    txns = txns_q.order_by(desc(Transaction.registration_date)).limit(6).all()
    for t in txns:
        source_ids.add(t.source_id)

    anomalies = (
        db.query(Anomaly)
        .filter(Anomaly.locality_id == loc.id)
        .order_by(desc(Anomaly.detected_at))
        .limit(5)
        .all()
    )

    sources = (
        db.query(DataSource).filter(DataSource.id.in_(list(source_ids))).all()
        if source_ids
        else []
    )

    return {
        "locality": {
            "id": loc.id,
            "name": loc.name,
            "city": city.name,
            "city_id": city.id,
            "state": state.name,
            "region": city.region,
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
        "summary_metrics": {
            "avg_asking_price_sqft_inr": round(float(avg_listing_psf), 2)
            if avg_listing_psf is not None
            else (latest_ask_obs.median_price_sqft_inr if latest_ask_obs else loc.median_price_sqft_inr),
            "median_asking_obs_psf_inr": latest_ask_obs.median_price_sqft_inr if latest_ask_obs else None,
            "median_registered_psf_inr": latest_reg_obs.median_price_sqft_inr if latest_reg_obs else None,
            "asking_yoy_change_pct": latest_ask_obs.yoy_change_pct if latest_ask_obs else None,
            "asking_qoq_change_pct": latest_ask_obs.qoq_change_pct if latest_ask_obs else None,
            "available_property_count": available_property_count,
            "registered_transaction_count": registered_txn_count,
            "growth_category": _classify_growth(
                latest_ask_obs.yoy_change_pct if latest_ask_obs else None,
                loc.data_coverage_score,
            ),
            "rental_indicator": {
                "available": False,
                "yield_pct": None,
                "note": "No verified rental yield feed integrated yet; synthetic rental figures are not fabricated.",
            },
        },
        "sources": [
            {
                "name": s.name,
                "slug": s.slug,
                "connection_status": s.connection_status,
                "verification_status": s.verification_status,
                "source_attribution": s.source_attribution,
                "license_notes": s.license_notes,
            }
            for s in sources
        ],
        "historical_trend": list(trend_map.values()),
        "infrastructure_projects": [
            {
                "id": p.id,
                "name": p.name,
                "category": p.category,
                "status": p.status,
                "expected_completion_year": p.expected_completion_year,
                "estimated_budget_cr": p.estimated_budget_cr,
                "impact_radius_km": p.impact_radius_km,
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
                "property_segment": l.property_segment,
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
                "property_segment": t.property_segment,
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
