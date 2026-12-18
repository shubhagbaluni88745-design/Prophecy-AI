"""Phase D3.7 — External Source Activation & Manual Official Dataset Import Tests."""

import json
from pathlib import Path
from types import SimpleNamespace
import zipfile

import pytest
from fastapi.testclient import TestClient

from ai_agent.ops_tools import tool_get_data_source_health
from backend.app.db.models import City, EconomicIndicator, MarketIndex
from backend.app.db.session import SessionLocal
from data_engine.connectors.indian_sources import DataGovInConnector, MOSPIConnector
from data_engine.pipeline.d3_readiness import compute_d3_geographic_and_state_coverage
from data_engine.pipeline.manual_import import execute_manual_official_import


def _write_minimal_xlsx(dest: Path, headers: list[str], rows: list[list[str]]) -> None:
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        "</Relationships>"
    )
    wb = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets></workbook>'
    )
    all_rows = [headers] + rows
    row_xml = []
    for r_i, r_vals in enumerate(all_rows, start=1):
        cells = []
        for c_i, val in enumerate(r_vals):
            col = chr(65 + c_i)
            cells.append(f'<c r="{col}{r_i}" t="inlineStr"><is><t>{val}</t></is></c>')
        row_xml.append(f'<row r="{r_i}">{"".join(cells)}</row>')
    sheet = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(row_xml)}</sheetData></worksheet>'
    )
    with zipfile.ZipFile(dest, "w") as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        zf.writestr("xl/workbook.xml", wb)
        zf.writestr("xl/worksheets/sheet1.xml", sheet)


def test_d3_7_connectors_error_taxonomy_and_secret_redaction(monkeypatch: pytest.MonkeyPatch):
    ogd = DataGovInConnector()
    mospi = MOSPIConnector()

    # 1. Missing credentials
    monkeypatch.setattr(
        "data_engine.connectors.indian_sources.get_settings",
        lambda: SimpleNamespace(DATA_GOV_IN_API_KEY="", MOSPI_API_TOKEN="", REQUEST_TIMEOUT_SECONDS=5),
    )
    assert ogd.fetch(resource_id="res-1").metadata["outcome_status"] == "blocked_missing_credentials"
    assert mospi.fetch_api().metadata["outcome_status"] == "blocked_missing_credentials"

    # 2. Valid credentials -> success + empty -> no_relevant_records + malformed -> schema_validation_failed
    secret_tok = "SECRET_D37_TOKEN_XYZ"
    monkeypatch.setattr(
        "data_engine.connectors.indian_sources.get_settings",
        lambda: SimpleNamespace(DATA_GOV_IN_API_KEY=secret_tok, MOSPI_API_TOKEN=secret_tok, REQUEST_TIMEOUT_SECONDS=5),
    )

    monkeypatch.setattr(
        ogd,
        "http_get_with_retry",
        lambda *args, **kwargs: SimpleNamespace(json=lambda: {"records": [{"state": "Karnataka"}], "total": 1}),
    )
    ok_res = ogd.fetch(resource_id="uuid-ok")
    assert ok_res.metadata["outcome_status"] == "success"
    assert len(ok_res.records) == 1

    monkeypatch.setattr(
        ogd,
        "http_get_with_retry",
        lambda *args, **kwargs: SimpleNamespace(json=lambda: {"records": [], "total": 0}),
    )
    assert ogd.fetch(resource_id="uuid-empty").metadata["outcome_status"] == "no_relevant_records"

    monkeypatch.setattr(
        mospi,
        "http_get_with_retry",
        lambda *args, **kwargs: SimpleNamespace(json=lambda: {"bad": "shape"}),
    )
    assert mospi.fetch_api().metadata["outcome_status"] == "schema_validation_failed"

    # 3. HTTP 403 -> blocked_access_restricted and Timeout -> source_unavailable (secret redacted)
    def _raise_403(*args, **kwargs):
        raise RuntimeError(f"HTTP 403 Forbidden key={secret_tok}")

    monkeypatch.setattr(ogd, "http_get_with_retry", _raise_403)
    res_403 = ogd.fetch(resource_id="uuid-403")
    assert res_403.metadata["outcome_status"] == "blocked_access_restricted"
    assert secret_tok not in (res_403.error_message or "")

    def _raise_timeout(*args, **kwargs):
        raise TimeoutError(f"Request timed out bearer={secret_tok}")

    monkeypatch.setattr(mospi, "http_get_with_retry", _raise_timeout)
    res_to = mospi.fetch_api()
    assert res_to.metadata["outcome_status"] == "source_unavailable"
    assert secret_tok not in (res_to.error_message or "")


