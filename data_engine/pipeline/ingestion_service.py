from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from backend.app.core.logging import redact_secrets
from backend.app.db.models import (
    AcquisitionAttempt,
    City,
    DataQualityResult,
    DataSource,
    EconomicIndicator,
    IngestionRun,
    MarketIndex,
    NewsArticle,
    OfficialDataset,
    QuarantinedRecord,
    RentalObservation,
)
from data_engine.connectors.indian_sources import (
    ALL_CONNECTORS,
    MOSPIConnector,
    NHBResidexConnector,
    NewsRSSConnector,
    RBIDbieConnector,
)
from data_engine.pipeline.normalizer import resolve_city_mapping
from data_engine.pipeline.official_registry import ensure_official_source_and_dataset_registry, is_ingestion_permitted
from data_engine.pipeline.validator import (
    ValidationIssue,
    validate_cpi_indicator,
    validate_index_observation,
    validate_rental_observation,
)


def _json_safe(payload: Any) -> Any:
    return json.loads(json.dumps(payload, default=str)) if payload is not None else None


def _quarantine_record(
    db: Session,
    run_id: int,
    source_id: int,
    entity_type: str,
    rejection_reason: str,
    issues: List[ValidationIssue],
    raw_payload: Dict[str, Any],
    source_record_id: Optional[str] = None,
    city_id: Optional[int] = None,
    locality_id: Optional[int] = None,
    dataset_id: Optional[int] = None,
) -> None:
    safe_payload = _json_safe(raw_payload)
    issues_json = [{"check_name": i.check_name, "severity": i.severity, "details": i.details} for i in issues]
    db.add(
        QuarantinedRecord(
            ingestion_run_id=run_id,
            dataset_id=dataset_id,
            source_id=source_id,
            entity_type=entity_type,
            source_record_id=source_record_id,
            city_id=city_id,
            locality_id=locality_id,
            rejection_reason=rejection_reason[:180],
            validation_issues_json=issues_json,
            raw_payload_json=safe_payload,
        )
    )
    db.add(
        DataQualityResult(
            ingestion_run_id=run_id,
            source_id=source_id,
            entity_type=entity_type,
            record_ref=source_record_id,
            check_name=issues[0].check_name if issues else "ingestion_validation_failed",
            status="quarantined",
            severity=issues[0].severity if issues else "high",
            details=rejection_reason,
            raw_payload_json=safe_payload,
        )
    )


