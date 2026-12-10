"""Integration tests for Phase 4 — Investment & Rental Yield Intelligence API."""

from fastapi.testclient import TestClient


def _find_city(client: TestClient, name: str) -> dict:
    resp = client.get("/api/v1/market/cities")
    assert resp.status_code == 200
    cities = resp.json()["items"]
    match = next((c for c in cities if c["name"] == name), None)
    assert match is not None, f"City {name} not found"
    return match


def test_locality_intelligence_separates_history_and_withholds_unverified_rental(client: TestClient):
    noida = _find_city(client, "Noida")
    locs = client.get(f"/api/v1/localities?city_id={noida['id']}").json()["items"]
    loc = locs[0]

    resp = client.get(
        "/api/v1/investment/locality-intelligence",
        params={"city_id": noida["id"], "locality_id": loc["id"], "property_category": "apartment"},
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["geography"]["city_name"] == "Noida"
    assert data["geography"]["locality_name"] == loc["name"]
    assert data["overall_ranking_applied"] is False

    # Rental feed is genuinely unintegrated — never fabricated
    rental = data["rental_intelligence"]
    assert rental["rental_data_available"] is False
    assert rental["asking_rent"]["available"] is False
    assert rental["verified_rental_transactions"]["available"] is False
    assert rental["gross_rental_yield_observed_pct"] is None

    # Noida has >= 12m historical asking series -> marked non-guaranteed observation
    ha = data["historical_appreciation"]
    assert ha["available"] is True
    assert ha["is_historical_observation_only"] is True
    assert ha["is_guarantee_of_future_return"] is False
    assert len(data["provenance"]["sources"]) >= 1

    # Mumbai (< 12 months) must withhold appreciation
    mumbai = _find_city(client, "Mumbai")
    mum_resp = client.get("/api/v1/investment/locality-intelligence", params={"city_id": mumbai["id"]})
    assert mum_resp.status_code == 200
    assert mum_resp.json()["historical_appreciation"]["available"] is False


def test_investment_analyze_with_financing_and_custom_scenarios(client: TestClient):
    noida = _find_city(client, "Noida")
    locs = client.get(f"/api/v1/localities?city_id={noida['id']}").json()["items"]

    payload = {
        "city_id": noida["id"],
        "locality_id": locs[0]["id"],
        "property_segment": "residential",
        "property_type": "apartment",
        "built_up_area_sqft": 1500,
        "purchase_price_source": "user_input",
        "purchase_price_inr": 10000000,
        "registration_stamp_duty_inr": 600000,
        "brokerage_inr": 100000,
        "furnishing_inr": 300000,
        "expected_monthly_rent_inr": 40000,
        "vacancy_rate_pct": 5,
        "monthly_maintenance_inr": 4000,
        "annual_property_tax_inr": 12000,
        "use_financing": True,
        "down_payment_inr": 2500000,
        "annual_interest_rate_pct": 8.5,
        "loan_tenure_years": 20,
        "custom_scenarios": [
            {"name": "Stress Case", "monthly_rent_inr": 35000, "vacancy_rate_pct": 10}
        ],
    }

    resp = client.post("/api/v1/investment/analyze", json=payload)
    assert resp.status_code == 200
    data = resp.json()

    assert data["analysis_status"] == "calculated"
    assert data["input_provenance"]["purchase_price_source"] == "user_assumption"
    assert data["input_provenance"]["monthly_rent_source"] == "user_assumption"

    m = data["metrics"]
    assert m["gross_rental_yield_pct"] == 4.8
    assert m["net_rental_yield_pct"] == 3.6
    assert m["acquisition_breakdown"]["total_acquisition_cost_inr"] == 11000000.0

    fin = data["financing"]
    assert fin["financing_status"] == "computed"
    assert fin["ltv_pct"] == 75.0
    assert fin["emi_breakdown"]["monthly_emi_inr"] > 60000

    sens = data["sensitivities"]
    assert sens["available"] is True
    assert sens["is_hypothetical_scenario"] is True
    assert len(sens["vacancy_sensitivity"]) >= 4
    assert len(sens["rental_income_sensitivity"]) == 5
    assert len(sens["interest_rate_sensitivity"]) == 6
    assert len(sens["maintenance_cost_sensitivity"]) == 5
    assert any(s["scenario_name"] == "Custom: Stress Case" for s in sens["scenario_comparison"])


def test_investment_analyze_missing_rent_valuation_gating_and_validation(client: TestClient):
    noida = _find_city(client, "Noida")
    kochi = _find_city(client, "Kochi")

    # 1. Missing monthly rent returns insufficient_inputs cleanly without fabricating rent
    no_rent = client.post(
        "/api/v1/investment/analyze",
        json={
            "city_id": noida["id"],
            "purchase_price_source": "user_input",
            "purchase_price_inr": 10000000,
        },
    )
    assert no_rent.status_code == 200
    nr_data = no_rent.json()
    assert nr_data["analysis_status"] == "partial_missing_inputs"
    assert nr_data["metrics"]["yield_status"] == "insufficient_inputs"
    assert nr_data["metrics"]["gross_rental_yield_pct"] is None

    # 2. Valuation-backed pricing requires locality_id, succeeds on modeled Noida, and gates unmodeled Kochi
    noida_locs = client.get(f"/api/v1/localities?city_id={noida['id']}").json()["items"]
    modeled_val = client.post(
        "/api/v1/investment/analyze",
        json={
            "city_id": noida["id"],
            "locality_id": noida_locs[0]["id"],
            "built_up_area_sqft": 1500,
            "purchase_price_source": "valuation_estimate",
            "expected_monthly_rent_inr": 36000,
        },
    )
    assert modeled_val.status_code == 200
    mv_data = modeled_val.json()
    assert mv_data["analysis_status"] == "calculated"
    assert mv_data["input_provenance"]["purchase_price_source"] == "model_estimate"
    assert mv_data["valuation_estimate"]["estimated_value_inr"] > 0

    gated_val = client.post(
        "/api/v1/investment/analyze",
        json={
            "city_id": kochi["id"],
            "built_up_area_sqft": 1500,
            "purchase_price_source": "valuation_estimate",
            "expected_monthly_rent_inr": 30000,
        },
    )
    assert gated_val.status_code == 200
    assert gated_val.json()["analysis_status"] == "unavailable"

    # 3. Invalid zero purchase price fails Pydantic validation (422)
    bad = client.post(
        "/api/v1/investment/analyze",
        json={"city_id": noida["id"], "purchase_price_source": "user_input", "purchase_price_inr": 0},
    )
    assert bad.status_code == 422