def test_d3_7_manual_import_security_licences_formats_and_geo_isolation(tmp_path: Path):
    with SessionLocal() as db:
        # 1. Spoofed filename with unregistered source -> rejected
        spoof = tmp_path / "RBI_Official_Govt_India_Prices.csv"
        spoof.write_text("quarter,city,index_value\nQ2:2026-27,Mumbai,120.0\n", encoding="utf-8")
        bad_src = execute_manual_official_import(
            db, source_slug="fake_govt_source", dataset_key="rbi_dbie_hpi_18_cities", file_path=spoof, is_fixture=True
        )
        assert bad_src["outcome_status"] == "source_unavailable"

        # 2. Unapproved licence (NHB RESIDEX) blocked on non-fixture run even with valid-looking CSV
        nhb_csv = tmp_path / "NHB_RESIDEX_Official.csv"
        nhb_csv.write_text("quarter,city,index_value\nQ2:2026-27,Mumbai,115.0\n", encoding="utf-8")
        nhb_blk = execute_manual_official_import(
            db, source_slug="nhb_residex", dataset_key="nhb_residex_50_cities", file_path=nhb_csv, allow_outside_raw_dir=True, is_fixture=False
        )
        assert nhb_blk["outcome_status"] == "blocked_licence_review"

        # 3. Path traversal / file outside data/raw rejected when allow_outside_raw_dir=False & is_fixture=False
        outside = tmp_path / "outside_rbi.csv"
        outside.write_text("quarter,city,index_value\nQ2:2026-27,Jaipur,112.0\n", encoding="utf-8")
        path_blk = execute_manual_official_import(
            db, source_slug="rbi_dbie", dataset_key="rbi_dbie_hpi_18_cities", file_path=outside, is_fixture=False
        )
        assert path_blk["outcome_status"] == "schema_validation_failed"

        # 4. Invalid file extension / binary .xls cleanly rejected
        bad_xls = tmp_path / "legacy_biff.xls"
        bad_xls.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1binary")
        xls_blk = execute_manual_official_import(
            db, source_slug="mospi", dataset_key="mospi_cpi_housing_urban_combined", file_path=bad_xls, is_fixture=True
        )
        assert xls_blk["outcome_status"] == "schema_validation_failed"

        # 5. Valid XLSX import + invalid geography quarantine -> partial_success
        xlsx_file = tmp_path / "rbi_d37_fixture.xlsx"
        _write_minimal_xlsx(
            xlsx_file,
            ["quarter", "city", "index_value", "base_period"],
            [
                ["Q2:2026-27", "Jaipur", "124.5", "FY 2022-23 = 100"],
                ["Q2:2026-27", "NonExistentCity99", "105.0", "FY 2022-23 = 100"],
            ],
        )
        xlsx_res = execute_manual_official_import(
            db, source_slug="rbi_dbie", dataset_key="rbi_dbie_hpi_18_cities", file_path=xlsx_file, is_fixture=True
        )
        assert xlsx_res["outcome_status"] == "partial_success"
        assert xlsx_res["records_accepted"] == 1
        assert xlsx_res["records_quarantined"] == 1

        # 6. Duplicate XLSX re-import -> 0 newly accepted, 1 deduplicated
        dup_res = execute_manual_official_import(
            db, source_slug="rbi_dbie", dataset_key="rbi_dbie_hpi_18_cities", file_path=xlsx_file, is_fixture=True
        )
        assert dup_res["outcome_status"] == "success"
        assert dup_res["records_accepted"] == 0
        assert dup_res["records_deduplicated"] == 1

        # 7. Valid JSON MoSPI CPI import preserves Urban/Combined/State level WITHOUT creating fake city prices
        mospi_json = tmp_path / "mospi_cpi_d37_fixture.json"
        mospi_json.write_text(
            json.dumps(
                {
                    "records": [
                        {"month": "2026-10", "geography": "Maharashtra", "sector": "Urban", "value": 182.4, "unit": "index_2012_100"},
                        {"month": "2026-10", "geography": "Maharashtra", "sector": "Rural", "value": "-", "unit": "index_2012_100"},
                    ]
                }
            ),
            encoding="utf-8",
        )
        mospi_res = execute_manual_official_import(
            db, source_slug="mospi", dataset_key="mospi_cpi_housing_urban_combined", file_path=mospi_json, is_fixture=True
        )
        assert mospi_res["outcome_status"] == "partial_success"
        assert mospi_res["records_accepted"] == 1
        assert mospi_res["records_quarantined"] == 1

        # Verify State CPI indicator NEVER elevates city verified_market_data count or training readiness
        geo = compute_d3_geographic_and_state_coverage(db)
        assert geo["summary"]["coverage_breakdown"]["verified_market_data"] == 0
        assert geo["summary"]["cities_ready_for_real_data_training"] == 0


