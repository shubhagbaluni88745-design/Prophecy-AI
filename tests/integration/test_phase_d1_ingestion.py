"""Phase D1 — National Data Ingestion Pipeline & Provenance Integration Tests."""

import zipfile
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.app.db.models import (
    City,
    DataQualityResult,
    DataSource,
    EconomicIndicator,
    MarketIndex,
    MarketObservation,
    PropertyListing,
    QuarantinedRecord,
    RentalObservation,
    Transaction,
)
from backend.app.db.session import SessionLocal
from data_engine.connectors.bulk_parsers import parse_nhb_residex_rows, read_tabular_file
from data_engine.connectors.indian_sources import DataGovInConnector, NHBResidexConnector
from data_engine.pipeline.ingestion_service import ingest_rental_batch, run_connector_sync
from data_engine.pipeline.normalizer import (
    normalize_indian_currency_to_inr,
    normalize_period_date,
    resolve_city_mapping,
)
from data_engine.pipeline.validator import (
    validate_cpi_indicator,
    validate_index_observation,
    validate_rental_observation,
)

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"


def _write_minimal_xlsx(dest: Path, rows: list[list[str]]) -> None:
    """Create a valid minimal OOXML .xlsx workbook with stdlib zipfile for XLSX parser testing."""
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '</Types>'
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        '</Relationships>'
    )
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '</Relationships>'
    )
    wb = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="RESIDEX" sheetId="1" r:id="rId1"/></sheets></workbook>'
    )
    row_xml_parts = []
    for r_idx, row in enumerate(rows, start=1):
        cells = []
        for c_idx, val in enumerate(row):
            col = chr(ord("A") + c_idx)
            esc = str(val).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            cells.append(f'<c r="{col}{r_idx}" t="inlineStr"><is><t>{esc}</t></is></c>')
        row_xml_parts.append(f'<row r="{r_idx}">{"".join(cells)}</row>')
    sheet = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(row_xml_parts)}</sheetData></worksheet>'
    )
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        zf.writestr("xl/workbook.xml", wb)
        zf.writestr("xl/worksheets/sheet1.xml", sheet)


def test_phase_d1_indian_normalizers_and_validators():
    # Indian unit conversions -> INR
    assert normalize_indian_currency_to_inr("1.5 Cr") == 15000000.0
    assert normalize_indian_currency_to_inr("75 Lac") == 7500000.0
    assert normalize_indian_currency_to_inr("85 Lakh") == 8500000.0
    assert normalize_indian_currency_to_inr("₹ 42,500") == 42500.0
    assert normalize_indian_currency_to_inr(-100) is None

    # Quarter & month period normalization
    assert normalize_period_date("Q1 FY2024-25") == date(2024, 6, 1)
    assert normalize_period_date("Q4 2024-25") == date(2025, 3, 1)
    assert normalize_period_date("2024-11") == date(2024, 11, 1)
    assert normalize_period_date("2024-09-15") == date(2024, 9, 15)
    assert normalize_period_date("invalid-date") is None

    # City mapping including historical aliases & Visakhapatnam (city_id=25)
    with SessionLocal() as db:
        city_map = {c.name: c.id for c in db.query(City).all()}

    vizag = resolve_city_mapping("Vizag", city_map)
    assert vizag["matched"] is True and vizag["canonical_name"] == "Visakhapatnam"
    assert vizag["city_id"] == city_map["Visakhapatnam"] and city_map["Visakhapatnam"] > 0

    blr = resolve_city_mapping("Bangalore", city_map)
    assert blr["matched"] is True and blr["canonical_name"] == "Bengaluru"

    all_india = resolve_city_mapping("All-India", city_map)
    assert all_india["matched"] is True and all_india["is_national"] is True and all_india["city_id"] is None

    unknown = resolve_city_mapping("NonExistentCity", city_map)
    assert unknown["matched"] is False

    # Index, CPI, Rental validator guardrails
    assert validate_index_observation(
        {
            "index_series": "RBI_HPI_MUMBAI",
            "index_category": "official_residential_index",
            "period_date": date(2024, 6, 30),
            "index_value": 112.4,
            "city_id": 1,
        },
        known_city_ids={1},
    ).is_valid
    assert not validate_index_observation(
        {
            "index_series": "RBI_HPI_MUMBAI",
            "index_category": "official_residential_index",
            "period_date": date(2024, 6, 30),
            "index_value": -5.0,
            "city_id": 1,
        },
        known_city_ids={1},
    ).is_valid
    assert not validate_cpi_indicator(
        {"indicator_code": "MOSPI_CPI_HOUSING_INDIA", "period_date": date(2024, 11, 1), "value": 0.0}
    ).is_valid
    assert validate_rental_observation(
        {"city_id": 1, "observation_type": "rental_asking", "period_date": date(2024, 11, 1), "monthly_rent_inr": 45000.0},
        known_city_ids={1},
    ).is_valid
    assert not validate_rental_observation(
        {"city_id": 1, "observation_type": "asking_price", "period_date": date(2024, 11, 1), "monthly_rent_inr": 45000.0},
        known_city_ids={1},
    ).is_valid


