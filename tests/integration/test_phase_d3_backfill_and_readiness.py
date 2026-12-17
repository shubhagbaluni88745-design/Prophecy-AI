"""Phase D3 — Controlled National Backfill, Licensing Audit & Readiness Integration Tests."""

from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from ai_agent.ops_tools import tool_get_data_source_health
from backend.app.db.models import City, MarketIndex, QuarantinedRecord
from backend.app.db.session import SessionLocal
from data_engine.connectors.indian_sources import DataGovInConnector
from data_engine.pipeline.d3_readiness import (
    BackfillRequest,
    build_d3_source_access_and_licensing_matrix,
    compute_d3_geographic_and_state_coverage,
    compute_d3_readiness_summary,
    get_credential_requirements_status,
    run_controlled_backfill,
)


def test_d3_source_access_matrix_and_safe_credential_posture():
    creds = get_credential_requirements_status()
    env_vars = {c["env_var"] for c in creds}
    assert {"DATA_GOV_IN_API_KEY", "MOSPI_API_TOKEN", "LICENSED_LISTINGS_API_URL", "LICENSED_LISTINGS_API_KEY"}.issubset(env_vars)
    for c in creds:
        assert isinstance(c["is_configured"], bool)

    with SessionLocal() as db:
        matrix = build_d3_source_access_and_licensing_matrix(db)
        by_key = {d["dataset_key"]: d for d in matrix["datasets"]}
        assert by_key["nhb_residex_50_cities"]["d3_status"] == "licence_review_required"
        assert by_key["nhb_residex_50_cities"]["automated_ingestion_permitted"] is False
        assert by_key["rbi_hpi_all_india_quarterly"]["d3_status"] == "approved_for_ingestion"
        assert by_key["data_gov_in_pmay_urban_housing"]["d3_status"] == "auth_required"


def test_d3_controlled_backfill_gates_resume_conflict_and_idempotency(tmp_path: Path):
    with SessionLocal() as db:
        # 1. Restricted licence blocked
        nhb_res = run_controlled_backfill(db, BackfillRequest(dataset_key="nhb_residex_50_cities"))
        assert nhb_res["status"] == "licence_review_required"
        assert nhb_res["accepted"] == 0

        # 2. Missing credential blocked cleanly
        ogd_res = run_controlled_backfill(db, BackfillRequest(dataset_key="data_gov_in_pmay_urban_housing"))
        assert ogd_res["status"] == "auth_required"
        assert ogd_res["accepted"] == 0

        # 3. Interrupted backfill -> resume safely without duplicating first record
        rbi_csv = tmp_path / "rbi_d3_fixture.csv"
        rbi_csv.write_text(
            "quarter,city,index_value,yoy_change_pct,base_period\n"
            "Q1:2026-27,Mumbai,121.0,4.1,FY 2022-23 = 100\n"
            "Q2:2026-27,Mumbai,123.5,5.0,FY 2022-23 = 100\n"
            "Q2:2026-27,UnknownCityXYZ,110.0,1.0,FY 2022-23 = 100\n",
            encoding="utf-8",
        )
        first_part = run_controlled_backfill(
            db,
            BackfillRequest(
                dataset_key="rbi_dbie_hpi_18_cities",
                local_file_path=rbi_csv,
                simulate_interrupt_after=1,
                is_fixture=True,
            ),
        )
        assert first_part["status"] == "interrupted_resumable"
        assert first_part["accepted"] == 1
        assert first_part["cursor_offset"] == 1
        assert first_part["resumable"] is True

        resumed = run_controlled_backfill(
            db,
            BackfillRequest(
                dataset_key="rbi_dbie_hpi_18_cities",
                local_file_path=rbi_csv,
                resume_from_run_id=first_part["run_id"],
                is_fixture=True,
            ),
        )
        assert resumed["status"] == "completed_with_quarantine"
        assert resumed["accepted"] == 1
        assert resumed["quarantined"] == 1

        # 4. Idempotent re-ingestion produces 0 accepted, 2 deduplicated
        repeat = run_controlled_backfill(
            db,
            BackfillRequest(
                dataset_key="rbi_dbie_hpi_18_cities",
                local_file_path=rbi_csv,
                is_fixture=True,
            ),
        )
        assert repeat["accepted"] == 0
        assert repeat["deduplicated"] == 2

        # 5. Conflicting value triggers conflicting_observation quarantine without overwriting existing record
        conflict_csv = tmp_path / "rbi_d3_conflict_fixture.csv"
        conflict_csv.write_text(
            "quarter,city,index_value,yoy_change_pct,base_period\n"
            "Q1:2026-27,Mumbai,199.9,9.9,FY 2022-23 = 100\n",
            encoding="utf-8",
        )
        conflict = run_controlled_backfill(
            db,
            BackfillRequest(
                dataset_key="rbi_dbie_hpi_18_cities",
                local_file_path=conflict_csv,
                is_fixture=True,
            ),
        )
        assert conflict["conflicting"] == 1
        assert conflict["quarantined"] == 1
        assert conflict["accepted"] == 0

        # Original value preserved
        mumbai = db.query(City).filter(City.name == "Mumbai").first()
        kept = (
            db.query(MarketIndex)
            .filter(MarketIndex.city_id == mumbai.id, MarketIndex.period_date == date(2026, 6, 1))
            .first()
        )
        assert kept is not None and kept.index_value == 121.0

        # Schema drift quarantine
        bad_schema_csv = tmp_path / "rbi_bad_schema.csv"
        bad_schema_csv.write_text("foo,bar\n1,2\n", encoding="utf-8")
        drift = run_controlled_backfill(
            db,
            BackfillRequest(
                dataset_key="rbi_dbie_hpi_18_cities",
                local_file_path=bad_schema_csv,
                is_fixture=True,
            ),
        )
        assert drift["status"] == "quarantined"