def _ingest_market_indices(
    db: Session,
    ds: DataSource,
    run: IngestionRun,
    records: List[Dict[str, Any]],
    city_name_to_id: Dict[str, int],
    known_city_ids: set[int],
    origin_tag: str,
    dataset_id: Optional[int] = None,
) -> Dict[str, int]:
    accepted = 0
    quarantined = 0
    deduped = 0
    has_non_fixture = False

    for rec in records:
        mapped = resolve_city_mapping(rec.get("raw_city"), city_name_to_id)
        if not mapped["matched"]:
            reason = f"Unmapped city '{rec.get('raw_city')}' in {origin_tag}"
            _quarantine_record(
                db,
                run_id=run.id,
                source_id=ds.id,
                entity_type="market_index",
                rejection_reason=reason,
                issues=[ValidationIssue("unmapped_city_name", "high", reason)],
                raw_payload=rec.get("raw_payload") or rec,
                source_record_id=f"{rec.get('index_series')}:{rec.get('raw_city')}:{rec.get('period_date')}",
                dataset_id=dataset_id,
            )
            quarantined += 1
            continue

        candidate = {
            "index_series": rec.get("index_series"),
            "period_date": rec.get("period_date"),
            "index_value": rec.get("index_value"),
            "index_category": rec.get("index_category") or "official_residential_index",
            "measurement_unit": rec.get("measurement_unit") or "index_points",
            "is_national": mapped["is_national"],
            "city_id": mapped["city_id"],
        }
        outcome = validate_index_observation(candidate, known_city_ids=known_city_ids)
        if not outcome.is_valid:
            reason = "; ".join(i.details for i in outcome.issues)
            _quarantine_record(
                db,
                run_id=run.id,
                source_id=ds.id,
                entity_type="market_index",
                rejection_reason=reason,
                issues=outcome.issues,
                raw_payload=rec.get("raw_payload") or rec,
                source_record_id=f"{rec.get('index_series')}:{mapped['city_id']}:{rec.get('period_date')}",
                city_id=mapped["city_id"],
                dataset_id=dataset_id,
            )
            quarantined += 1
            continue

        existing = (
            db.query(MarketIndex)
            .filter(
                MarketIndex.index_series == rec["index_series"],
                MarketIndex.city_id == mapped["city_id"],
                MarketIndex.period_date == rec["period_date"],
            )
            .first()
        )
        if existing:
            deduped += 1
            continue

        is_fix = bool(rec.get("is_fixture"))
        if not is_fix:
            has_non_fixture = True

        db.add(
            MarketIndex(
                source_id=ds.id,
                city_id=mapped["city_id"],
                index_name=str(rec["index_name"])[:120],
                index_series=str(rec["index_series"])[:120],
                index_category=str(rec.get("index_category") or "official_residential_index"),
                property_category=rec.get("property_category"),
                period_date=rec["period_date"],
                publication_date=rec.get("publication_date"),
                index_value=float(rec["index_value"]),
                base_period=str(rec.get("base_period") or "FY 2017-18 = 100")[:48],
                measurement_unit=str(rec.get("measurement_unit") or "index_points")[:32],
                currency=rec.get("currency"),
                yoy_change_pct=rec.get("yoy_change_pct"),
                validation_status="validated",
                verification_status="fixture_only" if is_fix else "verified_official",
                is_synthetic=is_fix,
                data_origin="fixture_test" if is_fix else origin_tag,
                source_reference=str(rec.get("source_reference") or "")[:240],
                license_classification="fixture_test" if is_fix else "public_authority_attribution",
                raw_payload_json=rec.get("raw_payload"),
            )
        )
        accepted += 1

    return {"accepted": accepted, "quarantined": quarantined, "deduplicated": deduped, "has_non_fixture": int(has_non_fixture)}


def _ingest_cpi_indicators(
    db: Session,
    ds: DataSource,
    run: IngestionRun,
    records: List[Dict[str, Any]],
) -> Dict[str, int]:
    accepted = 0
    quarantined = 0
    deduped = 0
    has_non_fixture = False

    for rec in records:
        outcome = validate_cpi_indicator(rec)
        if not outcome.is_valid:
            reason = "; ".join(i.details for i in outcome.issues)
            _quarantine_record(
                db,
                run_id=run.id,
                source_id=ds.id,
                entity_type="economic_indicator",
                rejection_reason=reason,
                issues=outcome.issues,
                raw_payload=rec.get("raw_payload") or rec,
                source_record_id=f"{rec.get('indicator_code')}:{rec.get('period_date')}",
            )
            quarantined += 1
            continue

        existing = (
            db.query(EconomicIndicator)
            .filter(
                EconomicIndicator.indicator_code == rec["indicator_code"],
                EconomicIndicator.geography == rec["geography"],
                EconomicIndicator.period_date == rec["period_date"],
            )
            .first()
        )
        if existing:
            deduped += 1
            continue

        is_fix = bool(rec.get("is_fixture"))
        if not is_fix:
            has_non_fixture = True

        db.add(
            EconomicIndicator(
                source_id=ds.id,
                indicator_name=str(rec["indicator_name"])[:120],
                indicator_code=str(rec["indicator_code"])[:64],
                geography=str(rec["geography"])[:64],
                period_date=rec["period_date"],
                publication_date=rec.get("publication_date"),
                value=float(rec["value"]),
                unit=str(rec["unit"])[:32],
                validation_status="validated",
                verification_status="fixture_only" if is_fix else "verified_official",
                is_synthetic=is_fix,
                data_origin="fixture_test" if is_fix else "mospi_cpi_housing",
                source_reference=str(rec.get("source_reference") or "")[:240],
                license_classification="fixture_test" if is_fix else "open_gov_ndsap",
            )
        )
        accepted += 1

    return {"accepted": accepted, "quarantined": quarantined, "deduplicated": deduped, "has_non_fixture": int(has_non_fixture)}


