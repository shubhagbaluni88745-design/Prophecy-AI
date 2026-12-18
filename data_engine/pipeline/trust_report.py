from datetime import date, datetime, timezone
from typing import Any, Dict, List

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app.db.models import (
    Anomaly,
    City,
    DataQualityResult,
    DataSource,
    EconomicIndicator,
    InfrastructureProject,
    Locality,
    MarketIndex,
    MarketObservation,
    ModelRegistry,
    NewsArticle,
    OfficialDataset,
    Prediction,
    PropertyListing,
    QuarantinedRecord,
    RentalObservation,
    State,
    Transaction,
)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def compute_data_trust_and_provenance_report(db: Session) -> Dict[str, Any]:
    """
    Computes an auditable, non-inflated Data Trust & Provenance report directly
    from live database records. Strictly separates:
      - Source availability (connection_status)
      - Pipeline data quality (validation/completeness/duplicate checks)
      - Verification integrity (verified live feeds vs synthetic_demo baselines)
      - Observation/publication dates vs collection/ingestion timestamps
    """
    now = datetime.now(timezone.utc)
    today = now.date()

    # 1. Record Counts & Verified vs Synthetic Separation
    total_listings = db.query(func.count(PropertyListing.id)).scalar() or 0
    synth_listings = db.query(func.count(PropertyListing.id)).filter(PropertyListing.is_synthetic.is_(True)).scalar() or 0
    dup_listings = db.query(func.count(PropertyListing.id)).filter(PropertyListing.is_duplicate.is_(True)).scalar() or 0
    stale_listings = db.query(func.count(PropertyListing.id)).filter(PropertyListing.is_stale.is_(True)).scalar() or 0

    total_txns = db.query(func.count(Transaction.id)).scalar() or 0
    synth_txns = db.query(func.count(Transaction.id)).filter(Transaction.is_synthetic.is_(True)).scalar() or 0

    total_obs = db.query(func.count(MarketObservation.id)).scalar() or 0
    synth_obs = db.query(func.count(MarketObservation.id)).filter(MarketObservation.is_synthetic.is_(True)).scalar() or 0
    asking_obs = (
        db.query(func.count(MarketObservation.id))
        .filter(MarketObservation.observation_type == "asking_price")
        .scalar()
        or 0
    )
    synth_asking_obs = (
        db.query(func.count(MarketObservation.id))
        .filter(MarketObservation.observation_type == "asking_price", MarketObservation.is_synthetic.is_(True))
        .scalar()
        or 0
    )
    reg_obs = (
        db.query(func.count(MarketObservation.id))
        .filter(MarketObservation.observation_type == "registered_transaction")
        .scalar()
        or 0
    )
    synth_reg_obs = (
        db.query(func.count(MarketObservation.id))
        .filter(MarketObservation.observation_type == "registered_transaction", MarketObservation.is_synthetic.is_(True))
        .scalar()
        or 0
    )

    total_indices = db.query(func.count(MarketIndex.id)).scalar() or 0
    synth_indices = db.query(func.count(MarketIndex.id)).filter(MarketIndex.is_synthetic.is_(True)).scalar() or 0
    total_rentals = db.query(func.count(RentalObservation.id)).scalar() or 0
    synth_rentals = db.query(func.count(RentalObservation.id)).filter(RentalObservation.is_synthetic.is_(True)).scalar() or 0
    latest_rental_period = db.query(func.max(RentalObservation.period_date)).scalar()
    latest_rental_collect = db.query(func.max(RentalObservation.collection_timestamp)).scalar()
    total_cpi = (
        db.query(func.count(EconomicIndicator.id))
        .filter(EconomicIndicator.indicator_code.like("MOSPI_CPI_%"))
        .scalar()
        or 0
    )
    synth_cpi = (
        db.query(func.count(EconomicIndicator.id))
        .filter(EconomicIndicator.indicator_code.like("MOSPI_CPI_%"), EconomicIndicator.is_synthetic.is_(True))
        .scalar()
        or 0
    )
    latest_cpi_period = (
        db.query(func.max(EconomicIndicator.period_date))
        .filter(EconomicIndicator.indicator_code.like("MOSPI_CPI_%"), EconomicIndicator.is_synthetic.is_(False))
        .scalar()
    )
    latest_cpi_collect = (
        db.query(func.max(EconomicIndicator.collection_timestamp))
        .filter(EconomicIndicator.indicator_code.like("MOSPI_CPI_%"), EconomicIndicator.is_synthetic.is_(False))
        .scalar()
    )
    quarantined_table_cnt = db.query(func.count(QuarantinedRecord.id)).scalar() or 0

    val_preds = db.query(func.count(Prediction.id)).filter(Prediction.prediction_type == "valuation").scalar() or 0
    fc_preds = db.query(func.count(Prediction.id)).filter(Prediction.prediction_type == "forecast").scalar() or 0
    total_news = db.query(func.count(NewsArticle.id)).scalar() or 0
    total_infra = db.query(func.count(InfrastructureProject.id)).scalar() or 0

    quarantined_cnt = (
        db.query(func.count(DataQualityResult.id))
        .filter(DataQualityResult.status == "quarantined")
        .scalar()
        or 0
    )
    open_dq_anomalies = (
        db.query(func.count(Anomaly.id))
        .filter(Anomaly.anomaly_category == "data_quality", Anomaly.status == "open")
        .scalar()
        or 0
    )

    # 2. Observation / Event Date vs Ingestion Timestamp Separation
    latest_listing_event = db.query(func.max(PropertyListing.event_timestamp)).scalar()
    latest_listing_collect = db.query(func.max(PropertyListing.collection_timestamp)).scalar()
    latest_txn_date = db.query(func.max(Transaction.registration_date)).scalar()
    latest_txn_collect = db.query(func.max(Transaction.collection_timestamp)).scalar()
    latest_obs_period = db.query(func.max(MarketObservation.period_date)).scalar()
    latest_obs_collect = db.query(func.max(MarketObservation.collection_timestamp)).scalar()
    latest_idx_period = db.query(func.max(MarketIndex.period_date)).scalar()
    latest_idx_collect = db.query(func.max(MarketIndex.collection_timestamp)).scalar()
    latest_news_pub = db.query(func.max(NewsArticle.published_at)).scalar()
    latest_news_collect = db.query(func.max(NewsArticle.retrieved_at)).scalar()

    # 3. Direct Consistency & Completeness Checks on Live Tables
    listings_missing_carpet = (
        db.query(func.count(PropertyListing.id)).filter(PropertyListing.carpet_area_sqft.is_(None)).scalar() or 0
    )
    listings_inconsistent_area = (
        db.query(func.count(PropertyListing.id))
        .filter(
            PropertyListing.carpet_area_sqft.is_not(None),
            PropertyListing.carpet_area_sqft > PropertyListing.built_up_area_sqft * 1.02,
        )
        .scalar()
        or 0
    )
    # Unit-price arithmetic check across validated listings
    listings_for_checks = db.query(
        PropertyListing.asking_price_inr,
        PropertyListing.built_up_area_sqft,
        PropertyListing.price_per_sqft_inr,
    ).all()
    listings_unit_mismatch = 0
    for price, area, ppsf in listings_for_checks:
        if area > 0 and price > 0:
            computed = price / area
            if abs(ppsf - computed) / computed > 0.03:
                listings_unit_mismatch += 1

    obs_inconsistent_quartiles = (
        db.query(func.count(MarketObservation.id))
        .filter(
            (MarketObservation.p25_price_sqft_inr > MarketObservation.median_price_sqft_inr)
            | (MarketObservation.p75_price_sqft_inr < MarketObservation.median_price_sqft_inr)
        )
        .scalar()
        or 0
    )
    obs_missing_yoy = (
        db.query(func.count(MarketObservation.id)).filter(MarketObservation.yoy_change_pct.is_(None)).scalar() or 0
    )
    locs_missing_pin = db.query(func.count(Locality.id)).filter(Locality.pin_code.is_(None)).scalar() or 0

    total_records_checked = max(1, total_listings + total_obs + total_txns)
    inconsistency_total = listings_inconsistent_area + listings_unit_mismatch + obs_inconsistent_quartiles
    defect_total = quarantined_cnt + dup_listings + inconsistency_total

    quality_checks = [
        {
            "check_id": "quarantine_validation_gate",
            "label": "Ingestion Validation & Bounds Gate (price, area, geography)",
            "entity": "PropertyListing / Transaction",
            "violations": quarantined_cnt,
            "total_evaluated": total_listings + total_txns + quarantined_cnt,
            "pass_rate_pct": round(100.0 * (1.0 - quarantined_cnt / max(1, total_listings + total_txns + quarantined_cnt)), 2),
        },
        {
            "check_id": "duplicate_listing_detector",
            "label": "Exact-Hash & Near-Duplicate Listing Suppression",
            "entity": "PropertyListing",
            "violations": dup_listings,
            "total_evaluated": total_listings,
            "pass_rate_pct": round(100.0 * (1.0 - dup_listings / max(1, total_listings)), 2),
        },
        {
            "check_id": "unit_price_and_area_consistency",
            "label": "Carpet <= Built-Up Area & Unit-Price Arithmetic Consistency",
            "entity": "PropertyListing",
            "violations": listings_inconsistent_area + listings_unit_mismatch,
            "total_evaluated": total_listings,
            "pass_rate_pct": round(
                100.0 * (1.0 - (listings_inconsistent_area + listings_unit_mismatch) / max(1, total_listings)), 2
            ),
        },
        {
            "check_id": "observation_quartile_integrity",
            "label": "Monthly Observation Interquartile Ordering (p25 <= median <= p75)",
            "entity": "MarketObservation",
            "violations": obs_inconsistent_quartiles,
            "total_evaluated": total_obs,
            "pass_rate_pct": round(100.0 * (1.0 - obs_inconsistent_quartiles / max(1, total_obs)), 2),
        },
        {
            "check_id": "stale_record_detection",
            "label": "Freshness Threshold Compliance (Listings <= 180d, Obs <= 90d)",
            "entity": "PropertyListing",
            "violations": stale_listings,
            "total_evaluated": total_listings,
            "pass_rate_pct": round(100.0 * (1.0 - stale_listings / max(1, total_listings)), 2),
        },
        {
            "check_id": "missing_optional_attributes",
            "label": "Optional Attribute Completeness (Carpet Area, YoY, PIN Codes)",
            "entity": "Multi-Table",
            "violations": listings_missing_carpet + obs_missing_yoy + locs_missing_pin,
            "total_evaluated": total_listings + total_obs + (db.query(func.count(Locality.id)).scalar() or 0),
            "pass_rate_pct": round(
                100.0
                * (
                    1.0
                    - (listings_missing_carpet + obs_missing_yoy + locs_missing_pin)
                    / max(1, total_listings + total_obs + (db.query(func.count(Locality.id)).scalar() or 0))
                ),
                2,
            ),
        },
    ]

    # 4. City-Wise & Locality-Wise Coverage Breakdown
    states_map = {s.id: s for s in db.query(State).all()}
    cities = db.query(City).order_by(City.is_pilot.desc(), City.data_coverage_score.desc(), City.name.asc()).all()
    localities = db.query(Locality).order_by(Locality.city_id.asc(), Locality.name.asc()).all()

    lst_city_rows = (
        db.query(Locality.city_id, PropertyListing.is_synthetic, func.count(PropertyListing.id))
        .join(PropertyListing, PropertyListing.locality_id == Locality.id)
        .filter(PropertyListing.is_duplicate.is_(False))
        .group_by(Locality.city_id, PropertyListing.is_synthetic)
        .all()
    )
    city_lst_counts: Dict[int, Dict[str, int]] = {}
    for cid, is_s, cnt in lst_city_rows:
        d = city_lst_counts.setdefault(cid, {"verified": 0, "synthetic": 0})
        d["synthetic" if is_s else "verified"] += int(cnt)

    txn_city_counts = dict(
        db.query(Locality.city_id, func.count(Transaction.id))
        .join(Transaction, Transaction.locality_id == Locality.id)
        .group_by(Locality.city_id)
        .all()
    )

    obs_city_stats = (
        db.query(
            MarketObservation.city_id,
            MarketObservation.observation_type,
            func.count(func.distinct(MarketObservation.period_date)),
            func.max(MarketObservation.period_date),
            func.max(MarketObservation.collection_timestamp),
        )
        .group_by(MarketObservation.city_id, MarketObservation.observation_type)
        .all()
    )
    city_obs_info: Dict[int, Dict[str, Any]] = {}
    for cid, otype, m_cnt, max_p, max_c in obs_city_stats:
        entry = city_obs_info.setdefault(cid, {"asking_months": 0, "registered_months": 0, "latest_period": None, "latest_collected": None})
        if otype == "asking_price":
            entry["asking_months"] = int(m_cnt)
        else:
            entry["registered_months"] = int(m_cnt)
        if max_p and (entry["latest_period"] is None or max_p > entry["latest_period"]):
            entry["latest_period"] = max_p
        if max_c and (entry["latest_collected"] is None or max_c > entry["latest_collected"]):
            entry["latest_collected"] = max_c

    loc_count_by_city = {}
    for l in localities:
        loc_count_by_city[l.city_id] = loc_count_by_city.get(l.city_id, 0) + 1

    city_coverage: List[Dict[str, Any]] = []
    cities_with_series = 0
    fresh_cities = 0
    stale_cities = 0
    for c in cities:
        st = states_map.get(c.state_id)
        l_stats = city_lst_counts.get(c.id, {"verified": 0, "synthetic": 0})
        obs_i = city_obs_info.get(c.id, {"asking_months": 0, "registered_months": 0, "latest_period": None, "latest_collected": None})
        tx_cnt = int(txn_city_counts.get(c.id, 0))
        ask_m = obs_i["asking_months"]
        reg_m = obs_i["registered_months"]
        latest_p: date | None = obs_i["latest_period"]
        days_since_obs = (today - latest_p).days if latest_p else None
        is_stale_city = bool(days_since_obs is not None and days_since_obs > 90)
        if ask_m > 0 or reg_m > 0:
            cities_with_series += 1
            if is_stale_city:
                stale_cities += 1
            else:
                fresh_cities += 1

        missing_dims: List[str] = []
        if l_stats["verified"] == 0:
            missing_dims.append("verified_live_listings")
        if ask_m == 0:
            missing_dims.append("asking_price_history")
        if reg_m == 0 and tx_cnt == 0:
            missing_dims.append("registered_transactions")
        if c.boundary_geojson is None:
            missing_dims.append("geojson_boundaries")
        missing_dims.append("verified_rental_yield")

        freshness_label = (
            "no_observations" if latest_p is None else ("stale" if is_stale_city else "fresh")
        )
        city_coverage.append(
            {
                "city_id": c.id,
                "city_name": c.name,
                "state_name": st.name if st else "",
                "district_name": c.district_name,
                "metropolitan_region": c.metropolitan_region,
                "region": c.region,
                "nhb_residex_covered": bool(c.nhb_residex_covered),
                "rbi_hpi_covered": bool(c.rbi_hpi_covered),
                "data_availability_status": c.data_availability_status,
                "data_coverage_score": c.data_coverage_score,
                "real_data_coverage_score": float(c.real_data_coverage_score or 0.0),
                "localities_count": loc_count_by_city.get(c.id, 0),
                "verified_listings_count": l_stats["verified"],
                "synthetic_listings_count": l_stats["synthetic"],
                "transactions_count": tx_cnt,
                "asking_months": ask_m,
                "registered_months": reg_m,
                "latest_observation_period": latest_p.isoformat() if latest_p else None,
                "latest_collection_timestamp": obs_i["latest_collected"].isoformat() if obs_i["latest_collected"] else None,
                "days_since_observation": days_since_obs,
                "freshness_status": freshness_label,
                "missing_dimensions": missing_dims,
            }
        )

    # Locality-level coverage breakdown
    loc_obs_rows = (
        db.query(
            MarketObservation.locality_id,
            MarketObservation.observation_type,
            func.count(func.distinct(MarketObservation.period_date)),
            func.max(MarketObservation.period_date),
        )
        .group_by(MarketObservation.locality_id, MarketObservation.observation_type)
        .all()
    )
    loc_obs_map: Dict[int, Dict[str, Any]] = {}
    for lid, otype, m_cnt, max_p in loc_obs_rows:
        d = loc_obs_map.setdefault(lid, {"asking_months": 0, "registered_months": 0, "latest_period": None})
        if otype == "asking_price":
            d["asking_months"] = int(m_cnt)
        else:
            d["registered_months"] = int(m_cnt)
        if max_p and (d["latest_period"] is None or max_p > d["latest_period"]):
            d["latest_period"] = max_p

    loc_lst_counts = dict(
        db.query(PropertyListing.locality_id, func.count(PropertyListing.id))
        .filter(PropertyListing.is_duplicate.is_(False))
        .group_by(PropertyListing.locality_id)
        .all()
    )
    loc_txn_counts = dict(
        db.query(Transaction.locality_id, func.count(Transaction.id)).group_by(Transaction.locality_id).all()
    )
    cities_by_id = {c.id: c for c in cities}
    locality_coverage: List[Dict[str, Any]] = []
    for l in localities:
        c_obj = cities_by_id.get(l.city_id)
        lo = loc_obs_map.get(l.id, {"asking_months": 0, "registered_months": 0, "latest_period": None})
        latest_lp: date | None = lo["latest_period"]
        days_l = (today - latest_lp).days if latest_lp else None
        l_missing = []
        if l.data_availability_status == "demonstration_data_only" or l.data_availability_status == "partial_data_available":
            l_missing.append("verified_live_feed")
        if lo["registered_months"] == 0 and loc_txn_counts.get(l.id, 0) == 0:
            l_missing.append("registered_transactions")
        if l.boundary_geojson is None:
            l_missing.append("geojson_polygon")
        locality_coverage.append(
            {
                "locality_id": l.id,
                "locality_name": l.name,
                "city_id": l.city_id,
                "city_name": c_obj.name if c_obj else "",
                "pin_code": l.pin_code,
                "data_availability_status": l.data_availability_status,
                "data_coverage_score": l.data_coverage_score,
                "listings_count": int(loc_lst_counts.get(l.id, 0)),
                "transactions_count": int(loc_txn_counts.get(l.id, 0)),
                "asking_months": lo["asking_months"],
                "registered_months": lo["registered_months"],
                "latest_observation_period": latest_lp.isoformat() if latest_lp else None,
                "freshness_status": "no_observations" if latest_lp is None else ("stale" if (days_l or 0) > 90 else "fresh"),
                "missing_dimensions": l_missing,
            }
        )

    # 5. Central Data Source Registry Freshness
    sources = db.query(DataSource).order_by(DataSource.id.asc()).all()
    source_rows: List[Dict[str, Any]] = []
    verified_source_count = 0
    for s in sources:
        if s.verification_status == "verified_official":
            verified_source_count += 1
        ls_utc = _ensure_utc(s.last_success_at)
        cadence_h = s.expected_cadence_hours or 24
        if ls_utc is None:
            src_freshness = "never_ingested"
        elif (now - ls_utc).total_seconds() > cadence_h * 3600:
            src_freshness = "stale"
        else:
            src_freshness = "fresh"

        source_rows.append(
            {
                "id": s.id,
                "name": s.name,
                "slug": s.slug,
                "category": s.category,
                "base_url": s.base_url,
                "connection_status": s.connection_status,
                "verification_status": s.verification_status,
                "expected_cadence_hours": cadence_h,
                "freshness_status": src_freshness,
                "source_attribution": s.source_attribution or s.name,
                "publisher_organization": getattr(s, "publisher_organization", "") or s.name,
                "source_classification": getattr(s, "source_classification", "unknown"),
                "license_status": getattr(s, "license_status", "unverified"),
                "permitted_use_notes": getattr(s, "permitted_use_notes", "") or "",
                "auth_required": s.auth_required,
                "is_configured": s.is_configured,
                "robots_respected": s.robots_respected,
                "license_notes": s.license_notes,
                "last_checked_at": s.last_checked_at.isoformat() if s.last_checked_at else None,
                "last_success_at": s.last_success_at.isoformat() if s.last_success_at else None,
                "last_error": s.last_error,
            }
        )

    # 6. Transparent Data-Quality Scoring Methodology (no score inflation)
    verified_total = (total_listings - synth_listings) + (total_txns - synth_txns) + (total_obs - synth_obs)
    all_market_total = total_listings + total_txns + total_obs
    verified_share = verified_total / max(1, all_market_total)
    dim_verification = round(30.0 * verified_share, 2)

    pass_rate = max(0.0, 1.0 - (defect_total / max(1, total_records_checked + quarantined_cnt)))
    dim_validation = round(25.0 * pass_rate, 2)

    completeness_ratios = [
        1.0 - (listings_missing_carpet / max(1, total_listings)),
        1.0 - (obs_missing_yoy / max(1, total_obs)),
        1.0 - (locs_missing_pin / max(1, len(localities))),
    ]
    dim_completeness = round(20.0 * (sum(completeness_ratios) / len(completeness_ratios)), 2)

    geo_ratio = cities_with_series / max(1, len(cities))
    dim_geo_coverage = round(15.0 * geo_ratio, 2)

    fresh_ratio = fresh_cities / max(1, cities_with_series)
    dim_freshness = round(10.0 * fresh_ratio, 2)

    pipeline_hygiene_score = round((dim_validation + dim_completeness + dim_freshness) / 55.0 * 100.0, 1)
    overall_trust_score = round(dim_verification + dim_validation + dim_completeness + dim_geo_coverage + dim_freshness, 1)

    # 7. Measurement-Type Provenance Matrix
    val_models = db.query(func.count(ModelRegistry.id)).filter(ModelRegistry.engine_type == "valuation").scalar() or 0
    fc_models = db.query(func.count(ModelRegistry.id)).filter(ModelRegistry.engine_type == "forecasting").scalar() or 0

    indicator_attribution = [
        {
            "measurement_type": "Asking Listing Prices",
            "category": "asking_prices",
            "record_count": total_listings + asking_obs,
            "verified_count": (total_listings - synth_listings) + (asking_obs - synth_asking_obs),
            "synthetic_count": synth_listings + synth_asking_obs,
            "latest_observation_date": latest_obs_period.isoformat() if latest_obs_period else (
                latest_listing_event.date().isoformat() if latest_listing_event else None
            ),
            "latest_collection_timestamp": latest_obs_collect.isoformat() if latest_obs_collect else (
                latest_listing_collect.isoformat() if latest_listing_collect else None
            ),
            "source_attribution": "PROPHECY Synthetic Demonstration Generator (Licensed Listings API adapter unconfigured)" if (total_listings - synth_listings) + (asking_obs - synth_asking_obs) == 0 else "Verified Partner / Authorized Listing & Observation Feeds + Synthetic Baseline",
            "usage_boundary": "Reflects seller asking levels; never conflated with registered deed prices.",
        },
        {
            "measurement_type": "Registered Transaction Prices",
            "category": "registered_transactions",
            "record_count": total_txns + reg_obs,
            "verified_count": (total_txns - synth_txns) + (reg_obs - synth_reg_obs),
            "synthetic_count": synth_txns + synth_reg_obs,
            "latest_observation_date": latest_txn_date.isoformat() if latest_txn_date else None,
            "latest_collection_timestamp": latest_txn_collect.isoformat() if latest_txn_collect else None,
            "source_attribution": "PROPHECY Synthetic Demonstration Generator (State registration feeds pending)" if (total_txns - synth_txns) + (reg_obs - synth_reg_obs) == 0 else "Verified Registered Deed & Locality Observation Extracts + Synthetic Baseline",
            "usage_boundary": "Stored separately in transactions & registered_transaction series.",
        },
        {
            "measurement_type": "Official Housing & Macro Indices",
            "category": "official_indices",
            "record_count": total_indices,
            "verified_count": total_indices - synth_indices,
            "synthetic_count": synth_indices,
            "latest_observation_date": latest_idx_period.isoformat() if latest_idx_period else None,
            "latest_collection_timestamp": latest_idx_collect.isoformat() if latest_idx_collect else None,
            "source_attribution": "RBI DBIE / NHB RESIDEX (Aggregate city/national index points; separate from unit prices)",
            "usage_boundary": "Aggregate HPI series must never be treated as locality-level unit INR/sqft training rows.",
        },
        {
            "measurement_type": "Rental Asking & Registered Leases",
            "category": "rental_observations",
            "record_count": total_rentals,
            "verified_count": total_rentals - synth_rentals,
            "synthetic_count": synth_rentals,
            "latest_observation_date": latest_rental_period.isoformat() if latest_rental_period else None,
            "latest_collection_timestamp": latest_rental_collect.isoformat() if latest_rental_collect else None,
            "source_attribution": "Commercial / Licensed Rental Feeds (rental_observations table)",
            "usage_boundary": "Strictly isolated from capital sale prices and MoSPI CPI Housing indices.",
        },
        {
            "measurement_type": "MoSPI CPI Housing Economic Indicators",
            "category": "cpi_housing_indicators",
            "record_count": total_cpi,
            "verified_count": total_cpi - synth_cpi,
            "synthetic_count": synth_cpi,
            "latest_observation_date": latest_cpi_period.isoformat() if latest_cpi_period else None,
            "latest_collection_timestamp": latest_cpi_collect.isoformat() if latest_cpi_collect else None,
            "source_attribution": "Ministry of Statistics & Programme Implementation (MOSPI CPI Housing)",
            "usage_boundary": "Macro dwelling inflation index; never used as property valuation or rental yield targets.",
        },
        {
            "measurement_type": "Property Valuation Estimates",
            "category": "valuation_estimates",
            "record_count": val_preds,
            "verified_count": 0,
            "synthetic_count": val_preds,
            "latest_observation_date": latest_listing_event.date().isoformat() if latest_listing_event else None,
            "latest_collection_timestamp": None,
            "source_attribution": f"Engine A ML Registry ({val_models} models trained on synthetic_demo NCR cohort)",
            "usage_boundary": "Statistical model estimate with 80% conformal interval; NOT a certified bank appraisal.",
        },
        {
            "measurement_type": "Market Trend Forecasts",
            "category": "market_forecasts",
            "record_count": fc_preds,
            "verified_count": 0,
            "synthetic_count": fc_preds,
            "latest_observation_date": latest_obs_period.isoformat() if latest_obs_period else None,
            "latest_collection_timestamp": None,
            "source_attribution": f"Engine B Time-Series Backtester ({fc_models} registered model artifacts)",
            "usage_boundary": "Rolling-origin out-of-sample projection for 5 NCR pilot cities; strictly gated elsewhere.",
        },
        {
            "measurement_type": "News & Infrastructure References",
            "category": "news_and_infra",
            "record_count": total_news + total_infra,
            "verified_count": total_infra,
            "synthetic_count": 0,
            "latest_observation_date": latest_news_pub.date().isoformat() if latest_news_pub else None,
            "latest_collection_timestamp": latest_news_collect.isoformat() if latest_news_collect else None,
            "source_attribution": "Curated public project references + syndicated RSS feeds",
            "usage_boundary": "RSS items carry rss_syndicated / unverified status unless verified against official bulletins.",
        },
    ]

    ds_rows = db.query(OfficialDataset).all()
    by_acq: Dict[str, int] = {}
    by_lic: Dict[str, int] = {}
    for d in ds_rows:
        by_acq[d.acquisition_status] = by_acq.get(d.acquisition_status, 0) + 1
        by_lic[d.license_status] = by_lic.get(d.license_status, 0) + 1

    return {
        "evaluated_at": now.isoformat(),
        "official_datasets_summary": {
            "total_datasets": len(ds_rows),
            "approved_for_ingestion": sum(1 for d in ds_rows if d.approved_for_ingestion),
            "by_acquisition_status": by_acq,
            "by_license_status": by_lic,
        },
        "inventory": {
            "total_listings": total_listings,
            "synthetic_listings": synth_listings,
            "real_listings": total_listings - synth_listings,
            "duplicate_listings_flagged": dup_listings,
            "stale_listings_flagged": stale_listings,
            "total_transactions": total_txns,
            "synthetic_transactions": synth_txns,
            "real_transactions": total_txns - synth_txns,
            "verified_transactions": total_txns - synth_txns,
            "total_market_observations": total_obs,
            "verified_market_observations": total_obs - synth_obs,
            "synthetic_market_observations": synth_obs,
            "asking_observations": asking_obs,
            "registered_observations": reg_obs,
            "quarantined_records_logged": max(quarantined_cnt, quarantined_table_cnt),
            "quarantined_table_records": quarantined_table_cnt,
            "verified_official_indices": total_indices - synth_indices,
            "rental_observations_count": total_rentals,
            "verified_rental_observations": total_rentals - synth_rentals,
            "synthetic_rental_observations": synth_rentals,
            "cpi_housing_indicators_count": total_cpi,
            "inconsistent_records_detected": inconsistency_total,
            "open_data_quality_anomalies": open_dq_anomalies,
            "verified_official_sources": verified_source_count,
            "total_registered_sources": len(source_rows),
        },
        "freshness_summary": {
            "latest_listing_event_at": latest_listing_event.isoformat() if latest_listing_event else None,
            "latest_listing_collected_at": latest_listing_collect.isoformat() if latest_listing_collect else None,
            "latest_transaction_date": latest_txn_date.isoformat() if latest_txn_date else None,
            "latest_transaction_collected_at": latest_txn_collect.isoformat() if latest_txn_collect else None,
            "latest_observation_period": latest_obs_period.isoformat() if latest_obs_period else None,
            "latest_observation_collected_at": latest_obs_collect.isoformat() if latest_obs_collect else None,
            "latest_index_period": latest_idx_period.isoformat() if latest_idx_period else None,
            "cities_with_series": cities_with_series,
            "total_cities": len(cities),
            "fresh_series_cities": fresh_cities,
            "stale_series_cities": stale_cities,
        },
        "quality_scorecard": {
            "overall_data_trust_score": overall_trust_score,
            "pipeline_hygiene_score": pipeline_hygiene_score,
            "trust_tier": (
                "verified_production"
                if overall_trust_score >= 80
                else ("demonstration_and_partial" if overall_trust_score >= 30 else "limited")
            ),
            "dimensions": [
                {
                    "name": "Verification Integrity (Non-Synthetic Share)",
                    "score": dim_verification,
                    "max_score": 30.0,
                    "formula": "30 * (verified_live_records / all_market_records)",
                    "detail": f"{verified_total} verified live vs {all_market_total} total market records.",
                },
                {
                    "name": "Pipeline Validation & Consistency Pass Rate",
                    "score": dim_validation,
                    "max_score": 25.0,
                    "formula": "25 * (1 - (quarantined + duplicates + inconsistencies) / evaluated_records)",
                    "detail": f"{defect_total} flagged defects across {total_records_checked + quarantined_cnt} evaluated rows.",
                },
                {
                    "name": "Attribute & Identifier Completeness",
                    "score": dim_completeness,
                    "max_score": 20.0,
                    "formula": "20 * avg(non_null_carpet_ratio, non_null_yoy_ratio, locality_pincode_ratio)",
                    "detail": f"Missing carpet={listings_missing_carpet}, YoY={obs_missing_yoy}, PIN={locs_missing_pin}.",
                },
                {
                    "name": "All-India City Coverage Breadth",
                    "score": dim_geo_coverage,
                    "max_score": 15.0,
                    "formula": f"15 * (cities_with_validated_series / {len(cities)} tracked cities)",
                    "detail": f"{cities_with_series} of {len(cities)} tracked cities currently have monthly series.",
                },
                {
                    "name": "Observation Freshness Compliance",
                    "score": dim_freshness,
                    "max_score": 10.0,
                    "formula": "10 * (fresh_cities_within_90d / cities_with_series)",
                    "detail": f"{fresh_cities} fresh / {stale_cities} stale among active series cities.",
                },
            ],
            "methodology_disclosure": (
                "Distinguishes connector availability from data validation quality and source verification. "
                "Synthetic demonstration baselines receive 0/30 on Verification Integrity by policy so UI metrics never overstate trustworthiness."
            ),
        },
        "quality_checks": quality_checks,
        "indicator_attribution": indicator_attribution,
        "city_coverage": city_coverage,
        "locality_coverage": locality_coverage,
        "sources": source_rows,
    }
