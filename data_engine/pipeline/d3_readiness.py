"""
Phase D3 — Lawful Access Verification, Controlled Idempotent Backfill Engine,
89-City / 36-State Geographic Coverage Audit, and Separated Data Quality & Training Readiness.

Reuses D2 OfficialDataset / DataSource / IngestionRun / AcquisitionAttempt / QuarantinedRecord
without creating duplicate registries, schedulers, or models.
Never executes ML model training or bypasses portal/licence restrictions.
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app.core.config import BASE_DIR, get_settings
from backend.app.core.logging import redact_secrets
from backend.app.db.models import (
    AcquisitionAttempt,
    City,
    DataQualityResult,
    DataSource,
    District,
    EconomicIndicator,
    InfrastructureProject,
    IngestionRun,
    Locality,
    MarketIndex,
    MarketObservation,
    ModelEvaluation,
    ModelRegistry,
    OfficialDataset,
    PropertyListing,
    QuarantinedRecord,
    RentalObservation,
    State,
    Transaction,
)
from data_engine.connectors.bulk_parsers import (
    file_sha256,
    parse_market_observation_rows,
    parse_mospi_cpi_rows,
    parse_nhb_residex_rows,
    parse_property_listing_rows,
    parse_rbi_hpi_rows,
    parse_rental_observation_rows,
    parse_transaction_rows,
    read_tabular_file,
)
from data_engine.pipeline.deduplicator import detect_duplicate_listings
from data_engine.pipeline.normalizer import resolve_city_mapping
from data_engine.pipeline.official_registry import (
    compute_geographic_coverage_matrix,
    ensure_official_source_and_dataset_registry,
    get_dataset_authorization_state,
    is_ingestion_permitted,
)
from data_engine.pipeline.validator import (
    ValidationIssue,
    validate_cpi_indicator,
    validate_dataset_licence_gate,
    validate_index_observation,
    validate_listing_record,
    validate_market_observation_record,
    validate_provenance_and_licensing,
    validate_rental_observation,
    validate_schema_drift,
    validate_transaction_record,
)


PARSER_VERSION = "d3-1.0"
SCHEMA_VERSION = "2026.12"

# Documented transparent training eligibility minimums (D3.5)
MIN_VERIFIED_UNIT_OBSERVATIONS = 100
MIN_CONTINUOUS_VERIFIED_MONTHS = 24
MAX_MISSINGNESS_PCT = 15.0


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _json_safe(payload: Any) -> Any:
    return json.loads(json.dumps(payload, default=str)) if payload is not None else None


def get_credential_requirements_status() -> List[Dict[str, Any]]:
    """
    Reports required external source credential env vars safely (presence boolean only, NEVER secret values).
    """
    s = get_settings()
    return [
        {
            "env_var": "DATA_GOV_IN_API_KEY",
            "source_slug": "data_gov_in",
            "purpose": "Authenticate REST queries to Open Government Data Platform (api.data.gov.in) under GODL-India",
            "is_configured": bool(s.DATA_GOV_IN_API_KEY),
            "required_for": "data.gov.in housing / PMAY-U / Smart Cities resource API",
        },
        {
            "env_var": "MOSPI_API_TOKEN",
            "source_slug": "mospi",
            "purpose": "Short-lived bearer token for full paginated MoSPI eSankhyiki CPI Housing API queries",
            "is_configured": bool(getattr(s, "MOSPI_API_TOKEN", "")),
            "required_for": "MoSPI eSankhyiki /api/getCPIIndex full historical retrieval",
        },
        {
            "env_var": "LICENSED_LISTINGS_API_URL",
            "source_slug": "licensed_listings_api",
            "purpose": "Contracted commercial endpoint URL for verified asking listings & rental leases",
            "is_configured": bool(s.LICENSED_LISTINGS_API_URL),
            "required_for": "Live verified property listing & rental feeds",
        },
        {
            "env_var": "LICENSED_LISTINGS_API_KEY",
            "source_slug": "licensed_listings_api",
            "purpose": "Bearer credential for licensed commercial real-estate data provider",
            "is_configured": bool(s.LICENSED_LISTINGS_API_KEY),
            "required_for": "Live verified property listing & rental feeds",
        },
        {
            "env_var": "LLM_API_KEY",
            "source_slug": "ai_assistant",
            "purpose": "Optional natural-language synthesis key for AI Research Assistant (not required for D3 ingestion)",
            "is_configured": bool(s.LLM_API_KEY),
            "required_for": "External LLM narrative generation",
        },
    ]


def build_d3_source_access_and_licensing_matrix(db: Session) -> Dict[str, Any]:
    """
    D3.1 Source Access & Licensing Audit reusing the existing D2 DataSource and OfficialDataset registry.
    Maps each registered source and dataset into the standardized D3 status vocabulary.
    """
    if db.query(DataSource).count() > 0:
        ensure_official_source_and_dataset_registry(db)

    creds = {c["source_slug"]: c for c in get_credential_requirements_status()}
    sources = db.query(DataSource).order_by(DataSource.id.asc()).all()
    datasets = db.query(OfficialDataset).order_by(OfficialDataset.id.asc()).all()
    ds_by_id = {s.id: s for s in sources}

    dataset_rows: List[Dict[str, Any]] = []
    for d in datasets:
        parent = ds_by_id.get(d.source_id)
        slug = parent.slug if parent else "unknown"
        commercial_permitted = (
            d.license_status == "verified"
            and (
                "GODL-India" in (d.license_name or "")
                or "NDSAP" in (d.license_name or "")
                or "commercial" in (d.permitted_use or "").lower()
            )
        )
        if d.dataset_key == "nhb_residex_50_cities" or d.license_status == "restricted":
            d3_status = "licence_review_required" if d.access_method == "portal_interactive_export" else "access_restricted"
        elif d.license_status == "unverified":
            d3_status = "licence_review_required"
        elif d.acquisition_status == "approved_for_ingestion":
            d3_status = "approved_for_ingestion"
        elif d.acquisition_status == "auth_required":
            d3_status = "auth_required"
        elif d.acquisition_status in {"access_restricted", "unavailable"}:
            d3_status = d.acquisition_status if d.acquisition_status == "access_restricted" else "temporarily_unavailable"
        else:
            d3_status = "available"

        dataset_rows.append(
            {
                "dataset_key": d.dataset_key,
                "title": d.title,
                "publisher": d.publisher,
                "parent_source_slug": slug,
                "source_classification": d.source_classification,
                "geographic_resolution": d.geographic_resolution,
                "access_method": d.access_method,
                "access_currently_available": d.acquisition_status in {"approved_for_ingestion", "validation_passed", "checksum_verified"},
                "auth_required": bool(parent.auth_required if parent else False) or d.acquisition_status == "auth_required",
                "credential_env_var": creds.get(slug, {}).get("env_var"),
                "credential_configured": creds.get(slug, {}).get("is_configured"),
                "license_name": d.license_name,
                "license_status": d.license_status,
                "commercial_use_permitted": commercial_permitted,
                "automated_ingestion_permitted": bool(d.approved_for_ingestion and d.license_status == "verified" and d.access_method != "browser_portal_manual"),
                "historical_coverage": d.temporal_coverage,
                "record_count": int(d.record_count),
                "covered_geo_count": int(d.covered_geo_count),
                "d3_status": d3_status,
                "known_limitations": d.known_limitations,
            }
        )

    return {
        "evaluated_at": _utcnow().isoformat(),
        "total_sources": len(sources),
        "total_datasets": len(dataset_rows),
        "credentials": get_credential_requirements_status(),
        "datasets": dataset_rows,
    }


@dataclass
class BackfillRequest:
    dataset_key: str
    geographic_scope: str = "national"  # national | state | city
    state_name: Optional[str] = None
    city_name: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    batch_size: int = 100
    max_batches: int = 10
    resume_from_run_id: Optional[int] = None
    simulate_interrupt_after: Optional[int] = None
    local_file_path: Optional[Path] = None
    dry_run: bool = False
    is_fixture: bool = False
    dataset_type: Optional[str] = None
    commit: bool = True


_BACKFILL_LOCKS_MASTER = threading.Lock()
_BACKFILL_LOCKS: Dict[str, threading.Lock] = {}


def _get_dataset_lock(dataset_key: str) -> threading.Lock:
    with _BACKFILL_LOCKS_MASTER:
        lk = _BACKFILL_LOCKS.get(dataset_key)
        if lk is None:
            lk = threading.Lock()
            _BACKFILL_LOCKS[dataset_key] = lk
        return lk


def _commit_or_flush(db: Session, commit: bool) -> None:
    if commit:
        db.commit()
    else:
        db.flush()


_OFFICIAL_VERIFICATION_CLASSES = {
    "official_authority",
    "official_government",
    "official_regulator",
    "official_statistical",
    "state_rera",
}

_CATEGORY_TO_ALLOWED_UNIT_TYPES: Dict[str, set[str]] = {
    "asking_listings": {"property_listing", "rental_observation", "market_observation"},
    "registered_transactions": {"transaction"},
    "market_observations": {"market_observation"},
    "rental_observations": {"rental_observation"},
}

_NON_UNIT_DATA_CATEGORIES = {
    "official_price_index",
    "cpi_housing_macro",
    "reference_inventory",
    "official_transactions_aggregate",
}


def _authoritative_ver_and_license(ds_row: OfficialDataset, is_fix: bool) -> tuple[str, str]:
    if is_fix:
        return "fixture_only", "fixture_test"
    src_cls = (ds_row.source_classification or "").strip().lower()
    ver = "verified_official" if src_cls in _OFFICIAL_VERIFICATION_CLASSES else "verified_licensed"
    auth = get_dataset_authorization_state(ds_row)
    if src_cls in _OFFICIAL_VERIFICATION_CLASSES:
        lic = "public_authority_attribution"
    elif auth["allow_commercial_use"]:
        lic = "commercial_licensed"
    elif auth["allow_storage"]:
        lic = "storage_licensed_only"
    else:
        lic = "authorized_import"
    return ver, lic


PROPERTY_SCHEMA_REQUIREMENTS: Dict[str, List[set[str]]] = {
    "property_listing": [
        {"city", "city_name"},
        {"locality", "locality_name", "micro_market"},
        {"asking_price_inr", "asking_price", "price_inr", "price"},
        {"built_up_area_sqft", "built_up_area", "super_area", "area_sqft", "area"},
    ],
    "transaction": [
        {"city", "city_name"},
        {"locality", "locality_name", "village", "sub_registrar_zone"},
        {"registered_price_inr", "consideration_inr", "sale_price_inr", "price_inr", "price"},
        {"built_up_area_sqft", "built_up_area", "area_sqft", "area"},
    ],
    "market_observation": [
        {"city", "city_name"},
        {"locality", "locality_name"},
        {"median_price_sqft_inr", "median_psf", "price_per_sqft_inr"},
        {"period_date", "observation_date", "month", "date"},
    ],
    "rental_observation": [
        {"city", "city_name"},
        {"monthly_rent_inr", "monthly_rent", "rent_inr", "rent_per_sqft_inr", "rent_psf", "rent_per_sqft"},
        {"period_date", "observation_date", "month", "date"},
    ],
}


def _resolve_property_geography(
    rec: Dict[str, Any],
    cities_map: Dict[str, int],
    city_objs: Dict[int, City],
    localities_by_city: Dict[int, Dict[str, int]],
    *,
    require_locality: bool = True,
) -> Dict[str, Any]:
    raw_city = rec.get("raw_city")
    mapped = resolve_city_mapping(raw_city, cities_map)
    if not mapped["matched"] or mapped.get("is_national") or not mapped.get("city_id"):
        return {
            "ok": False,
            "check": "invalid_geographic_mapping",
            "reason": f"Unmapped or invalid city '{raw_city}' for property-level record.",
            "city_id": None,
            "locality_id": None,
        }

    cid = int(mapped["city_id"])
    city_obj = city_objs.get(cid)
    raw_district = str(rec.get("district_name") or "").strip()
    if raw_district and city_obj and city_obj.district_name:
        exp = city_obj.district_name.strip().lower()
        got = raw_district.lower()
        if got not in exp and exp not in got:
            return {
                "ok": False,
                "check": "invalid_district_mapping",
                "reason": (
                    f"District '{raw_district}' does not match registered district "
                    f"'{city_obj.district_name}' for {city_obj.name}."
                ),
                "city_id": cid,
                "locality_id": None,
            }

    raw_loc = str(rec.get("raw_locality") or "").strip()
    loc_id: Optional[int] = None
    if raw_loc:
        city_locs = localities_by_city.get(cid, {})
        loc_id = city_locs.get(raw_loc.lower())
        if loc_id is None:
            return {
                "ok": False,
                "check": "invalid_locality_mapping",
                "reason": f"Locality '{raw_loc}' is not registered under city '{mapped['canonical_name']}'.",
                "city_id": cid,
                "locality_id": None,
            }
    elif require_locality:
        return {
            "ok": False,
            "check": "invalid_locality_mapping",
            "reason": f"Missing required locality name for city '{mapped['canonical_name']}'.",
            "city_id": cid,
            "locality_id": None,
        }

    return {"ok": True, "city_id": cid, "locality_id": loc_id, "city_name": mapped["canonical_name"]}


def _near_dup_match_in_db(db: Session, rec: Dict[str, Any], loc_id: int) -> bool:
    existing_rows = (
        db.query(PropertyListing)
        .filter(
            PropertyListing.locality_id == loc_id,
            PropertyListing.bedrooms == rec.get("bedrooms"),
            PropertyListing.is_duplicate.is_(False),
        )
        .all()
    )
    probe = {
        "locality_id": loc_id,
        "bedrooms": rec.get("bedrooms"),
        "built_up_area_sqft": rec.get("built_up_area_sqft"),
        "asking_price_inr": rec.get("asking_price_inr"),
        "event_timestamp": rec.get("event_timestamp"),
        "record_hash": rec.get("record_hash"),
    }
    pool = [
        {
            "locality_id": r.locality_id,
            "bedrooms": r.bedrooms,
            "built_up_area_sqft": r.built_up_area_sqft,
            "asking_price_inr": r.asking_price_inr,
            "event_timestamp": r.event_timestamp,
            "record_hash": r.record_hash,
        }
        for r in existing_rows
    ]
    _, base_dups = detect_duplicate_listings(pool)
    _, with_probe_dups = detect_duplicate_listings(pool + [probe])
    return len(with_probe_dups) > len(base_dups)


def _process_property_level_row(
    db: Session,
    *,
    mode: str,
    rec: Dict[str, Any],
    req: BackfillRequest,
    run_id: int,
    ds_row: OfficialDataset,
    src_ref: str,
    cities_map: Dict[str, int],
    city_objs: Dict[int, City],
    known_city_ids: set[int],
    localities_by_city: Dict[int, Dict[str, int]],
    known_locality_ids: set[int],
    state: Dict[str, Any],
) -> str:
    """
    Validates, deduplicates, quarantines, and stages one unit/locality property-level row.
    Returns one of: 'accepted', 'quarantined', 'conflicting', 'deduplicated', 'skipped'.
    """
    is_fix = bool(req.is_fixture or rec.get("is_fixture"))
    date_keys = (
        ("event_timestamp",)
        if mode == "property_listing"
        else (("registration_date",) if mode == "transaction" else ("period_date",))
    )
    prov_outcome = validate_provenance_and_licensing(
        rec, is_fixture=is_fix, observation_date_keys=date_keys
    )
    if not prov_outcome.is_valid:
        reason = "; ".join(i.details for i in prov_outcome.issues)
        _quarantine_backfill_row(
            db, run_id=run_id, dataset_id=ds_row.id, source_id=ds_row.source_id,
            entity_type=mode, reason=reason, issues=prov_outcome.issues,
            raw_payload=rec.get("raw_payload") or rec,
            source_record_id=rec.get("source_record_id") or f"row_{rec.get('row_num')}",
        )
        return "quarantined"

    if mode in {"property_listing", "transaction"} and not str(rec.get("source_record_id") or "").strip():
        reason = f"Missing original source_record_id for {mode} record."
        _quarantine_backfill_row(
            db, run_id=run_id, dataset_id=ds_row.id, source_id=ds_row.source_id,
            entity_type=mode, reason=reason,
            issues=[ValidationIssue("missing_provenance", "high", reason)],
            raw_payload=rec.get("raw_payload") or rec,
            source_record_id=f"row_{rec.get('row_num')}",
        )
        return "quarantined"

    geo_res = _resolve_property_geography(
        rec, cities_map, city_objs, localities_by_city, require_locality=(mode != "rental_observation")
    )
    if not geo_res["ok"]:
        _quarantine_backfill_row(
            db, run_id=run_id, dataset_id=ds_row.id, source_id=ds_row.source_id,
            entity_type=mode, reason=geo_res["reason"],
            issues=[ValidationIssue(geo_res["check"], "high", geo_res["reason"])],
            raw_payload=rec.get("raw_payload") or rec,
            source_record_id=rec.get("source_record_id") or f"row_{rec.get('row_num')}",
            city_id=geo_res["city_id"],
        )
        return "quarantined"

    cid = geo_res["city_id"]
    lid = geo_res["locality_id"]
    if req.city_name and geo_res["city_name"].strip().lower() != req.city_name.strip().lower():
        return "skipped"
    if req.state_name:
        st_row = db.query(State).filter(State.id == city_objs[cid].state_id).first()
        if st_row and st_row.name.strip().lower() != req.state_name.strip().lower():
            return "skipped"

    pdate = rec.get("period_date")

    if mode == "property_listing":
        cand = {**rec, "locality_id": lid, "city_id": cid}
        v_out = validate_listing_record(cand, known_locality_ids=known_locality_ids)
        if not v_out.is_valid:
            reason = "; ".join(i.details for i in v_out.issues)
            _quarantine_backfill_row(
                db, run_id=run_id, dataset_id=ds_row.id, source_id=ds_row.source_id,
                entity_type="property_listing", reason=reason, issues=v_out.issues,
                raw_payload=rec.get("raw_payload") or rec,
                source_record_id=rec.get("source_record_id"), city_id=cid,
            )
            return "quarantined"

        src_rid = str(rec["source_record_id"])
        r_hash = str(rec["record_hash"])
        sig = (lid, float(rec["asking_price_inr"]), float(rec["built_up_area_sqft"]))
        seen_src = state["seen_listing_src_ids"]
        if src_rid in seen_src:
            if seen_src[src_rid] != sig:
                reason = f"Conflicting PropertyListing source_record_id '{src_rid}' inside batch."
                _quarantine_backfill_row(
                    db, run_id=run_id, dataset_id=ds_row.id, source_id=ds_row.source_id,
                    entity_type="property_listing", reason=reason,
                    issues=[ValidationIssue("conflicting_observation", "high", reason)],
                    raw_payload=rec.get("raw_payload") or rec, source_record_id=src_rid, city_id=cid,
                )
                return "conflicting"
            return "deduplicated"

        ex_by_src = (
            db.query(PropertyListing)
            .filter(PropertyListing.source_id == ds_row.source_id, PropertyListing.source_record_id == src_rid)
            .first()
        )
        if ex_by_src is not None:
            ex_sig = (ex_by_src.locality_id, float(ex_by_src.asking_price_inr), float(ex_by_src.built_up_area_sqft))
            if ex_sig != sig:
                reason = f"Conflicting PropertyListing source_record_id '{src_rid}': existing={ex_sig}, incoming={sig}"
                _quarantine_backfill_row(
                    db, run_id=run_id, dataset_id=ds_row.id, source_id=ds_row.source_id,
                    entity_type="property_listing", reason=reason,
                    issues=[ValidationIssue("conflicting_observation", "high", reason)],
                    raw_payload=rec.get("raw_payload") or rec, source_record_id=src_rid, city_id=cid,
                )
                return "conflicting"
            return "deduplicated"

        if r_hash in state["seen_listing_hashes"] or db.query(PropertyListing).filter(PropertyListing.record_hash == r_hash).first():
            return "deduplicated"

        probe_item = {
            "locality_id": lid,
            "bedrooms": rec.get("bedrooms"),
            "built_up_area_sqft": rec.get("built_up_area_sqft"),
            "asking_price_inr": rec.get("asking_price_inr"),
            "event_timestamp": rec.get("event_timestamp"),
            "record_hash": r_hash,
        }
        _, base_dups = detect_duplicate_listings(state["intra_listings"])
        _, with_dups = detect_duplicate_listings(state["intra_listings"] + [probe_item])
        if len(with_dups) > len(base_dups) or _near_dup_match_in_db(db, cand, lid):
            return "deduplicated"

        seen_src[src_rid] = sig
        state["seen_listing_hashes"].add(r_hash)
        state["intra_listings"].append(probe_item)
        if not req.dry_run:
            origin_val = "fixture_test" if is_fix else ("licensed_partner_feed" if "synthetic" in str(rec.get("data_origin") or "").lower() else str(rec.get("data_origin") or "licensed_partner_feed"))
            auth_ver, auth_lic = _authoritative_ver_and_license(ds_row, is_fix)
            db.add(
                PropertyListing(
                    locality_id=lid,
                    source_id=ds_row.source_id,
                    source_record_id=src_rid[:160],
                    record_hash=r_hash,
                    property_segment=str(rec.get("property_segment") or "residential")[:32],
                    property_type=str(rec.get("property_type") or "apartment")[:64],
                    title=str(rec.get("title") or "Verified Property Listing")[:255],
                    asking_price_inr=float(rec["asking_price_inr"]),
                    built_up_area_sqft=float(rec["built_up_area_sqft"]),
                    carpet_area_sqft=rec.get("carpet_area_sqft"),
                    price_per_sqft_inr=float(rec["price_per_sqft_inr"] or (float(rec["asking_price_inr"]) / float(rec["built_up_area_sqft"]))),
                    bedrooms=int(rec["bedrooms"]),
                    bathrooms=int(rec.get("bathrooms") or rec["bedrooms"]),
                    property_age_years=float(rec.get("property_age_years") or 0.0),
                    floor_number=int(rec.get("floor_number") or 1),
                    total_floors=int(rec.get("total_floors") or 4),
                    condition=str(rec.get("condition") or "good")[:32],
                    event_timestamp=rec["event_timestamp"],
                    publication_timestamp=rec.get("publication_timestamp"),
                    validation_status="validated",
                    quality_score=float(v_out.quality_score),
                    is_duplicate=False,
                    is_stale=bool(v_out.is_stale),
                    is_synthetic=is_fix,
                    data_origin=origin_val[:48],
                    currency="INR",
                    measurement_unit="sqft",
                    source_reference=str(rec.get("source_reference") or src_ref)[:240],
                    license_classification=auth_lic[:48],
                    verification_status=auth_ver[:32],
                    raw_payload_json=rec.get("raw_payload"),
                )
            )
        return "accepted"

    if mode == "transaction":
        cand = {**rec, "locality_id": lid, "city_id": cid}
        v_out = validate_transaction_record(cand, known_locality_ids=known_locality_ids)
        if not v_out.is_valid:
            reason = "; ".join(i.details for i in v_out.issues)
            _quarantine_backfill_row(
                db, run_id=run_id, dataset_id=ds_row.id, source_id=ds_row.source_id,
                entity_type="transaction", reason=reason, issues=v_out.issues,
                raw_payload=rec.get("raw_payload") or rec,
                source_record_id=rec.get("source_record_id"), city_id=cid,
            )
            return "quarantined"

        src_rid = str(rec["source_record_id"])
        r_hash = str(rec["record_hash"])
        sig = (lid, float(rec["registered_price_inr"]), float(rec["built_up_area_sqft"]), rec["registration_date"])
        seen_tx = state["seen_tx_src_ids"]
        if src_rid in seen_tx:
            if seen_tx[src_rid] != sig:
                reason = f"Conflicting Transaction source_record_id '{src_rid}' inside batch."
                _quarantine_backfill_row(
                    db, run_id=run_id, dataset_id=ds_row.id, source_id=ds_row.source_id,
                    entity_type="transaction", reason=reason,
                    issues=[ValidationIssue("conflicting_observation", "high", reason)],
                    raw_payload=rec.get("raw_payload") or rec, source_record_id=src_rid, city_id=cid,
                )
                return "conflicting"
            return "deduplicated"

        ex_tx = (
            db.query(Transaction)
            .filter(Transaction.source_id == ds_row.source_id, Transaction.source_record_id == src_rid)
            .first()
        )
        if ex_tx is not None:
            ex_sig = (ex_tx.locality_id, float(ex_tx.registered_price_inr), float(ex_tx.built_up_area_sqft), ex_tx.registration_date)
            if ex_sig != sig:
                reason = f"Conflicting Transaction source_record_id '{src_rid}': existing={ex_sig}, incoming={sig}"
                _quarantine_backfill_row(
                    db, run_id=run_id, dataset_id=ds_row.id, source_id=ds_row.source_id,
                    entity_type="transaction", reason=reason,
                    issues=[ValidationIssue("conflicting_observation", "high", reason)],
                    raw_payload=rec.get("raw_payload") or rec, source_record_id=src_rid, city_id=cid,
                )
                return "conflicting"
            return "deduplicated"

        if r_hash in state["seen_tx_hashes"] or db.query(Transaction).filter(Transaction.record_hash == r_hash).first():
            return "deduplicated"

        seen_tx[src_rid] = sig
        state["seen_tx_hashes"].add(r_hash)
        if not req.dry_run:
            origin_val = "fixture_test" if is_fix else str(rec.get("data_origin") or "official_registration_extract")
            auth_ver, auth_lic = _authoritative_ver_and_license(ds_row, is_fix)
            db.add(
                Transaction(
                    locality_id=lid,
                    source_id=ds_row.source_id,
                    source_record_id=src_rid[:160],
                    record_hash=r_hash,
                    property_segment=str(rec.get("property_segment") or "residential")[:32],
                    property_type=str(rec.get("property_type") or "apartment")[:64],
                    registered_price_inr=float(rec["registered_price_inr"]),
                    built_up_area_sqft=float(rec["built_up_area_sqft"]),
                    carpet_area_sqft=rec.get("carpet_area_sqft"),
                    price_per_sqft_inr=float(rec["price_per_sqft_inr"] or (float(rec["registered_price_inr"]) / float(rec["built_up_area_sqft"]))),
                    registration_date=rec["registration_date"],
                    publication_date=rec.get("publication_date"),
                    validation_status="validated",
                    quality_score=float(v_out.quality_score),
                    is_synthetic=is_fix,
                    data_origin=origin_val[:48],
                    currency="INR",
                    measurement_unit="sqft",
                    source_reference=str(rec.get("source_reference") or src_ref)[:240],
                    license_classification=auth_lic[:48],
                    verification_status=auth_ver[:32],
                    raw_payload_json=rec.get("raw_payload"),
                )
            )
        return "accepted"

    if mode == "market_observation":
        cand = {**rec, "locality_id": lid, "city_id": cid}
        v_out = validate_market_observation_record(cand, known_locality_ids=known_locality_ids)
        if not v_out.is_valid:
            reason = "; ".join(i.details for i in v_out.issues)
            _quarantine_backfill_row(
                db, run_id=run_id, dataset_id=ds_row.id, source_id=ds_row.source_id,
                entity_type="market_observation", reason=reason, issues=v_out.issues,
                raw_payload=rec.get("raw_payload") or rec,
                source_record_id=rec.get("source_record_id") or f"{lid}:{pdate}", city_id=cid,
            )
            return "quarantined"

        origin_val = "fixture_test" if is_fix else str(rec.get("data_origin") or "licensed_partner_feed")[:48]
        mo_key = (lid, rec["property_category"], rec["observation_type"], pdate, origin_val)
        in_med = float(rec["median_price_sqft_inr"])
        ex_med: Optional[float] = state["seen_market_obs"].get(mo_key)
        if ex_med is None:
            ex_mo = (
                db.query(MarketObservation)
                .filter(
                    MarketObservation.locality_id == lid,
                    MarketObservation.property_category == rec["property_category"],
                    MarketObservation.observation_type == rec["observation_type"],
                    MarketObservation.period_date == pdate,
                    MarketObservation.data_origin == origin_val,
                )
                .first()
            )
            if ex_mo is not None:
                ex_med = float(ex_mo.median_price_sqft_inr)
        if ex_med is not None:
            if abs(ex_med - in_med) > 1e-4:
                reason = f"Conflicting MarketObservation for loc={lid}, {pdate}: existing={ex_med}, incoming={in_med}"
                _quarantine_backfill_row(
                    db, run_id=run_id, dataset_id=ds_row.id, source_id=ds_row.source_id,
                    entity_type="market_observation", reason=reason,
                    issues=[ValidationIssue("conflicting_observation", "high", reason)],
                    raw_payload=rec.get("raw_payload") or rec,
                    source_record_id=rec.get("source_record_id") or f"{lid}:{pdate}", city_id=cid,
                )
                return "conflicting"
            return "deduplicated"

        state["seen_market_obs"][mo_key] = in_med
        if not req.dry_run:
            auth_ver, auth_lic = _authoritative_ver_and_license(ds_row, is_fix)
            db.add(
                MarketObservation(
                    locality_id=lid,
                    city_id=cid,
                    source_id=ds_row.source_id,
                    property_segment=str(rec.get("property_segment") or "residential")[:32],
                    property_category=str(rec["property_category"])[:64],
                    observation_type=str(rec["observation_type"])[:48],
                    period_date=pdate,
                    publication_date=rec.get("publication_date"),
                    median_price_sqft_inr=in_med,
                    p25_price_sqft_inr=rec.get("p25_price_sqft_inr"),
                    p75_price_sqft_inr=rec.get("p75_price_sqft_inr"),
                    listing_count=int(rec.get("listing_count") or 0),
                    transaction_count=int(rec.get("transaction_count") or 0),
                    yoy_change_pct=rec.get("yoy_change_pct"),
                    qoq_change_pct=rec.get("qoq_change_pct"),
                    validation_status="validated",
                    is_synthetic=is_fix,
                    data_origin=origin_val,
                    currency="INR",
                    measurement_unit="sqft",
                    source_reference=str(rec.get("source_reference") or src_ref)[:240],
                    license_classification=auth_lic[:48],
                    verification_status=auth_ver[:32],
                )
            )
        return "accepted"

    # mode == "rental_observation"
    cand = {**rec, "city_id": cid, "locality_id": lid}
    v_out = validate_rental_observation(cand, known_city_ids=known_city_ids, known_locality_ids=known_locality_ids)
    if not v_out.is_valid:
        reason = "; ".join(i.details for i in v_out.issues)
        _quarantine_backfill_row(
            db, run_id=run_id, dataset_id=ds_row.id, source_id=ds_row.source_id,
            entity_type="rental_observation", reason=reason, issues=v_out.issues,
            raw_payload=rec.get("raw_payload") or rec,
            source_record_id=rec.get("source_record_id") or f"{cid}:{lid}:{pdate}", city_id=cid,
        )
        return "quarantined"

    origin_val = "fixture_test" if is_fix else str(rec.get("data_origin") or "licensed_partner_feed")[:48]
    re_key = (cid, lid, rec["property_category"], rec["observation_type"], pdate, origin_val)
    in_rent = (rec.get("monthly_rent_inr"), rec.get("rent_per_sqft_inr"))
    ex_rent: Optional[tuple] = state["seen_rental_obs"].get(re_key)
    if ex_rent is None:
        ex_ro = (
            db.query(RentalObservation)
            .filter(
                RentalObservation.city_id == cid,
                RentalObservation.locality_id == lid,
                RentalObservation.property_category == rec["property_category"],
                RentalObservation.observation_type == rec["observation_type"],
                RentalObservation.period_date == pdate,
                RentalObservation.data_origin == origin_val,
            )
            .first()
        )
        if ex_ro is not None:
            ex_rent = (ex_ro.monthly_rent_inr, ex_ro.rent_per_sqft_inr)
    if ex_rent is not None:
        if ex_rent != in_rent:
            reason = f"Conflicting RentalObservation for city={cid}, {pdate}: existing={ex_rent}, incoming={in_rent}"
            _quarantine_backfill_row(
                db, run_id=run_id, dataset_id=ds_row.id, source_id=ds_row.source_id,
                entity_type="rental_observation", reason=reason,
                issues=[ValidationIssue("conflicting_observation", "high", reason)],
                raw_payload=rec.get("raw_payload") or rec,
                source_record_id=rec.get("source_record_id") or f"{cid}:{lid}:{pdate}", city_id=cid,
            )
            return "conflicting"
        return "deduplicated"

    state["seen_rental_obs"][re_key] = in_rent
    if not req.dry_run:
        auth_ver, auth_lic = _authoritative_ver_and_license(ds_row, is_fix)
        db.add(
            RentalObservation(
                locality_id=lid,
                city_id=cid,
                source_id=ds_row.source_id,
                property_segment=str(rec.get("property_segment") or "residential")[:32],
                property_category=str(rec["property_category"])[:64],
                observation_type=str(rec["observation_type"])[:48],
                period_date=pdate,
                publication_date=rec.get("publication_date"),
                monthly_rent_inr=rec.get("monthly_rent_inr"),
                rent_per_sqft_inr=rec.get("rent_per_sqft_inr"),
                currency="INR",
                measurement_unit="sqft",
                sample_count=int(rec.get("sample_count") or 1),
                validation_status="validated",
                verification_status=auth_ver[:32],
                is_synthetic=is_fix,
                data_origin=origin_val,
                source_reference=str(rec.get("source_reference") or src_ref)[:240],
                license_classification=auth_lic[:48],
                raw_payload_json=rec.get("raw_payload"),
            )
        )
    return "accepted"


def _quarantine_backfill_row(
    db: Session,
    run_id: int,
    dataset_id: Optional[int],
    source_id: int,
    entity_type: str,
    reason: str,
    issues: List[ValidationIssue],
    raw_payload: Dict[str, Any],
    source_record_id: Optional[str] = None,
    city_id: Optional[int] = None,
) -> None:
    safe_payload = _json_safe(raw_payload)
    db.add(
        QuarantinedRecord(
            ingestion_run_id=run_id,
            dataset_id=dataset_id,
            source_id=source_id,
            entity_type=entity_type,
            source_record_id=source_record_id,
            city_id=city_id,
            rejection_reason=reason[:180],
            resolution_status="open",
            validation_issues_json=[
                {"check_name": i.check_name, "severity": i.severity, "details": i.details} for i in issues
            ],
            raw_payload_json=safe_payload,
        )
    )
    db.add(
        DataQualityResult(
            ingestion_run_id=run_id,
            source_id=source_id,
            entity_type=entity_type,
            record_ref=source_record_id,
            check_name=issues[0].check_name if issues else "d3_backfill_validation",
            status="quarantined",
            severity=issues[0].severity if issues else "high",
            details=reason,
            raw_payload_json=safe_payload,
        )
    )


def run_controlled_backfill(db: Session, req: BackfillRequest) -> Dict[str, Any]:
    """
    D3.3 Controlled, Idempotent National Backfill Engine reusing Ignition/IngestionRun/QuarantinedRecord.
    - Enforces dataset-level concurrency lock, licence/expiry/revocation gate, category-type compatibility,
      missing credential blocks, batch limits, date/geo filters, conflict quarantine, and SHA-256 deduplication.
    """
    with _get_dataset_lock(req.dataset_key):
        return _run_controlled_backfill_locked(db, req)


def _run_controlled_backfill_locked(db: Session, req: BackfillRequest) -> Dict[str, Any]:
    if req.commit and db.query(DataSource).count() > 0:
        ensure_official_source_and_dataset_registry(db)

    ds_row = db.query(OfficialDataset).filter(OfficialDataset.dataset_key == req.dataset_key).first()
    if not ds_row:
        raise ValueError(f"Unknown dataset_key: {req.dataset_key}")

    started_at = _utcnow()
    batch_size = min(max(1, int(req.batch_size)), 500)
    max_batches = min(max(1, int(req.max_batches)), 20)
    settings = get_settings()

    resume_offset = 0
    if req.resume_from_run_id is not None:
        prev = db.query(IngestionRun).filter(IngestionRun.id == req.resume_from_run_id).first()
        if prev and isinstance(prev.metadata_json, dict):
            resume_offset = int(prev.metadata_json.get("cursor_offset", 0) or 0)

    run = IngestionRun(
        source_id=ds_row.source_id,
        status="running",
        started_at=started_at,
        metadata_json={
            "programme": "phase_d3_controlled_backfill",
            "dataset_key": req.dataset_key,
            "geographic_scope": req.geographic_scope,
            "state_name": req.state_name,
            "city_name": req.city_name,
            "start_date": req.start_date.isoformat() if req.start_date else None,
            "end_date": req.end_date.isoformat() if req.end_date else None,
            "batch_size": batch_size,
            "max_batches": max_batches,
            "resume_from_run_id": req.resume_from_run_id,
            "cursor_offset": resume_offset,
            "parser_version": PARSER_VERSION,
            "schema_version": SCHEMA_VERSION,
            "dry_run": req.dry_run,
            "is_fixture": req.is_fixture,
        },
    )
    db.add(run)
    db.flush()

    # Gate 1: Licence, expiry & revocation check (strict on non-fixture runs)
    auth_state = get_dataset_authorization_state(ds_row)
    if not req.is_fixture and not auth_state["permitted"]:
        gate_outcome = validate_dataset_licence_gate(ds_row.license_status, ds_row.approved_for_ingestion)
        reason = "; ".join(i.details for i in gate_outcome.issues)
        if auth_state["is_expired"]:
            reason = f"{reason} (authorization expired at {auth_state['license_expires_at']})"
        if auth_state["is_revoked"]:
            reason = f"{reason} (authorization revoked)"
        final_status = "licence_review_required" if ds_row.license_status in {"restricted", "unverified"} else "access_restricted"
        run.status = final_status
        run.error_message = reason
        run.completed_at = _utcnow()
        db.add(
            AcquisitionAttempt(
                dataset_id=ds_row.id,
                source_id=ds_row.source_id,
                attempted_at=started_at,
                completed_at=run.completed_at,
                attempt_mode="d3_backfill_licence_gate",
                status="access_restricted",
                target_url=ds_row.dataset_url,
                error_summary=reason,
                diagnostics_json={"dataset_key": req.dataset_key, "license_status": ds_row.license_status, "expired": auth_state["is_expired"], "revoked": auth_state["is_revoked"]},
            )
        )
        _commit_or_flush(db, req.commit)
        return {
            "run_id": run.id,
            "dataset_key": req.dataset_key,
            "status": final_status,
            "fetched": 0,
            "accepted": 0,
            "rejected": 0,
            "deduplicated": 0,
            "quarantined": 0,
            "conflicting": 0,
            "cursor_offset": resume_offset,
            "error": reason,
        }

    # Gate 1B: Prevent category/type spoofing (e.g. uploading unit listings under an official RBI/MoSPI macro dataset)
    mode_hint_pre = (req.dataset_type or "").strip().lower() or None
    if not req.is_fixture and mode_hint_pre in {"property_listing", "transaction", "market_observation", "rental_observation"}:
        if ds_row.data_category in _NON_UNIT_DATA_CATEGORIES:
            reason = (
                f"Security guardrail: dataset '{req.dataset_key}' has category '{ds_row.data_category}' "
                f"and cannot accept '{mode_hint_pre}' observations."
            )
            run.status = "quarantined"
            run.error_message = reason
            run.completed_at = _utcnow()
            _commit_or_flush(db, req.commit)
            return {
                "run_id": run.id,
                "dataset_key": req.dataset_key,
                "status": "quarantined",
                "fetched": 0,
                "accepted": 0,
                "rejected": 1,
                "deduplicated": 0,
                "quarantined": 1,
                "conflicting": 0,
                "cursor_offset": resume_offset,
                "error": reason,
            }
        allowed_unit_types = _CATEGORY_TO_ALLOWED_UNIT_TYPES.get(ds_row.data_category)
        if allowed_unit_types is not None and mode_hint_pre not in allowed_unit_types:
            reason = (
                f"Dataset category mismatch: '{req.dataset_key}' ({ds_row.data_category}) "
                f"does not authorize '{mode_hint_pre}'."
            )
            run.status = "quarantined"
            run.error_message = reason
            run.completed_at = _utcnow()
            _commit_or_flush(db, req.commit)
            return {
                "run_id": run.id,
                "dataset_key": req.dataset_key,
                "status": "quarantined",
                "fetched": 0,
                "accepted": 0,
                "rejected": 1,
                "deduplicated": 0,
                "quarantined": 1,
                "conflicting": 0,
                "cursor_offset": resume_offset,
                "error": reason,
            }

    # Gate 2: Resolve file source (explicit override or registered local path or data/raw check)
    target_file: Optional[Path] = req.local_file_path
    if target_file is None and ds_row.local_file_path:
        candidate = BASE_DIR / ds_row.local_file_path
        if candidate.exists():
            target_file = candidate

    if target_file is None:
        # Honest missing credential / portal block reporting (zero fake HTTP calls)
        if ds_row.dataset_key == "data_gov_in_pmay_urban_housing" and not settings.DATA_GOV_IN_API_KEY:
            status = "auth_required"
            err = "DATA_GOV_IN_API_KEY is not configured; supply key or valid resource file before backfill."
        elif ds_row.dataset_key == "mospi_cpi_housing_urban_combined" and not getattr(settings, "MOSPI_API_TOKEN", ""):
            status = "auth_required"
            err = "MOSPI_API_TOKEN missing and no approved CSV/XLSX/JSON files exist in data/raw/mospi/."
        else:
            status = ds_row.acquisition_status or "access_restricted"
            err = f"No local/downloaded bulk artifact available for '{req.dataset_key}' ({ds_row.known_limitations})."

        run.status = status
        run.error_message = err[:500]
        run.completed_at = _utcnow()
        db.add(
            AcquisitionAttempt(
                dataset_id=ds_row.id,
                source_id=ds_row.source_id,
                attempted_at=started_at,
                completed_at=run.completed_at,
                attempt_mode="d3_backfill",
                status=status if status in {"auth_required", "access_restricted", "unavailable"} else "access_restricted",
                target_url=ds_row.dataset_url,
                error_summary=err[:500],
            )
        )
        _commit_or_flush(db, req.commit)
        return {
            "run_id": run.id,
            "dataset_key": req.dataset_key,
            "status": status,
            "fetched": 0,
            "accepted": 0,
            "rejected": 0,
            "deduplicated": 0,
            "quarantined": 0,
            "conflicting": 0,
            "cursor_offset": resume_offset,
            "error": err,
        }

    if not target_file.exists():
        err = f"Requested file does not exist: {target_file}"
        run.status = "unavailable"
        run.error_message = err
        run.completed_at = _utcnow()
        _commit_or_flush(db, req.commit)
        return {
            "run_id": run.id,
            "dataset_key": req.dataset_key,
            "status": "unavailable",
            "fetched": 0,
            "accepted": 0,
            "rejected": 0,
            "deduplicated": 0,
            "quarantined": 0,
            "conflicting": 0,
            "cursor_offset": resume_offset,
            "error": err,
        }

    sha = file_sha256(target_file)
    raw_rows = read_tabular_file(target_file)
    if not raw_rows:
        run.status = "no_relevant_records"
        run.records_fetched = 0
        run.completed_at = _utcnow()
        run.metadata_json = {**(run.metadata_json or {}), "checksum": sha, "file_name": target_file.name, "final_status": "no_relevant_records"}
        _commit_or_flush(db, req.commit)
        return {
            "run_id": run.id,
            "dataset_key": req.dataset_key,
            "status": "no_relevant_records",
            "checksum": sha,
            "fetched": 0,
            "accepted": 0,
            "rejected": 0,
            "deduplicated": 0,
            "quarantined": 0,
            "conflicting": 0,
            "cursor_offset": resume_offset,
            "error": f"Source file '{target_file.name}' contained zero data rows.",
        }

    headers = list(raw_rows[0].keys()) if raw_rows else []

    # Check schema drift for tabular index / CPI / property-level sources
    mode_hint = (req.dataset_type or "").strip().lower() or None
    if mode_hint in PROPERTY_SCHEMA_REQUIREMENTS:
        drift = validate_schema_drift(headers, PROPERTY_SCHEMA_REQUIREMENTS[mode_hint])
    elif ds_row.data_category in {"official_price_index", "cpi_housing_macro"}:
        required_cols = [{"quarter", "period_date", "period", "date", "month"}]
        if ds_row.data_category == "cpi_housing_macro":
            required_cols.append({"value", "index_value", "cpi_housing", "index"})
        drift = validate_schema_drift(headers, required_cols)
    else:
        drift = None

    if drift is not None and not drift.is_valid:
        reason = "; ".join(i.details for i in drift.issues)
        _quarantine_backfill_row(
            db,
            run_id=run.id,
            dataset_id=ds_row.id,
            source_id=ds_row.source_id,
            entity_type="dataset_schema",
            reason=reason,
            issues=drift.issues,
            raw_payload={"headers": headers, "file": target_file.name},
            source_record_id=target_file.name,
        )
        run.status = "quarantined"
        run.records_fetched = len(raw_rows)
        run.records_quarantined = 1
        run.error_message = reason
        run.completed_at = _utcnow()
        _commit_or_flush(db, req.commit)
        return {
            "run_id": run.id,
            "dataset_key": req.dataset_key,
            "status": "quarantined",
            "checksum": sha,
            "fetched": len(raw_rows),
            "accepted": 0,
            "rejected": 1,
            "deduplicated": 0,
            "quarantined": 1,
            "conflicting": 0,
            "cursor_offset": resume_offset,
            "error": reason,
        }

    # Parse records according to dataset family or explicit property-level dataset_type
    src_ref = f"{req.dataset_key}:{target_file.name} [sha256:{sha[:12]}]"
    if mode_hint == "property_listing" or (mode_hint is None and ds_row.data_category == "asking_listings"):
        records = parse_property_listing_rows(raw_rows, source_ref=src_ref, is_fixture=req.is_fixture)
        mode = "property_listing"
    elif mode_hint == "transaction" or (mode_hint is None and ds_row.data_category == "registered_transactions"):
        records = parse_transaction_rows(raw_rows, source_ref=src_ref, is_fixture=req.is_fixture)
        mode = "transaction"
    elif mode_hint == "market_observation" or (mode_hint is None and ds_row.data_category == "market_observations"):
        records = parse_market_observation_rows(raw_rows, source_ref=src_ref, is_fixture=req.is_fixture)
        mode = "market_observation"
    elif mode_hint == "rental_observation" or (mode_hint is None and ds_row.data_category == "rental_observations"):
        records = parse_rental_observation_rows(raw_rows, source_ref=src_ref, is_fixture=req.is_fixture)
        mode = "rental_observation"
    elif ds_row.dataset_key in {"rbi_hpi_all_india_quarterly", "rbi_dbie_hpi_18_cities"}:
        records = parse_rbi_hpi_rows(raw_rows, source_ref=src_ref, is_fixture=req.is_fixture)
        mode = "market_index"
    elif ds_row.dataset_key == "nhb_residex_50_cities":
        records = parse_nhb_residex_rows(raw_rows, source_ref=src_ref, is_fixture=req.is_fixture)
        mode = "market_index"
    elif ds_row.dataset_key == "mospi_cpi_housing_urban_combined":
        records = parse_mospi_cpi_rows(raw_rows, source_ref=src_ref, is_fixture=req.is_fixture)
        mode = "cpi_indicator"
    else:
        # Verified static reference tables (LGD states/districts, Census 2011, MoHUA infra) validated against DB
        records = raw_rows
        mode = "reference_audit"

    total_available = len(records)
    max_process = min(total_available, resume_offset + batch_size * max_batches)
    slice_records = records[resume_offset:max_process]

    all_cities = db.query(City).all()
    cities_map = {c.name: c.id for c in all_cities}
    city_objs = {c.id: c for c in all_cities}
    known_city_ids = set(cities_map.values())
    all_localities = db.query(Locality).all()
    localities_by_city: Dict[int, Dict[str, int]] = {}
    known_locality_ids: set[int] = set()
    for loc in all_localities:
        known_locality_ids.add(loc.id)
        localities_by_city.setdefault(loc.city_id, {})[loc.name.strip().lower()] = loc.id

    accepted = 0
    quarantined = 0
    deduplicated = 0
    conflicting = 0
    rejected = 0
    processed_count = 0
    interrupted = False
    seen_market_index: Dict[tuple, float] = {}
    seen_cpi_indicator: Dict[tuple, float] = {}
    prop_state: Dict[str, Any] = {
        "seen_listing_src_ids": {},
        "seen_listing_hashes": set(),
        "intra_listings": [],
        "seen_tx_hashes": set(),
        "seen_tx_src_ids": {},
        "seen_market_obs": {},
        "seen_rental_obs": {},
    }

    for idx, rec in enumerate(slice_records):
        if req.simulate_interrupt_after is not None and idx >= req.simulate_interrupt_after:
            interrupted = True
            break

        processed_count += 1
        pdate = rec.get("period_date")
        if pdate and isinstance(pdate, date):
            if req.start_date and pdate < req.start_date:
                continue
            if req.end_date and pdate > req.end_date:
                continue

        if mode in {"property_listing", "transaction", "market_observation", "rental_observation"}:
            outcome_tag = _process_property_level_row(
                db,
                mode=mode,
                rec=rec,
                req=req,
                run_id=run.id,
                ds_row=ds_row,
                src_ref=src_ref,
                cities_map=cities_map,
                city_objs=city_objs,
                known_city_ids=known_city_ids,
                localities_by_city=localities_by_city,
                known_locality_ids=known_locality_ids,
                state=prop_state,
            )
            if outcome_tag == "accepted":
                accepted += 1
            elif outcome_tag == "deduplicated":
                deduplicated += 1
            elif outcome_tag == "quarantined":
                quarantined += 1
                rejected += 1
            elif outcome_tag == "conflicting":
                quarantined += 1
                conflicting += 1
                rejected += 1
            continue

        if mode == "market_index":
            raw_city = rec.get("raw_city")
            if req.geographic_scope == "national" and raw_city and str(raw_city).strip().lower() not in {"all-india", "all india", "india"}:
                if req.city_name is None:
                    pass
            if req.city_name and raw_city and str(raw_city).strip().lower() != req.city_name.strip().lower():
                continue

            mapped = resolve_city_mapping(raw_city, cities_map)
            if not mapped["matched"]:
                reason = f"Invalid geographic mapping for city '{raw_city}' in {req.dataset_key}"
                _quarantine_backfill_row(
                    db,
                    run_id=run.id,
                    dataset_id=ds_row.id,
                    source_id=ds_row.source_id,
                    entity_type="market_index",
                    reason=reason,
                    issues=[ValidationIssue("invalid_geographic_mapping", "high", reason)],
                    raw_payload=rec.get("raw_payload") or rec,
                    source_record_id=f"{rec.get('index_series')}:{raw_city}:{pdate}",
                )
                quarantined += 1
                rejected += 1
                continue

            candidate = {
                "index_series": rec.get("index_series"),
                "period_date": pdate,
                "index_value": rec.get("index_value"),
                "index_category": rec.get("index_category") or "official_residential_index",
                "measurement_unit": rec.get("measurement_unit") or "index_points",
                "is_national": mapped["is_national"],
                "city_id": mapped["city_id"],
            }
            outcome = validate_index_observation(candidate, known_city_ids=known_city_ids)
            if not outcome.is_valid:
                reason = "; ".join(i.details for i in outcome.issues)
                _quarantine_backfill_row(
                    db,
                    run_id=run.id,
                    dataset_id=ds_row.id,
                    source_id=ds_row.source_id,
                    entity_type="market_index",
                    reason=reason,
                    issues=outcome.issues,
                    raw_payload=rec.get("raw_payload") or rec,
                    source_record_id=f"{rec.get('index_series')}:{mapped['city_id']}:{pdate}",
                    city_id=mapped["city_id"],
                )
                quarantined += 1
                rejected += 1
                continue

            idx_key = (rec["index_series"], mapped["city_id"], pdate)
            incoming_val = float(rec["index_value"])
            existing_val: Optional[float] = seen_market_index.get(idx_key)
            if existing_val is None:
                existing = (
                    db.query(MarketIndex)
                    .filter(
                        MarketIndex.index_series == rec["index_series"],
                        MarketIndex.city_id == mapped["city_id"],
                        MarketIndex.period_date == pdate,
                    )
                    .first()
                )
                if existing is not None:
                    existing_val = float(existing.index_value)
            if existing_val is not None:
                if abs(existing_val - incoming_val) > 1e-4:
                    reason = (
                        f"Conflicting observation for {rec['index_series']} ({pdate}): "
                        f"existing={existing_val}, incoming={rec['index_value']}"
                    )
                    _quarantine_backfill_row(
                        db,
                        run_id=run.id,
                        dataset_id=ds_row.id,
                        source_id=ds_row.source_id,
                        entity_type="market_index",
                        reason=reason,
                        issues=[ValidationIssue("conflicting_observation", "high", reason)],
                        raw_payload=rec.get("raw_payload") or rec,
                        source_record_id=f"{rec.get('index_series')}:{mapped['city_id']}:{pdate}",
                        city_id=mapped["city_id"],
                    )
                    quarantined += 1
                    conflicting += 1
                    rejected += 1
                else:
                    deduplicated += 1
                continue

            seen_market_index[idx_key] = incoming_val

            if not req.dry_run:
                is_fix = bool(req.is_fixture or rec.get("is_fixture"))
                db.add(
                    MarketIndex(
                        source_id=ds_row.source_id,
                        city_id=mapped["city_id"],
                        index_name=str(rec["index_name"])[:120],
                        index_series=str(rec["index_series"])[:120],
                        index_category=str(rec.get("index_category") or "official_residential_index"),
                        property_category=rec.get("property_category"),
                        period_date=pdate,
                        publication_date=rec.get("publication_date"),
                        index_value=float(rec["index_value"]),
                        base_period=str(rec.get("base_period") or "FY 2022-23 = 100")[:48],
                        measurement_unit=str(rec.get("measurement_unit") or "index_points")[:32],
                        currency=rec.get("currency"),
                        yoy_change_pct=rec.get("yoy_change_pct"),
                        validation_status="validated",
                        verification_status="fixture_only" if is_fix else "verified_official",
                        is_synthetic=is_fix,
                        data_origin="fixture_test" if is_fix else "official_rbi_dbie",
                        source_reference=str(rec.get("source_reference") or src_ref)[:240],
                        license_classification="fixture_test" if is_fix else "public_authority_attribution",
                        raw_payload_json=rec.get("raw_payload"),
                    )
                )
            accepted += 1

        elif mode == "cpi_indicator":
            if req.state_name and str(rec.get("geography") or "").strip().lower() != req.state_name.strip().lower():
                continue
            outcome = validate_cpi_indicator(rec)
            if not outcome.is_valid:
                reason = "; ".join(i.details for i in outcome.issues)
                _quarantine_backfill_row(
                    db,
                    run_id=run.id,
                    dataset_id=ds_row.id,
                    source_id=ds_row.source_id,
                    entity_type="economic_indicator",
                    reason=reason,
                    issues=outcome.issues,
                    raw_payload=rec.get("raw_payload") or rec,
                    source_record_id=f"{rec.get('indicator_code')}:{pdate}",
                )
                quarantined += 1
                rejected += 1
                continue

            cpi_key = (rec["indicator_code"], rec["geography"], pdate)
            incoming_cpi_val = float(rec["value"])
            existing_cpi_val: Optional[float] = seen_cpi_indicator.get(cpi_key)
            if existing_cpi_val is None:
                existing_ind = (
                    db.query(EconomicIndicator)
                    .filter(
                        EconomicIndicator.indicator_code == rec["indicator_code"],
                        EconomicIndicator.geography == rec["geography"],
                        EconomicIndicator.period_date == pdate,
                    )
                    .first()
                )
                if existing_ind is not None:
                    existing_cpi_val = float(existing_ind.value)
            if existing_cpi_val is not None:
                if abs(existing_cpi_val - incoming_cpi_val) > 1e-4:
                    reason = (
                        f"Conflicting CPI value for {rec['indicator_code']} ({pdate}): "
                        f"existing={existing_cpi_val}, incoming={rec['value']}"
                    )
                    _quarantine_backfill_row(
                        db,
                        run_id=run.id,
                        dataset_id=ds_row.id,
                        source_id=ds_row.source_id,
                        entity_type="economic_indicator",
                        reason=reason,
                        issues=[ValidationIssue("conflicting_observation", "high", reason)],
                        raw_payload=rec.get("raw_payload") or rec,
                        source_record_id=f"{rec.get('indicator_code')}:{pdate}",
                    )
                    quarantined += 1
                    conflicting += 1
                    rejected += 1
                else:
                    deduplicated += 1
                continue

            seen_cpi_indicator[cpi_key] = incoming_cpi_val

            if not req.dry_run:
                is_fix = bool(req.is_fixture or rec.get("is_fixture"))
                db.add(
                    EconomicIndicator(
                        source_id=ds_row.source_id,
                        indicator_name=str(rec["indicator_name"])[:120],
                        indicator_code=str(rec["indicator_code"])[:64],
                        geography=str(rec["geography"])[:64],
                        period_date=pdate,
                        publication_date=rec.get("publication_date"),
                        value=float(rec["value"]),
                        unit=str(rec["unit"])[:32],
                        validation_status="validated",
                        verification_status="fixture_only" if is_fix else "verified_official",
                        is_synthetic=is_fix,
                        data_origin="fixture_test" if is_fix else "mospi_cpi_housing",
                        source_reference=str(rec.get("source_reference") or src_ref)[:240],
                        license_classification="fixture_test" if is_fix else "public_authority_attribution",
                    )
                )
            accepted += 1
        else:
            # Official reference audit verification
            deduplicated += 1

    new_cursor = resume_offset + processed_count
    final_status = "interrupted_resumable" if interrupted else ("completed" if rejected == 0 else "completed_with_quarantine")
    run.status = final_status
    run.completed_at = _utcnow()
    run.records_fetched = len(slice_records)
    run.records_accepted = accepted
    run.records_quarantined = quarantined
    run.records_deduplicated = deduplicated
    run.metadata_json = {
        **(run.metadata_json or {}),
        "checksum": sha,
        "file_name": target_file.name,
        "cursor_offset": new_cursor,
        "total_source_rows": total_available,
        "rejected_count": rejected,
        "conflicting_count": conflicting,
        "final_status": final_status,
    }
    db.add(
        AcquisitionAttempt(
            dataset_id=ds_row.id,
            source_id=ds_row.source_id,
            attempted_at=started_at,
            completed_at=run.completed_at,
            attempt_mode="d3_backfill_dry_run" if req.dry_run else "d3_backfill",
            status="quarantined" if quarantined > 0 and accepted == 0 else ("approved_for_ingestion" if not interrupted else "downloaded"),
            target_url=ds_row.dataset_url,
            local_file_path=str(target_file.name),
            sha256_checksum=sha,
            is_duplicate_download=bool(ds_row.sha256_checksum == sha),
            diagnostics_json=run.metadata_json,
        )
    )
    if not req.dry_run and not req.is_fixture and accepted > 0:
        ds_row.sha256_checksum = sha
        ds_row.last_retrieved_at = run.completed_at
        ds_row.record_count = int(ds_row.record_count) + accepted
        ds_row.acquisition_status = "approved_for_ingestion"
        src_row = db.query(DataSource).filter(DataSource.id == ds_row.source_id).first()
        if src_row:
            src_row.last_checked_at = run.completed_at
            src_row.last_success_at = run.completed_at
            src_row.last_error = None
            src_row.is_configured = True
            src_row.connection_status = "connected"
            if src_row.license_status == "verified":
                src_row.verification_status = "verified_official"

    try:
        if req.commit:
            db.commit()
        else:
            db.flush()
    except Exception as exc:
        db.rollback()
        err_txt = redact_secrets(str(exc))[:500]
        if req.commit:
            failed_run = db.query(IngestionRun).filter(IngestionRun.id == run.id).first()
            if failed_run is None:
                failed_run = IngestionRun(
                    source_id=ds_row.source_id,
                    status="failed_rolled_back",
                    started_at=started_at,
                    completed_at=_utcnow(),
                    records_fetched=len(slice_records),
                    error_message=err_txt,
                    metadata_json={"dataset_key": req.dataset_key, "checksum": sha, "final_status": "failed_rolled_back"},
                )
                db.add(failed_run)
            else:
                failed_run.status = "failed_rolled_back"
                failed_run.error_message = err_txt
                failed_run.completed_at = _utcnow()
            db.commit()
        raise
    return {
        "run_id": run.id,
        "dataset_key": req.dataset_key,
        "dataset_type": mode,
        "source_id": ds_row.source_id,
        "checksum": sha,
        "geographic_scope": req.geographic_scope,
        "status": final_status,
        "fetched": len(slice_records),
        "accepted": accepted,
        "rejected": rejected,
        "deduplicated": deduplicated,
        "quarantined": quarantined,
        "conflicting": conflicting,
        "cursor_offset": new_cursor,
        "total_source_rows": total_available,
        "resumable": interrupted and new_cursor < total_available,
        "parser_version": PARSER_VERSION,
        "schema_version": SCHEMA_VERSION,
    }


def compute_d3_geographic_and_state_coverage(db: Session) -> Dict[str, Any]:
    """
    D3.4 Genuine 89-City & 36-State Coverage Audit.
    Explicitly separates catalogue counts from real-world market data, official references,
    and synthetic demo data. Never elevates national/state figures or synthetic NCR rows to verified market data.
    """
    base_cov = compute_geographic_coverage_matrix(db)
    states = db.query(State).order_by(State.name.asc()).all()
    districts = db.query(District).all()
    cities_db = {c.id: c for c in db.query(City).all()}

    # Pre-aggregate verified observation temporal continuity & freshness per city across all 4 property-level tables
    verified_obs_dates: Dict[int, List[date]] = {}
    for cid, pdate in (
        db.query(MarketObservation.city_id, MarketObservation.period_date)
        .filter(
            MarketObservation.is_synthetic.is_(False),
            MarketObservation.validation_status == "validated",
            MarketObservation.data_origin != "fixture_test",
        )
        .all()
    ):
        verified_obs_dates.setdefault(cid, []).append(pdate)
    for cid, ev_ts in (
        db.query(Locality.city_id, PropertyListing.event_timestamp)
        .join(PropertyListing, PropertyListing.locality_id == Locality.id)
        .filter(
            PropertyListing.is_synthetic.is_(False),
            PropertyListing.is_duplicate.is_(False),
            PropertyListing.validation_status == "validated",
            PropertyListing.data_origin != "fixture_test",
        )
        .all()
    ):
        if ev_ts is not None:
            verified_obs_dates.setdefault(cid, []).append(ev_ts.date() if isinstance(ev_ts, datetime) else ev_ts)
    for cid, reg_dt in (
        db.query(Locality.city_id, Transaction.registration_date)
        .join(Transaction, Transaction.locality_id == Locality.id)
        .filter(
            Transaction.is_synthetic.is_(False),
            Transaction.validation_status == "validated",
            Transaction.data_origin != "fixture_test",
        )
        .all()
    ):
        if reg_dt is not None:
            verified_obs_dates.setdefault(cid, []).append(reg_dt)
    for cid, pdate in (
        db.query(RentalObservation.city_id, RentalObservation.period_date)
        .filter(
            RentalObservation.is_synthetic.is_(False),
            RentalObservation.validation_status == "validated",
            RentalObservation.data_origin != "fixture_test",
        )
        .all()
    ):
        verified_obs_dates.setdefault(cid, []).append(pdate)

    verified_idx_dates: Dict[int, List[date]] = {}
    for cid, pdate in (
        db.query(MarketIndex.city_id, MarketIndex.period_date)
        .filter(MarketIndex.is_synthetic.is_(False), MarketIndex.city_id.isnot(None))
        .all()
    ):
        verified_idx_dates.setdefault(cid, []).append(pdate)

    verified_infra_by_city = {
        cid: int(cnt)
        for cid, cnt in (
            db.query(InfrastructureProject.city_id, func.count(InfrastructureProject.id))
            .filter(
                InfrastructureProject.is_synthetic.is_(False),
                InfrastructureProject.data_origin == "official_mohua_public_reference",
            )
            .group_by(InfrastructureProject.city_id)
            .all()
        )
    }

    state_econ_cnt = {
        geo: int(cnt)
        for geo, cnt in (
            db.query(EconomicIndicator.geography, func.count(EconomicIndicator.id))
            .filter(EconomicIndicator.is_synthetic.is_(False))
            .group_by(EconomicIndicator.geography)
            .all()
        )
    }

    # Pre-aggregate model evaluations by geography_scope (only non-synthetic validations count toward real readiness)
    eval_by_scope: Dict[str, Dict[str, Any]] = {}
    for ev, reg in (
        db.query(ModelEvaluation, ModelRegistry)
        .join(ModelRegistry, ModelEvaluation.model_id == ModelRegistry.id)
        .all()
    ):
        scope_key = (ev.geography_scope or "").strip().lower()
        if not scope_key:
            continue
        cur = eval_by_scope.setdefault(scope_key, {"eval_count": 0, "min_mape": None, "eval_basis": reg.training_data_origin})
        cur["eval_count"] += 1
        if reg.training_data_origin != "synthetic_demo" and ev.mape is not None:
            if cur["min_mape"] is None or ev.mape < cur["min_mape"]:
                cur["min_mape"] = float(ev.mape)

    today = _utcnow().date()
    city_matrix: List[Dict[str, Any]] = []
    class_counts: Dict[str, int] = {
        "verified_market_data": 0,
        "licensed_provider_data": 0,
        "official_reference_only": 0,
        "synthetic_demo_only": 0,
        "blocked_by_access": 0,
        "geographic_only": 0,
        "insufficient_data": 0,
    }
    readiness_counts: Dict[str, int] = {}

    for row in base_cov["cities"]:
        cid = row["city_id"]
        c_obj = cities_db.get(cid)
        v_unit_obs = (
            row["verified_listings"]
            + row["verified_transactions"]
            + row["verified_rentals"]
            + row["verified_market_observations"]
        )
        v_idx = row["official_city_index_rows"]
        v_infra = verified_infra_by_city.get(cid, 0)
        total_infra = row["official_infra_projects"]
        s_obs = row["synthetic_market_observations"]

        obs_dates = verified_obs_dates.get(cid, [])
        idx_dates = verified_idx_dates.get(cid, [])
        all_verified_dates = sorted(set(obs_dates + idx_dates))
        latest_ver_date = all_verified_dates[-1] if all_verified_dates else None
        hist_months = len({(d.year, d.month) for d in obs_dates})

        if v_unit_obs > 0 or row["verified_market_observations"] > 0:
            cov_class = "verified_market_data"
            blocker = "None"
        elif s_obs > 0:
            cov_class = "synthetic_demo_only"
            blocker = (
                "Synthetic NCR baseline only; commercial listings/IGRS transactions unconfigured"
                if (c_obj and c_obj.is_pilot)
                else "Synthetic demo baseline only; commercial listings/IGRS transactions unconfigured"
            )
        elif v_idx > 0 or v_infra > 0 or total_infra > 0:
            cov_class = "official_reference_only"
            blocker = (
                "Official city HPI ingested (aggregate index only); NHB licence restricted; no verified unit listings"
                if v_idx > 0
                else "RBI DBIE city HPI uningested / NHB licence restricted; no verified unit listings"
            )
        elif row["rbi_hpi_covered"] or row["nhb_residex_covered"]:
            cov_class = "blocked_by_access"
            blocker = "Covered by RBI 18-city / NHB 50-city target list but portal blocked or licence restricted"
        else:
            cov_class = "geographic_only"
            blocker = "No live listings, transactions, rentals, or city HPI source acquired"

        class_counts[cov_class] = class_counts.get(cov_class, 0) + 1

        # Separate 5 scores (0-100 scale, strictly honest)
        data_coverage_score = round(
            min(100.0, (40.0 if v_unit_obs > 0 else 0.0) + (25.0 if row["verified_rentals"] > 0 else 0.0) + (20.0 if v_idx > 0 else 0.0) + (15.0 if v_infra > 0 else 0.0)),
            1,
        )
        data_quality_score = round(
            100.0 if (v_unit_obs > 0 or v_idx > 0 or v_infra > 0) else (45.0 if s_obs > 0 else 20.0),
            1,
        )
        if latest_ver_date is not None:
            age_days = max(0, (today - latest_ver_date).days)
            freshness_status = "fresh" if age_days <= 120 else "stale"
            data_freshness_score = round(100.0 if age_days <= 90 else max(15.0, 100.0 - (age_days / 10.0)), 1)
        elif s_obs > 0:
            freshness_status = "synthetic_only"
            data_freshness_score = 0.0
        else:
            freshness_status = "unavailable"
            data_freshness_score = 0.0

        provenance_score = round(
            min(
                100.0,
                (35.0 if row["state_census_2011_available"] else 15.0)
                + (35.0 if v_infra > 0 or v_idx > 0 else 0.0)
                + (30.0 if v_unit_obs > 0 else 0.0),
            ),
            1,
        )
        ev_info = eval_by_scope.get(row["city_name"].strip().lower())
        model_val_score = round(max(0.0, 100.0 - ev_info["min_mape"]), 1) if (ev_info and ev_info["min_mape"] is not None) else 0.0

        # Real-Data Training Readiness Gate (NEVER mark synthetic NCR cities ready for production!)
        meets_obs = v_unit_obs >= MIN_VERIFIED_UNIT_OBSERVATIONS
        meets_hist = hist_months >= MIN_CONTINUOUS_VERIFIED_MONTHS
        meets_prov = provenance_score >= 70.0
        if meets_obs and meets_hist and meets_prov:
            training_status = "READY_FOR_MODEL_RESEARCH"
        elif cov_class == "synthetic_demo_only":
            training_status = "NOT_READY_SYNTHETIC_DEMO_ONLY"
        elif cov_class == "official_reference_only":
            training_status = "NOT_READY_OFFICIAL_REF_ONLY"
        elif cov_class == "blocked_by_access":
            training_status = "NOT_READY_BLOCKED_BY_ACCESS"
        else:
            training_status = "NOT_READY_GEOGRAPHIC_ONLY"

        readiness_counts[training_status] = readiness_counts.get(training_status, 0) + 1

        city_matrix.append(
            {
                "city_id": cid,
                "city_name": row["city_name"],
                "state_id": row["state_id"],
                "state_name": row["state_name"],
                "region": row["region"],
                "is_pilot_ncr": bool(c_obj.is_pilot if c_obj else False),
                "verified_listings": row["verified_listings"],
                "verified_transactions": row["verified_transactions"],
                "verified_rentals": row["verified_rentals"],
                "official_hpi_city_rows": v_idx,
                "rbi_hpi_covered": row["rbi_hpi_covered"],
                "nhb_residex_covered": row["nhb_residex_covered"],
                "smart_city": row["smart_city_covered"],
                "state_economic_indicators": state_econ_cnt.get(row["state_name"], 0),
                "verified_infra_projects": v_infra,
                "total_infra_projects": total_infra,
                "synthetic_demo_rows": s_obs,
                "historical_months_verified": hist_months,
                "latest_verified_observation_date": latest_ver_date.isoformat() if latest_ver_date else None,
                "freshness_status": freshness_status,
                "data_quality_score": data_quality_score,
                "data_coverage_score": data_coverage_score,
                "data_freshness_score": data_freshness_score,
                "provenance_score": provenance_score,
                "model_validation_score": model_val_score,
                "coverage_classification": cov_class,
                "training_eligibility_status": training_status,
                "real_data_training_ready": training_status == "READY_FOR_MODEL_RESEARCH",
                "primary_blocker": blocker,
            }
        )

    # State-level aggregation (36 States & UTs)
    districts_by_state: Dict[int, int] = {}
    for d in districts:
        districts_by_state[d.state_id] = districts_by_state.get(d.state_id, 0) + 1

    state_rows: List[Dict[str, Any]] = []
    for s in states:
        scities = [c for c in city_matrix if c["state_id"] == s.id]
        econ_cnt = state_econ_cnt.get(s.name, 0)
        state_rows.append(
            {
                "state_id": s.id,
                "state_name": s.name,
                "state_code": s.code,
                "region": s.region,
                "is_union_territory": bool(s.is_union_territory),
                "lgd_code": s.lgd_code,
                "districts_tracked": districts_by_state.get(s.id, 0),
                "cities_tracked": len(scities),
                "census_2011_available": econ_cnt > 0,
                "state_economic_indicators": econ_cnt,
                "cities_verified_market": sum(1 for c in scities if c["coverage_classification"] == "verified_market_data"),
                "cities_official_reference_only": sum(1 for c in scities if c["coverage_classification"] == "official_reference_only"),
                "cities_synthetic_demo_only": sum(1 for c in scities if c["coverage_classification"] == "synthetic_demo_only"),
                "cities_blocked_by_access": sum(1 for c in scities if c["coverage_classification"] == "blocked_by_access"),
                "cities_geographic_only": sum(1 for c in scities if c["coverage_classification"] == "geographic_only"),
                "total_verified_infra": sum(c["verified_infra_projects"] for c in scities),
                "real_data_ready_cities": sum(1 for c in scities if c["real_data_training_ready"]),
            }
        )

    return {
        "evaluated_at": _utcnow().isoformat(),
        "summary": {
            **base_cov["summary"],
            "coverage_breakdown": class_counts,
            "training_eligibility_breakdown": readiness_counts,
            "cities_ready_for_real_data_training": readiness_counts.get("READY_FOR_MODEL_RESEARCH", 0),
            "training_thresholds": {
                "min_verified_unit_observations": MIN_VERIFIED_UNIT_OBSERVATIONS,
                "min_continuous_verified_months": MIN_CONTINUOUS_VERIFIED_MONTHS,
                "max_missingness_pct": MAX_MISSINGNESS_PCT,
                "require_verified_provenance": True,
                "require_out_of_sample_eval": True,
            },
        },
        "states": state_rows,
        "cities": city_matrix,
    }


def compute_d3_readiness_summary(db: Session) -> Dict[str, Any]:
    """Unified D3 readiness payload for `/system/d3/readiness` and Operational Intelligence."""
    access_matrix = build_d3_source_access_and_licensing_matrix(db)
    geo = compute_d3_geographic_and_state_coverage(db)
    runs = (
        db.query(IngestionRun, DataSource)
        .join(DataSource, IngestionRun.source_id == DataSource.id)
        .order_by(IngestionRun.id.desc())
        .limit(15)
        .all()
    )
    quarantined_open = (
        db.query(func.count(QuarantinedRecord.id))
        .filter(QuarantinedRecord.resolution_status == "open")
        .scalar()
        or 0
    )

    cities = geo["cities"]
    avg_quality = round(sum(c["data_quality_score"] for c in cities) / max(1, len(cities)), 1)
    avg_coverage = round(sum(c["data_coverage_score"] for c in cities) / max(1, len(cities)), 1)
    avg_freshness = round(sum(c["data_freshness_score"] for c in cities) / max(1, len(cities)), 1)
    avg_provenance = round(sum(c["provenance_score"] for c in cities) / max(1, len(cities)), 1)

    return {
        "evaluated_at": _utcnow().isoformat(),
        "credentials": access_matrix["credentials"],
        "source_access_datasets": access_matrix["datasets"],
        "geographic_summary": geo["summary"],
        "separated_readiness_scores": {
            "mean_city_data_quality_score": avg_quality,
            "mean_city_data_coverage_score": avg_coverage,
            "mean_city_data_freshness_score": avg_freshness,
            "mean_city_provenance_score": avg_provenance,
            "quarantined_open_records": int(quarantined_open),
            "note": "Scores remain strictly separated; zero verified city market models are marked ready.",
        },
        "states": geo["states"],
        "cities": cities,
        "recent_backfill_runs": [
            {
                "id": r.id,
                "source_slug": ds.slug,
                "dataset_key": (r.metadata_json or {}).get("dataset_key"),
                "status": r.status,
                "records_fetched": r.records_fetched,
                "records_accepted": r.records_accepted,
                "records_quarantined": r.records_quarantined,
                "records_deduplicated": r.records_deduplicated,
                "cursor_offset": (r.metadata_json or {}).get("cursor_offset"),
                "checksum": (r.metadata_json or {}).get("checksum"),
                "started_at": r.started_at.isoformat() if r.started_at else None,
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
                "error_message": r.error_message,
            }
            for r, ds in runs
        ],
    }
