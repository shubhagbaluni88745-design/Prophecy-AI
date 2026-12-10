"""Integration tests for Phase 7 — Scenario-Based Market Simulation, Persistence & AI Agent."""

from fastapi.testclient import TestClient


def _login(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return resp.json()["access_token"]


def _find_city(client: TestClient, name: str) -> dict:
    cities = client.get("/api/v1/market/cities").json()["items"]
    return next(c for c in cities if c["name"] == name)


def test_phase7_scenario_run_comparison_missing_rent_and_validation(client: TestClient):
    noida = _find_city(client, "Noida")
    kochi = _find_city(client, "Kochi")
    noida_locs = client.get(f"/api/v1/localities?city_id={noida['id']}").json()["items"]

    # 1. Run multi-factor scenario with rent + financing
    resp = client.post(
        "/api/v1/simulation/run",
        json={
            "scenario_name": "Rate Shock +100bps",
            "assumptions": {
                "city_id": noida["id"],
                "locality_id": noida_locs[0]["id"],
                "horizon_months": 12,
                "interest_rate_delta_bps": 100.0,
                "property_demand_change_pct": -5.0,
                "housing_supply_change_pct": 5.0,
                "rental_demand_change_pct": 4.0,
                "infra_delay_months": 6,
                "operating_cost_change_pct": 10.0,
                "vacancy_rate_delta_pp": 2.0,
                "expected_monthly_rent_inr": 36000.0,
                "base_vacancy_rate_pct": 5.0,
                "monthly_maintenance_inr": 4000.0,
                "use_financing": True,
                "base_interest_rate_pct": 8.65,
                "loan_tenure_years": 20,
            },
            "include_comparison": True,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["simulation_status"] == "simulated"
    assert data["is_hypothetical_scenario"] is True
    assert data["overall_ranking_applied"] is False
    assert data["baseline_anchor"]["is_synthetic"] is True
    assert data["scenario_outputs"]["price_adjustment_pct"] < 0
    assert data["scenario_outputs"]["financial_outputs"]["available"] is True
    assert len(data["scenario_comparison"]) == 4
    assert len(data["sensitivity_decomposition"]) == 9
    assert len(data["locality_scenarios"]) >= 1

    # 2. Without monthly rent, financials report unavailable cleanly
    no_rent = client.post(
        "/api/v1/simulation/run",
        json={
            "assumptions": {"city_id": noida["id"], "interest_rate_delta_bps": 50.0},
            "include_comparison": False,
        },
    )
    assert no_rent.status_code == 200
    assert no_rent.json()["scenario_outputs"]["financial_outputs"]["available"] is False

    # 3. Pending city with zero data (Kochi) cleanly reports unavailable
    pending = client.post(
        "/api/v1/simulation/run",
        json={"assumptions": {"city_id": kochi["id"], "interest_rate_delta_bps": 100.0}},
    )
    assert pending.status_code == 200
    assert pending.json()["simulation_status"] == "unavailable"

    # 4. Out-of-range inputs rejected with 422
    bad = client.post(
        "/api/v1/simulation/run",
        json={"assumptions": {"city_id": noida["id"], "interest_rate_delta_bps": 9999.0}},
    )
    assert bad.status_code == 422


def test_phase7_saved_scenarios_ownership_and_crud(client: TestClient):
    noida = _find_city(client, "Noida")

    # Unauthenticated blocked cleanly
    assert client.get("/api/v1/simulation/scenarios").status_code == 401
    assert (
        client.post(
            "/api/v1/simulation/scenarios",
            json={"name": "Unauth", "assumptions": {"city_id": noida["id"]}},
        ).status_code
        == 401
    )

    analyst_tok = _login(client, "analyst@prophecy.ai", "ProphecyAnalyst!2026")
    admin_tok = _login(client, "admin@prophecy.ai", "ProphecyAdmin!2026")
    analyst_h = {"Authorization": f"Bearer {analyst_tok}"}
    admin_h = {"Authorization": f"Bearer {admin_tok}"}

    created = client.post(
        "/api/v1/simulation/scenarios",
        headers=analyst_h,
        json={
            "name": "My Noida Rate Test",
            "notes": "Initial check",
            "assumptions": {"city_id": noida["id"], "interest_rate_delta_bps": 100.0},
        },
    )
    assert created.status_code == 201
    sid = created.json()["id"]

    # Owner can list, restore, and rename
    listed = client.get("/api/v1/simulation/scenarios", headers=analyst_h).json()["items"]
    assert any(item["id"] == sid for item in listed)
    assert client.get(f"/api/v1/simulation/scenarios/{sid}", headers=analyst_h).status_code == 200

    renamed = client.patch(
        f"/api/v1/simulation/scenarios/{sid}",
        headers=analyst_h,
        json={"name": "Renamed Rate Test"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Renamed Rate Test"

    # Different user (even Admin) cannot access/modify/delete private scenario (403)
    assert client.get(f"/api/v1/simulation/scenarios/{sid}", headers=admin_h).status_code == 403
    assert client.patch(f"/api/v1/simulation/scenarios/{sid}", headers=admin_h, json={"name": "Hijack"}).status_code == 403
    assert client.delete(f"/api/v1/simulation/scenarios/{sid}", headers=admin_h).status_code == 403
    assert all(item["id"] != sid for item in client.get("/api/v1/simulation/scenarios", headers=admin_h).json()["items"])

    # Owner deletes cleanly
    assert client.delete(f"/api/v1/simulation/scenarios/{sid}", headers=analyst_h).status_code == 200


def test_phase7_ai_assistant_and_report_integration(client: TestClient):
    noida = _find_city(client, "Noida")

    # Natural-language what-if query runs controlled simulation tool
    res = client.post(
        "/api/v1/agent/query",
        json={"query": "What happens if interest rates increase by 1% in Noida?"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "market_scenario_simulation"
    assert any(t["tool_name"] == "run_market_scenario_simulation" for t in body["tools_executed"])
    assert any("HYPOTHETICAL SCENARIO" in kf for kf in body["key_findings"])
    assert any(c["data_origin"] == "hypothetical_scenario" for c in body["citations"])

    # Scenario report + PDF export
    tok = _login(client, "analyst@prophecy.ai", "ProphecyAnalyst!2026")
    headers = {"Authorization": f"Bearer {tok}"}
    rep = client.post(
        "/api/v1/agent/reports/generate",
        headers=headers,
        json={
            "report_type": "market_scenario",
            "city_id": noida["id"],
            "scenario_assumptions": {"interest_rate_delta_bps": 100},
        },
    )
    assert rep.status_code == 200
    assert rep.json()["report_type"] == "market_scenario"

    pdf_res = client.post(
        "/api/v1/agent/reports/export-pdf",
        headers=headers,
        json={
            "report_type": "market_scenario",
            "city_id": noida["id"],
            "scenario_assumptions": {"interest_rate_delta_bps": 100},
        },
    )
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF-")
