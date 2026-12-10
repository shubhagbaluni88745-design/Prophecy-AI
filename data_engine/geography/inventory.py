"""
Part 1 — Complete Location Inventory & Missing-Data Gap Classification Engine.
Audits States/UTs, Districts, Cities/Urban Centres, Metropolitan Regions, and Localities
across SQLite/PostgreSQL without fabricating coverage or treating synthetic rows as verified.
"""

import csv
import io
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app.db.models import (
    City,
    DataSource,
    InfrastructureProject,
    IngestionRun,
    Locality,
    MarketIndex,
    MarketObservation,
    ModelEvaluation,
    ModelRegistry,
    PropertyListing,
    State,
    Transaction,
)

# Canonical India-wide missing-data taxonomy (Part 1)
CLASSIFICATION_COMPLETE = "COMPLETE"
CLASSIFICATION_PARTIAL = "PARTIAL"
CLASSIFICATION_STALE = "STALE"
CLASSIFICATION_SYNTHETIC_ONLY = "SYNTHETIC ONLY"
CLASSIFICATION_GEOGRAPHIC_ONLY = "GEOGRAPHIC ONLY"
CLASSIFICATION_NO_DATA = "NO DATA"
CLASSIFICATION_FORECAST_UNAVAILABLE = "FORECAST UNAVAILABLE"


def _iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def _days_old(dt: Optional[datetime], now: datetime) -> Optional[int]:
    if dt is None:
        return None
    ref = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return max(0, (now - ref).days)


