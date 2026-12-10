from backend.app.db.models import City, State
from backend.app.db.session import SessionLocal
from data_engine.geography.india_geo import INDIA_CITIES, INDIA_STATES
from data_engine.pipeline.demo_generator import seed_geography_and_sources


def test_national_indian_cities_and_36_states_uts_seeded():
    with SessionLocal() as db:
        states = db.query(State).all()
        cities = db.query(City).all()
        assert len(states) == len(INDIA_STATES) == 36
        assert len(cities) == len(INDIA_CITIES) == 89

        # Coordinates within India's bounding box and unique city names
        names = [c.name for c in cities]
        assert len(set(names)) == len(INDIA_CITIES)
        for c in cities:
            assert 6.0 <= c.latitude <= 37.0
            assert 68.0 <= c.longitude <= 98.0

        # Idempotent re-run produces zero duplicates
        res = seed_geography_and_sources(db)
        assert res["new_cities"] == 0
        assert res["new_localities"] == 0


def test_city_coverage_statuses_and_forecast_flags_honest(client):
    resp = client.get("/api/v1/market/cities")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == len(INDIA_CITIES) == 89

    by_name = {c["name"]: c for c in body["items"]}
    # Group A Pilot
    assert by_name["Noida"]["data_availability_status"] == "demonstration_data_only"
    assert by_name["Noida"]["forecast_available"] is True
    assert by_name["Noida"]["last_data_update_at"] is not None
    # Group A Pending
    assert by_name["Faridabad"]["data_availability_status"] == "data_collection_pending"
    assert by_name["Faridabad"]["forecast_available"] is False
    assert by_name["Faridabad"]["last_data_update_at"] is None
    # Group B Partial vs Pending
    assert by_name["Mumbai"]["data_availability_status"] == "partial_data_available"
    assert by_name["Mumbai"]["forecast_available"] is False
    assert by_name["Kolkata"]["data_availability_status"] == "data_collection_pending"
    # Group C Tier-2 Pending
    assert by_name["Kochi"]["region"] == "South"
    assert by_name["Indore"]["region"] == "Central"
    assert by_name["Bhubaneswar"]["region"] == "East"


def test_city_search_filters_and_pin_search(client):
    south = client.get("/api/v1/market/cities?region=South").json()
    south_names = {c["name"] for c in south["items"]}
    assert {"Bengaluru", "Hyderabad", "Chennai", "Coimbatore", "Kochi", "Visakhapatnam"}.issubset(south_names)

    search_guj = client.get("/api/v1/market/cities?q=Ahmedabad").json()
    assert search_guj["total"] >= 1
    assert any(c["name"] == "Ahmedabad" for c in search_guj["items"])
    assert all(c["state_code"] == "GJ" for c in search_guj["items"])

    pin_res = client.get("/api/v1/localities?q=201309").json()
    assert pin_res["total"] >= 1
    assert any(l["name"] == "Sector 62" for l in pin_res["items"])

    # Forecast must refuse pending city without data
    kochi = client.get("/api/v1/market/cities?q=Kochi").json()["items"][0]
    fc = client.get(f"/api/v1/market/forecast?city_id={kochi['id']}&horizon_months=12").json()
    assert fc["data_sufficiency_status"] == "insufficient_data"
    assert fc["forecast"] == []
