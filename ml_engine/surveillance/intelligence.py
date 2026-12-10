import math
from typing import Any, Dict, List, Optional

import numpy as np
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.core.security import sanitize_untrusted_document
from backend.app.db.models import (
    Anomaly,
    City,
    EconomicIndicator,
    InfrastructureProject,
    Locality,
    MarketObservation,
    ModelEvaluation,
    ModelRegistry,
)


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


def _classify_trend(series: List[MarketObservation]) -> Dict[str, Any]:
    if len(series) < 6:
        return {
            "classification": "insufficient_data",
            "months_observed": len(series),
            "latest_asking_psf": series[-1].median_price_sqft_inr if series else None,
            "latest_yoy_pct": series[-1].yoy_change_pct if series else None,
            "qoq_change_pct": series[-1].qoq_change_pct if series else None,
            "volume_change_pct": None,
            "reason": "At least 6 monthly observations are required for trend classification.",
        }

    latest = series[-1]
    prev_3 = series[-4:-1]
    yoy_recent = float(np.mean([r.yoy_change_pct for r in series[-3:] if r.yoy_change_pct is not None] or [0.0]))
    yoy_prior = float(np.mean([r.yoy_change_pct for r in prev_3 if r.yoy_change_pct is not None] or [yoy_recent]))
    momentum_delta = yoy_recent - yoy_prior
    qoq = float(latest.qoq_change_pct or 0.0)

    vols_prior = [r.listing_count for r in series[-7:-1] if r.listing_count > 0]
    vol_pct = None
    if vols_prior and latest.listing_count > 0:
        med_v = float(np.median(vols_prior))
        if med_v > 0:
            vol_pct = round((latest.listing_count - med_v) / med_v * 100.0, 2)

    if yoy_recent < 0 or qoq <= -2.0:
        label = "cooling"
    elif yoy_recent >= 10.0 or momentum_delta >= 1.5:
        label = "accelerating"
    elif yoy_recent >= 3.0 and momentum_delta <= -1.0:
        label = "moderating"
    else:
        label = "stable"

    return {
        "classification": label,
        "months_observed": len(series),
        "latest_period": latest.period_date.isoformat(),
        "latest_asking_psf": latest.median_price_sqft_inr,
        "latest_yoy_pct": round(yoy_recent, 2),
        "momentum_delta_pp": round(momentum_delta, 2),
        "qoq_change_pct": round(qoq, 2),
        "listing_volume": latest.listing_count,
        "volume_change_vs_6m_pct": vol_pct,
        "is_synthetic": latest.is_synthetic,
        "data_origin": latest.data_origin,
    }