def build_location_inventory(db: Session, stale_days_threshold: int = 90) -> Dict[str, Any]:
    """
    Audits every State/UT, District, City/Urban Centre, and Locality in the database.
    Returns structured inventory, missing-data classifications, duplicate/orphan checks,
    and prioritized collection recommendations.
    """
    now = datetime.now(timezone.utc)
    states = db.query(State).order_by(State.id.asc()).all()
    state_by_id = {s.id: s for s in states}
    cities = db.query(City).order_by(City.id.asc()).all()
    city_by_id = {c.id: c for c in cities}
    localities = db.query(Locality).order_by(Locality.id.asc()).all()

    # Check source freshness & ingestion success timestamps
    last_ingestion_at = db.query(func.max(IngestionRun.completed_at)).filter(IngestionRun.status == "success").scalar()
    if not last_ingestion_at:
        last_ingestion_at = db.query(func.max(DataSource.last_success_at)).scalar()

    # Pre-aggregate MarketObservation stats per city and per locality
    city_obs_stats: Dict[int, Dict[str, Any]] = {}
    for cid, is_syn, cnt, min_p, max_p, max_col in (
        db.query(
            MarketObservation.city_id,
            MarketObservation.is_synthetic,
            func.count(MarketObservation.id),
            func.min(MarketObservation.period_date),
            func.max(MarketObservation.period_date),
            func.max(MarketObservation.collection_timestamp),
        )
        .filter(MarketObservation.validation_status == "validated")
        .group_by(MarketObservation.city_id, MarketObservation.is_synthetic)
        .all()
    ):
        d = city_obs_stats.setdefault(cid, {"verified_cnt": 0, "synthetic_cnt": 0, "min_p": None, "max_p": None, "max_col": None})
        if is_syn:
            d["synthetic_cnt"] += int(cnt)
        else:
            d["verified_cnt"] += int(cnt)
        if min_p and (d["min_p"] is None or min_p < d["min_p"]):
            d["min_p"] = min_p
        if max_p and (d["max_p"] is None or max_p > d["max_p"]):
            d["max_p"] = max_p
        if max_col and (d["max_col"] is None or max_col > d["max_col"]):
            d["max_col"] = max_col

    loc_obs_stats: Dict[int, Dict[str, Any]] = {}
    for lid, is_syn, cnt, max_p, max_col in (
        db.query(
            MarketObservation.locality_id,
            MarketObservation.is_synthetic,
            func.count(MarketObservation.id),
            func.max(MarketObservation.period_date),
            func.max(MarketObservation.collection_timestamp),
        )
        .filter(MarketObservation.validation_status == "validated")
        .group_by(MarketObservation.locality_id, MarketObservation.is_synthetic)
        .all()
    ):
        d = loc_obs_stats.setdefault(lid, {"verified_cnt": 0, "synthetic_cnt": 0, "max_p": None, "max_col": None})
        if is_syn:
            d["synthetic_cnt"] += int(cnt)
        else:
            d["verified_cnt"] += int(cnt)
        if max_p and (d["max_p"] is None or max_p > d["max_p"]):
            d["max_p"] = max_p
        if max_col and (d["max_col"] is None or max_col > d["max_col"]):
            d["max_col"] = max_col

    # Property Listings & Transactions per locality
    loc_lst_counts = dict(
        db.query(PropertyListing.locality_id, func.count(PropertyListing.id))
        .filter(PropertyListing.is_duplicate.is_(False))
        .group_by(PropertyListing.locality_id)
        .all()
    )
    loc_txn_counts = dict(db.query(Transaction.locality_id, func.count(Transaction.id)).group_by(Transaction.locality_id).all())
    city_infra_counts = dict(
        db.query(InfrastructureProject.city_id, func.count(InfrastructureProject.id))
        .group_by(InfrastructureProject.city_id)
        .all()
    )
    loc_infra_counts = dict(
        db.query(InfrastructureProject.locality_id, func.count(InfrastructureProject.id))
        .filter(InfrastructureProject.locality_id.isnot(None))
        .group_by(InfrastructureProject.locality_id)
        .all()
    )

    # Check modeled cities for Engine A (Valuation)
    val_model = (
        db.query(ModelRegistry)
        .filter(ModelRegistry.engine_type == "valuation", ModelRegistry.status == "production")
        .first()
    )
    modeled_city_ids: set[int] = set()
    if val_model and isinstance(val_model.feature_schema_json, dict):
        modeled_city_ids = set(int(x) for x in val_model.feature_schema_json.get("trained_city_ids", []))

    # Orphan & Duplicate Audit
    orphaned_cities = [c.name for c in cities if c.state_id not in state_by_id]
    orphaned_localities = [l.name for l in localities if l.city_id not in city_by_id]
    city_name_counts: Dict[tuple[int, str], int] = {}
    for c in cities:
        k = (c.state_id, c.name.strip().lower())
        city_name_counts[k] = city_name_counts.get(k, 0) + 1
    duplicate_cities = [f"state={k[0]} name={k[1]}" for k, cnt in city_name_counts.items() if cnt > 1]

    loc_name_counts: Dict[tuple[int, str], int] = {}
    for l in localities:
        k = (l.city_id, l.name.strip().lower())
        loc_name_counts[k] = loc_name_counts.get(k, 0) + 1
    duplicate_localities = [f"city={k[0]} name={k[1]}" for k, cnt in loc_name_counts.items() if cnt > 1]

    inventory_rows: List[Dict[str, Any]] = []
    class_counts: Dict[str, int] = {}

    for c in cities:
        st = state_by_id.get(c.state_id)
        c_locs = [l for l in localities if l.city_id == c.id]
        obs_info = city_obs_stats.get(c.id, {"verified_cnt": 0, "synthetic_cnt": 0, "min_p": None, "max_p": None, "max_col": None})
        verified_cnt = obs_info["verified_cnt"]
        synthetic_cnt = obs_info["synthetic_cnt"]
        infra_cnt = int(city_infra_counts.get(c.id, 0))
        lst_cnt = sum(int(loc_lst_counts.get(l.id, 0)) for l in c_locs)
        txn_cnt = sum(int(loc_txn_counts.get(l.id, 0)) for l in c_locs)
        has_coords = (c.latitude is not None and c.longitude is not None and 6.0 <= c.latitude <= 37.5 and 68.0 <= c.longitude <= 98.0)

        max_obs_date = obs_info["max_p"]
        days_since_obs = (now.date() - max_obs_date).days if max_obs_date else None
        is_stale = bool(days_since_obs is not None and days_since_obs > stale_days_threshold)

        # Determine Data Origin honestly
        if verified_cnt > 0 and synthetic_cnt == 0:
            origin = "verified"
        elif verified_cnt > 0 and synthetic_cnt > 0:
            origin = "partial"
        elif synthetic_cnt > 0:
            origin = "synthetic_demonstration"
        elif c.data_availability_status == "partial_data_available":
            origin = "partial"
        else:
            origin = "pending"

        # Classification Rules (Strict — never mark COMPLETE just because rows exist)
        classifications: List[str] = []
        if verified_cnt == 0 and synthetic_cnt == 0:
            primary_class = CLASSIFICATION_GEOGRAPHIC_ONLY if has_coords else CLASSIFICATION_NO_DATA
        elif synthetic_cnt > 0 and verified_cnt == 0:
            primary_class = CLASSIFICATION_SYNTHETIC_ONLY if c.forecast_available else CLASSIFICATION_PARTIAL
        elif verified_cnt > 0 and not is_stale and c.forecast_available and len(c_locs) > 0:
            primary_class = CLASSIFICATION_COMPLETE
        elif is_stale:
            primary_class = CLASSIFICATION_STALE
        else:
            primary_class = CLASSIFICATION_PARTIAL

        classifications.append(primary_class)
        if not c.forecast_available:
            classifications.append(CLASSIFICATION_FORECAST_UNAVAILABLE)

        class_counts[primary_class] = class_counts.get(primary_class, 0) + 1

        # Missing Fields Diagnosis
        missing_gaps: List[str] = []
        if not getattr(c, "district_name", None):
            missing_gaps.append("district_mapping")
        if not getattr(c, "urban_classification", None):
            missing_gaps.append("urban_classification")
        if not getattr(c, "census_population", None):
            missing_gaps.append("census_population")
        if not c.boundary_geojson:
            missing_gaps.append("city_boundary_geojson")
        if len(c_locs) == 0:
            missing_gaps.append("localities")
        if verified_cnt == 0:
            missing_gaps.append("verified_property_market_observations")
        if True:
            missing_gaps.append("verified_rental_market_data")
        if infra_cnt == 0:
            missing_gaps.append("infrastructure_projects")
        if not c.forecast_available:
            missing_gaps.append("validated_time_series_forecast")
        if c.id not in modeled_city_ids:
            missing_gaps.append("validated_valuation_model")

        # Priority rank for data acquisition (1 = highest impact Tier-1 metro / RERA hub missing data)
        if c.city_group == "group_b_metro" and verified_cnt == 0:
            priority = "P1_CRITICAL_METRO"
        elif c.is_pilot or c.city_group == "group_a_ncr":
            priority = "P1_LIVE_REPLACE_PILOT"
        elif c.city_group == "group_c_tier2" or c.tier == "Tier-2":
            priority = "P2_TIER2_EXPANSION"
        else:
            priority = "P3_NATIONAL_CATALOGUE"

        inventory_rows.append(
            {
                "entity_level": "city",
                "state_id": c.state_id,
                "state": st.name if st else "Unknown",
                "state_code": st.code if st else None,
                "is_union_territory": bool(getattr(st, "is_union_territory", False)) if st else False,
                "region": c.region,
                "district": getattr(c, "district_name", None),
                "urban_agglomeration": getattr(c, "metropolitan_region", None),
                "city_id": c.id,
                "city": c.name,
                "locality_id": None,
                "locality": None,
                "localities_count": len(c_locs),
                "tier": c.tier,
                "coordinates_verified": has_coords,
                "latitude": c.latitude,
                "longitude": c.longitude,
                "boundary_available": bool(c.boundary_geojson),
                "property_data_available": (lst_cnt + txn_cnt) > 0,
                "historical_observations_count": verified_cnt + synthetic_cnt,
                "verified_observations_count": verified_cnt,
                "synthetic_observations_count": synthetic_cnt,
                "rental_data_available": False,
                "infrastructure_projects_count": infra_cnt,
                "forecast_available": bool(c.forecast_available),
                "valuation_available": c.id in modeled_city_ids,
                "data_source": "synthetic_demo_engine" if synthetic_cnt > 0 and verified_cnt == 0 else ("mixed" if verified_cnt > 0 else "none_verified"),
                "last_observation_date": max_obs_date.isoformat() if max_obs_date else None,
                "last_successful_ingestion_at": _iso(c.last_data_update_at or last_ingestion_at),
                "data_origin": origin,
                "missing_data_classification": primary_class,
                "classifications": classifications,
                "missing_gaps": missing_gaps,
                "collection_priority": priority,
            }
        )

    # Prioritized action list (sorted by priority then coverage ascending)
    prioritized_collection_queue = sorted(
        [
            {
                "priority": r["collection_priority"],
                "city": r["city"],
                "state": r["state"],
                "current_classification": r["missing_data_classification"],
                "missing_gaps": r["missing_gaps"],
                "recommended_sources": ["NHB RESIDEX", "RBI DBIE", "State RERA", "data.gov.in", "Official Registration Dept"],
            }
            for r in inventory_rows
        ],
        key=lambda x: (x["priority"], x["city"]),
    )

    return {
        "audited_at": now.isoformat(),
        "database_totals": {
            "states_and_uts": len(states),
            "cities_and_urban_centres": len(cities),
            "localities": len(localities),
            "cities_with_verified_observations": sum(1 for r in inventory_rows if r["verified_observations_count"] > 0),
            "cities_with_synthetic_only_observations": sum(1 for r in inventory_rows if r["synthetic_observations_count"] > 0 and r["verified_observations_count"] == 0),
            "cities_with_verified_rental_data": 0,
            "cities_with_forecast_enabled": sum(1 for r in inventory_rows if r["forecast_available"]),
            "cities_with_valuation_enabled": sum(1 for r in inventory_rows if r["valuation_available"]),
            "cities_geographic_only": sum(1 for r in inventory_rows if r["missing_data_classification"] == CLASSIFICATION_GEOGRAPHIC_ONLY),
        },
        "classification_breakdown": class_counts,
        "integrity_audit": {
            "orphaned_cities": orphaned_cities,
            "orphaned_localities": orphaned_localities,
            "duplicate_cities": duplicate_cities,
            "duplicate_localities": duplicate_localities,
        },
        "inventory": inventory_rows,
        "prioritized_collection_queue": prioritized_collection_queue,
    }


def export_missing_data_csv(inventory_report: Dict[str, Any]) -> str:
    """Renders exportable CSV of every location's data availability & classification."""
    buf = io.StringIO()
    fields = [
        "city_id",
        "city",
        "state",
        "state_code",
        "is_union_territory",
        "district",
        "urban_agglomeration",
        "region",
        "tier",
        "localities_count",
        "coordinates_verified",
        "latitude",
        "longitude",
        "boundary_available",
        "property_data_available",
        "historical_observations_count",
        "verified_observations_count",
        "synthetic_observations_count",
        "rental_data_available",
        "infrastructure_projects_count",
        "forecast_available",
        "valuation_available",
        "data_origin",
        "last_observation_date",
        "last_successful_ingestion_at",
        "missing_data_classification",
        "classifications",
        "collection_priority",
        "missing_gaps",
    ]
    writer = csv.DictWriter(buf, fieldnames=fields)
    writer.writeheader()
    for row in inventory_report["inventory"]:
        flat = {k: row.get(k) for k in fields}
        flat["classifications"] = ";".join(row.get("classifications", []))
        flat["missing_gaps"] = ";".join(row.get("missing_gaps", []))
        writer.writerow(flat)
    return buf.getvalue()
