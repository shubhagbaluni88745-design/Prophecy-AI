"""Phase D3.9 Stage 2 — Verified Property-Level Ingestion, Provenance, Quarantine, Preview-Confirm & Readiness Tests."""

from datetime import date
import io
import json
from pathlib import Path
import zipfile

from fastapi.testclient import TestClient
import pytest

from backend.app.db.models import (
    City,
    DataQualityResult,
    DataSource,
    AcquisitionAttempt,
    IngestionRun,
    Locality,
    MarketObservation,
    OfficialDataset,
    PropertyListing,
    QuarantinedRecord,
    RentalObservation,
    Transaction,
)
from backend.app.db.session import SessionLocal
from data_engine.pipeline.d3_readiness import (
    BackfillRequest,
    compute_d3_geographic_and_state_coverage,
    run_controlled_backfill,
)
from data_engine.pipeline.manual_import import execute_manual_official_import, preview_manual_dataset_import
from data_engine.pipeline.trust_report import compute_data_trust_and_provenance_report


def _build_minimal_xlsx(path: Path, headers: list[str], rows: list[list[str]]) -> None:
    """Writes a minimal dependency-free .xlsx workbook for isolated parser testing."""
    def _col(idx: int) -> str:
        return chr(ord("A") + idx)

    sheet_rows = []
    for r_i, vals in enumerate([headers] + rows, start=1):
        cells = []
        for c_i, val in enumerate(vals):
            cells.append(f'<c r="{_col(c_i)}{r_i}" t="inlineStr"><is><t>{val}</t></is></c>')
        sheet_rows.append(f'<row r="{r_i}">{"".join(cells)}</row>')

    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(sheet_rows)}</sheetData></worksheet>'
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>'
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)


