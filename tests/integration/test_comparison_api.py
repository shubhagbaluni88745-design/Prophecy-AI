def test_cross_city_three_locality_comparison(client):
    locs = client.get("/api/v1/localities?page_size=100").json()["items"]
    sec62 = next(l for l in locs if l["name"] == "Sector 62")
    dwarka = next(l for l in locs if l["name"] == "Dwarka")
    bandra = next(l for l in locs if l["name"] == "Bandra West")

    resp = client.get(
        f"/api/v1/market/compare?locality_ids={sec62['id']}&locality_ids={dwarka['id']}&locality_ids={bandra['id']}"
    )
    assert resp.status_code == 200
    body = resp.json()

    assert body["overall_ranking_applied"] is False
    assert len(body["comparisons"]) == 3
    assert len(body["aligned_historical_chart"]) >= 12
    assert len(body["metric_differences"]) >= 3

    by_name = {c["locality"]: c for c in body["comparisons"]}
    assert by_name["Sector 62"]["city"] == "Noida"
    assert by_name["Dwarka"]["city"] == "Delhi"
    assert by_name["Bandra West"]["city"] == "Mumbai"

    # Bandra West is partial/sparse (8m, 0 individual listings) — must report honestly
    assert by_name["Bandra West"]["available_property_count"] == 0
    assert by_name["Bandra West"]["avg_listing_price_inr"] is None
    assert by_name["Bandra West"]["yoy_change_pct"] is None
    assert by_name["Bandra West"]["rental_yield"]["available"] is False

    # Comparability warnings must highlight depth & coverage tier mismatch
    joined_warnings = " ".join(body["comparability_warnings"])
    assert "Observation depth mismatch" in joined_warnings
    assert "Mixed coverage tiers" in joined_warnings
    assert "Individual property listing counts" in joined_warnings
    assert "Rental yields are unavailable" in joined_warnings


def test_comparison_rejects_duplicates_and_more_than_three(client):
    locs = client.get("/api/v1/localities?page_size=10").json()["items"]
    ids = [l["id"] for l in locs[:4]]

    dup = client.get(f"/api/v1/market/compare?locality_ids={ids[0]}&locality_ids={ids[0]}")
    assert dup.status_code == 422

    too_many = client.get(
        f"/api/v1/market/compare?locality_ids={ids[0]}&locality_ids={ids[1]}&locality_ids={ids[2]}&locality_ids={ids[3]}"
    )
    assert too_many.status_code == 422

    missing = client.get("/api/v1/market/compare?locality_ids=999999")
    assert missing.status_code == 404
