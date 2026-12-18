"""
Phase D3.9 Stage 2.1 — Focused Security, Transactional, Source Authorization & Data Integrity Hardening Tests.
"""

from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import zipfile

import pytest
from fastapi.testclient import TestClient

from backend.app.core.logging import redact_secrets
from backend.app.db.models import (
    AcquisitionAttempt,
    City,
    DataSource,
    IngestionRun,
    Locality,
    OfficialDataset,
    PropertyListing,
    QuarantinedRecord,
)
from backend.app.db.session import SessionLocal
from backend.app.main import app
from data_engine.connectors.bulk_parsers import MAX_IMPORT_ROWS, read_tabular_file
from data_engine.pipeline.d3_readiness import BackfillRequest, run_controlled_backfill
from data_engine.pipeline.manual_import import (
    _compute_preview_token,
    execute_manual_official_import,
    preview_manual_dataset_import,
    verify_and_consume_preview_token,
)
from data_engine.pipeline.official_registry import register_authorized_dataset


def _build_xlsx_bytes(xml_parts: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in xml_parts.items():
            zf.writestr(name, data)
    return buf.getvalue()


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    tok = client.post("/api/v1/auth/login", json={"email": email, "password": password}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_stage2_1_preview_token_expiry_user_binding_replay_and_direct_bypass(client: TestClient):
    analyst_h = _login(client, "analyst@prophecy.ai", "ProphecyAnalyst!2026")
    admin_h = _login(client, "admin@prophecy.ai", "ProphecyAdmin!2026")

    # Register clean test dataset (stays pending_review until explicit review)
    reg = client.post(
        "/api/v1/system/official-datasets/register-authorized",
        json={
            "source_slug": "licensed_listings_api",
            "dataset_key": "stage2_1_hardening_ds",
            "title": "Stage 2.1 Hardening Dataset",
            "publisher": "Authorized Test Partner",
            "data_category": "asking_listings",
            "geographic_resolution": "locality",
            "license_name": "Commercial Test Feed Licence",
            "permitted_use": "Internal analytics and storage only; non-commercial resale",
            "attribution_text": "Partner Feed Stage 2.1",
            "allow_storage": True,
            "allow_commercial_use": False,
        },
        headers=admin_h,
    )
    assert reg.status_code == 200
    assert reg.json()["approved_for_ingestion"] is False
    assert reg.json()["allow_storage"] is False
    assert reg.json()["allow_commercial_use"] is False

    # Explicit admin review sign-off grants storage-only authorization
    rev = client.post(
        "/api/v1/system/official-datasets/stage2_1_hardening_ds/review-authorization",
        json={
            "decision": "approve",
            "allow_storage": True,
            "allow_commercial_use": False,
            "evidence_reference": "Executed Partner Storage Agreement ST21-AGMT-01",
            "review_notes": "Storage-only analytical permission verified; commercial redistribution denied.",
        },
        headers=admin_h,
    )
    assert rev.status_code == 200
    assert rev.json()["allow_storage"] is True
    assert rev.json()["allow_commercial_use"] is False

    uploaded_file: Path | None = None
    try:
        with SessionLocal() as db:
            noida = db.query(City).filter(City.name == "Noida").first()
            loc_name = db.query(Locality).filter(Locality.city_id == noida.id).first().name

        csv_body = (
            "source_record_id,city,locality,property_type,asking_price_inr,built_up_area_sqft,bedrooms,event_timestamp,source_reference,verification_status\n"
            f"ST21-01,Noida,{loc_name},apartment,12500000,1250,3,2026-11-18,partner:st21:01,verified_official\n"
        )
        prev = client.post(
            "/api/v1/system/d3/manual-import/preview",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": "stage2_1_hardening_ds",
                "dataset_type": "property_listing",
                "file_name": "st21_valid.csv",
                "file_content": csv_body,
                "mime_type": "text/csv",
            },
            headers=analyst_h,
        )
        assert prev.status_code == 200
        pj = prev.json()
        uploaded_file = Path(pj["file_path"])
        assert pj["outcome_status"] == "preview_ready"
        tok = pj["preview_token"]

        # 1. Cross-user confirmation rejected (admin trying to consume analyst's preview_token)
        cross_res = client.post(
            "/api/v1/system/d3/manual-import/confirm",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": "stage2_1_hardening_ds",
                "dataset_type": "property_listing",
                "file_path": pj["file_path"],
                "confirmed": True,
                "preview_token": tok,
            },
            headers=admin_h,
        )
        assert cross_res.status_code == 400
        assert "different user session" in cross_res.json()["detail"].lower()

        # 2. Direct non-dry-run HTTP bypass to /d3/manual-import without valid confirmation refused
        bypass_res = client.post(
            "/api/v1/system/d3/manual-import",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": "stage2_1_hardening_ds",
                "dataset_type": "property_listing",
                "file_path": pj["file_path"],
                "dry_run": False,
            },
            headers=analyst_h,
        )
        assert bypass_res.status_code == 400

        # 3. Analyst confirms successfully; CSV verification_status='verified_official' cannot spoof commercial feed
        ok_res = client.post(
            "/api/v1/system/d3/manual-import/confirm",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": "stage2_1_hardening_ds",
                "dataset_type": "property_listing",
                "file_path": pj["file_path"],
                "confirmed": True,
                "preview_token": tok,
            },
            headers=analyst_h,
        )
        assert ok_res.status_code == 200
        assert ok_res.json()["records_accepted"] == 1
        with SessionLocal() as db:
            row = db.query(PropertyListing).filter(PropertyListing.source_record_id == "ST21-01").first()
            assert row is not None
            assert row.verification_status == "verified_licensed"
            assert row.license_classification == "storage_licensed_only"
            assert row.is_synthetic is False

        # 4. Token replay must fail with 400
        replay = client.post(
            "/api/v1/system/d3/manual-import/confirm",
            json={
                "source_slug": "licensed_listings_api",
                "dataset_key": "stage2_1_hardening_ds",
                "dataset_type": "property_listing",
                "file_path": pj["file_path"],
                "confirmed": True,
                "preview_token": tok,
            },
            headers=analyst_h,
        )
        assert replay.status_code == 400
        assert "already been used" in replay.json()["detail"].lower()

        # 5. Expired token unit verification
        exp_tok = _compute_preview_token(
            "licensed_listings_api",
            "stage2_1_hardening_ds",
            "property_listing",
            pj["sha256_checksum"],
            user_id=99,
            ttl_seconds=-10,
        )
        from backend.app.db.models import PreviewConfirmationToken
        with SessionLocal() as db:
            db.query(PreviewConfirmationToken).filter(PreviewConfirmationToken.dataset_key == "stage2_1_hardening_ds").delete()
            db.commit()
        assert exp_tok
        from backend.app.core.config import get_settings
        import hashlib, hmac
        past_payload = {
            "v": 2, "src": "licensed_listings_api", "ds": "stage2_1_hardening_ds",
            "dtype": "property_listing", "sha": pj["sha256_checksum"], "uid": 99,
            "iat": 1000, "exp": 1001, "jti": "expiredjti123",
        }
        b64 = base64.urlsafe_b64encode(json.dumps(past_payload, separators=(",", ":"), sort_keys=True).encode()).decode().rstrip("=")
        sig = hmac.new(get_settings().SECRET_KEY.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
        v_ok, v_err, _ = verify_and_consume_preview_token(
            f"{b64}.{sig}",
            source_slug="licensed_listings_api",
            dataset_key="stage2_1_hardening_ds",
            dataset_type="property_listing",
            sha256_checksum=pj["sha256_checksum"],
            user_id=99,
        )
        assert v_ok is False
        assert "expired" in (v_err or "").lower()
    finally:
        if uploaded_file and uploaded_file.exists():
            uploaded_file.unlink()
        with SessionLocal() as db:
            src_obj = db.query(DataSource).filter(DataSource.slug == "licensed_listings_api").first()
            if src_obj:
                db.query(PropertyListing).filter(PropertyListing.source_record_id == "ST21-01").delete()
                ds_obj = db.query(OfficialDataset).filter(OfficialDataset.dataset_key == "stage2_1_hardening_ds").first()
                if ds_obj:
                    db.query(AcquisitionAttempt).filter(AcquisitionAttempt.dataset_id == ds_obj.id).delete()
                    db.delete(ds_obj)
                db.query(QuarantinedRecord).filter(QuarantinedRecord.source_id == src_obj.id).delete()
                db.query(IngestionRun).filter(IngestionRun.source_id == src_obj.id).delete()
                db.commit()


def test_stage2_1_file_upload_security_magic_formula_macro_xxe_size_and_rows(client: TestClient, tmp_path: Path):
    analyst_h = _login(client, "analyst@prophecy.ai", "ProphecyAnalyst!2026")

    # 1. Path traversal / wrong MIME / fake extension / executable header
    bad_ext = client.post(
        "/api/v1/system/d3/manual-import/preview",
        json={
            "source_slug": "licensed_listings_api",
            "dataset_key": "licensed_residential_listings_and_rentals",
            "file_name": "../../evil.exe",
            "file_content": "hello",
        },
        headers=analyst_h,
    )
    assert bad_ext.status_code == 400

    bad_mime = client.post(
        "/api/v1/system/d3/manual-import/preview",
        json={
            "source_slug": "licensed_listings_api",
            "dataset_key": "licensed_residential_listings_and_rentals",
            "file_name": "spoof.csv",
            "file_content": "MZ\x90\x00executable",
            "mime_type": "text/html",
        },
        headers=analyst_h,
    )
    assert bad_mime.status_code == 400

    # Spoofed .xlsx magic bytes (actually plain text)
    fake_xlsx = client.post(
        "/api/v1/system/d3/manual-import/preview",
        json={
            "source_slug": "licensed_listings_api",
            "dataset_key": "licensed_residential_listings_and_rentals",
            "file_name": "fake.xlsx",
            "file_content": base64.b64encode(b"not a zip archive").decode("ascii"),
            "is_base64": True,
        },
        headers=analyst_h,
    )
    assert fake_xlsx.status_code == 400

    # 2. CSV DDE / formula injection blocked safely
    dde_csv = tmp_path / "dde_attack.csv"
    dde_csv.write_text(
        "city,locality,title,asking_price_inr,built_up_area_sqft,bedrooms,event_timestamp,source_reference\n"
        "Noida,Sector 62,=cmd|'/C calc'!A0,10000000,1000,2,2026-11-01,partner:01\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="formula/DDE injection"):
        read_tabular_file(dde_csv)

    # 3. XLSX macro (xl/vbaProject.bin) blocked
    macro_xlsx = tmp_path / "macro.xlsx"
    macro_xlsx.write_bytes(
        _build_xlsx_bytes(
            {
                "xl/vbaProject.bin": b"fake-vba-macro-binary",
                "xl/worksheets/sheet1.xml": b'<?xml version="1.0"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData/></worksheet>',
            }
        )
    )
    with pytest.raises(ValueError, match="macro-enabled"):
        read_tabular_file(macro_xlsx)

    # 4. XLSX formula cell (<f>) blocked
    formula_xlsx = tmp_path / "formula.xlsx"
    formula_xlsx.write_bytes(
        _build_xlsx_bytes(
            {
                "xl/worksheets/sheet1.xml": (
                    b'<?xml version="1.0"?>'
                    b'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                    b'<sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>city</t></is></c></row>'
                    b'<row r="2"><c r="A2"><f>1+1</f><v>2</v></c></row></sheetData></worksheet>'
                ),
            }
        )
    )
    with pytest.raises(ValueError, match="formula cells"):
        read_tabular_file(formula_xlsx)

    # 5. XXE DOCTYPE/ENTITY blocked in XML inside XLSX
    xxe_xlsx = tmp_path / "xxe.xlsx"
    xxe_xlsx.write_bytes(
        _build_xlsx_bytes(
            {
                "xl/worksheets/sheet1.xml": b'<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><worksheet/>',
            }
        )
    )
    with pytest.raises(ValueError, match="XXE|DOCTYPE|ENTITY"):
        read_tabular_file(xxe_xlsx)

    # 6. Max row cap enforced cleanly
    huge_csv = tmp_path / "too_many_rows.csv"
    with huge_csv.open("w", encoding="utf-8") as fh:
        fh.write("city,locality\n")
        for _ in range(MAX_IMPORT_ROWS + 5):
            fh.write("Noida,Sector 62\n")
    with pytest.raises(ValueError, match="maximum row limit"):
        read_tabular_file(huge_csv)


def test_stage2_1_source_authorization_expiry_revocation_and_category_spoofing(tmp_path: Path):
    with SessionLocal() as db:
        # 1. Expired licence registration cannot be approved and blocks import
        with pytest.raises(ValueError, match="expired"):
            register_authorized_dataset(
                db,
                source_slug="licensed_listings_api",
                dataset_key="stage2_1_expired_ds",
                title="Expired Test Feed",
                publisher="Test Partner",
                data_category="asking_listings",
                geographic_resolution="locality",
                license_name="Expired Commercial Feed",
                permitted_use="Expired contract",
                attribution_text="Test",
                license_status="verified",
                approved_for_ingestion=True,
                license_expires_at=(datetime.now(timezone.utc) - timedelta(days=2)).date().isoformat(),
            )

        # 2. Register active, then revoke -> subsequent import immediately blocked
        register_authorized_dataset(
            db,
            source_slug="licensed_listings_api",
            dataset_key="stage2_1_revokable_ds",
            title="Revokable Test Feed",
            publisher="Test Partner",
            data_category="asking_listings",
            geographic_resolution="locality",
            license_name="Partner Feed",
            permitted_use="Storage only",
            attribution_text="Partner",
            license_status="verified",
            approved_for_ingestion=True,
        )
        register_authorized_dataset(
            db,
            source_slug="licensed_listings_api",
            dataset_key="stage2_1_revokable_ds",
            title="Revokable Test Feed",
            publisher="Test Partner",
            data_category="asking_listings",
            geographic_resolution="locality",
            license_name="Partner Feed",
            permitted_use="Storage only",
            attribution_text="Partner",
            license_status="revoked",
            approved_for_ingestion=False,
            revocation_reason="Licence terminated by provider",
        )
        dummy_csv = tmp_path / "dummy.csv"
        dummy_csv.write_text("city,locality,asking_price_inr,built_up_area_sqft,bedrooms,event_timestamp,source_reference\n", encoding="utf-8")
        try:
            blk = preview_manual_dataset_import(
                db,
                source_slug="licensed_listings_api",
                dataset_key="stage2_1_revokable_ds",
                dataset_type="property_listing",
                file_path=dummy_csv,
                allow_outside_raw_dir=True,
            )
            assert blk["outcome_status"] == "blocked_access_restricted"

            # 3. Cannot mark arbitrary listings as official RBI/MoSPI data via category spoofing
            spoof_csv = tmp_path / "spoof_rbi_listings.csv"
            noida = db.query(City).filter(City.name == "Noida").first()
            loc_name = db.query(Locality).filter(Locality.city_id == noida.id).first().name
            spoof_csv.write_text(
                "source_record_id,city,locality,property_type,asking_price_inr,built_up_area_sqft,bedrooms,event_timestamp,source_reference\n"
                f"SPF-01,Noida,{loc_name},apartment,10000000,1000,2,2026-11-10,fake:rbi\n",
                encoding="utf-8",
            )
            spoof_res = run_controlled_backfill(
                db,
                BackfillRequest(
                    dataset_key="rbi_dbie_hpi_18_cities",
                    dataset_type="property_listing",
                    local_file_path=spoof_csv,
                    is_fixture=False,
                ),
            )
            assert spoof_res["status"] == "quarantined"
            assert spoof_res["accepted"] == 0
            assert "cannot accept" in (spoof_res.get("error") or "").lower()
        finally:
            ds_obj = db.query(OfficialDataset).filter(OfficialDataset.dataset_key == "stage2_1_revokable_ds").first()
            if ds_obj:
                db.query(AcquisitionAttempt).filter(AcquisitionAttempt.dataset_id == ds_obj.id).delete()
                db.delete(ds_obj)
            db.query(IngestionRun).filter(IngestionRun.error_message.ilike("%cannot accept 'property_listing'%")).delete()
            db.commit()


def test_stage2_1_malformed_dates_impossible_prices_and_log_redaction(tmp_path: Path):
    # Secret redaction check
    msg = "Authorization: Bearer secretJwtAbc123 and preview_token=tok12345&api_key=MYSECRETKEY99"
    red = redact_secrets(msg)
    assert "secretJwtAbc123" not in red
    assert "tok12345" not in red
    assert "MYSECRETKEY99" not in red

    with SessionLocal() as db:
        noida = db.query(City).filter(City.name == "Noida").first()
        loc_name = db.query(Locality).filter(Locality.city_id == noida.id).first().name
        bad_csv = tmp_path / "bad_data.csv"
        bad_csv.write_text(
            "source_record_id,city,locality,property_type,asking_price_inr,built_up_area_sqft,bedrooms,event_timestamp,source_reference\n"
            f"BAD-DT,Noida,{loc_name},apartment,10000000,1000,2,2099-12-31,partner:01\n"
            f"BAD-MALDT,Noida,{loc_name},apartment,10000000,1000,2,not-a-date,partner:02\n"
            f"BAD-NEG,Noida,{loc_name},apartment,-5000000,1000,2,2026-11-01,partner:03\n"
            f"BAD-INF,Noida,{loc_name},apartment,10000000,0,2,2026-11-01,partner:04\n"
            f"BAD-REF,Noida,{loc_name},apartment,10000000,1000,2,2026-11-01,\n",
            encoding="utf-8",
        )
        try:
            res = run_controlled_backfill(
                db,
                BackfillRequest(
                    dataset_key="licensed_residential_listings_and_rentals",
                    dataset_type="property_listing",
                    local_file_path=bad_csv,
                    is_fixture=True,
                ),
            )
            assert res["accepted"] == 0
            assert res["quarantined"] == 5
        finally:
            src_obj = db.query(DataSource).filter(DataSource.slug == "licensed_listings_api").first()
            if src_obj:
                db.query(QuarantinedRecord).filter(QuarantinedRecord.source_id == src_obj.id).delete()
                db.query(IngestionRun).filter(IngestionRun.source_id == src_obj.id).delete()
                db.commit()


def test_stage2_1_concurrent_imports_no_duplicates(tmp_path: Path):
    with SessionLocal() as db:
        noida = db.query(City).filter(City.name == "Noida").first()
        loc_name = db.query(Locality).filter(Locality.city_id == noida.id).first().name

    conc_csv = tmp_path / "conc_listings.csv"
    conc_csv.write_text(
        "source_record_id,city,locality,property_type,asking_price_inr,built_up_area_sqft,bedrooms,event_timestamp,source_reference\n"
        f"CONC-01,Noida,{loc_name},apartment,15000000,1500,3,2026-11-15,partner:conc:01\n",
        encoding="utf-8",
    )

    def _worker(_i: int) -> int:
        with SessionLocal() as db:
            r = execute_manual_official_import(
                db,
                source_slug="licensed_listings_api",
                dataset_key="licensed_residential_listings_and_rentals",
                dataset_type="property_listing",
                file_path=conc_csv,
                is_fixture=True,
            )
            return int(r.get("records_accepted", 0))

    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            counts = list(pool.map(_worker, range(3)))
        assert sum(counts) == 1
        with SessionLocal() as db:
            assert db.query(PropertyListing).filter(PropertyListing.source_record_id == "CONC-01").count() == 1
    finally:
        with SessionLocal() as db:
            src_obj = db.query(DataSource).filter(DataSource.slug == "licensed_listings_api").first()
            if src_obj:
                db.query(PropertyListing).filter(PropertyListing.source_record_id == "CONC-01").delete()
                db.query(AcquisitionAttempt).filter(AcquisitionAttempt.source_id == src_obj.id).delete()
                db.query(IngestionRun).filter(IngestionRun.source_id == src_obj.id).delete()
                db.commit()