def _auth_header(client: TestClient, email: str, password: str) -> dict[str, str]:
    tok = client.post("/api/v1/auth/login", json={"email": email, "password": password}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_d3_9_register_authorized_dataset_rbac_and_licence_guard(client: TestClient):
    analyst_h = _auth_header(client, "analyst@prophecy.ai", "ProphecyAnalyst!2026")
    admin_h = _auth_header(client, "admin@prophecy.ai", "ProphecyAdmin!2026")

    payload = {
        "source_slug": "licensed_listings_api",
        "dataset_key": "authorized_fixture_listings_feed",
        "title": "Authorized Partner Residential Listings Feed",
        "publisher": "Authorized PropTech Test Partner",
        "data_category": "asking_listings",
        "geographic_resolution": "locality",
        "license_name": "Authorized Partner Analytics Licence",
        "permitted_use": "Internal valuation & analytics under partner contract.",
        "attribution_text": "Source: Authorized PropTech Test Partner",
        "license_status": "verified",
        "approved_for_ingestion": True,
    }
    try:
        # Viewer/analyst blocked from admin-only dataset authorization
        assert client.post("/api/v1/system/official-datasets/register-authorized", json=payload, headers=analyst_h).status_code == 403

        # Admin blocked from approving a restricted licence
        bad_payload = {**payload, "dataset_key": "restricted_bad", "license_status": "restricted", "approved_for_ingestion": True}
        assert client.post("/api/v1/system/official-datasets/register-authorized", json=bad_payload, headers=admin_h).status_code == 400

        res = client.post("/api/v1/system/official-datasets/register-authorized", json=payload, headers=admin_h)
        assert res.status_code == 200
        # Registering operator metadata stays pending_review & unapproved until explicit review
        assert res.json()["approved_for_ingestion"] is False
        assert res.json()["authorization_review_status"] == "pending_review"
        assert res.json()["data_category"] == "asking_listings"

        rev = client.post(
            "/api/v1/system/official-datasets/authorized_fixture_listings_feed/review-authorization",
            json={
                "decision": "approve",
                "allow_storage": True,
                "allow_commercial_use": False,
                "evidence_reference": "Signed Partner Agreement D39-AUTH-2026 Clause 4",
                "review_notes": "Admin verified internal analytics storage licence; commercial resale prohibited.",
            },
            headers=admin_h,
        )
        assert rev.status_code == 200
        assert rev.json()["approved_for_ingestion"] is True
        assert rev.json()["allow_storage"] is True
        assert rev.json()["allow_commercial_use"] is False
    finally:
        with SessionLocal() as db:
            db.query(OfficialDataset).filter(OfficialDataset.dataset_key == "authorized_fixture_listings_feed").delete()
            db.commit()


def test_d3_9_preview_confirm_and_all_four_property_pathways(client: TestClient, tmp_path: Path):
    admin_h = _auth_header(client, "admin@prophecy.ai", "ProphecyAdmin!2026")
    analyst_h = _auth_header(client, "analyst@prophecy.ai", "ProphecyAnalyst!2026")

    uploaded_file: Path | None = None
    with SessionLocal() as db:
        noida = db.query(City).filter(City.name == "Noida").first()
        sec62 = db.query(Locality).filter(Locality.city_id == noida.id).first()
        assert sec62 is not None
        loc_name = sec62.name
        base_listings_cnt = db.query(PropertyListing).count()
        base_quar_cnt = db.query(QuarantinedRecord).count()
        base_dqr_cnt = db.query(DataQualityResult).count()
        base_run_cnt = db.query(IngestionRun).count()
        src_obj = db.query(DataSource).filter(DataSource.slug == "licensed_listings_api").first()
        orig_src_state = (
            src_obj.connection_status,
            src_obj.verification_status,
            src_obj.is_configured,
            src_obj.last_success_at,
        )

    try:
        # Authorize a test-only listings dataset via API
        reg_res = client.post(
            "/api/v1/system/official-datasets/register-authorized",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": "authorized_test_listings_d39",
                "title": "D3.9 Isolated Test Listings Feed",
                "publisher": "Isolated Test Fixture Partner",
                "data_category": "asking_listings",
                "geographic_resolution": "locality",
                "license_name": "Authorized Test Licence",
                "permitted_use": "Automated test verification only",
                "attribution_text": "Test Fixture Attribution",
                "license_status": "verified",
                "approved_for_ingestion": False,
            },
            headers=admin_h,
        )
        assert reg_res.status_code == 200
        assert reg_res.json()["approved_for_ingestion"] is False

        rev_res = client.post(
            "/api/v1/system/official-datasets/authorized_test_listings_d39/review-authorization",
            json={
                "decision": "approve",
                "allow_storage": True,
                "allow_commercial_use": False,
                "evidence_reference": "Test Fixture Authorization Contract D39-01",
                "review_notes": "Approved storage-only automated E2E fixture verification.",
            },
            headers=admin_h,
        )
        assert rev_res.status_code == 200
        assert rev_res.json()["approved_for_ingestion"] is True

        # 1. PropertyListing CSV upload -> Preview (must NOT write DB rows!) -> Tamper blocked -> Confirm
        csv_body = (
            "source_record_id,city,district,locality,property_type,asking_price_inr,built_up_area_sqft,carpet_area_sqft,bedrooms,event_timestamp,source_reference,is_synthetic,data_origin\n"
            f"LST-D39-01,Noida,Gautam Buddha Nagar,{loc_name},apartment,12000000,1200,980,3,2026-11-15,partner:feed:01,false,authorized_partner_csv\n"
            f"LST-D39-DUP,Noida,Gautam Buddha Nagar,{loc_name},apartment,12000000,1200,980,3,2026-11-16,partner:feed:01,false,authorized_partner_csv\n"
            f"LST-D39-SYN,Noida,Gautam Buddha Nagar,{loc_name},apartment,14000000,1400,1100,3,2026-11-16,partner:feed:02,true,synthetic_demo\n"
            f"LST-D39-NOPROV,Noida,Gautam Buddha Nagar,{loc_name},apartment,14000000,1400,1100,3,2026-11-16,,false,authorized_partner_csv\n"
            "LST-D39-BADLOC,Noida,Gautam Buddha Nagar,NonExistentSector999,apartment,14000000,1400,1100,3,2026-11-16,partner:feed:03,false,authorized_partner_csv\n"
            f"LST-D39-DISTBAD,Noida,Pune District,{loc_name},apartment,14000000,1400,1100,3,2026-11-16,partner:feed:04,false,authorized_partner_csv\n"
        )
        prev_res = client.post(
            "/api/v1/system/d3/manual-import/preview",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": "authorized_test_listings_d39",
                "dataset_type": "property_listing",
                "file_name": "d39_listings.csv",
                "file_content": csv_body,
            },
            headers=analyst_h,
        )
        assert prev_res.status_code == 200
        prev = prev_res.json()
        if prev.get("file_path"):
            uploaded_file = Path(prev["file_path"])
        assert prev["outcome_status"] == "preview_ready"
        assert prev["estimated_accepted"] == 1
        assert prev["estimated_deduplicated"] == 1
        assert prev["estimated_quarantined"] == 4
        assert prev["requires_confirmation"] is True
        assert prev["preview_token"]

        # Confirm zero permanent rows written during preview
        with SessionLocal() as db:
            assert db.query(PropertyListing).count() == base_listings_cnt
            assert db.query(QuarantinedRecord).count() == base_quar_cnt

        # Missing/invalid token must be refused before ingestion
        bad_confirm = client.post(
            "/api/v1/system/d3/manual-import/confirm",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": "authorized_test_listings_d39",
                "dataset_type": "property_listing",
                "file_path": prev["file_path"],
                "confirmed": True,
                "preview_token": "0" * 64,
            },
            headers=analyst_h,
        )
        assert bad_confirm.status_code == 400

        # Valid confirmation executes ingestion
        conf_res = client.post(
            "/api/v1/system/d3/manual-import/confirm",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": "authorized_test_listings_d39",
                "dataset_type": "property_listing",
                "file_path": prev["file_path"],
                "confirmed": True,
                "preview_token": prev["preview_token"],
            },
            headers=analyst_h,
        )
        assert conf_res.status_code == 200
        conf = conf_res.json()
        assert conf["outcome_status"] == "partial_success"
        assert conf["records_accepted"] == 1
        assert conf["records_deduplicated"] == 1
        assert conf["records_quarantined"] == 4

        # Replaying the exact same single-use preview_token must be refused (400)
        replay_res = client.post(
            "/api/v1/system/d3/manual-import/confirm",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": "authorized_test_listings_d39",
                "dataset_type": "property_listing",
                "file_path": prev["file_path"],
                "confirmed": True,
                "preview_token": prev["preview_token"],
            },
            headers=analyst_h,
        )
        assert replay_res.status_code == 400

        # Obtaining a fresh preview token and confirming identical file deduplicates cleanly without duplicates
        prev_rep = client.post(
            "/api/v1/system/d3/manual-import/preview",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": "authorized_test_listings_d39",
                "dataset_type": "property_listing",
                "file_path": prev["file_path"],
            },
            headers=analyst_h,
        )
        assert prev_rep.status_code == 200
        rep_tok = prev_rep.json()["preview_token"]
        rep_res = client.post(
            "/api/v1/system/d3/manual-import/confirm",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": "authorized_test_listings_d39",
                "dataset_type": "property_listing",
                "file_path": prev["file_path"],
                "confirmed": True,
                "preview_token": rep_tok,
            },
            headers=analyst_h,
        )
        assert rep_res.status_code == 200
        assert rep_res.json()["records_accepted"] == 0
        assert rep_res.json()["records_deduplicated"] >= 1

        # Conflicting source_record_id is quarantined without overwriting
        conflict_csv = tmp_path / "listings_conflict.csv"
        conflict_csv.write_text(
            "source_record_id,city,locality,property_type,asking_price_inr,built_up_area_sqft,bedrooms,event_timestamp,source_reference\n"
            f"LST-D39-01,Noida,{loc_name},apartment,19500000,1200,3,2026-11-20,partner:feed:conflict\n",
            encoding="utf-8",
        )
        with SessionLocal() as db:
            c_res = execute_manual_official_import(
                db,
                source_slug="licensed_listings_api",
                dataset_key="authorized_test_listings_d39",
                dataset_type="property_listing",
                file_path=conflict_csv,
                is_fixture=True,
            )
            assert c_res["records_accepted"] == 0
            assert c_res["records_conflicting"] == 1
            assert c_res["records_quarantined"] == 1

            # 2. XLSX PropertyListing ingestion + unlicensed gate rejection
            xlsx_path = tmp_path / "listings.xlsx"
            _build_minimal_xlsx(
                xlsx_path,
                ["source_record_id", "city", "locality", "property_type", "asking_price_inr", "built_up_area_sqft", "bedrooms", "event_timestamp", "source_reference"],
                [["LST-XLSX-01", "Noida", loc_name, "apartment", "10800000", "1100", "2", "2026-11-18", "xlsx:test:01"]],
            )
            x_res = run_controlled_backfill(
                db,
                BackfillRequest(
                    dataset_key="authorized_test_listings_d39",
                    dataset_type="property_listing",
                    local_file_path=xlsx_path,
                    is_fixture=True,
                ),
            )
            assert x_res["accepted"] == 1

            # Unlicensed default dataset blocked strictly when is_fixture=False
            blocked = run_controlled_backfill(
                db,
                BackfillRequest(
                    dataset_key="licensed_residential_listings_and_rentals",
                    dataset_type="property_listing",
                    local_file_path=xlsx_path,
                    is_fixture=False,
                ),
            )
            assert blocked["status"] == "licence_review_required"
            assert blocked["accepted"] == 0

            # 3. Transaction JSON pathway + intra-batch duplicate + bad bounds quarantine
            tx_json = tmp_path / "transactions.json"
            tx_json.write_text(
                json.dumps(
                    [
                        {
                            "source_record_id": "DEED-01",
                            "city": "Noida",
                            "locality": loc_name,
                            "property_type": "apartment",
                            "registered_price_inr": 11500000,
                            "built_up_area_sqft": 1150,
                            "registration_date": "2026-10-15",
                            "source_reference": "igr:extract:deed01",
                        },
                        {
                            "source_record_id": "DEED-01",
                            "city": "Noida",
                            "locality": loc_name,
                            "property_type": "apartment",
                            "registered_price_inr": 11500000,
                            "built_up_area_sqft": 1150,
                            "registration_date": "2026-10-15",
                            "source_reference": "igr:extract:deed01",
                        },
                        {
                            "source_record_id": "DEED-BADPRICE",
                            "city": "Noida",
                            "locality": loc_name,
                            "property_type": "apartment",
                            "registered_price_inr": 50000,
                            "built_up_area_sqft": 1200,
                            "registration_date": "2026-10-15",
                            "source_reference": "igr:extract:bad",
                        },
                    ]
                ),
                encoding="utf-8",
            )
            tx_res = run_controlled_backfill(
                db,
                BackfillRequest(
                    dataset_key="authorized_test_listings_d39",
                    dataset_type="transaction",
                    local_file_path=tx_json,
                    is_fixture=True,
                ),
            )
            assert tx_res["accepted"] == 1
            assert tx_res["deduplicated"] == 1
            assert tx_res["quarantined"] == 1

            # 4. MarketObservation CSV pathway + conflict protection
            mo_csv = tmp_path / "market_obs.csv"
            mo_csv.write_text(
                "city,locality,property_category,observation_type,period_date,median_price_sqft_inr,p25_price_sqft_inr,p75_price_sqft_inr,listing_count,source_reference\n"
                f"Noida,{loc_name},apartment,asking_price,2026-11-01,10500,9800,11400,24,partner:mo:01\n"
                f"Noida,{loc_name},apartment,asking_price,2026-11-01,12900,11000,13500,24,partner:mo:01\n",
                encoding="utf-8",
            )
            mo_res = run_controlled_backfill(
                db,
                BackfillRequest(
                    dataset_key="authorized_test_listings_d39",
                    dataset_type="market_observation",
                    local_file_path=mo_csv,
                    is_fixture=True,
                ),
            )
            assert mo_res["accepted"] == 1
            assert mo_res["conflicting"] == 1

            # 5. RentalObservation JSON pathway
            rent_json = tmp_path / "rentals.json"
            rent_json.write_text(
                json.dumps(
                    [
                        {
                            "city": "Noida",
                            "locality": loc_name,
                            "observation_type": "rental_asking",
                            "period_date": "2026-11-01",
                            "monthly_rent_inr": 32000,
                            "rent_per_sqft_inr": 26.5,
                            "sample_count": 15,
                            "source_reference": "partner:rent:01",
                        },
                        {
                            "city": "Noida",
                            "locality": "UnknownLocXYZ",
                            "observation_type": "rental_asking",
                            "period_date": "2026-11-01",
                            "monthly_rent_inr": 25000,
                            "source_reference": "partner:rent:bad",
                        },
                    ]
                ),
                encoding="utf-8",
            )
            re_res = run_controlled_backfill(
                db,
                BackfillRequest(
                    dataset_key="authorized_test_listings_d39",
                    dataset_type="rental_observation",
                    local_file_path=rent_json,
                    is_fixture=True,
                ),
            )
            assert re_res["accepted"] == 1
            assert re_res["quarantined"] == 1

            # 6. Model readiness thresholds stay protected (<100 verified obs & <24 months -> 0 ready cities!)
            geo_cov = compute_d3_geographic_and_state_coverage(db)
            assert geo_cov["summary"]["cities_ready_for_real_data_training"] == 0
            assert geo_cov["summary"]["training_thresholds"]["min_verified_unit_observations"] == 100
            assert geo_cov["summary"]["training_thresholds"]["min_continuous_verified_months"] == 24

            # Verify A-G trust report inventory exposes all 4 tables + quarantined counts
            trust = compute_data_trust_and_provenance_report(db)
            inv = trust["inventory"]
            assert "verified_market_observations" in inv
            assert "verified_rental_observations" in inv
            assert "verified_transactions" in inv
    finally:
        if uploaded_file and uploaded_file.exists():
            uploaded_file.unlink()
        with SessionLocal() as db:
            src_obj = db.query(DataSource).filter(DataSource.slug == "licensed_listings_api").first()
            if src_obj:
                db.query(PropertyListing).filter(PropertyListing.source_id == src_obj.id).delete()
                db.query(Transaction).filter(Transaction.source_id == src_obj.id).delete()
                db.query(MarketObservation).filter(MarketObservation.source_id == src_obj.id).delete()
                db.query(RentalObservation).filter(RentalObservation.source_id == src_obj.id).delete()
                ds_t = db.query(OfficialDataset).filter(OfficialDataset.dataset_key == "authorized_test_listings_d39").first()
                if ds_t:
                    db.query(AcquisitionAttempt).filter(AcquisitionAttempt.dataset_id == ds_t.id).delete()
                    db.delete(ds_t)
                db.query(QuarantinedRecord).filter(QuarantinedRecord.source_id == src_obj.id).delete()
                db.query(DataQualityResult).filter(DataQualityResult.source_id == src_obj.id).delete()
                db.query(IngestionRun).filter(IngestionRun.source_id == src_obj.id).delete()
                src_obj.connection_status, src_obj.verification_status, src_obj.is_configured, src_obj.last_success_at = orig_src_state
                db.commit()


