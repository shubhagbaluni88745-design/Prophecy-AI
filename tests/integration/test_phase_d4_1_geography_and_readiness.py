"""Phase D4.1 — Mumbai/Thane Geography Hygiene, Cross-City Guard, News Classification & Readiness Tests."""

from __future__ import annotations

import os
from pathlib import Path
import sqlite3
import subprocess
import sys

from data_engine.connectors.indian_sources import NewsRSSConnector
from data_engine.pipeline.d3_readiness import (
    MIN_CONTINUOUS_VERIFIED_MONTHS,
    MIN_VERIFIED_UNIT_OBSERVATIONS,
    BackfillRequest,
    compute_d3_geographic_and_state_coverage,
    run_controlled_backfill,
)
from data_engine.pipeline.demo_generator import seed_geography_and_sources
from backend.app.db.models import (
    City,
    DataQualityResult,
    DataSource,
    IngestionRun,
    Locality,
    OfficialDataset,
    PropertyListing,
    QuarantinedRecord,
)
from backend.app.db.session import SessionLocal


def test_d4_1_mumbai_thane_locality_mapping_and_idempotent_seeder():
    with SessionLocal() as db:
        mumbai = db.query(City).filter(City.name == "Mumbai").one()
        thane = db.query(City).filter(City.name == "Thane").one()

        assert mumbai.district_name == "Mumbai City / Mumbai Suburban"
        assert thane.district_name == "Thane"

        mumbai_locs = {loc.name: loc for loc in db.query(Locality).filter(Locality.city_id == mumbai.id).all()}
        thane_locs = {loc.name: loc for loc in db.query(Locality).filter(Locality.city_id == thane.id).all()}

        assert "Bandra West" in mumbai_locs
        assert "Thane West" not in mumbai_locs
        assert "Thane West" in thane_locs
        assert thane_locs["Thane West"].pin_code == "400601"

        # Re-running idempotent seeder must never duplicate Thane West under Mumbai
        seed_geography_and_sources(db)
        mumbai_locs_after = {loc.name for loc in db.query(Locality).filter(Locality.city_id == mumbai.id).all()}
        assert "Thane West" not in mumbai_locs_after
        assert db.query(Locality).filter(Locality.name == "Thane West").count() == 1


