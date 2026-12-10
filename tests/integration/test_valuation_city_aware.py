def test_property_coverage_reports_5_modeled_and_gated_national_cities(client):
    resp = client.get("/api/v1/property/coverage")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_cities"] == 89
    assert body["modeled_city_count"] == 5

    by_name = {c["city_name"]: c for c in body["cities"]}
    for ncr_city in ("Delhi", "Noida", "Greater Noida", "Ghaziabad", "Gurugram"):
        assert by_name[ncr_city]["valuation_model_available"] is True
        assert by_name[ncr_city]["city_holdout_metrics"] is not None
        assert by_name[ncr_city]["city_holdout_metrics"]["mae"] > 0

    for unmodeled in ("Mumbai", "Pune", "Bengaluru", "Kochi", "Faridabad"):
        assert by_name[unmodeled]["valuation_model_available"] is False
        assert by_name[unmodeled]["unavailable_reason"] is not None


def test_city_aware_valuation_gating_and_explainability(client):
    geo = client.get("/api/v1/market/states").json()
    noida = next(c for c in geo["cities"] if c["name"] == "Noida")
    sec62 = next(l for l in geo["localities"] if l["name"] == "Sector 62")
    mumbai = next(c for c in geo["cities"] if c["name"] == "Mumbai")
    bandra = next(l for l in geo["localities"] if l["name"] == "Bandra West")
    kochi = next(c for c in geo["cities"] if c["name"] == "Kochi")

    # 1. Modeled NCR city + supported residential apartment -> available
    ok = client.post(
        "/api/v1/property/valuation",
        json={
            "city_id": noida["id"],
            "locality_id": sec62["id"],
            "property_segment": "residential",
            "property_type": "apartment",
            "built_up_area_sqft": 1500,
            "carpet_area_sqft": 1120,
            "bedrooms": 3,
            "bathrooms": 2,
            "property_age_years": 2,
            "floor_number": 5,
            "total_floors": 16,
            "condition": "good",
        },
    )
    assert ok.status_code == 200
    ok_body = ok.json()
    assert ok_body["valuation_status"] == "available"
    assert ok_body["city_model_available"] is True
    assert ok_body["estimated_value_inr"] > 5000000
    assert ok_body["city_validation_metrics"] is not None
    assert len(ok_body["data_sources"]) >= 1
    assert ok_body["observation_date_range"]["min_date"] < ok_body["observation_date_range"]["max_date"]
    assert any("not causal" in s.lower() for s in ok_body["explanation_summary"])

    # 2. Unmodeled metro (Mumbai / Bandra West) -> strictly unavailable (no NCR weight transfer)
    mum_resp = client.post(
        "/api/v1/property/valuation",
        json={
            "city_id": mumbai["id"],
            "locality_id": bandra["id"],
            "property_type": "apartment",
            "built_up_area_sqft": 1200,
            "bedrooms": 2,
            "bathrooms": 2,
        },
    )
    assert mum_resp.status_code == 200
    mum_body = mum_resp.json()
    assert mum_body["valuation_status"] == "unavailable"
    assert mum_body["estimated_value_inr"] is None
    assert mum_body["city_model_available"] is False

    # 3. Pending city with 0 localities (Kochi) -> unavailable
    kochi_resp = client.post(
        "/api/v1/property/valuation",
        json={"city_id": kochi["id"], "built_up_area_sqft": 1400},
    )
    assert kochi_resp.status_code == 200
    assert kochi_resp.json()["valuation_status"] == "unavailable"

    # 4. Unsupported property type (plot) or segment (commercial) -> unavailable
    plot_resp = client.post(
        "/api/v1/property/valuation",
        json={"city_id": noida["id"], "locality_id": sec62["id"], "property_type": "plot", "built_up_area_sqft": 1800},
    )
    assert plot_resp.status_code == 200
    assert plot_resp.json()["valuation_status"] == "unavailable"

    comm_resp = client.post(
        "/api/v1/property/valuation",
        json={"city_id": noida["id"], "locality_id": sec62["id"], "property_segment": "commercial", "built_up_area_sqft": 1800},
    )
    assert comm_resp.status_code == 200
    assert comm_resp.json()["valuation_status"] == "unavailable"

    # 5. Mismatched city_id and locality_id -> 422
    mismatch = client.post(
        "/api/v1/property/valuation",
        json={"city_id": mumbai["id"], "locality_id": sec62["id"], "built_up_area_sqft": 1400},
    )
    assert mismatch.status_code == 422