def test_d3_datagov_pagination_and_backoff_params(monkeypatch: pytest.MonkeyPatch):
    conn = DataGovInConnector()
    captured = {}
    monkeypatch.setattr(
        "data_engine.connectors.indian_sources.get_settings",
        lambda: SimpleNamespace(DATA_GOV_IN_API_KEY="TEST_KEY_NOT_REAL", REQUEST_TIMEOUT_SECONDS=4),
    )

    def _fake_get(url, params=None, timeout=10.0):
        captured["url"] = url
        captured["params"] = params
        captured["timeout"] = timeout
        return SimpleNamespace(json=lambda: {"records": [{"state": "Kerala"}], "total": 1, "title": "OGD Fixture"})

    monkeypatch.setattr(conn, "http_get_with_retry", _fake_get)
    res = conn.fetch(resource_id="res-uuid-123", limit=50, offset=100)
    assert res.connection_status == "connected"
    assert captured["params"]["offset"] == 100
    assert captured["params"]["limit"] == 50
    assert captured["timeout"] == 4.0


def test_d3_geographic_coverage_readiness_and_apis(client: TestClient):
    with SessionLocal() as db:
        geo = compute_d3_geographic_and_state_coverage(db)
        summary = geo["summary"]
        assert summary["states_uts_total"] >= 36
        assert summary["cities_ready_for_real_data_training"] == 0
        # Synthetic NCR pilot cities must NEVER become READY_FOR_MODEL_RESEARCH without real observations
        by_city = {c["city_name"]: c for c in geo["cities"]}
        assert by_city["Noida"]["coverage_classification"] == "synthetic_demo_only"
        assert by_city["Noida"]["real_data_training_ready"] is False

        ops = tool_get_data_source_health(db)
        assert "credential_requirements" in ops
        assert "d3_geographic_summary" in ops

    # Public/UI readiness endpoint works cleanly
    r_res = client.get("/api/v1/system/d3/readiness?search=Noida")
    assert r_res.status_code == 200
    body = r_res.json()
    assert body["filtered_cities_count"] >= 1
    assert body["separated_readiness_scores"]["mean_city_data_quality_score"] >= 0.0

    # Backfill POST enforces Auth + Role
    assert client.post("/api/v1/system/d3/backfill", json={"dataset_key": "nhb_residex_50_cities"}).status_code == 401
    a_login = client.post(
        "/api/v1/auth/login",
        json={"email": "analyst@prophecy.ai", "password": "ProphecyAnalyst!2026"},
    ).json()
    b_res = client.post(
        "/api/v1/system/d3/backfill",
        json={"dataset_key": "rbi_hpi_all_india_quarterly", "dry_run": True},
        headers={"Authorization": f"Bearer {a_login['access_token']}"},
    )
    assert b_res.status_code == 200
    assert b_res.json()["status"] in {"completed", "auth_required", "access_restricted"}
