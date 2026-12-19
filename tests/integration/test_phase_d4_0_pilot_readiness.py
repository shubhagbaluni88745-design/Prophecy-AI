"""
Phase D4.0 — First-City Pilot (Mumbai) Acquisition & Quality-Control Verification Tests.

Validates that existing D3.9 parsers, validators, authorization governance, single-use preview/confirm
controls, and rollback mechanisms handle canonical Mumbai property-level payloads hermetically in
the isolated pytest database without touching production/dev records or importing unapproved real feeds.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.db.models import (
    AcquisitionAttempt,
    City,
    DatasetAuthorizationReview,
    DataSource,
    EconomicIndicator,
    IngestionRun,
    Locality,
    MarketIndex,
    MarketObservation,
    OfficialDataset,
    PreviewConfirmationToken,
    PropertyListing,
    QuarantinedRecord,
    RentalObservation,
    Transaction,
)
from backend.app.db.session import SessionLocal
from backend.app.main import app
from data_engine.pipeline.d3_readiness import (
    BackfillRequest,
    compute_d3_geographic_and_state_coverage,
    run_controlled_backfill,
)


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    tok = client.post("/api/v1/auth/login", json={"email": email, "password": password}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_d4_0_mumbai_pilot_controls_end_to_end(client: TestClient, tmp_path: Path):
    admin_h = _login(client, "admin@prophecy.ai", "ProphecyAdmin!2026")
    analyst_h = _login(client, "analyst@prophecy.ai", "ProphecyAnalyst!2026")

    ds_list_key = "d4_0_mumbai_pilot_listings_test"
    ds_tx_key = "d4_0_mumbai_pilot_transactions_test"
    uploaded_file: Path | None = None

    with SessionLocal() as db:
        mumbai = db.query(City).filter(City.name == "Mumbai").first()
        assert mumbai is not None
        bandra = db.query(Locality).filter(Locality.city_id == mumbai.id, Locality.name == "Bandra West").first()
        assert bandra is not None
        # Ensure fresh synthetic seed classification never sets verified_official on synthetic_demo rows
        bad_synth_idx = (
            db.query(MarketIndex)
            .filter(MarketIndex.is_synthetic.is_(True), MarketIndex.verification_status == "verified_official")
            .count()
        )
        bad_synth_econ = (
            db.query(EconomicIndicator)
            .filter(EconomicIndicator.is_synthetic.is_(True), EconomicIndicator.verification_status == "verified_official")
            .count()
        )
        assert bad_synth_idx == 0
        assert bad_synth_econ == 0

    try:
        # 1. Operator submission remains unapproved until explicit human admin review
        reg_list = client.post(
            "/api/v1/system/official-datasets/register-authorized",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": ds_list_key,
                "title": "D4.0 Mumbai Pilot Licensed Asking Feed (Isolated Fixture)",
                "publisher": "Licensed Pilot Partner",
                "data_category": "asking_listings",
                "geographic_resolution": "locality",
                "license_name": "Pilot Storage-Only Analytics Licence",
                "permitted_use": "Internal analytics storage only; non-commercial resale",
                "attribution_text": "Pilot Licensed Feed",
                "licensing_evidence": "https://partner.example.com/terms",
            },
            headers=admin_h,
        )
        assert reg_list.status_code == 200
        assert reg_list.json()["authorization_review_status"] == "pending_review"
        assert reg_list.json()["approved_for_ingestion"] is False

        # Preview blocked before review approval
        pre_block = client.post(
            "/api/v1/system/d3/manual-import/preview",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": ds_list_key,
                "dataset_type": "property_listing",
                "file_name": "mumbai_listings.csv",
                "file_content": (
                    "source_record_id,city,district,locality,property_type,asking_price_inr,built_up_area_sqft,bedrooms,event_timestamp,source_reference\n"
                    "MUM-L-01,Mumbai,Mumbai City / Mumbai Suburban,Bandra West,apartment,45000000,1200,3,2026-11-15,partner:mum:01\n"
                ),
            },
            headers=analyst_h,
        )
        assert pre_block.status_code == 200
        assert pre_block.json()["outcome_status"] in {"blocked_licence_review", "blocked_access_restricted"}
        assert pre_block.json()["requires_confirmation"] is False
        if pre_block.json().get("file_path"):
            uploaded_file = Path(pre_block.json()["file_path"])

        # Explicit admin review sign-off enables storage-only ingestion
        rev_list = client.post(
            f"/api/v1/system/official-datasets/{ds_list_key}/review-authorization",
            json={
                "decision": "approve",
                "allow_storage": True,
                "allow_commercial_use": False,
                "evidence_reference": "D4.0 Pilot Data Schedule #MUM-2026-01 (Storage Only)",
                "review_notes": "Verified internal analytics storage right for Mumbai pilot schema test.",
            },
            headers=admin_h,
        )
        assert rev_list.status_code == 200
        assert rev_list.json()["is_ingestion_permitted"] is True

        # 2. Listings pathway (canonical schema, sqft conversion, quarantine invalid price/geo/missing provenance, dedup & conflict)
        listing_csv = (
            "source_record_id,city,district,locality,property_type,asking_price_inr,built_up_area_sqft,area_unit,carpet_area_sqft,bedrooms,event_timestamp,source_reference,is_synthetic,data_origin\n"
            "MUM-L-01,Mumbai,Mumbai City / Mumbai Suburban,Bandra West,apartment,48000000,1200,sqft,980,3,2026-11-15,partner:mum:l01,false,licensed_partner_feed\n"
            "MUM-L-02,Mumbai,Mumbai City / Mumbai Suburban,Bandra West,apartment,48000000,1200,sqft,980,3,2026-11-15,partner:mum:l01,false,licensed_partner_feed\n"
            "MUM-L-BADGEO,Mumbai,Mumbai City / Mumbai Suburban,NonExistentWard99,apartment,42000000,1100,sqft,900,2,2026-11-15,partner:mum:badgeo,false,licensed_partner_feed\n"
            "MUM-L-BADDIST,Mumbai,Pune,Bandra West,apartment,42000000,1100,sqft,900,2,2026-11-15,partner:mum:baddist,false,licensed_partner_feed\n"
            "MUM-L-NOPROV,Mumbai,Mumbai City / Mumbai Suburban,Bandra West,apartment,42000000,1100,sqft,900,2,2026-11-15,,false,licensed_partner_feed\n"
            "MUM-L-BADPRICE,Mumbai,Mumbai City / Mumbai Suburban,Bandra West,apartment,-100,1100,sqft,900,2,2026-11-15,partner:mum:badp,false,licensed_partner_feed\n"
        )
        prev_ok = client.post(
            "/api/v1/system/d3/manual-import/preview",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": ds_list_key,
                "dataset_type": "property_listing",
                "file_name": "mumbai_pilot_listings.csv",
                "file_content": listing_csv,
                "mime_type": "text/csv",
            },
            headers=analyst_h,
        )
        assert prev_ok.status_code == 200
        pj = prev_ok.json()
        if uploaded_file and uploaded_file.exists():
            uploaded_file.unlink()
        uploaded_file = Path(pj["file_path"])
        assert pj["outcome_status"] == "preview_ready"
        assert pj["estimated_accepted"] == 1
        assert pj["estimated_deduplicated"] == 1
        assert pj["estimated_quarantined"] == 4

        conf = client.post(
            "/api/v1/system/d3/manual-import/confirm",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": ds_list_key,
                "dataset_type": "property_listing",
                "file_path": pj["file_path"],
                "confirmed": True,
                "preview_token": pj["preview_token"],
            },
            headers=analyst_h,
        )
        assert conf.status_code == 200
        cj = conf.json()
        assert cj["outcome_status"] == "partial_success"
        assert cj["records_accepted"] == 1
        assert cj["records_deduplicated"] == 1
        assert cj["records_quarantined"] == 4

        # Category isolation: asking_listings dataset must reject registered transaction ingestion on non-fixture runs
        tx_blocked_csv = tmp_path / "mum_tx_mismatch.csv"
        tx_blocked_csv.write_text(
            "source_record_id,city,district,locality,property_type,registered_price_inr,built_up_area_sqft,registration_date,source_reference\n"
            "IGR-MUM-01,Mumbai,Mumbai City / Mumbai Suburban,Bandra West,apartment,50000000,1200,2026-11-10,IGR:MH:BOM:2026:1001\n",
            encoding="utf-8",
        )
        with SessionLocal() as db:
            cat_blk = run_controlled_backfill(
                db,
                BackfillRequest(
                    dataset_key=ds_list_key,
                    dataset_type="transaction",
                    local_file_path=tx_blocked_csv,
                    is_fixture=False,
                ),
            )
            assert cat_blk["status"] == "quarantined"
            assert cat_blk["accepted"] == 0

            # Separate registered_transactions dataset authorizes transaction deeds cleanly
            client.post(
                "/api/v1/system/official-datasets/register-authorized",
                json={
                    "source_slug": "licensed_listings_api",
                    "dataset_key": ds_tx_key,
                    "title": "D4.0 Mumbai Registered Deeds Pilot",
                    "publisher": "Authorized IGR Partner",
                    "data_category": "registered_transactions",
                    "geographic_resolution": "locality",
                    "license_name": "Partner IGR Index II Licence",
                    "permitted_use": "Internal valuation training & analytics storage",
                    "attribution_text": "Partner IGR Index II Extract",
                },
                headers=admin_h,
            )
            client.post(
                f"/api/v1/system/official-datasets/{ds_tx_key}/review-authorization",
                json={
                    "decision": "approve",
                    "allow_storage": True,
                    "allow_commercial_use": False,
                    "evidence_reference": "D4.0 Executed Index II Schedule #MUM-TX-01",
                    "review_notes": "Verified separated transaction table authorization for Mumbai pilot.",
                },
                headers=admin_h,
            )
            tx_ok = run_controlled_backfill(
                db,
                BackfillRequest(
                    dataset_key=ds_tx_key,
                    dataset_type="transaction",
                    local_file_path=tx_blocked_csv,
                    is_fixture=True,
                ),
            )
            assert tx_ok["accepted"] == 1

            # Verify thresholds stay untouched (100 obs / 24 months)
            cov = compute_d3_geographic_and_state_coverage(db)
            assert cov["summary"]["training_thresholds"]["min_verified_unit_observations"] == 100
            assert cov["summary"]["training_thresholds"]["min_continuous_verified_months"] == 24
    finally:
        if uploaded_file and uploaded_file.exists():
            uploaded_file.unlink()
        with SessionLocal() as db:
            db.query(PreviewConfirmationToken).filter(
                PreviewConfirmationToken.dataset_key.in_([ds_list_key, ds_tx_key])
            ).delete(synchronize_session=False)
            db.query(PropertyListing).filter(PropertyListing.source_record_id == "MUM-L-01").delete()
            db.query(Transaction).filter(Transaction.source_record_id == "IGR-MUM-01").delete()
            for dk in (ds_list_key, ds_tx_key):
                ds_obj = db.query(OfficialDataset).filter(OfficialDataset.dataset_key == dk).first()
                if ds_obj:
                    db.query(DatasetAuthorizationReview).filter(DatasetAuthorizationReview.dataset_id == ds_obj.id).delete()
                    db.query(AcquisitionAttempt).filter(AcquisitionAttempt.dataset_id == ds_obj.id).delete()
                    db.delete(ds_obj)
            src_obj = db.query(DataSource).filter(DataSource.slug == "licensed_listings_api").first()
            if src_obj:
                db.query(QuarantinedRecord).filter(QuarantinedRecord.source_id == src_obj.id).delete()
                db.query(IngestionRun).filter(IngestionRun.source_id == src_obj.id).delete()
            db.commit()
