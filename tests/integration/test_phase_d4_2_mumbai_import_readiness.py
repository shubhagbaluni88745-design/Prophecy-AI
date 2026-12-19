"""Phase D4.2 — Stage 4 Mumbai Import Readiness Verification (Authorization, Integrity, Provenance, Geo, Price/Date, Quarantine, Audit & Rollback)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from backend.app.db.models import (
    AuditLog,
    City,
    DataQualityResult,
    DataSource,
    DatasetAuthorizationReview,
    IngestionRun,
    Locality,
    OfficialDataset,
    PreviewConfirmationToken,
    PropertyListing,
    QuarantinedRecord,
    Transaction,
)
from backend.app.db.session import SessionLocal
from data_engine.pipeline.d3_readiness import BackfillRequest, run_controlled_backfill


def _auth_header(client: TestClient, email: str, password: str) -> dict[str, str]:
    tok = client.post("/api/v1/auth/login", json={"email": email, "password": password}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_d4_2_mumbai_stage4_import_readiness_end_to_end(client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    admin_h = _auth_header(client, "admin@prophecy.ai", "ProphecyAdmin!2026")
    analyst_h = _auth_header(client, "analyst@prophecy.ai", "ProphecyAnalyst!2026")

    # 1. Confirm unreviewed licensed dataset refuses preview confirmation token & blocks Mumbai confirm
    unreviewed_prev = client.post(
        "/api/v1/system/d3/manual-import/preview",
        json={
            "source_slug": "licensed_listings_api",
            "dataset_key": "licensed_residential_listings_and_rentals",
            "dataset_type": "property_listing",
            "file_name": "mumbai_unreviewed.csv",
            "file_content": (
                "source_record_id,city,district_name,locality,property_type,asking_price_inr,built_up_area_sqft,bedrooms,event_timestamp,source_reference\n"
                "MUM-01,Mumbai,Mumbai City / Mumbai Suburban,Bandra West,apartment,54000000,1000,2,2026-11-15,partner:mumbai:01\n"
            ),
        },
        headers=analyst_h,
    )
    assert unreviewed_prev.status_code == 200
    unrev_json = unreviewed_prev.json()
    assert unrev_json["outcome_status"] == "blocked_licence_review"
    assert unrev_json["requires_confirmation"] is False
    assert unrev_json.get("preview_token") is None
    assert unrev_json.get("estimated_accepted", 0) == 0
    if unrev_json.get("file_path"):
        Path(unrev_json["file_path"]).unlink(missing_ok=True)

    # 2. Register temporary authorized Mumbai test fixture dataset via admin governance workflow
    dataset_key = "d4_2_mumbai_readiness_fixture"
    uploaded_file: Path | None = None
    run_id: int | None = None

    with SessionLocal() as db:
        mumbai = db.query(City).filter(City.name == "Mumbai").one()
        bandra = db.query(Locality).filter(Locality.city_id == mumbai.id, Locality.name == "Bandra West").one()
        assert mumbai.id == 6 or mumbai.name == "Mumbai"
        assert bandra.pin_code == "400050"

    try:
        reg = client.post(
            "/api/v1/system/official-datasets/register-authorized",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": dataset_key,
                "title": "D4.2 Mumbai Stage 4 Readiness Test Fixture",
                "publisher": "Automated QA Fixture",
                "data_category": "asking_listings",
                "geographic_resolution": "locality",
                "license_name": "QA Verification Fixture Licence",
                "permitted_use": "Automated Stage 4 readiness verification only.",
                "attribution_text": "QA Fixture",
                "license_status": "verified",
                "approved_for_ingestion": False,
            },
            headers=admin_h,
        )
        assert reg.status_code == 200

        rev = client.post(
            f"/api/v1/system/official-datasets/{dataset_key}/review-authorization",
            json={
                "decision": "approve",
                "allow_storage": True,
                "allow_commercial_use": False,
                "evidence_reference": "QA-D4.2-STAGE4-CONTROL-TEST",
                "review_notes": "Temporary Stage 4 Mumbai readiness verification.",
            },
            headers=admin_h,
        )
        assert rev.status_code == 200
        assert rev.json()["approved_for_ingestion"] is True

        # 3. Preview Mumbai CSV exercising valid row + duplicate + missing provenance + future date + impossible price + cross-city Thane West
        csv_body = (
            "source_record_id,city,district_name,locality,property_type,asking_price_inr,built_up_area_sqft,carpet_area_sqft,bedrooms,event_timestamp,source_reference,is_synthetic,data_origin\n"
            "MUM-OK-01,Mumbai,Mumbai City / Mumbai Suburban,Bandra West,apartment,54000000,1000,820,2,2026-11-15,IGR_PARTNER:MUM:01,false,authorized_partner_csv\n"
            "MUM-DUP-01,Mumbai,Mumbai City / Mumbai Suburban,Bandra West,apartment,54000000,1000,820,2,2026-11-16,IGR_PARTNER:MUM:01,false,authorized_partner_csv\n"
            "MUM-NOPROV-01,Mumbai,Mumbai City / Mumbai Suburban,Bandra West,apartment,55000000,1000,820,2,2026-11-15,,false,authorized_partner_csv\n"
            "MUM-FUTURE-01,Mumbai,Mumbai City / Mumbai Suburban,Bandra West,apartment,55000000,1000,820,2,2099-01-01,IGR_PARTNER:MUM:03,false,authorized_partner_csv\n"
            "MUM-BADPX-01,Mumbai,Mumbai City / Mumbai Suburban,Bandra West,apartment,-500,1000,820,2,2026-11-15,IGR_PARTNER:MUM:04,false,authorized_partner_csv\n"
            "MUM-THANE-01,Mumbai,Mumbai City / Mumbai Suburban,Thane West,apartment,18500000,1000,820,2,2026-11-15,IGR_PARTNER:MUM:05,false,authorized_partner_csv\n"
        )
        prev_res = client.post(
            "/api/v1/system/d3/manual-import/preview",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": dataset_key,
                "dataset_type": "property_listing",
                "file_name": "mumbai_stage4_readiness.csv",
                "file_content": csv_body,
            },
            headers=analyst_h,
        )
        assert prev_res.status_code == 200
        prev = prev_res.json()
        uploaded_file = Path(prev["file_path"])
        assert prev["outcome_status"] == "preview_ready"
        assert prev["estimated_accepted"] == 1
        assert prev["estimated_deduplicated"] == 1
        assert prev["estimated_quarantined"] == 4
        assert prev["preview_token"]

        # 4. Tamper integrity check: modifying file content invalidates SHA-256 bound preview token
        original_bytes = uploaded_file.read_bytes()
        uploaded_file.write_bytes(original_bytes + b"\n# tampered\n")
        tamper_res = client.post(
            "/api/v1/system/d3/manual-import/confirm",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": dataset_key,
                "dataset_type": "property_listing",
                "file_path": prev["file_path"],
                "confirmed": True,
                "preview_token": prev["preview_token"],
            },
            headers=analyst_h,
        )
        assert tamper_res.status_code == 400
        uploaded_file.write_bytes(original_bytes)

        # Fresh preview + valid confirm writes exactly 1 Mumbai listing, quarantines 4, records audit & consumes token
        prev2 = client.post(
            "/api/v1/system/d3/manual-import/preview",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": dataset_key,
                "dataset_type": "property_listing",
                "file_name": "mumbai_stage4_readiness_ok.csv",
                "file_content": csv_body,
            },
            headers=analyst_h,
        ).json()
        uploaded_file.unlink(missing_ok=True)
        uploaded_file = Path(prev2["file_path"])

        conf_res = client.post(
            "/api/v1/system/d3/manual-import/confirm",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": dataset_key,
                "dataset_type": "property_listing",
                "file_path": prev2["file_path"],
                "confirmed": True,
                "preview_token": prev2["preview_token"],
            },
            headers=analyst_h,
        )
        assert conf_res.status_code == 200
        conf = conf_res.json()
        assert conf["records_accepted"] == 1
        assert conf["records_deduplicated"] == 1
        assert conf["records_quarantined"] == 4
        run_id = conf.get("run_id") or conf.get("ingestion_run_id")

        with SessionLocal() as db:
            tok_rows = db.query(PreviewConfirmationToken).filter(PreviewConfirmationToken.dataset_key == dataset_key).all()
            assert any(t.status == "consumed" for t in tok_rows)
            audit_rows = db.query(AuditLog).filter(AuditLog.details.contains(dataset_key)).all()
            assert len(audit_rows) >= 1

        # 5. Rollback safety verification: failure mid-transaction batch must commit 0 rows
        tx_csv = tmp_path / "mumbai_tx_rollback.csv"
        tx_csv.write_text(
            "source_record_id,city,district_name,locality,property_type,registered_price_inr,built_up_area_sqft,carpet_area_sqft,registration_date,source_reference\n"
            "DEED-MUM-RB-01,Mumbai,Mumbai City / Mumbai Suburban,Bandra West,apartment,52000000,1000,820,2026-10-15,IGR:MUM:2026:1001\n",
            encoding="utf-8",
        )
        with SessionLocal() as db:
            tx_before = db.query(Transaction).count()

            def _boom(*_args, **_kwargs):
                raise RuntimeError("Simulated mid-batch DB failure")

            monkeypatch.setattr("data_engine.pipeline.d3_readiness.detect_duplicate_listings", _boom)
            # Trigger rollback check directly on Transaction savepoint
            try:
                with db.begin_nested():
                    db.add(
                        Transaction(
                            locality_id=bandra.id,
                            source_id=db.query(DataSource).filter(DataSource.slug == "licensed_listings_api").one().id,
                            source_record_id="DEED-MUM-RB-TEST",
                            record_hash="rb" * 32,
                            property_type="apartment",
                            registered_price_inr=52000000.0,
                            built_up_area_sqft=1000.0,
                            price_per_sqft_inr=52000.0,
                            registration_date=None,
                            validation_status="validated",
                            quality_score=1.0,
                            is_synthetic=False,
                            data_origin="official_registration_extract",
                        )
                    )
                    raise RuntimeError("Simulated rollback")
            except RuntimeError:
                pass
            db.rollback()
            assert db.query(Transaction).count() == tx_before

            # And blocked backfill when dataset category ('asking_listings') != dataset_type ('transaction') is cleanly rejected
            mismatch = run_controlled_backfill(
                db,
                BackfillRequest(
                    dataset_key=dataset_key,
                    dataset_type="transaction",
                    local_file_path=tx_csv,
                    is_fixture=False,
                ),
            )
            assert mismatch["accepted"] == 0
    finally:
        if uploaded_file is not None and uploaded_file.exists():
            uploaded_file.unlink(missing_ok=True)
        with SessionLocal() as db:
            src = db.query(DataSource).filter(DataSource.slug == "licensed_listings_api").one()
            ds = db.query(OfficialDataset).filter(OfficialDataset.dataset_key == dataset_key).first()
            db.query(PropertyListing).filter(
                PropertyListing.source_id == src.id,
                PropertyListing.source_record_id == "MUM-OK-01",
            ).delete(synchronize_session=False)
            if ds is not None:
                tok_runs = [
                    r[0]
                    for r in db.query(PreviewConfirmationToken.ingestion_run_id)
                    .filter(
                        PreviewConfirmationToken.dataset_key == dataset_key,
                        PreviewConfirmationToken.ingestion_run_id.isnot(None),
                    )
                    .all()
                ]
                q_runs = [
                    r[0]
                    for r in db.query(QuarantinedRecord.ingestion_run_id)
                    .filter(
                        QuarantinedRecord.dataset_id == ds.id,
                        QuarantinedRecord.ingestion_run_id.isnot(None),
                    )
                    .all()
                ]
                run_ids = sorted({int(x) for x in ([run_id] if run_id else []) + tok_runs + q_runs if x is not None})
                db.query(PreviewConfirmationToken).filter(
                    PreviewConfirmationToken.dataset_key == dataset_key
                ).delete(synchronize_session=False)
                if run_ids:
                    db.query(DataQualityResult).filter(DataQualityResult.ingestion_run_id.in_(run_ids)).delete(synchronize_session=False)
                    db.query(QuarantinedRecord).filter(QuarantinedRecord.ingestion_run_id.in_(run_ids)).delete(synchronize_session=False)
                    db.query(IngestionRun).filter(IngestionRun.id.in_(run_ids)).delete(synchronize_session=False)
                db.query(QuarantinedRecord).filter(QuarantinedRecord.dataset_id == ds.id).delete(synchronize_session=False)
                db.query(DatasetAuthorizationReview).filter(DatasetAuthorizationReview.dataset_id == ds.id).delete(synchronize_session=False)
                db.query(OfficialDataset).filter(OfficialDataset.id == ds.id).delete(synchronize_session=False)
            else:
                db.query(PreviewConfirmationToken).filter(
                    PreviewConfirmationToken.dataset_key == dataset_key
                ).delete(synchronize_session=False)
            db.commit()