def ingest_rental_batch(
    db: Session,
    source_slug: str,
    records: List[Dict[str, Any]],
    is_fixture: bool = False,
) -> Dict[str, Any]:
    """
    Validates, deduplicates, quarantines, and persists rental_asking / rental_registered
    observations strictly inside rental_observations (isolated from sale/asking/CPI/index series).
    """
    ds = db.query(DataSource).filter(DataSource.slug == source_slug).first()
    if not ds:
        raise ValueError(f"Unknown DataSource slug: {source_slug}")

    now = datetime.now(timezone.utc)
    run = IngestionRun(source_id=ds.id, status="running", started_at=now)
    db.add(run)
    db.flush()

    known_city_ids = {cid for (cid,) in db.query(City.id).all()}
    accepted = 0
    quarantined = 0
    deduped = 0

    for rec in records:
        outcome = validate_rental_observation(rec, known_city_ids=known_city_ids)
        if not outcome.is_valid:
            reason = "; ".join(i.details for i in outcome.issues)
            _quarantine_record(
                db,
                run_id=run.id,
                source_id=ds.id,
                entity_type="rental_observation",
                rejection_reason=reason,
                issues=outcome.issues,
                raw_payload=rec,
                source_record_id=f"{rec.get('city_id')}:{rec.get('observation_type')}:{rec.get('period_date')}",
                city_id=rec.get("city_id") if isinstance(rec.get("city_id"), int) else None,
            )
            quarantined += 1
            continue

        is_fix = is_fixture or bool(rec.get("is_fixture"))
        origin = "fixture_test" if is_fix else str(rec.get("data_origin") or source_slug)
        existing = (
            db.query(RentalObservation)
            .filter(
                RentalObservation.city_id == rec["city_id"],
                RentalObservation.locality_id == rec.get("locality_id"),
                RentalObservation.property_category == rec.get("property_category", "apartment"),
                RentalObservation.observation_type == rec["observation_type"],
                RentalObservation.period_date == rec["period_date"],
                RentalObservation.data_origin == origin,
            )
            .first()
        )
        if existing:
            deduped += 1
            continue

        db.add(
            RentalObservation(
                locality_id=rec.get("locality_id"),
                city_id=rec["city_id"],
                source_id=ds.id,
                property_segment=rec.get("property_segment", "residential"),
                property_category=rec.get("property_category", "apartment"),
                observation_type=rec["observation_type"],
                period_date=rec["period_date"],
                publication_date=rec.get("publication_date"),
                monthly_rent_inr=rec.get("monthly_rent_inr"),
                rent_per_sqft_inr=rec.get("rent_per_sqft_inr"),
                sample_count=int(rec.get("sample_count", 0)),
                validation_status="validated",
                verification_status="fixture_only" if is_fix else str(rec.get("verification_status", "verified_licensed")),
                is_synthetic=is_fix,
                data_origin=origin,
                source_reference=str(rec.get("source_reference") or "")[:240],
                license_classification="fixture_test" if is_fix else str(rec.get("license_classification", "commercial_licensed")),
                raw_payload_json=_json_safe(rec),
            )
        )
        accepted += 1

    run.completed_at = datetime.now(timezone.utc)
    run.status = "completed"
    run.records_fetched = len(records)
    run.records_accepted = accepted
    run.records_quarantined = quarantined
    run.records_deduplicated = deduped
    db.commit()
    return {
        "source": source_slug,
        "run_id": run.id,
        "fetched": len(records),
        "accepted": accepted,
        "quarantined": quarantined,
        "deduplicated": deduped,
    }