def test_phase_d1_xlsx_stdlib_parser_reads_nhb_workbook(tmp_path: Path):
    xlsx_path = tmp_path / "nhb_residex_fixture.xlsx"
    _write_minimal_xlsx(
        xlsx_path,
        [
            ["quarter", "city", "methodology", "property_category", "index_value", "measurement_unit", "is_fixture"],
            ["Q1 2024-25", "Visakhapatnam", "HPI@Assessment", "carpet_60_to_110_sqm", "126.4", "index_points", "true"],
            ["Q2 2024-25", "Visakhapatnam", "HPI@Market Prices", "under_construction", "6510.0", "INR_per_sqft", "true"],
        ],
    )
    conn = NHBResidexConnector()
    res = conn.fetch(data_dir=tmp_path, is_fixture=True)
    assert res.connection_status == "connected"
    assert len(res.records) == 2
    parsed = parse_nhb_residex_rows(read_tabular_file(xlsx_path), source_ref="nhb:test.xlsx", is_fixture=True)
    assert parsed[0]["raw_city"] == "Visakhapatnam"
    assert parsed[0]["methodology"] == "HPI@Assessment"
    assert parsed[1]["methodology"] == "HPI@Market Prices"
    assert parsed[1]["currency"] == "INR"


def test_phase_d1_controlled_fixture_sync_separation_dedup_and_quarantine():
    with SessionLocal() as db:
        before_listings = db.query(PropertyListing).count()
        before_tx = db.query(Transaction).count()
        before_obs = db.query(MarketObservation).count()
        vizag_city = db.query(City).filter(City.name == "Visakhapatnam").first()
        assert vizag_city is not None
        before_vizag_status = vizag_city.data_availability_status

        data_dirs = {
            "rbi_dbie": FIXTURES_DIR / "rbi",
            "nhb_residex": FIXTURES_DIR / "nhb",
            "mospi": FIXTURES_DIR / "mospi",
        }
        first = run_connector_sync(db, data_dirs=data_dirs, is_fixture=True)
        by_slug = {r["source"]: r for r in first}

        # RBI HPI: 3 valid long + 6 valid wide = 9 accepted, 1 invalid/unmapped quarantined
        assert by_slug["rbi_dbie"]["status"] == "connected"
        assert by_slug["rbi_dbie"]["accepted"] == 9
        assert by_slug["rbi_dbie"]["quarantined"] == 1

        # NHB RESIDEX: 3 valid (2 Visakhapatnam + 1 Pune), 2 invalid/unmapped quarantined
        assert by_slug["nhb_residex"]["status"] == "connected"
        assert by_slug["nhb_residex"]["accepted"] == 3
        assert by_slug["nhb_residex"]["quarantined"] == 2

        # MoSPI CPI: 2 valid indicators, 1 negative outlier quarantined
        assert by_slug["mospi"]["status"] == "connected"
        assert by_slug["mospi"]["accepted"] == 2
        assert by_slug["mospi"]["quarantined"] == 1

        # Strict category isolation: unit-level listings/transactions/market_observations untouched
        assert db.query(PropertyListing).count() == before_listings
        assert db.query(Transaction).count() == before_tx
        assert db.query(MarketObservation).count() == before_obs

        # Strict provenance tagging: fixtures marked synthetic/fixture_only, never verified_official
        idx_rows = db.query(MarketIndex).filter(MarketIndex.data_origin == "fixture_test").all()
        assert len(idx_rows) == 12
        assert all(r.is_synthetic is True and r.verification_status == "fixture_only" for r in idx_rows)
        assert any(r.index_category == "official_commercial_index" for r in idx_rows)
        assert any(r.index_category == "official_residential_index" for r in idx_rows)

        # Visakhapatnam NHB records preserve city_id=25 without changing city readiness status
        vizag_indices = [r for r in idx_rows if r.city_id == vizag_city.id]
        assert len(vizag_indices) == 2
        db.refresh(vizag_city)
        assert vizag_city.data_availability_status == before_vizag_status

        # MoSPI stays strictly inside economic_indicators
        cpi_rows = db.query(EconomicIndicator).filter(EconomicIndicator.data_origin == "fixture_test").all()
        assert len(cpi_rows) == 2
        assert all(c.is_synthetic is True and c.verification_status == "fixture_only" for c in cpi_rows)

        # Quarantine table + DataQualityResult both captured rejected rows
        q_rows = db.query(QuarantinedRecord).all()
        assert len(q_rows) >= 4
        dqr_rows = db.query(DataQualityResult).filter(DataQualityResult.status == "quarantined").all()
        assert len(dqr_rows) >= 4

        # Fixture sync must NOT promote DataSource to verified_official
        rbi_ds = db.query(DataSource).filter(DataSource.slug == "rbi_dbie").first()
        assert rbi_ds.verification_status != "verified_official"

        # Idempotent re-run deduplicates all previously accepted records cleanly
        second = run_connector_sync(db, data_dirs=data_dirs, is_fixture=True)
        by_slug_2 = {r["source"]: r for r in second}
        assert by_slug_2["rbi_dbie"]["accepted"] == 0
        assert by_slug_2["rbi_dbie"]["deduplicated"] == 9
        assert by_slug_2["nhb_residex"]["accepted"] == 0
        assert by_slug_2["nhb_residex"]["deduplicated"] == 3
        assert by_slug_2["mospi"]["accepted"] == 0
        assert by_slug_2["mospi"]["deduplicated"] == 2

        # Separate rental observation ingestion & deduplication
        rental_res = ingest_rental_batch(
            db,
            source_slug="licensed_listings_api",
            records=[
                {
                    "city_id": 1,
                    "observation_type": "rental_asking",
                    "period_date": date(2024, 11, 1),
                    "monthly_rent_inr": 48500.0,
                    "rent_per_sqft_inr": 52.0,
                    "sample_count": 35,
                    "source_reference": "FIXTURE_RENTAL_MUMBAI",
                },
                {
                    "city_id": 1,
                    "observation_type": "rental_asking",
                    "period_date": date(2024, 11, 1),
                    "monthly_rent_inr": -999.0,
                    "source_reference": "FIXTURE_RENTAL_INVALID",
                },
            ],
            is_fixture=True,
        )
        assert rental_res["accepted"] == 1
        assert rental_res["quarantined"] == 1
        assert db.query(RentalObservation).filter(RentalObservation.data_origin == "fixture_test").count() == 1


