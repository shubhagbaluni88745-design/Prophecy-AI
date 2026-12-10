def test_health_and_overview(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["database_connected"] is True

    ov = client.get("/api/v1/market/overview")
    assert ov.status_code == 200
    body = ov.json()
    assert body["kpis"]["tracked_localities"] >= 20
    assert body["kpis"]["demonstration_mode"] is True
    assert len(body["historical_trend"]) > 0
    assert len(body["recent_observations"]) > 0


def test_trends_separate_asking_and_registered(client):
    geo = client.get("/api/v1/market/states").json()
    noida = next(c for c in geo["cities"] if c["name"] == "Noida")
    r = client.get(f"/api/v1/market/trends?city_id={noida['id']}&property_category=apartment")
    assert r.status_code == 200
    data = r.json()
    assert len(data["series"]) >= 36
    sample = data["series"][-1]
    assert sample["asking_median_psf_inr"] > sample["registered_median_psf_inr"]
    assert sample["is_synthetic"] is True


def test_forecast_sufficient_and_insufficient_gates(client):
    geo = client.get("/api/v1/market/states").json()
    noida = next(c for c in geo["cities"] if c["name"] == "Noida")
    mumbai = next(c for c in geo["cities"] if c["name"] == "Mumbai")

    ok_fc = client.get(f"/api/v1/market/forecast?city_id={noida['id']}&horizon_months=12")
    assert ok_fc.status_code == 200
    ok_body = ok_fc.json()
    assert ok_body["data_sufficiency_status"] == "sufficient"
    assert len(ok_body["forecast"]) == 12
    assert ok_body["is_simulated_forecast"] is True

    sparse_fc = client.get(f"/api/v1/market/forecast?city_id={mumbai['id']}&horizon_months=36")
    assert sparse_fc.status_code == 200
    sparse_body = sparse_fc.json()
    assert sparse_body["data_sufficiency_status"] == "insufficient_data"
    assert sparse_body["forecast"] == []


def test_property_valuation_endpoint(client):
    geo = client.get("/api/v1/market/states").json()
    dwarka = next(l for l in geo["localities"] if l["name"] == "Dwarka")
    resp = client.post(
        "/api/v1/property/valuation",
        json={
            "locality_id": dwarka["id"],
            "property_type": "apartment",
            "built_up_area_sqft": 1600,
            "carpet_area_sqft": 1200,
            "bedrooms": 3,
            "bathrooms": 2,
            "property_age_years": 3,
            "floor_number": 5,
            "total_floors": 12,
            "parking_available": True,
            "condition": "good",
        },
    )
    assert resp.status_code == 200
    val = resp.json()
    assert val["estimated_value_inr"] > 5000000
    assert val["prediction_interval_inr"]["lower"] < val["estimated_value_inr"] < val["prediction_interval_inr"]["upper"]
    assert len(val["contributing_factors"]) > 0
    assert val["is_simulated_estimate"] is True


def test_localities_surveillance_news_and_system_health(client):
    locs = client.get("/api/v1/localities?q=Sector").json()
    assert locs["total"] >= 3
    first_id = locs["items"][0]["id"]
    detail = client.get(f"/api/v1/localities/{first_id}").json()
    assert detail["locality"]["id"] == first_id

    anom = client.get("/api/v1/surveillance/anomalies").json()
    assert anom["total"] > 0

    news = client.get("/api/v1/news").json()
    assert news["total"] >= 1

    infra = client.get("/api/v1/infrastructure").json()
    assert infra["total"] >= 5

    dh = client.get("/api/v1/system/data-health").json()
    assert dh["inventory"]["quarantined_records_logged"] >= 3
    assert any(s["slug"] == "nhb_residex" and s["connection_status"] == "adapter_only" for s in dh["sources"])

    mh = client.get("/api/v1/system/model-health").json()
    assert mh["total_registered_models"] >= 4
    assert len(mh["production_models"]) == 1


def test_ai_agent_executes_tools_and_blocks_transactions(client):
    comp = client.post("/api/v1/agent/query", json={"query": "Compare Sector 62 and Sector 150"})
    assert comp.status_code == 200
    c_body = comp.json()
    tool_names = [t["tool_name"] for t in c_body["tools_executed"]]
    assert "compare_localities" in tool_names
    assert len(c_body["citations"]) >= 1

    blocked = client.post("/api/v1/agent/query", json={"query": "Buy this flat in Noida for me autonomously now"})
    assert blocked.status_code == 200
    assert blocked.json()["intent"] == "disallowed_autonomous_transaction"
