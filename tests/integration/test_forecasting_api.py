def _get_geo(client):
    res = client.get("/api/v1/market/states")
    assert res.status_code == 200
    return res.json()


def test_forecast_coverage_reports_national_cities_honestly(client):
    res = client.get("/api/v1/market/forecast/coverage")
    assert res.status_code == 200
    data = res.json()

    assert data["total_cities"] == 89
    assert data["forecast_ready_cities"] == 5

    by_name = {c["city_name"]: c for c in data["cities"]}
    assert by_name["Noida"]["forecast_available"] is True
    assert by_name["Noida"]["available_months"] == 42
    assert by_name["Noida"]["supported_horizons"] == [3, 6, 12, 24, 36]
    assert by_name["Noida"]["is_synthetic"] is True

    assert by_name["Mumbai"]["forecast_available"] is False
    assert by_name["Mumbai"]["available_months"] == 8
    assert by_name["Mumbai"]["supported_horizons"] == []

    assert by_name["Kochi"]["forecast_available"] is False
    assert by_name["Kochi"]["available_months"] == 0
    assert by_name["Kochi"]["supported_horizons"] == []


def test_city_and_locality_forecast_with_baseline_and_intervals(client):
    geo = _get_geo(client)
    noida = next(c for c in geo["cities"] if c["name"] == "Noida")
    sector_62 = next(l for l in geo["localities"] if l["city_id"] == noida["id"] and "62" in l["name"])

    # City-level asking_price 12m forecast
    city_res = client.get(
        f"/api/v1/market/forecast?city_id={noida['id']}&property_category=apartment&property_segment=residential&observation_type=asking_price&horizon_months=12"
    )
    assert city_res.status_code == 200
    city_data = city_res.json()

    assert city_data["forecast_status"] == "available"
    assert city_data["data_sufficiency_status"] == "sufficient"
    assert city_data["is_simulated_forecast"] is True
    assert city_data["property_segment"] == "residential"
    assert city_data["forecast_generated_at"]
    assert len(city_data["historical"]) == 42
    assert len(city_data["forecast"]) == 12

    # Prediction intervals must widen with horizon step
    widths = [pt["upper_bound_psf"] - pt["lower_bound_psf"] for pt in city_data["forecast"]]
    assert all(w > 0 for w in widths)
    assert widths[-1] > widths[0]

    # Simple baseline comparison & rolling-origin metrics
    model_names = [c["model"] for c in city_data["model_info"]["candidates_compared"]]
    assert "NaiveDriftBaseline" in model_names
    assert "beats_baseline" in city_data["model_info"]
    assert "baseline_rmse" in city_data["model_info"]
    assert "skill_vs_baseline_pct" in city_data["model_info"]
    assert city_data["validation"]["wape"] >= 0
    assert city_data["validation"]["rmse"] >= 0
    assert city_data["validation"]["mae"] >= 0
    assert 0.0 <= city_data["validation"]["directional_accuracy"] <= 100.0

    # Freshness and staleness indicators
    freshness = city_data["data_freshness"]
    assert freshness["available_months"] == 42
    assert freshness["required_months"] == 18
    assert freshness["missing_months_count"] == 0
    assert isinstance(freshness["is_stale"], bool)
    assert freshness["data_origin"] == "synthetic_demo"

    # Locality-level registered_transaction 24m forecast
    loc_res = client.get(
        f"/api/v1/market/forecast?city_id={noida['id']}&locality_id={sector_62['id']}&property_category=apartment&property_segment=residential&observation_type=registered_transaction&horizon_months=24"
    )
    assert loc_res.status_code == 200
    loc_data = loc_res.json()
    assert loc_data["forecast_status"] == "available"
    assert loc_data["observation_type"] == "registered_transaction"
    assert len(loc_data["forecast"]) == 24
    assert sector_62["name"] in loc_data["geography"]


def test_forecast_refuses_insufficient_or_unsupported_segments(client):
    geo = _get_geo(client)
    noida = next(c for c in geo["cities"] if c["name"] == "Noida")
    mumbai = next(c for c in geo["cities"] if c["name"] == "Mumbai")
    kochi = next(c for c in geo["cities"] if c["name"] == "Kochi")
    delhi = next(c for c in geo["cities"] if c["name"] == "Delhi")
    noida_loc = next(l for l in geo["localities"] if l["city_id"] == noida["id"])

    # Mumbai has only 8 months -> insufficient_data
    mumbai_res = client.get(
        f"/api/v1/market/forecast?city_id={mumbai['id']}&property_category=apartment&horizon_months=12"
    )
    assert mumbai_res.status_code == 200
    mumbai_data = mumbai_res.json()
    assert mumbai_data["forecast_status"] == "unavailable"
    assert mumbai_data["data_sufficiency_status"] == "insufficient_data"
    assert mumbai_data["forecast"] == []
    assert "reason" in mumbai_data and mumbai_data["reason"]

    # Kochi has 0 months -> unavailable
    kochi_res = client.get(
        f"/api/v1/market/forecast?city_id={kochi['id']}&property_category=apartment&horizon_months=3"
    )
    assert kochi_res.status_code == 200
    assert kochi_res.json()["forecast_status"] == "unavailable"
    assert kochi_res.json()["forecast"] == []

    # Commercial segment has no observations -> unavailable
    comm_res = client.get(
        f"/api/v1/market/forecast?city_id={noida['id']}&property_segment=commercial&property_category=apartment&horizon_months=6"
    )
    assert comm_res.status_code == 200
    assert comm_res.json()["forecast_status"] == "unavailable"
    assert comm_res.json()["forecast"] == []

    # Locality-city mismatch -> 422
    mismatch_res = client.get(
        f"/api/v1/market/forecast?city_id={delhi['id']}&locality_id={noida_loc['id']}&horizon_months=12"
    )
    assert mismatch_res.status_code == 422