def test_d3_9_backfill_rollback_on_commit_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    with SessionLocal() as db:
        noida = db.query(City).filter(City.name == "Noida").first()
        sec62 = db.query(Locality).filter(Locality.city_id == noida.id).first()
        before_tx = db.query(Transaction).count()

        tx_csv = tmp_path / "tx_rollback.csv"
        tx_csv.write_text(
            "source_record_id,city,locality,property_type,registered_price_inr,built_up_area_sqft,registration_date,source_reference\n"
            f"TX-RB-01,Noida,{sec62.name},apartment,11000000,1100,2026-10-15,igr:rb:01\n",
            encoding="utf-8",
        )

        orig_commit = db.commit
        call_n = {"n": 0}

        def _fail_once():
            call_n["n"] += 1
            if call_n["n"] == 2:
                raise RuntimeError("Simulated DB failure on batch commit")
            orig_commit()

        monkeypatch.setattr(db, "commit", _fail_once)
        with pytest.raises(RuntimeError, match="Simulated DB failure"):
            run_controlled_backfill(
                db,
                BackfillRequest(
                    dataset_key="licensed_residential_listings_and_rentals",
                    dataset_type="transaction",
                    local_file_path=tx_csv,
                    is_fixture=True,
                ),
            )
        assert db.query(Transaction).count() == before_tx
        latest_run = db.query(IngestionRun).order_by(IngestionRun.id.desc()).first()
        assert latest_run is not None
        assert latest_run.status == "failed_rolled_back"