def test_phase_d1_datagov_error_handling_and_secret_redaction(monkeypatch: pytest.MonkeyPatch):
    conn = DataGovInConnector()

    # 1. Missing API key -> honest auth_required
    monkeypatch.setattr(
        "data_engine.connectors.indian_sources.get_settings",
        lambda: SimpleNamespace(DATA_GOV_IN_API_KEY="", REQUEST_TIMEOUT_SECONDS=5),
    )
    missing = conn.fetch(resource_id="test-resource")
    assert missing.connection_status == "auth_required"

    # 2. HTTP exception containing API key must be redacted before surfacing
    fake_secret = "OGD_SECRET_TOKEN_ABC987654"
    monkeypatch.setattr(
        "data_engine.connectors.indian_sources.get_settings",
        lambda: SimpleNamespace(DATA_GOV_IN_API_KEY=fake_secret, REQUEST_TIMEOUT_SECONDS=5),
    )

    def _boom(*args, **kwargs):
        raise RuntimeError(f"429 Too Many Requests for url: https://api.data.gov.in/resource/test?api-key={fake_secret}")

    monkeypatch.setattr(conn, "http_get_with_retry", _boom)
    err = conn.fetch(resource_id="abc-123")
    assert err.connection_status == "error"
    assert fake_secret not in (err.error_message or "")

    # 3. Malformed OGD payload without `records` list fails schema validation cleanly
    monkeypatch.setattr(
        conn,
        "http_get_with_retry",
        lambda *args, **kwargs: SimpleNamespace(json=lambda: {"status": "ok", "message": "wrong schema"}),
    )
    bad_schema = conn.fetch(resource_id="abc-123")
    assert bad_schema.connection_status == "error"
    assert "records" in (bad_schema.error_message or "")


def test_phase_d1_quarantine_rbac_and_data_health_provenance(client: TestClient):
    # Unauthenticated blocked
    assert client.get("/api/v1/system/quarantine").status_code == 401

    # Viewer role blocked (403)
    client.post(
        "/api/v1/auth/register",
        json={"email": "viewer_d1@example.in", "full_name": "Viewer D1", "password": "ViewerPass!2026"},
    )
    v_login = client.post(
        "/api/v1/auth/login",
        json={"email": "viewer_d1@example.in", "password": "ViewerPass!2026"},
    ).json()
    v_res = client.get("/api/v1/system/quarantine", headers={"Authorization": f"Bearer {v_login['access_token']}"})
    assert v_res.status_code == 403

    # Analyst role authorized (200) & sees quarantined records
    a_login = client.post(
        "/api/v1/auth/login",
        json={"email": "analyst@prophecy.ai", "password": "ProphecyAnalyst!2026"},
    ).json()
    a_res = client.get("/api/v1/system/quarantine", headers={"Authorization": f"Bearer {a_login['access_token']}"})
    assert a_res.status_code == 200
    payload = a_res.json()
    assert payload["total"] >= 4
    assert any(item["entity_type"] in {"market_index", "economic_indicator", "rental_observation"} for item in payload["items"])

    # Data Health endpoint exposes newly tracked provenance categories separately
    dh = client.get("/api/v1/system/data-health")
    assert dh.status_code == 200
    dh_json = dh.json()
    assert "quarantined_table_records" in dh_json["inventory"]
    assert "rental_observations_count" in dh_json["inventory"]
    assert "cpi_housing_indicators_count" in dh_json["inventory"]
    categories = {row["category"] for row in dh_json["indicator_attribution"]}
    assert "official_indices" in categories
    assert "rental_observations" in categories
    assert "cpi_housing_indicators" in categories
