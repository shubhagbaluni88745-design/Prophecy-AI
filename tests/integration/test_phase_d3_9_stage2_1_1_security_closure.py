"""
Phase D3.9 Stage 2.1.1 — Signing-Secret Closure, Durable DB Replay Prevention,
Multi-Worker Concurrency, Failed-Import Retry, and Reviewed Authorization Governance Tests.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.db.models import (
    AcquisitionAttempt,
    City,
    DatasetAuthorizationReview,
    DataSource,
    IngestionRun,
    Locality,
    OfficialDataset,
    PreviewConfirmationToken,
    PropertyListing,
    QuarantinedRecord,
)
from backend.app.db.session import SessionLocal
from backend.app.main import app
from data_engine.pipeline.d3_readiness import compute_d3_geographic_and_state_coverage
from data_engine.pipeline.manual_import import (
    PreviewSigningConfigurationError,
    _compute_preview_token,
    verify_and_consume_preview_token,
)
from data_engine.pipeline.official_registry import (
    get_dataset_authorization_state,
    register_authorized_dataset,
    review_dataset_authorization,
)


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    tok = client.post("/api/v1/auth/login", json={"email": email, "password": password}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_stage2_1_1_signing_secret_fail_closed_and_dry_run_separation(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    analyst_h = _login(client, "analyst@prophecy.ai", "ProphecyAnalyst!2026")
    admin_h = _login(client, "admin@prophecy.ai", "ProphecyAdmin!2026")
    ds_key = "stage2_1_1_secret_ds"
    uploaded_file: Path | None = None

    try:
        client.post(
            "/api/v1/system/official-datasets/register-authorized",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": ds_key,
                "title": "Stage 2.1.1 Secret Enforcement Feed",
                "publisher": "Partner Governance Test",
                "data_category": "asking_listings",
                "geographic_resolution": "locality",
                "license_name": "Governance Test Licence",
                "permitted_use": "Internal analytics storage only",
                "attribution_text": "Partner Governance",
            },
            headers=admin_h,
        )
        client.post(
            f"/api/v1/system/official-datasets/{ds_key}/review-authorization",
            json={
                "decision": "approve",
                "allow_storage": True,
                "allow_commercial_use": False,
                "evidence_reference": "Executed Partner Contract SEC-2026-01",
                "review_notes": "Storage-only verified agreement for security closure validation.",
            },
            headers=admin_h,
        )

        with SessionLocal() as db:
            noida = db.query(City).filter(City.name == "Noida").first()
            loc_name = db.query(Locality).filter(Locality.city_id == noida.id).first().name

        csv_body = (
            "source_record_id,city,locality,property_type,asking_price_inr,built_up_area_sqft,bedrooms,event_timestamp,source_reference\n"
            f"SEC-01,Noida,{loc_name},apartment,13000000,1300,3,2026-11-18,partner:sec:01\n"
        )
        # Valid preview under configured dev key
        prev_ok = client.post(
            "/api/v1/system/d3/manual-import/preview",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": ds_key,
                "dataset_type": "property_listing",
                "file_name": "sec_test.csv",
                "file_content": csv_body,
            },
            headers=analyst_h,
        )
        assert prev_ok.status_code == 200
        pj = prev_ok.json()
        uploaded_file = Path(pj["file_path"])
        valid_tok = pj["preview_token"]

        # 1. Missing/blank signing secret -> fail closed directly AND invalid PREVIEW_TOKEN_SIGNING_KEY -> 503 via HTTP
        s_obj = get_settings()
        monkeypatch.setattr(s_obj, "SECRET_KEY", "")
        monkeypatch.setattr(s_obj, "PREVIEW_TOKEN_SIGNING_KEY", "")

        with pytest.raises(PreviewSigningConfigurationError):
            _compute_preview_token("licensed_listings_api", ds_key, "property_listing", pj["sha256_checksum"], user_id=1)

        # Restore auth JWT key while misconfiguring dedicated confirmation signing secret -> HTTP endpoints fail closed 503
        monkeypatch.undo()
        bad_signing_val = "CHANGE_ME_BAD_PLACEHOLDER_KEY_EXCEEDING_32_BYTES"
        monkeypatch.setattr(s_obj, "PREVIEW_TOKEN_SIGNING_KEY", bad_signing_val)

        prev_fail = client.post(
            "/api/v1/system/d3/manual-import/preview",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": ds_key,
                "dataset_type": "property_listing",
                "file_path": pj["file_path"],
            },
            headers=analyst_h,
        )
        assert prev_fail.status_code == 503
        assert bad_signing_val not in prev_fail.text

        conf_fail = client.post(
            "/api/v1/system/d3/manual-import/confirm",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": ds_key,
                "dataset_type": "property_listing",
                "file_path": pj["file_path"],
                "confirmed": True,
                "preview_token": valid_tok,
            },
            headers=analyst_h,
        )
        assert conf_fail.status_code == 503
        assert bad_signing_val not in conf_fail.text

        # 2. Dry-run inspection via /d3/manual-import (no confirmation token) stays strictly separate and works
        dry_res = client.post(
            "/api/v1/system/d3/manual-import",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": ds_key,
                "dataset_type": "property_listing",
                "file_path": pj["file_path"],
                "dry_run": True,
            },
            headers=analyst_h,
        )
        assert dry_res.status_code == 200
        assert dry_res.json()["dry_run"] is True

        # 3. Production environment with dev default secret MUST fail closed AND never leak secret value
        sentinel_secret = "dev-only-insecure-secret-key-change-in-production-32bytes"
        monkeypatch.setattr(s_obj, "APP_ENV", "production")
        monkeypatch.setattr(s_obj, "PREVIEW_TOKEN_SIGNING_KEY", sentinel_secret)
        with pytest.raises(PreviewSigningConfigurationError) as exc_info:
            _compute_preview_token("licensed_listings_api", ds_key, "property_listing", pj["sha256_checksum"], user_id=1)
        assert sentinel_secret not in str(exc_info.value)

        conf_prod_fail = client.post(
            "/api/v1/system/d3/manual-import/confirm",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": ds_key,
                "dataset_type": "property_listing",
                "file_path": pj["file_path"],
                "confirmed": True,
                "preview_token": valid_tok,
            },
            headers=analyst_h,
        )
        assert conf_prod_fail.status_code == 503
        assert sentinel_secret not in conf_prod_fail.text
    finally:
        if uploaded_file and uploaded_file.exists():
            uploaded_file.unlink()
        with SessionLocal() as db:
            db.query(PreviewConfirmationToken).filter(PreviewConfirmationToken.dataset_key == ds_key).delete()
            ds_obj = db.query(OfficialDataset).filter(OfficialDataset.dataset_key == ds_key).first()
            if ds_obj:
                db.query(AcquisitionAttempt).filter(AcquisitionAttempt.dataset_id == ds_obj.id).delete()
                db.query(DatasetAuthorizationReview).filter(DatasetAuthorizationReview.dataset_id == ds_obj.id).delete()
                db.delete(ds_obj)
            db.commit()


def test_stage2_1_1_durable_replay_restart_multiworker_and_failed_retry(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    analyst_h = _login(client, "analyst@prophecy.ai", "ProphecyAnalyst!2026")
    admin_h = _login(client, "admin@prophecy.ai", "ProphecyAdmin!2026")
    ds_key = "stage2_1_1_replay_ds"
    uploaded_file: Path | None = None

    try:
        client.post(
            "/api/v1/system/official-datasets/register-authorized",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": ds_key,
                "title": "Stage 2.1.1 Durable Replay Feed",
                "publisher": "Partner Replay Governance",
                "data_category": "asking_listings",
                "geographic_resolution": "locality",
                "license_name": "Partner Durable Test Licence",
                "permitted_use": "Internal storage and audit verification",
                "attribution_text": "Partner Replay",
            },
            headers=admin_h,
        )
        client.post(
            f"/api/v1/system/official-datasets/{ds_key}/review-authorization",
            json={
                "decision": "approve",
                "allow_storage": True,
                "allow_commercial_use": True,
                "evidence_reference": "Executed Commercial Feed Contract RPLY-2026-09",
                "review_notes": "Admin reviewed full storage and commercial feed permissions.",
            },
            headers=admin_h,
        )

        with SessionLocal() as db:
            noida = db.query(City).filter(City.name == "Noida").first()
            loc_name = db.query(Locality).filter(Locality.city_id == noida.id).first().name

        csv_body = (
            "source_record_id,city,locality,property_type,asking_price_inr,built_up_area_sqft,bedrooms,event_timestamp,source_reference\n"
            f"RPLY-01,Noida,{loc_name},apartment,14200000,1420,3,2026-11-19,partner:rply:01\n"
        )
        prev = client.post(
            "/api/v1/system/d3/manual-import/preview",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": ds_key,
                "dataset_type": "property_listing",
                "file_name": "replay_test.csv",
                "file_content": csv_body,
            },
            headers=analyst_h,
        )
        assert prev.status_code == 200
        pj = prev.json()
        uploaded_file = Path(pj["file_path"])
        tok_1 = pj["preview_token"]

        # Verify durable DB token row created on preview with status='issued'
        with SessionLocal() as db:
            tok_rows = db.query(PreviewConfirmationToken).filter(PreviewConfirmationToken.dataset_key == ds_key).all()
            assert len(tok_rows) == 1
            assert tok_rows[0].status == "issued"
            jti_1 = tok_rows[0].jti

        # 1. Failed import followed by retry semantics:
        # Force run_controlled_backfill to fail inside execute_manual_official_import
        import data_engine.pipeline.manual_import as mi_mod

        def _boom(*_args, **_kwargs):
            raise RuntimeError("Simulated mid-import database commit failure")

        monkeypatch.setattr(mi_mod, "run_controlled_backfill", _boom)
        fail_confirm = client.post(
            "/api/v1/system/d3/manual-import/confirm",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": ds_key,
                "dataset_type": "property_listing",
                "file_path": pj["file_path"],
                "confirmed": True,
                "preview_token": tok_1,
            },
            headers=analyst_h,
        )
        assert fail_confirm.status_code == 200
        assert fail_confirm.json()["outcome_status"] == "schema_validation_failed"
        assert db_query_count(PropertyListing, "RPLY-01") == 0

        # Old token tok_1 is now permanently status='failed' -> replay MUST be refused (400)
        with SessionLocal() as db:
            t1 = db.query(PreviewConfirmationToken).filter(PreviewConfirmationToken.jti == jti_1).first()
            assert t1 is not None and t1.status == "failed"

        monkeypatch.undo()
        replay_failed_tok = client.post(
            "/api/v1/system/d3/manual-import/confirm",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": ds_key,
                "dataset_type": "property_listing",
                "file_path": pj["file_path"],
                "confirmed": True,
                "preview_token": tok_1,
            },
            headers=analyst_h,
        )
        assert replay_failed_tok.status_code == 400
        assert "failed import" in replay_failed_tok.json()["detail"].lower()

        # 2. Fresh preview issues tok_2 -> concurrent workers race to confirm tok_2 -> ONLY ONE wins!
        prev_2 = client.post(
            "/api/v1/system/d3/manual-import/preview",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": ds_key,
                "dataset_type": "property_listing",
                "file_path": pj["file_path"],
            },
            headers=analyst_h,
        )
        assert prev_2.status_code == 200
        tok_2 = prev_2.json()["preview_token"]
        assert tok_2 != tok_1

        with SessionLocal() as db:
            analyst_uid = db.query(PreviewConfirmationToken).filter(
                PreviewConfirmationToken.dataset_key == ds_key,
                PreviewConfirmationToken.status == "issued",
            ).first().issued_by_user_id

        # Simulate 4 separate worker threads (separate DB sessions) racing to claim the SAME token atomically
        def _worker_claim(_idx: int) -> bool:
            with SessionLocal() as wdb:
                ok, _err, _jti = verify_and_consume_preview_token(
                    tok_2,
                    source_slug="licensed_listings_api",
                    dataset_key=ds_key,
                    dataset_type="property_listing",
                    sha256_checksum=pj["sha256_checksum"],
                    user_id=analyst_uid,
                    consume=True,
                    db=wdb,
                )
                return ok

        with ThreadPoolExecutor(max_workers=4) as pool:
            claims = list(pool.map(_worker_claim, range(4)))
        assert claims.count(True) == 1
        assert claims.count(False) == 3

        # 3. Simulated application restart: fresh token issued + consumed -> even after reloading manual_import module
        # (clearing any Python module globals), DB-backed JTI still blocks replay!
        import importlib
        prev_3 = client.post(
            "/api/v1/system/d3/manual-import/preview",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": ds_key,
                "dataset_type": "property_listing",
                "file_path": pj["file_path"],
            },
            headers=analyst_h,
        )
        tok_3 = prev_3.json()["preview_token"]
        ok_confirm = client.post(
            "/api/v1/system/d3/manual-import/confirm",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": ds_key,
                "dataset_type": "property_listing",
                "file_path": pj["file_path"],
                "confirmed": True,
                "preview_token": tok_3,
            },
            headers=analyst_h,
        )
        assert ok_confirm.status_code == 200
        assert ok_confirm.json()["records_accepted"] == 1

        importlib.reload(mi_mod)
        post_restart_replay = client.post(
            "/api/v1/system/d3/manual-import/confirm",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": ds_key,
                "dataset_type": "property_listing",
                "file_path": pj["file_path"],
                "confirmed": True,
                "preview_token": tok_3,
            },
            headers=analyst_h,
        )
        assert post_restart_replay.status_code == 400
        assert "already been used" in post_restart_replay.json()["detail"].lower()
        assert db_query_count(PropertyListing, "RPLY-01") == 1
    finally:
        if uploaded_file and uploaded_file.exists():
            uploaded_file.unlink()
        with SessionLocal() as db:
            src_obj = db.query(DataSource).filter(DataSource.slug == "licensed_listings_api").first()
            db.query(PreviewConfirmationToken).filter(PreviewConfirmationToken.dataset_key == ds_key).delete()
            db.query(PropertyListing).filter(PropertyListing.source_record_id == "RPLY-01").delete()
            ds_obj = db.query(OfficialDataset).filter(OfficialDataset.dataset_key == ds_key).first()
            if ds_obj:
                db.query(AcquisitionAttempt).filter(AcquisitionAttempt.dataset_id == ds_obj.id).delete()
                db.query(DatasetAuthorizationReview).filter(DatasetAuthorizationReview.dataset_id == ds_obj.id).delete()
                db.delete(ds_obj)
            if src_obj:
                db.query(QuarantinedRecord).filter(QuarantinedRecord.source_id == src_obj.id).delete()
                db.query(IngestionRun).filter(IngestionRun.source_id == src_obj.id).delete()
            db.commit()


def db_query_count(model, src_record_id: str) -> int:
    with SessionLocal() as db:
        return db.query(model).filter(model.source_record_id == src_record_id).count()


def test_stage2_1_1_authorization_review_governance_and_threshold_preservation(client: TestClient, tmp_path: Path):
    admin_h = _login(client, "admin@prophecy.ai", "ProphecyAdmin!2026")
    ds_key = "stage2_1_1_auth_gov_ds"
    dummy_csv = tmp_path / "auth_gov.csv"
    dummy_csv.write_text(
        "source_record_id,city,locality,property_type,asking_price_inr,built_up_area_sqft,bedrooms,event_timestamp,source_reference\n"
        "AUTH-01,Noida,Sector 62,apartment,10000000,1000,2,2026-11-01,partner:auth:01\n",
        encoding="utf-8",
    )
    try:
        with SessionLocal() as db:
            # 1. Operator registers metadata WITH a URL + arbitrary licensing_evidence + approved_for_ingestion=True:
            # MUST remain pending_review & unapproved!
            reg_out = register_authorized_dataset(
                db,
                source_slug="licensed_listings_api",
                dataset_key=ds_key,
                title="Unreviewed URL-Evidence Feed",
                publisher="Unverified Partner",
                data_category="asking_listings",
                geographic_resolution="locality",
                license_name="Self-Declared Feed Terms",
                permitted_use="Operator claims storage & commercial use permitted",
                attribution_text="Self-Declared Attribution",
                license_status="verified",
                approved_for_ingestion=True,
                licensing_evidence="https://example.com/terms-of-service",
                allow_storage=True,
                allow_commercial_use=True,
                submitted_by_email="admin@prophecy.ai",
            )
            assert reg_out["authorization_review_status"] == "pending_review"
            assert reg_out["approved_for_ingestion"] is False
            assert reg_out["is_ingestion_permitted"] is False
            assert reg_out["allow_storage"] is False
            assert reg_out["allow_commercial_use"] is False

            # 2. Bare URL in review-authorization evidence_reference MUST be rejected (400)
            bad_rev = client.post(
                f"/api/v1/system/official-datasets/{ds_key}/review-authorization",
                json={
                    "decision": "approve",
                    "allow_storage": True,
                    "allow_commercial_use": False,
                    "evidence_reference": "https://example.com/license.pdf",
                    "review_notes": "Trying to approve with bare URL only.",
                },
                headers=admin_h,
            )
            assert bad_rev.status_code == 400
            assert "bare url" in bad_rev.json()["detail"].lower()

            # Unreviewed dataset remains blocked from import
            ds_row = db.query(OfficialDataset).filter(OfficialDataset.dataset_key == ds_key).first()
            assert get_dataset_authorization_state(ds_row)["permitted"] is False

            # 3. Valid documented admin review sign-off records reviewer, timestamp, and separate permissions
            good_rev = client.post(
                f"/api/v1/system/official-datasets/{ds_key}/review-authorization",
                json={
                    "decision": "approve",
                    "allow_storage": True,
                    "allow_commercial_use": False,
                    "evidence_reference": "Executed Data Schedule #DS-2026-88 (Clause 3.2 Internal Storage Only)",
                    "review_notes": "Reviewed signed agreement; internal analytics storage approved, commercial resale prohibited.",
                    "license_expires_at": (datetime.now(timezone.utc) + timedelta(days=30)).date().isoformat(),
                },
                headers=admin_h,
            )
            assert good_rev.status_code == 200
            rj = good_rev.json()
            assert rj["reviewer_email"] == "admin@prophecy.ai"
            assert rj["approved_for_ingestion"] is True
            assert rj["is_ingestion_permitted"] is True
            assert rj["allow_storage"] is True
            assert rj["allow_commercial_use"] is False

            # 4. Expired licence_expires_at blocks ingestion even after previous approval
            past_dt = datetime.now(timezone.utc) - timedelta(hours=2)
            ds_row = db.query(OfficialDataset).filter(OfficialDataset.dataset_key == ds_key).first()
            ds_row.license_expires_at = past_dt
            ds_row.metadata_json = {**(ds_row.metadata_json or {}), "license_expires_at": past_dt.isoformat()}
            db.commit()
            exp_state = get_dataset_authorization_state(ds_row)
            assert exp_state["is_expired"] is True
            assert exp_state["permitted"] is False

            # 5. Revocation immediately blocks ingestion while preserving immutable review trail
            revoke_rev = client.post(
                f"/api/v1/system/official-datasets/{ds_key}/review-authorization",
                json={
                    "decision": "revoke",
                    "allow_storage": False,
                    "allow_commercial_use": False,
                    "evidence_reference": "Revocation Notice #REV-2026-12",
                    "review_notes": "Partner terminated feed licence; revoking ingestion authorization immediately.",
                },
                headers=admin_h,
            )
            assert revoke_rev.status_code == 200
            assert revoke_rev.json()["is_ingestion_permitted"] is False
            assert revoke_rev.json()["authorization_review_status"] == "revoked"

            hist = client.get(
                f"/api/v1/system/official-datasets/{ds_key}/authorization-reviews",
                headers=admin_h,
            )
            assert hist.status_code == 200
            assert len(hist.json()["reviews"]) == 2
            assert {r["decision"] for r in hist.json()["reviews"]} == {"approve", "revoke"}

            # 5. Model-readiness thresholds stay untouched (100 obs / 24 months)
            cov = compute_d3_geographic_and_state_coverage(db)
            assert cov["summary"]["training_thresholds"]["min_verified_unit_observations"] == 100
            assert cov["summary"]["training_thresholds"]["min_continuous_verified_months"] == 24
    finally:
        with SessionLocal() as db:
            ds_obj = db.query(OfficialDataset).filter(OfficialDataset.dataset_key == ds_key).first()
            if ds_obj:
                db.query(DatasetAuthorizationReview).filter(DatasetAuthorizationReview.dataset_id == ds_obj.id).delete()
                db.query(AcquisitionAttempt).filter(AcquisitionAttempt.dataset_id == ds_obj.id).delete()
                db.delete(ds_obj)
            db.commit()