def test_d4_1_alembic_migration_preserves_historical_records_and_reverts_cleanly(tmp_path: Path):
    db_path = tmp_path / "d4_1_alembic.db"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"

    # Build schema up to f0a1b2c3d4e5 (pre-D4.1)
    r1 = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "f0a1b2c3d4e5"], env=env, capture_output=True, text=True)
    assert r1.returncode == 0, r1.stderr

    # Seed a legacy misplaced Thane West row under Mumbai with 4 historical market_observations
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            "INSERT INTO states (id, name, code, region, is_union_territory, created_at) "
            "VALUES (1, 'Maharashtra', 'MH', 'West', 0, CURRENT_TIMESTAMP)"
        )
        conn.execute(
            "INSERT INTO districts (id, state_id, name, created_at) "
            "VALUES (7, 1, 'Mumbai City / Mumbai Suburban', CURRENT_TIMESTAMP), (15, 1, 'Thane', CURRENT_TIMESTAMP)"
        )
        conn.execute(
            "INSERT INTO cities (id, state_id, district_id, name, district_name, region, city_group, tier, latitude, longitude, is_pilot, data_availability_status, data_coverage_score, real_data_coverage_score, forecast_available, created_at) "
            "VALUES "
            "(6, 1, 7, 'Mumbai', 'Mumbai City / Mumbai Suburban', 'West', 'Metro', 'Tier 1', 19.076, 72.8777, 1, 'partial_data_available', 0.3, 0.0, 0, CURRENT_TIMESTAMP), "
            "(28, 1, 15, 'Thane', 'Thane', 'West', 'MMR', 'Tier 2', 19.2183, 72.9781, 0, 'data_collection_pending', 0.0, 0.0, 0, CURRENT_TIMESTAMP)"
        )
        conn.execute(
            "INSERT INTO localities (id, city_id, name, pin_code, zone, latitude, longitude, data_availability_status, data_coverage_score, created_at) "
            "VALUES (21, 6, 'Thane West', '400601', 'MMR Thane', 19.2183, 72.9781, 'partial_data_available', 0.35, CURRENT_TIMESTAMP)"
        )
        conn.execute(
            "INSERT INTO data_sources (id, name, slug, category, base_url, connector_type, connection_status, verification_status, expected_cadence_hours, auth_required, is_configured, robots_respected, license_notes, created_at) "
            "VALUES (1, 'Synthetic Demo', 'synthetic_demo_engine', 'synthetic_demonstration', 'internal://synthetic-demo', 'synthetic_generator', 'demonstration_mode', 'synthetic_baseline', 24, 0, 1, 1, 'Synthetic test data', CURRENT_TIMESTAMP)"
        )
        for idx in range(4):
            conn.execute(
                "INSERT INTO market_observations (locality_id, city_id, source_id, property_category, observation_type, period_date, median_price_sqft_inr, listing_count, transaction_count, validation_status, is_synthetic, verification_status, data_origin, collection_timestamp) "
                "VALUES (21, 6, 1, 'apartment', 'median_price_sqft', ?, ?, 10, 5, 'passed', 1, 'synthetic_baseline', 'synthetic_demo', CURRENT_TIMESTAMP)",
                (f"2026-0{idx + 1}-01", 18000.0 + idx * 100.0),
            )
        conn.commit()
    finally:
        conn.close()

    # Upgrade to D4.1 head -> reassigns Thane West to city_id=28, preserves all 4 observations, logs audit row
    r2 = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], env=env, capture_output=True, text=True)
    assert r2.returncode == 0, r2.stderr

    conn = sqlite3.connect(str(db_path))
    try:
        rev = conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        loc_city = conn.execute("SELECT city_id FROM localities WHERE id = 21").fetchone()[0]
        obs_rows = conn.execute("SELECT city_id, COUNT(*) FROM market_observations WHERE locality_id = 21 GROUP BY city_id").fetchall()
        audit = conn.execute("SELECT action, resource FROM audit_logs WHERE action = 'd4_1_mumbai_thane_locality_fix'").fetchone()
    finally:
        conn.close()

    assert rev == "f1a2b3c4d5e6"
    assert loc_city == 28
    assert obs_rows == [(28, 4)]
    assert audit == ("d4_1_mumbai_thane_locality_fix", "localities:21")

    # Downgrade back to f0a1b2c3d4e5 -> restores city_id=6 cleanly without data loss
    r3 = subprocess.run([sys.executable, "-m", "alembic", "downgrade", "f0a1b2c3d4e5"], env=env, capture_output=True, text=True)
    assert r3.returncode == 0, r3.stderr

    conn = sqlite3.connect(str(db_path))
    try:
        loc_city_back = conn.execute("SELECT city_id FROM localities WHERE id = 21").fetchone()[0]
        obs_back = conn.execute("SELECT city_id, COUNT(*) FROM market_observations WHERE locality_id = 21 GROUP BY city_id").fetchall()
    finally:
        conn.close()
    assert loc_city_back == 6
    assert obs_back == [(6, 4)]


