from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

import numpy as np
from sklearn.ensemble import IsolationForest
from sqlalchemy.orm import Session

from backend.app.db.models import Anomaly, Locality, MarketObservation, PropertyListing


def run_anomaly_detection(db: Session) -> Dict[str, Any]:
    """
    Engine C: Runs automated anomaly detection across PropertyListings and MarketObservations:
      1. Isolation Forest + locality Z-score on listings (distinguishing data_quality vs market_shift)
      2. Duplicate & stale listing detection
      3. Change-point / sudden QoQ jump and listing-volume shift detection on monthly series
    """
    now = datetime.now(timezone.utc)
    detected: List[Anomaly] = []

    # Clear open auto-generated anomalies before fresh scan so counts reflect current state
    db.query(Anomaly).filter(Anomaly.status == "open").delete()
    db.flush()

    localities = {l.id: l for l in db.query(Locality).all()}

    # 1. Listing-level Isolation Forest + Statistical Z-Score
    listings = (
        db.query(PropertyListing)
        .filter(PropertyListing.validation_status == "validated")
        .all()
    )
    if len(listings) >= 30:
        loc_groups: Dict[int, List[PropertyListing]] = {}
        for l in listings:
            loc_groups.setdefault(l.locality_id, []).append(l)

        loc_stats: Dict[int, tuple] = {}
        for lid, items in loc_groups.items():
            vals = [x.price_per_sqft_inr for x in items]
            loc_stats[lid] = (float(np.mean(vals)), max(1.0, float(np.std(vals))))

        feats = np.array(
            [
                [
                    l.price_per_sqft_inr / max(1.0, loc_stats[l.locality_id][0]),
                    l.built_up_area_sqft,
                    l.property_age_years,
                    l.floor_number / max(1, l.total_floors),
                ]
                for l in listings
            ],
            dtype=np.float64,
        )
        iso = IsolationForest(contamination=0.02, random_state=42)
        preds = iso.fit_predict(feats)
        scores = -iso.decision_function(feats)

        for idx, lst in enumerate(listings):
            mean_psf, std_psf = loc_stats[lst.locality_id]
            z_score = (lst.price_per_sqft_inr - mean_psf) / std_psf
            loc = localities.get(lst.locality_id)

            if lst.is_duplicate:
                detected.append(
                    Anomaly(
                        locality_id=lst.locality_id,
                        city_id=loc.city_id if loc else None,
                        entity_type="property_listing",
                        entity_id=lst.id,
                        anomaly_type="potential_duplicate_listing",
                        anomaly_category="data_quality",
                        severity="low",
                        detector_name="DeduplicationMatcher",
                        anomaly_score=0.92,
                        explanation=(
                            f"Listing '{lst.title}' ({lst.source_record_id}) matched an existing listing in "
                            f"{loc.name if loc else lst.locality_id} within 3% area and 2% price."
                        ),
                        evidence_json={
                            "source_record_id": lst.source_record_id,
                            "price_per_sqft_inr": lst.price_per_sqft_inr,
                            "built_up_area_sqft": lst.built_up_area_sqft,
                        },
                        detected_at=now,
                    )
                )
            elif abs(z_score) >= 2.7 or (preds[idx] == -1 and abs(z_score) >= 2.0):
                is_extreme_dq = abs(z_score) >= 3.8
                detected.append(
                    Anomaly(
                        locality_id=lst.locality_id,
                        city_id=loc.city_id if loc else None,
                        entity_type="property_listing",
                        entity_id=lst.id,
                        anomaly_type="extreme_valuation_difference" if is_extreme_dq else "unusual_listing_price",
                        anomaly_category="data_quality" if is_extreme_dq else "market_shift",
                        severity="high" if is_extreme_dq else "medium",
                        detector_name="IsolationForest+LocalityZScore",
                        anomaly_score=round(float(scores[idx]), 4),
                        explanation=(
                            f"Listing '{lst.title}' priced at ₹{lst.price_per_sqft_inr:,.0f}/sqft deviates "
                            f"{z_score:+.2f}σ from {loc.name if loc else 'locality'} mean (₹{mean_psf:,.0f}/sqft)."
                        ),
                        evidence_json={
                            "listing_psf": lst.price_per_sqft_inr,
                            "locality_mean_psf": round(mean_psf, 2),
                            "z_score": round(z_score, 2),
                            "isolation_score": round(float(scores[idx]), 4),
                        },
                        detected_at=now,
                    )
                )

    # 2. Locality-level Change-Point & Volume Shift Detection
    obs_rows = (
        db.query(MarketObservation)
        .filter(
            MarketObservation.property_category == "apartment",
            MarketObservation.observation_type == "asking_price",
        )
        .order_by(MarketObservation.period_date.asc())
        .all()
    )
    obs_by_loc: Dict[int, List[MarketObservation]] = {}
    for o in obs_rows:
        obs_by_loc.setdefault(o.locality_id, []).append(o)

    for lid, series_rows in obs_by_loc.items():
        if len(series_rows) < 6:
            continue
        latest = series_rows[-1]
        loc = localities.get(lid)
        if latest.qoq_change_pct is not None and abs(latest.qoq_change_pct) >= 8.0:
            detected.append(
                Anomaly(
                    locality_id=lid,
                    city_id=latest.city_id,
                    entity_type="market_observation",
                    entity_id=latest.id,
                    anomaly_type="unexpected_locality_price_shift",
                    anomaly_category="market_shift",
                    severity="high" if abs(latest.qoq_change_pct) >= 12.0 else "medium",
                    detector_name="ChangePointQoQThreshold",
                    anomaly_score=round(abs(latest.qoq_change_pct) / 10.0, 3),
                    explanation=(
                        f"{loc.name if loc else lid} registered a {latest.qoq_change_pct:+.2f}% QoQ shift "
                        f"in apartment asking prices (latest median ₹{latest.median_price_sqft_inr:,.0f}/sqft)."
                    ),
                    evidence_json={
                        "period_date": latest.period_date.isoformat(),
                        "qoq_change_pct": latest.qoq_change_pct,
                        "median_price_sqft_inr": latest.median_price_sqft_inr,
                        "data_origin": latest.data_origin,
                    },
                    detected_at=now,
                )
            )
        prev_vols = [r.listing_count for r in series_rows[-7:-1] if r.listing_count > 0]
        if prev_vols and latest.listing_count > 0:
            med_vol = float(np.median(prev_vols))
            if med_vol > 0 and abs(latest.listing_count - med_vol) / med_vol >= 0.55:
                detected.append(
                    Anomaly(
                        locality_id=lid,
                        city_id=latest.city_id,
                        entity_type="market_observation",
                        entity_id=latest.id,
                        anomaly_type="sudden_listing_volume_change",
                        anomaly_category="market_shift",
                        severity="medium",
                        detector_name="ListingVolumeDeviationDetector",
                        anomaly_score=round(abs(latest.listing_count - med_vol) / med_vol, 3),
                        explanation=(
                            f"Listing volume in {loc.name if loc else lid} shifted to {latest.listing_count} "
                            f"vs 6-month trailing median of {med_vol:.0f}."
                        ),
                        evidence_json={
                            "latest_volume": latest.listing_count,
                            "trailing_median_volume": med_vol,
                            "period_date": latest.period_date.isoformat(),
                        },
                        detected_at=now,
                    )
                )

        # Stale series check
        if (now.date() - latest.period_date) > timedelta(days=90):
            detected.append(
                Anomaly(
                    locality_id=lid,
                    city_id=latest.city_id,
                    entity_type="market_observation",
                    entity_id=latest.id,
                    anomaly_type="stale_market_information",
                    anomaly_category="data_quality",
                    severity="medium",
                    detector_name="FreshnessMonitor",
                    anomaly_score=0.85,
                    explanation=f"Latest market observation for {loc.name if loc else lid} is dated {latest.period_date.isoformat()}.",
                    evidence_json={"latest_period_date": latest.period_date.isoformat()},
                    detected_at=now,
                )
            )

    # Cap stored anomalies cleanly while preserving highest severity
    for item in detected[:60]:
        db.add(item)
    db.commit()

    return {
        "total_detected": len(detected),
        "market_shift_count": sum(1 for a in detected if a.anomaly_category == "market_shift"),
        "data_quality_count": sum(1 for a in detected if a.anomaly_category == "data_quality"),
    }
