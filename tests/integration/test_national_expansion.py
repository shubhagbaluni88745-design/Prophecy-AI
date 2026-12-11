import csv
import io
import json
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.db.models import EconomicIndicator, InfrastructureProject, MarketIndex
from backend.app.db.session import SessionLocal
from data_engine.pipeline.national_exporter import export_national_datasets, run_national_import


def test_national_states_uts_districts_and_search(client: TestClient):
    res = client.get("/api/v1/market/states")
    assert res.status_code == 200
    body = res.json()

    # 28 States + 8 Union Territories = 36
    states = body["states"]
    assert len(states) == 36
    uts = [s for s in states if s["is_union_territory"]]
    full_states = [s for s in states if not s["is_union_territory"]]
    assert len(uts) == 8
    assert len(full_states) == 28

    # Districts & 89 Urban Centres exposed
    assert len(body["districts"]) >= 75
    assert len(body["cities"]) == 89

    # Verify newly added state/UT cities & district/metro search
    guwahati = client.get("/api/v1/market/cities?q=Kamrup").json()
    assert any(c["name"] == "Guwahati" for c in guwahati["items"])

    mmr = client.get("/api/v1/market/cities?q=Mumbai%20Metropolitan").json()
    mmr_names = {c["name"] for c in mmr["items"]}
    assert {"Mumbai", "Thane", "Navi Mumbai"}.issubset(mmr_names)

    # Distinct verified coordinates for Amaravati vs Vijayawada
    cities_by_name = {c["name"]: c for c in body["cities"]}
    assert cities_by_name["Amaravati"]["latitude"] != cities_by_name["Vijayawada"]["latitude"]
    assert cities_by_name["Leh"]["state_name"] == "Ladakh"
    assert cities_by_name["Leh"]["real_data_coverage_score"] == 0.0
    assert cities_by_name["Leh"]["data_availability_status"] == "data_collection_pending"

    # Visakhapatnam NHB RESIDEX coverage corrected without duplicates or mutating sibling AP/other flags
    vizag_matches = [c for c in body["cities"] if c["name"] == "Visakhapatnam"]
    assert len(vizag_matches) == 1
    assert vizag_matches[0]["state_name"] == "Andhra Pradesh"
    assert vizag_matches[0]["nhb_residex_covered"] is True
    assert cities_by_name["Vijayawada"]["nhb_residex_covered"] is True
    assert cities_by_name["Amaravati"]["nhb_residex_covered"] is False
    assert cities_by_name["Tirupati"]["nhb_residex_covered"] is False
    assert cities_by_name["Shimla"]["nhb_residex_covered"] is False
    assert cities_by_name["Surat"]["nhb_residex_covered"] is True


def test_verified_reference_indicators_and_zero_fabricated_metrics_for_new_cities(client: TestClient):
    # Ensure official indicators can be seeded idempotently into isolated test DB
    with SessionLocal() as db:
        summary1 = run_national_import(db)
        summary2 = run_national_import(db)
        assert summary1 == summary2
        assert summary1["rbi_hpi_points"] == 4
        assert summary1["mohua_metro_projects"] >= 17
        assert summary1["census_2011_state_indicators"] >= 30

        rbi_rows = db.query(MarketIndex).filter(MarketIndex.is_synthetic.is_(False)).all()
        assert len(rbi_rows) == 4
        assert all(r.base_period == "FY 2022-23 = 100" for r in rbi_rows)

        metro_rows = db.query(InfrastructureProject).filter(InfrastructureProject.is_synthetic.is_(False)).all()
        assert len(metro_rows) >= 17

        census_rows = db.query(EconomicIndicator).filter(EconomicIndicator.data_origin == "census_of_india_2011").all()
        assert len(census_rows) >= 30

    # Newly added city must NOT fabricate valuations or forecasts
    states_resp = client.get("/api/v1/market/states").json()
    guwahati = next(c for c in states_resp["cities"] if c["name"] == "Guwahati")
    assert guwahati["forecast_available"] is False

    fc_res = client.get(f"/api/v1/market/forecast?city_id={guwahati['id']}&horizon_months=12")
    assert fc_res.status_code == 200
    assert fc_res.json()["forecast_status"] == "unavailable"

    val_res = client.post(
        "/api/v1/property/valuation",
        json={
            "city_id": guwahati["id"],
            "property_type": "apartment",
            "property_segment": "residential",
            "built_up_area_sqft": 1200,
            "bedrooms": 2,
            "property_age_years": 3,
        },
    )
    assert val_res.status_code == 200
    assert val_res.json()["valuation_status"] == "unavailable"

    # AI Assistant refuses cross-city price transfer for newly added UT city Leh
    ai_res = client.post("/api/v1/agent/query", json={"query": "What is the property valuation for Leh?"})
    assert ai_res.status_code == 200
    assert ai_res.json()["refusal_or_caution"] is not None


def test_location_inventory_endpoint_and_national_exports(client: TestClient, tmp_path: Path):
    inv_json = client.get("/api/v1/system/location-inventory")
    assert inv_json.status_code == 200
    body = inv_json.json()
    assert body["database_totals"]["states_and_uts"] == 36
    assert body["database_totals"]["cities_and_urban_centres"] == 89
    assert body["database_totals"]["cities_geographic_only"] >= 70
    assert body["integrity_audit"]["orphaned_cities"] == []
    assert body["integrity_audit"]["duplicate_cities"] == []

    inv_csv = client.get("/api/v1/system/location-inventory?format=csv")
    assert inv_csv.status_code == 200
    assert "text/csv" in inv_csv.headers["content-type"]
    rows = list(csv.DictReader(io.StringIO(inv_csv.text)))
    assert len(rows) == 89

    # Test machine-readable export pipeline into temp directory
    with SessionLocal() as db:
        out = export_national_datasets(db, str(tmp_path / "national"))
    assert Path(out["files"]["data_dictionary"]).exists()
    assert Path(out["files"]["source_manifest"]).exists()
    manifest = json.loads(Path(out["files"]["source_manifest"]).read_text(encoding="utf-8"))
    assert len(manifest["sources"]) >= 5