def run_connector_sync(
    db: Session,
    data_dirs: Optional[Dict[str, Path]] = None,
    is_fixture: bool = False,
) -> List[Dict[str, Any]]:
    """
    Executes registered external/bulk connectors, enforces D2 licence verification gates on
    non-fixture production runs, logs IngestionRun + AcquisitionAttempt + QuarantinedRecord
    provenance, and preserves strict separation between synthetic, fixture, and verified official data.
    """
    ensure_official_source_and_dataset_registry(db)
    results: List[Dict[str, Any]] = []
    cities = {c.name: c.id for c in db.query(City).all()}
    known_city_ids = set(cities.values())
    now = datetime.now(timezone.utc)
    dir_overrides = data_dirs or {}

    primary_dataset_by_source = {
        "rbi_dbie": "rbi_dbie_hpi_18_cities",
        "nhb_residex": "nhb_residex_50_cities",
        "mospi": "mospi_cpi_housing_urban_combined",
        "data_gov_in": "data_gov_in_pmay_urban_housing",
        "up_rera": "state_rera_project_registry",
        "licensed_listings_api": "licensed_residential_listings_and_rentals",
    }

    for conn in ALL_CONNECTORS:
        ds = db.query(DataSource).filter(DataSource.slug == conn.slug).first()
        if not ds:
            continue

        ds_key = primary_dataset_by_source.get(conn.slug)
        dataset_row = (
            db.query(OfficialDataset).filter(OfficialDataset.dataset_key == ds_key).first()
            if ds_key
            else None
        )

        run = IngestionRun(source_id=ds.id, status="running", started_at=now)
        db.add(run)
        db.flush()

        # Non-fixture production runs enforce verified licence & ingestion approval gate
        if not is_fixture and dataset_row and not is_ingestion_permitted(dataset_row):
            gate_status = "access_restricted" if dataset_row.license_status == "restricted" else "auth_required"
            gate_msg = (
                f"Blocked by D2 licence/permission gate (license_status={dataset_row.license_status}, "
                f"approved_for_ingestion={dataset_row.approved_for_ingestion})."
            )
            run.status = gate_status
            run.error_message = gate_msg
            run.completed_at = datetime.now(timezone.utc)
            db.add(
                AcquisitionAttempt(
                    dataset_id=dataset_row.id,
                    source_id=ds.id,
                    attempted_at=now,
                    completed_at=run.completed_at,
                    attempt_mode="licence_gate_check",
                    status=gate_status,
                    target_url=dataset_row.dataset_url,
                    error_summary=gate_msg,
                )
            )
            results.append(
                {
                    "source": conn.slug,
                    "status": gate_status,
                    "fetched": 0,
                    "accepted": 0,
                    "quarantined": 0,
                    "deduplicated": 0,
                    "error": gate_msg,
                }
            )
            continue

        try:
            if isinstance(conn, (RBIDbieConnector, NHBResidexConnector, MOSPIConnector)):
                res = conn.fetch(data_dir=dir_overrides.get(conn.slug), is_fixture=is_fixture)
            else:
                res = conn.fetch()
        except Exception as exc:
            err_msg = redact_secrets(str(exc))
            ds.last_checked_at = datetime.now(timezone.utc)
            ds.connection_status = "error"
            ds.last_error = err_msg
            run.status = "error"
            run.error_message = err_msg
            run.completed_at = datetime.now(timezone.utc)
            if dataset_row:
                db.add(
                    AcquisitionAttempt(
                        dataset_id=dataset_row.id,
                        source_id=ds.id,
                        attempted_at=now,
                        completed_at=run.completed_at,
                        attempt_mode="offline_bulk" if dir_overrides.get(conn.slug) else "health_probe",
                        status="unavailable",
                        target_url=dataset_row.dataset_url,
                        error_summary=err_msg[:500],
                    )
                )
            results.append({"source": conn.slug, "status": "error", "fetched": 0, "accepted": 0, "quarantined": 0, "deduplicated": 0, "error": err_msg})
            continue

        if not is_fixture:
            ds.last_checked_at = res.retrieved_at
            ds.connection_status = res.connection_status
            ds.last_error = redact_secrets(res.error_message or "") or None
            ds.is_configured = res.connection_status in {"connected", "configured_ready"}

        accepted = 0
        quarantined = 0
        deduped = 0
        file_checksums = res.metadata.get("file_checksums") or []
        primary_sha = file_checksums[0].get("sha256") if file_checksums else None
        primary_file = file_checksums[0].get("file") if file_checksums else None
        is_dup_checksum = bool(dataset_row and primary_sha and dataset_row.sha256_checksum == primary_sha)

        if isinstance(conn, NewsRSSConnector) and res.records:
            for item in res.records:
                exists = db.query(NewsArticle).filter(NewsArticle.content_hash == item["content_hash"]).first()
                if exists:
                    deduped += 1
                    continue
                db.add(
                    NewsArticle(
                        source_id=ds.id,
                        headline=item["headline"],
                        summary=item["summary"],
                        original_source=item["original_source"],
                        published_at=item["published_at"],
                        retrieved_at=item["retrieved_at"],
                        location=item["location"],
                        city_id=cities.get(item["location"]),
                        category=item["category"],
                        source_url=item["source_url"],
                        verification_status=item["verification_status"],
                        is_synthetic=False,
                        data_origin=item["data_origin"],
                        content_hash=item["content_hash"],
                    )
                )
                accepted += 1
            ds.last_success_at = res.retrieved_at
            run.status = "completed"
        elif isinstance(conn, (RBIDbieConnector, NHBResidexConnector)) and res.connection_status == "connected":
            origin = "rbi_dbie_hpi" if isinstance(conn, RBIDbieConnector) else "nhb_residex_bulletin"
            stats = _ingest_market_indices(
                db,
                ds,
                run,
                res.records,
                cities,
                known_city_ids,
                origin_tag=origin,
                dataset_id=dataset_row.id if dataset_row else None,
            )
            accepted = stats["accepted"]
            quarantined = stats["quarantined"]
            deduped = stats["deduplicated"]
            if stats["has_non_fixture"]:
                ds.last_success_at = res.retrieved_at
                ds.verification_status = "verified_official"
            run.status = "completed"
        elif isinstance(conn, MOSPIConnector) and res.connection_status == "connected":
            stats = _ingest_cpi_indicators(db, ds, run, res.records)
            accepted = stats["accepted"]
            quarantined = stats["quarantined"]
            deduped = stats["deduplicated"]
            if stats["has_non_fixture"]:
                ds.last_success_at = res.retrieved_at
                ds.verification_status = "verified_official"
            run.status = "completed"
        elif res.connection_status == "connected":
            ds.last_success_at = res.retrieved_at
            accepted = len(res.records)
            run.status = "completed"
        else:
            run.status = res.connection_status
            run.error_message = redact_secrets(res.error_message or "") or None

        run.completed_at = datetime.now(timezone.utc)
        run.records_fetched = len(res.records)
        run.records_accepted = accepted
        run.records_quarantined = quarantined
        run.records_deduplicated = deduped
        run.metadata_json = res.metadata

        if dataset_row and not is_fixture:
            attempt_status = (
                "approved_for_ingestion"
                if (run.status == "completed" and accepted > 0 and quarantined == 0)
                else ("validation_passed" if run.status == "completed" else (
                    "auth_required" if res.connection_status == "auth_required" else (
                        "access_restricted" if res.connection_status == "adapter_only" else "unavailable"
                    )
                ))
            )
            if primary_sha:
                dataset_row.sha256_checksum = primary_sha
                dataset_row.local_file_path = primary_file
                dataset_row.last_retrieved_at = res.retrieved_at
            dataset_row.acquisition_status = attempt_status
            db.add(
                AcquisitionAttempt(
                    dataset_id=dataset_row.id,
                    source_id=ds.id,
                    attempted_at=now,
                    completed_at=run.completed_at,
                    attempt_mode="offline_bulk" if file_checksums else "health_probe",
                    status=attempt_status,
                    target_url=dataset_row.dataset_url,
                    local_file_path=primary_file,
                    sha256_checksum=primary_sha,
                    is_duplicate_download=is_dup_checksum,
                    error_summary=run.error_message,
                    diagnostics_json={
                        "fetched": len(res.records),
                        "accepted": accepted,
                        "quarantined": quarantined,
                        "deduplicated": deduped,
                    },
                )
            )

        results.append(
            {
                "source": conn.slug,
                "status": res.connection_status,
                "fetched": len(res.records),
                "accepted": accepted,
                "quarantined": quarantined,
                "deduplicated": deduped,
                "error": run.error_message,
            }
        )

    db.commit()
    return results
