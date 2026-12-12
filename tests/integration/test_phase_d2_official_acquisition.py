"""Phase D2 — Official Data Acquisition Foundation Tests (Explicitly Isolated Fixtures)."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ai_agent.ops_tools import tool_get_data_source_health, tool_get_quarantine_summary
from backend.app.automation.workflows import run_data_source_health_check
from backend.app.db.models import AcquisitionAttempt, OfficialDataset, QuarantinedRecord
from backend.app.db.session import SessionLocal
from data_engine.connectors.bulk_parsers import file_sha256, read_tabular_file
from data_engine.pipeline.ingestion_service import run_connector_sync
from data_engine.pipeline.normalizer import resolve_district_mapping, resolve_state_mapping
from data_engine.pipeline.official_registry import (
    attempt_lawful_dataset_acquisition,
    compute_geographic_coverage_matrix,
    ensure_official_source_and_dataset_registry,
)
from data_engine.pipeline.validator import validate_dataset_licence_gate, validate_schema_drift


def test_d2_official_registry_and_licence_gate():
    with SessionLocal() as db:
        sync_stats = ensure_official_source_and_dataset_registry(db)
        assert sync_stats["total_datasets"] >= 11

        datasets = {d.dataset_key: d for d in db.query(OfficialDataset).all()}
        assert "rbi_hpi_all_india_quarterly" in datasets
        assert "rbi_dbie_hpi_18_cities" in datasets
        assert "nhb_residex_50_cities" in datasets
        assert "mospi_cpi_housing_urban_combined" in datasets
        assert "data_gov_in_pmay_urban_housing" in datasets
        assert "census_2011_state_populations" in datasets

        # NHB RESIDEX must be held restricted / unapproved for automated redistribution ingestion
        nhb = datasets["nhb_residex_50_cities"]
        assert nhb.license_status == "restricted"
        assert nhb.approved_for_ingestion is False

        gate_blocked = validate_dataset_licence_gate(nhb.license_status, nhb.approved_for_ingestion)
        assert gate_blocked.is_valid is False

        # Non-fixture connector sync must respect licence gate for NHB
        outcomes = {r["source"]: r for r in run_connector_sync(db, is_fixture=False)}
        assert outcomes["nhb_residex"]["status"] == "access_restricted"
        assert outcomes["nhb_residex"]["accepted"] == 0


def test_d2_checksum_deduplication_and_formats(tmp_path: Path):
    # Test JSON and XML parsers using explicitly isolated temp files (non-production fixtures)
    json_file = tmp_path / "rbi_fixture.json"
    json_file.write_text(
        json.dumps({"records": [{"quarter": "Q2:2026-27", "city": "Mumbai", "index_value": 122.4}]}),
        encoding="utf-8",
    )
    parsed_json = read_tabular_file(json_file)
    assert len(parsed_json) == 1
    assert parsed_json[0]["city"] == "Mumbai"

    xml_file = tmp_path / "ogd_fixture.xml"
    xml_file.write_text(
        "<dataset><row><state>Kerala</state><year>2026</year><value>104.2</value></row></dataset>",
        encoding="utf-8",
    )
    parsed_xml = read_tabular_file(xml_file)
    assert len(parsed_xml) == 1
    assert parsed_xml[0]["state"] == "Kerala"

    # Schema drift validator rejects missing required column groups
    drift_ok = validate_schema_drift(["quarter", "city", "index_value"], [{"quarter", "period_date"}, {"index_value", "hpi"}])
    assert drift_ok.is_valid is True
    drift_bad = validate_schema_drift(["quarter", "city"], [{"index_value", "hpi"}])
    assert drift_bad.is_valid is False

    # Duplicate checksum detection against local bulk file without overwriting
    sample_csv = tmp_path / "rbi_bulk_sample.csv"
    sample_csv.write_text("quarter,city,index_value\nQ1:2026-27,Jaipur,119.5\n", encoding="utf-8")
    expected_sha = file_sha256(sample_csv)

    with SessionLocal() as db:
        first = attempt_lawful_dataset_acquisition(
            db,
            dataset_key="rbi_dbie_hpi_18_cities",
            local_import_file=sample_csv,
        )
        assert first["status"] == "checksum_verified"
        assert first["sha256_checksum"] == expected_sha
        assert first["is_duplicate_download"] is False

        second = attempt_lawful_dataset_acquisition(
            db,
            dataset_key="rbi_dbie_hpi_18_cities",
            local_import_file=sample_csv,
        )
        assert second["status"] == "checksum_verified"
        assert second["sha256_checksum"] == expected_sha
        assert second["is_duplicate_download"] is True


def test_d2_true_resolution_geo_mapping_and_coverage():
    state_map = {"Delhi": 10, "Odisha": 21, "Uttarakhand": 35}
    assert resolve_state_mapping("Delhi (NCT)", state_map)["state_id"] == 10
    assert resolve_state_mapping("Orissa", state_map)["state_id"] == 21
    assert resolve_state_mapping("Uttaranchal", state_map)["state_id"] == 35
    assert resolve_state_mapping("Nonexistent State", state_map)["matched"] is False

    district_map = {"Gautam Buddha Nagar": 44}
    assert resolve_district_mapping("Gautam Buddha Nagar", district_map)["district_id"] == 44

    with SessionLocal() as db:
        cov = compute_geographic_coverage_matrix(db)
        summary = cov["summary"]
        assert summary["states_uts_total"] >= 36
        assert summary["cities_total"] >= 27
        assert summary["integrity_checks"]["orphan_cities"] == 0
        assert summary["integrity_checks"]["orphan_districts"] == 0
        assert summary["integrity_checks"]["orphan_localities"] == 0


def test_d2_api_ops_tools_and_automation_workflow(client: TestClient):
    ds_res = client.get("/api/v1/system/official-datasets")
    assert ds_res.status_code == 200
    ds_payload = ds_res.json()
    assert ds_payload["total_datasets"] >= 11
    assert ds_payload["licence_verified_count"] >= 6

    cov_res = client.get("/api/v1/system/geographic-coverage?search=Mumbai")
    assert cov_res.status_code == 200
    cov_payload = cov_res.json()
    assert cov_payload["filtered_count"] >= 1
    assert cov_payload["cities"][0]["city_name"] == "Mumbai"

    # Acquire POST must enforce authentication and Analyst/Admin role
    assert client.post("/api/v1/system/official-datasets/acquire?dataset_key=data_gov_in_pmay_urban_housing").status_code == 401
    a_login = client.post(
        "/api/v1/auth/login",
        json={"email": "analyst@prophecy.ai", "password": "ProphecyAnalyst!2026"},
    ).json()
    acq_res = client.post(
        "/api/v1/system/official-datasets/acquire?dataset_key=data_gov_in_pmay_urban_housing",
        headers={"Authorization": f"Bearer {a_login['access_token']}"},
    )
    assert acq_res.status_code == 200
    assert acq_res.json()["status"] == "auth_required"

    with SessionLocal() as db:
        health = run_data_source_health_check(db)
        assert health["official_datasets_total"] >= 11
        assert health["licence_verified_datasets"] >= 6
        assert "official_datasets" in tool_get_data_source_health(db)

        # Ensure QuarantinedRecord summarization uses valid columns (`rejection_reason`, `quarantined_at`)
        db.add(
            QuarantinedRecord(
                source_id=1,
                entity_type="market_index",
                rejection_reason="[TEST FIXTURE] D2 quarantine serialization verification",
                validation_issues_json=[],
            )
        )
        db.commit()
        q_sum = tool_get_quarantine_summary(db)
        assert q_sum["quarantined_table_count"] >= 1
        assert any("D2 quarantine serialization" in (s.get("reason") or "") for s in q_sum["recent_quarantined_samples"])
