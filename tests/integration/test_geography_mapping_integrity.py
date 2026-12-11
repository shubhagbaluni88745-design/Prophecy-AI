"""Comprehensive Geographical Integrity & 36-State / 89-City API Regression Tests."""

from fastapi.testclient import TestClient

from ai_agent.tools import tool_search_cities_and_localities
from backend.app.db.models import City, District, Locality, State
from backend.app.db.session import SessionLocal
from data_engine.geography.national_catalog import INDIA_NATIONAL_CITIES, INDIA_STATES_AND_UTS


def test_database_36_states_85_districts_89_cities_full_integrity():
    with SessionLocal() as db:
        states = db.query(State).order_by(State.id.asc()).all()
        districts = db.query(District).order_by(District.id.asc()).all()
        cities = db.query(City).order_by(City.id.asc()).all()
        localities = db.query(Locality).order_by(Locality.id.asc()).all()

    assert len(states) == 36
    assert sum(1 for s in states if not s.is_union_territory) == 28
    assert sum(1 for s in states if s.is_union_territory) == 8
    assert len({s.id for s in states}) == 36
    assert len({s.name for s in states}) == 36
    assert len({s.code for s in states}) == 36

    state_by_id = {s.id: s for s in states}
    dist_by_id = {d.id: d for d in districts}
    city_by_id = {c.id: c for c in cities}

    # Every district references a valid state
    for d in districts:
        assert d.state_id in state_by_id

    # Exactly 89 unique cities, zero duplicates, all valid FKs & coordinates inside India
    assert len(cities) == 89
    assert len(INDIA_NATIONAL_CITIES) == 89
    assert len({(c.state_id, c.name) for c in cities}) == 89
    assert len({c.name.lower() for c in cities}) == 89

    cat_state_by_code = {s["code"]: s["name"] for s in INDIA_STATES_AND_UTS}
    expected_city_state = {c["name"]: cat_state_by_code[c["state_code"]] for c in INDIA_NATIONAL_CITIES}

    for c in cities:
        st = state_by_id.get(c.state_id)
        assert st is not None, f"Orphan city {c.name}"
        assert st.name == expected_city_state[c.name], f"Wrong state for {c.name}: {st.name}"
        assert c.region == st.region, f"Region mismatch for {c.name}: {c.region} vs {st.region}"
        assert 6.5 <= c.latitude <= 37.5, f"Invalid latitude for {c.name}: {c.latitude}"
        assert 68.0 <= c.longitude <= 97.5, f"Invalid longitude for {c.name}: {c.longitude}"
        if c.district_id is not None:
            dist = dist_by_id.get(c.district_id)
            assert dist is not None
            assert dist.state_id == c.state_id, f"Cross-state district FK on {c.name}"

    # Every locality belongs to a valid city
    for loc in localities:
        assert loc.city_id in city_by_id