def test_d3_7_manual_import_api_rbac_and_read_only_ops(client: TestClient):
    assert (
        client.post(
            "/api/v1/system/d3/manual-import",
            json={"source_slug": "rbi_dbie", "dataset_key": "rbi_dbie_hpi_18_cities", "file_path": "data/raw/rbi/missing.csv"},
        ).status_code
        == 401
    )

    client.post(
        "/api/v1/auth/register",
        json={"email": "viewer_d37@example.in", "full_name": "Viewer D37", "password": "ViewerPass!2026"},
    )
    v_tok = client.post(
        "/api/v1/auth/login", json={"email": "viewer_d37@example.in", "password": "ViewerPass!2026"}
    ).json()["access_token"]
    assert (
        client.post(
            "/api/v1/system/d3/manual-import",
            json={"source_slug": "rbi_dbie", "dataset_key": "rbi_dbie_hpi_18_cities", "file_path": "data/raw/rbi/missing.csv"},
            headers={"Authorization": f"Bearer {v_tok}"},
        ).status_code
        == 403
    )

    a_tok = client.post(
        "/api/v1/auth/login", json={"email": "analyst@prophecy.ai", "password": "ProphecyAnalyst!2026"}
    ).json()["access_token"]
    res = client.post(
        "/api/v1/system/d3/manual-import",
        json={"source_slug": "nhb_residex", "dataset_key": "nhb_residex_50_cities", "file_path": "data/raw/nhb/missing.csv"},
        headers={"Authorization": f"Bearer {a_tok}"},
    )
    assert res.status_code == 200
    assert res.json()["outcome_status"] == "source_unavailable"

    with SessionLocal() as db:
        ops = tool_get_data_source_health(db)
        assert "credential_requirements" in ops
        for c in ops["credential_requirements"]:
            assert set(c.keys()) >= {"env_var", "source_slug", "is_configured"}