def build_surveillance_intelligence(
    db: Session,
    city_id: Optional[int] = None,
    locality_id: Optional[int] = None,
    radius_km: float = 12.0,
) -> Dict[str, Any]:
    city_obj = db.query(City).filter(City.id == city_id).first() if city_id is not None else None
    loc_obj = db.query(Locality).filter(Locality.id == locality_id).first() if locality_id is not None else None

    if city_id is not None and not city_obj:
        return {"available": False, "reason": f"City id={city_id} not found."}
    if locality_id is not None and not loc_obj:
        return {"available": False, "reason": f"Locality id={locality_id} not found."}
    if loc_obj and city_obj and loc_obj.city_id != city_obj.id:
        return {"available": False, "reason": f"Locality '{loc_obj.name}' does not belong to '{city_obj.name}'."}

    effective_city_id = loc_obj.city_id if loc_obj else (city_obj.id if city_obj else None)
    cities_map = {c.id: c for c in db.query(City).all()}

    loc_q = db.query(Locality)
    if effective_city_id is not None:
        loc_q = loc_q.filter(Locality.city_id == effective_city_id)
    target_localities = loc_q.order_by(Locality.data_coverage_score.desc(), Locality.name.asc()).all()

    # Load apartment residential observations per locality
    obs_q = (
        db.query(MarketObservation)
        .filter(
            MarketObservation.property_category == "apartment",
            MarketObservation.property_segment == "residential",
            MarketObservation.observation_type == "asking_price",
        )
        .order_by(MarketObservation.period_date.asc())
    )
    if effective_city_id is not None:
        obs_q = obs_q.filter(MarketObservation.city_id == effective_city_id)
    obs_by_loc: Dict[int, List[MarketObservation]] = {}
    for o in obs_q.all():
        obs_by_loc.setdefault(o.locality_id, []).append(o)

    reg_q = db.query(MarketObservation).filter(
        MarketObservation.property_category == "apartment",
        MarketObservation.property_segment == "residential",
        MarketObservation.observation_type == "registered_transaction",
    )
    if effective_city_id is not None:
        reg_q = reg_q.filter(MarketObservation.city_id == effective_city_id)
    reg_latest: Dict[int, MarketObservation] = {}
    for r in reg_q.order_by(MarketObservation.period_date.asc()).all():
        reg_latest[r.locality_id] = r

    locality_trends: List[Dict[str, Any]] = []
    for l in target_localities:
        if locality_id is not None and l.id != locality_id:
            continue
        series = obs_by_loc.get(l.id, [])
        t_info = _classify_trend(series)
        reg = reg_latest.get(l.id)
        t_info.update(
            {
                "locality_id": l.id,
                "locality_name": l.name,
                "city_name": cities_map[l.city_id].name if l.city_id in cities_map else None,
                "data_availability_status": l.data_availability_status,
                "latest_registered_psf": reg.median_price_sqft_inr if reg else None,
                "is_synthetic": t_info.get("is_synthetic", l.data_availability_status == "demonstration_data_only"),
            }
        )
        locality_trends.append(t_info)

    # Neighbouring market divergence (all localities with verified lat/lon & median prices)
    all_geo_locs = (
        db.query(Locality)
        .filter(
            Locality.latitude.is_not(None),
            Locality.longitude.is_not(None),
            Locality.median_price_sqft_inr.is_not(None),
        )
        .all()
    )
    neighbour_divergences: List[Dict[str, Any]] = []
    anchor_pool = [loc_obj] if (loc_obj and loc_obj.median_price_sqft_inr) else [
        l for l in target_localities if l.latitude is not None and l.longitude is not None and l.median_price_sqft_inr
    ]
    seen_pairs: set[tuple[int, int]] = set()
    for a in anchor_pool:
        for b in all_geo_locs:
            if a.id == b.id:
                continue
            pair_key = (min(a.id, b.id), max(a.id, b.id))
            if pair_key in seen_pairs and not loc_obj:
                continue
            dist = _haversine_km(a.latitude, a.longitude, b.latitude, b.longitude)
            if dist <= radius_km and a.median_price_sqft_inr and b.median_price_sqft_inr:
                seen_pairs.add(pair_key)
                gap_inr = round(a.median_price_sqft_inr - b.median_price_sqft_inr, 1)
                gap_pct = round(gap_inr / max(1.0, b.median_price_sqft_inr) * 100.0, 2)
                if abs(gap_pct) >= 12.0 or loc_obj is not None:
                    neighbour_divergences.append(
                        {
                            "locality_a": a.name,
                            "city_a": cities_map[a.city_id].name if a.city_id in cities_map else None,
                            "locality_b": b.name,
                            "city_b": cities_map[b.city_id].name if b.city_id in cities_map else None,
                            "distance_km": dist,
                            "psf_a": a.median_price_sqft_inr,
                            "psf_b": b.median_price_sqft_inr,
                            "price_gap_inr": gap_inr,
                            "price_gap_pct": gap_pct,
                            "unusual_divergence": abs(gap_pct) >= 25.0,
                            "data_origin": (
                                "synthetic_demo"
                                if "demonstration" in a.data_availability_status
                                else a.data_availability_status
                            ),
                        }
                    )
    neighbour_divergences.sort(key=lambda x: abs(x["price_gap_pct"]), reverse=True)

    # Infrastructure intelligence (only distance-scored when verified lat/lon exist)
    infra_q = db.query(InfrastructureProject)
    if effective_city_id is not None:
        infra_q = infra_q.filter(InfrastructureProject.city_id == effective_city_id)
    infra_rows = infra_q.order_by(InfrastructureProject.expected_completion_year.asc()).all()

    infra_links: List[Dict[str, Any]] = []
    anchor_loc = loc_obj or (target_localities[0] if target_localities else None)
    for p in infra_rows:
        dist_km = None
        proximity_basis = "city_level_record"
        if (
            anchor_loc is not None
            and anchor_loc.latitude is not None
            and anchor_loc.longitude is not None
            and p.latitude is not None
            and p.longitude is not None
        ):
            dist_km = _haversine_km(anchor_loc.latitude, anchor_loc.longitude, p.latitude, p.longitude)
            proximity_basis = "verified_haversine_coordinates"
        elif p.locality_id is not None:
            proximity_basis = "locality_association"

        within_radius = dist_km is not None and dist_km <= max(p.impact_radius_km or 3.0, radius_km)
        if loc_obj is not None and dist_km is not None and dist_km > radius_km and p.locality_id != loc_obj.id:
            continue

        infra_links.append(
            {
                "id": p.id,
                "name": sanitize_untrusted_document(p.name, 160),
                "city": cities_map[p.city_id].name if p.city_id in cities_map else None,
                "category": p.category,
                "status": p.status,
                "corridor_or_line": p.corridor_or_line,
                "expected_completion_year": p.expected_completion_year,
                "impact_radius_km": p.impact_radius_km,
                "distance_km": dist_km,
                "within_radius": within_radius,
                "proximity_basis": proximity_basis,
                "verification_status": p.verification_status,
                "data_origin": p.data_origin,
                "published_at": p.published_at.isoformat() if p.published_at else None,
                "retrieved_at": p.retrieved_at.isoformat(),
                "source_url": p.source_url,
            }
        )

    # Relevant Economic Indicators
    econ_rows = (
        db.query(EconomicIndicator)
        .order_by(desc(EconomicIndicator.period_date))
        .limit(8)
        .all()
    )
    economic_indicators = [
        {
            "indicator_name": sanitize_untrusted_document(e.indicator_name, 120),
            "indicator_code": e.indicator_code,
            "geography": e.geography,
            "period_date": e.period_date.isoformat(),
            "value": e.value,
            "unit": e.unit,
            "is_synthetic": e.is_synthetic,
            "data_origin": e.data_origin,
        }
        for e in econ_rows
    ]

    # Engine C validation status from ModelRegistry & ModelEvaluation
    anom_reg = (
        db.query(ModelRegistry)
        .filter(
            ModelRegistry.model_name == "Prophecy-Anomaly-Surveillance-v1",
            ModelRegistry.engine_type == "anomaly",
        )
        .first()
    )
    anom_eval = (
        db.query(ModelEvaluation)
        .filter(ModelEvaluation.model_id == anom_reg.id)
        .order_by(desc(ModelEvaluation.evaluated_at))
        .first()
        if anom_reg
        else None
    )

    anom_q = db.query(Anomaly)
    if effective_city_id is not None:
        anom_q = anom_q.filter(Anomaly.city_id == effective_city_id)
    if locality_id is not None:
        anom_q = anom_q.filter(Anomaly.locality_id == locality_id)
    open_cnt = anom_q.filter(Anomaly.status == "open").count()
    reviewed_cnt = anom_q.filter(Anomaly.status == "reviewed").count()

    has_history = any(t["classification"] != "insufficient_data" for t in locality_trends)
    scope_name = (
        f"{loc_obj.name}, {cities_map[loc_obj.city_id].name}"
        if loc_obj and loc_obj.city_id in cities_map
        else (city_obj.name if city_obj else "Tracked Markets Overview")
    )

    return {
        "available": has_history or len(infra_links) > 0,
        "scope": scope_name,
        "city_availability_status": city_obj.data_availability_status if city_obj else None,
        "has_sufficient_trend_history": has_history,
        "locality_trends": locality_trends,
        "neighbour_divergences": neighbour_divergences[:12],
        "infrastructure_intelligence": infra_links[:12],
        "economic_indicators": economic_indicators,
        "surveillance_counts": {"open": open_cnt, "reviewed": reviewed_cnt},
        "detector_validation": (
            {
                "validation_available": bool(anom_eval),
                "model_name": anom_reg.model_name,
                "version": anom_reg.version,
                "data_origin": anom_reg.training_data_origin,
                "data_drift_psi": anom_eval.data_drift_psi if anom_eval else None,
                "validation_passed": anom_eval.validation_passed if anom_eval else False,
                "evaluated_at": anom_eval.evaluated_at.isoformat() if anom_eval and anom_eval.evaluated_at else None,
                **(anom_eval.metrics_json if anom_eval else {}),
            }
            if anom_reg
            else {"validation_available": False}
        ),
        "non_causation_disclosure": (
            "Co-occurrence near infrastructure corridors, macro indicators, or neighbouring market gaps "
            "does not establish direct causation; supply pipeline, financing conditions, and verified registrations must be assessed independently."
        ),
    }