def test_api_all_36_states_and_89_cities_isolation_and_regression_cases(client: TestClient):
    hierarchy = client.get("/api/v1/market/states")
    assert hierarchy.status_code == 200
    payload = hierarchy.json()
    states = payload["states"]
    all_cities = payload["cities"]
    assert len(states) == 36
    assert len(all_cities) == 89

    city_by_name = {c["name"]: c for c in all_cities}
    state_by_name = {s["name"]: s for s in states}

    # Explicit required city-to-state regression matrix
    expected_pairs = {
        "Dehradun": "Uttarakhand",
        "Meerut": "Uttar Pradesh",
        "Mumbai": "Maharashtra",
        "Bengaluru": "Karnataka",
        "Hyderabad": "Telangana",
        "Jaipur": "Rajasthan",
        "Chandigarh": "Chandigarh",
        "Srinagar": "Jammu and Kashmir",
        "Shimla": "Himachal Pradesh",
        "Visakhapatnam": "Andhra Pradesh",
    }
    for cname, sname in expected_pairs.items():
        c = city_by_name[cname]
        assert c["state_name"] == sname
        assert c["state_id"] == state_by_name[sname]["id"]

    # Special Chandigarh shared-capital verification (isolated UT state_id=CH, metadata shows shared capital)
    chd = city_by_name["Chandigarh"]
    assert chd["is_union_territory"] is True
    assert set(chd["capital_of_states"]) == {"Chandigarh", "Haryana", "Punjab"}
    chd_ut_cities = client.get(f"/api/v1/market/cities?state_id={state_by_name['Chandigarh']['id']}").json()["items"]
    assert [x["name"] for x in chd_ut_cities] == ["Chandigarh"]

    # Exhaustively query /market/cities and /localities for EVERY SINGLE ONE of all 36 States/UTs
    seen_city_ids = set()
    for st in states:
        res = client.get(f"/api/v1/market/cities?state_id={st['id']}")
        assert res.status_code == 200
        items = res.json()["items"]
        assert len(items) >= 1, f"State {st['name']} returned 0 cities"
        for c in items:
            assert c["state_id"] == st["id"]
            assert c["state_name"] == st["name"]
            seen_city_ids.add(c["id"])

        loc_res = client.get(f"/api/v1/localities?state_id={st['id']}")
        assert loc_res.status_code == 200
        for loc in loc_res.json()["items"]:
            assert loc["state_name"] == st["name"]

        geo_res = client.get(f"/api/v1/localities/geospatial/analysis?state_id={st['id']}")
        assert geo_res.status_code == 200
        for hp in geo_res.json()["heatmap_points"]:
            assert hp["state_name"] == st["name"]

    assert len(seen_city_ids) == 89

    # Uttarakhand vs Uttar Pradesh backend /market/trends isolation & conflict check
    uk_id = state_by_name["Uttarakhand"]["id"]
    up_id = state_by_name["Uttar Pradesh"]["id"]
    noida_id = city_by_name["Noida"]["id"]

    uk_trends = client.get(f"/api/v1/market/trends?state_id={uk_id}")
    assert uk_trends.status_code == 200
    uk_data = uk_trends.json()
    assert uk_data["filters"]["state_id"] == uk_id
    # Must NOT leak UP/Noida indices or series into Uttarakhand
    assert uk_data["series"] == []
    assert uk_data["market_indices"] == []

    # Cross-state mismatch (Uttarakhand state_id + Noida city_id) rejected loudly
    mismatch = client.get(f"/api/v1/market/trends?state_id={uk_id}&city_id={noida_id}")
    assert mismatch.status_code == 422

    # Surveillance state_id filter works cleanly for Uttarakhand vs UP
    uk_anom = client.get(f"/api/v1/surveillance/anomalies?state_id={uk_id}")
    assert uk_anom.status_code == 200
    assert uk_anom.json()["total"] == 0

    up_anom = client.get(f"/api/v1/surveillance/anomalies?state_id={up_id}")
    assert up_anom.status_code == 200


def test_ai_agent_state_search_exact_disambiguation():
    with SessionLocal() as db:
        uk_res = tool_search_cities_and_localities(db, state_name="Uttarakhand")
        assert [c["name"] for c in uk_res["matching_cities"]] == ["Dehradun"]
        assert all(c["state"] == "Uttarakhand" for c in uk_res["matching_cities"])

        uk_code = tool_search_cities_and_localities(db, state_name="UK")
        assert [c["name"] for c in uk_code["matching_cities"]] == ["Dehradun"]

        up_res = tool_search_cities_and_localities(db, state_name="Uttar Pradesh")
        assert len(up_res["matching_cities"]) == 9
        assert all(c["state"] == "Uttar Pradesh" for c in up_res["matching_cities"])
        assert all(c["name"] != "Dehradun" for c in up_res["matching_cities"])

        up_code = tool_search_cities_and_localities(db, state_name="UP")
        assert all(c["state"] == "Uttar Pradesh" for c in up_code["matching_cities"])