def test_d3_8_rbi_webi_multisection_xlsx_and_mospi_api_json_parsers(tmp_path: Path):
    from datetime import date
    from data_engine.connectors.bulk_parsers import parse_mospi_cpi_rows, parse_rbi_hpi_rows, read_json_rows
    from data_engine.pipeline.normalizer import normalize_period_date, resolve_state_mapping

    assert normalize_period_date("Q1.2022-23") == date(2022, 6, 1)
    assert normalize_period_date("Q2.2026-27(P)**") == date(2026, 9, 1)
    assert resolve_state_mapping("Delhi", {"Delhi (NCT)": 1})["state_id"] == 1

    # Multi-section RBI SAP WebI XLSX layout
    rbi_xlsx = tmp_path / "rbi_webi_multisection.xlsx"
    _write_minimal_xlsx(
        rbi_xlsx,
        ["", "House Price Index"],
        [
            ["", "Base Year : 2010-11 = 100", "", ""],
            ["", "", "Ahmedabad", "All India"],
            ["", "Q1.2022-23", "317.67", "296.61"],
            ["", "Base Year : 2022-23 = 100#", "", ""],
            ["", "", "Ahmedabad", "All India"],
            ["", "Q1.2022-23", "96.74", "97.98"],
            ["", "Q3.2024-25(P)**", "113.54", "111.60"],
        ],
    )
    with SessionLocal() as db:
        res = execute_manual_official_import(
            db, source_slug="rbi_dbie", dataset_key="rbi_dbie_hpi_18_cities", file_path=rbi_xlsx, dry_run=True, is_fixture=True
        )
        assert res["outcome_status"] == "success"
        assert res["records_fetched"] == 6
        assert res["records_accepted"] + res["records_deduplicated"] == 6
        assert res["records_quarantined"] == 0

    # MoSPI API JSON envelope with separate `year` / `month_code` / `baseyear`
    mospi_api_json = tmp_path / "mospi_api_cpi.json"
    mospi_api_json.write_text(
        json.dumps(
            {
                "data": [
                    {"baseyear": "2012", "year": 2025, "month_code": 12, "month": "December", "state": "Karnataka", "sector": "Urban", "index": "194.2"},
                    {"baseyear": "2012", "year": 2025, "month_code": 12, "month": "December", "state": "Karnataka", "sector": "Combined", "index": None},
                ],
                "msg": "Data fetched successfully",
                "statusCode": True,
            }
        ),
        encoding="utf-8",
    )
    parsed_mospi = parse_mospi_cpi_rows(read_json_rows(mospi_api_json), source_ref="test_mospi", is_fixture=True)
    assert len(parsed_mospi) == 2
    assert parsed_mospi[0]["period_date"] == date(2025, 12, 1)
    assert parsed_mospi[0]["value"] == 194.2
    assert parsed_mospi[0]["unit"] == "index_2012_100"
    assert parsed_mospi[1]["value"] is None
    assert parse_rbi_hpi_rows([{"quarter": "Q2.2026-27(P)**", "city": "Jaipur", "index_value": "152.92", "is_fixture": "true"}], source_ref="test_rbi")[0]["period_date"] == date(2026, 9, 1)

    # Intra-batch conflicting MoSPI series (e.g. Jan-2013 back-series vs 2012-series) must quarantine conflict cleanly
    mospi_conflict_json = tmp_path / "mospi_intrabatch_conflict.json"
    mospi_conflict_json.write_text(
        json.dumps(
            {
                "data": [
                    {"baseyear": "2012", "year": 2013, "month_code": 1, "month": "January", "state": "Karnataka", "sector": "Urban", "index": "106.0"},
                    {"baseyear": "2012", "year": 2013, "month_code": 1, "month": "January", "state": "Karnataka", "sector": "Urban", "index": "100.3"},
                ]
            }
        ),
        encoding="utf-8",
    )
    with SessionLocal() as db:
        conflict_res = execute_manual_official_import(
            db, source_slug="mospi", dataset_key="mospi_cpi_housing_urban_combined", file_path=mospi_conflict_json, dry_run=True, is_fixture=True
        )
        assert conflict_res["outcome_status"] == "partial_success"
        assert conflict_res["records_accepted"] == 1
        assert conflict_res["records_conflicting"] == 1
        assert conflict_res["records_quarantined"] == 1