def test_d4_1_cross_city_locality_and_district_contamination_quarantined(tmp_path: Path):
    csv_path = tmp_path / "mmr_cross_city_guard.csv"
    csv_path.write_text(
        "source_record_id,city,district_name,locality,property_type,asking_price_inr,built_up_area_sqft,bedrooms,event_timestamp,source_reference\n"
        "MMR-BAD-01,Mumbai,,Thane West,apartment,18500000,1000,2,2026-11-10,partner:test:01\n"
        "MMR-BAD-02,Mumbai,Thane,Bandra West,apartment,54000000,1000,2,2026-11-10,partner:test:02\n"
        "MMR-BAD-03,Thane,,Bandra West,apartment,54000000,1000,2,2026-11-10,partner:test:03\n"
        "MMR-OK-01,Thane,Thane,Thane West,apartment,18500000,1000,2,2026-11-10,partner:test:04\n",
        encoding="utf-8",
    )

    dataset_key = "d4_1_cross_city_guard_fixture"
    run_id = None
    with SessionLocal() as db:
        src = db.query(DataSource).filter(DataSource.slug == "licensed_listings_api").one()
        ds = OfficialDataset(
            source_id=src.id,
            dataset_key=dataset_key,
            title="D4.1 Cross-City Guard Test Fixture",
            publisher="Test Fixture",
            dataset_url="https://example.invalid/d4_1_fixture",
            source_classification="licensed_partner",
            data_category="asking_listings",
            geographic_resolution="locality",
            license_name="Fixture Licence",
            permitted_use="Automated test execution only.",
            attribution_text="Test Fixture",
            license_status="verified",
            approved_for_ingestion=True,
            authorization_review_status="approved",
            allow_storage=True,
            allow_commercial_use=False,
        )
        db.add(ds)
        db.commit()
        db.refresh(ds)

        try:
            res = run_controlled_backfill(
                db,
                BackfillRequest(
                    dataset_key=dataset_key,
                    dataset_type="property_listing",
                    local_file_path=csv_path,
                    is_fixture=True,
                ),
            )
            run_id = res.get("ingestion_run_id") or res.get("run_id")
            if run_id is None:
                latest_run = (
                    db.query(IngestionRun)
                    .filter(IngestionRun.source_id == src.id)
                    .order_by(IngestionRun.id.desc())
                    .first()
                )
                run_id = latest_run.id if latest_run else None
            assert res["accepted"] == 1
            assert res["quarantined"] == 3

            q_rows = db.query(QuarantinedRecord).filter(QuarantinedRecord.ingestion_run_id == run_id).all()
            reasons = [q.rejection_reason for q in q_rows]
            assert any("Thane West" in r and "Mumbai" in r for r in reasons)
            assert any("District 'Thane'" in r and "Mumbai" in r for r in reasons)
            assert any("Bandra West" in r and "Thane" in r for r in reasons)
        finally:
            db.query(PropertyListing).filter(
                PropertyListing.source_id == src.id,
                PropertyListing.source_record_id == "MMR-OK-01",
            ).delete(synchronize_session=False)
            if run_id is not None:
                db.query(DataQualityResult).filter(DataQualityResult.ingestion_run_id == run_id).delete()
                db.query(QuarantinedRecord).filter(QuarantinedRecord.ingestion_run_id == run_id).delete()
                db.query(IngestionRun).filter(IngestionRun.id == run_id).delete()
            db.query(OfficialDataset).filter(OfficialDataset.id == ds.id).delete()
            db.commit()


def test_d4_1_news_connector_does_not_misclassify_thane_or_navi_mumbai_as_mumbai():
    conn = NewsRSSConnector()
    assert conn._classify_location("New metro station opens in Thane West") == "Thane"
    assert conn._classify_location("Kharghar Navi Mumbai housing demand expands") == "Navi Mumbai"
    assert conn._classify_location("Bandra West luxury apartment registrations rise") == "Mumbai"


def test_d4_1_readiness_thresholds_and_mumbai_status_remain_strict():
    assert MIN_VERIFIED_UNIT_OBSERVATIONS == 100
    assert MIN_CONTINUOUS_VERIFIED_MONTHS == 24

    with SessionLocal() as db:
        cov = compute_d3_geographic_and_state_coverage(db)
        by_city = {row["city_name"]: row for row in cov["cities"]}

        mumbai = by_city["Mumbai"]
        thane = by_city["Thane"]

        mumbai_unit_obs = mumbai["verified_listings"] + mumbai["verified_transactions"] + mumbai["verified_rentals"]
        thane_unit_obs = thane["verified_listings"] + thane["verified_transactions"] + thane["verified_rentals"]

        assert mumbai_unit_obs == 0
        assert mumbai["historical_months_verified"] == 0
        assert mumbai["real_data_training_ready"] is False
        assert mumbai["training_eligibility_status"] == "NOT_READY_SYNTHETIC_DEMO_ONLY"

        assert thane_unit_obs == 0
        assert thane["historical_months_verified"] == 0
        assert thane["real_data_training_ready"] is False
