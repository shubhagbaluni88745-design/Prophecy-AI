def test_localities_synchronized_filters_and_honest_segments(client):
    cities = client.get("/api/v1/market/cities").json()["items"]
    noida = next(c for c in cities if c["name"] == "Noida")

    # City filter returns Noida localities with enriched metrics
    res = client.get(f"/api/v1/localities?city_id={noida['id']}").json()
    assert res["total"] == 4
    first = res["items"][0]
    assert first["available_property_count"] > 0
    assert first["registered_txn_count"] > 0
    assert first["nearest_infra_km"] is not None

    # Commercial segment must honestly return 0 when only residential records exist
    comm = client.get(f"/api/v1/localities?city_id={noida['id']}&property_segment=commercial").json()
    assert comm["total"] == 0

    # Price band filter
    high_band = client.get("/api/v1/localities?min_price_psf=18000").json()
    assert high_band["total"] >= 3
    assert all(item["median_price_sqft_inr"] >= 18000 for item in high_band["items"])

    # Infra proximity <= 5 km
    near = client.get("/api/v1/localities?infra_proximity_km=5").json()
    assert near["total"] >= 1
    assert all(item["nearest_infra_km"] <= 5.0 for item in near["items"])

    # Growth category must never assign growth label to low-coverage Mumbai locality
    mumbai = next(c for c in cities if c["name"] == "Mumbai")
    mum_locs = client.get(f"/api/v1/localities?city_id={mumbai['id']}").json()["items"]
    assert all(l["growth_category"] is None for l in mum_locs)


def test_locality_detail_separates_metrics_and_reports_rental_unavailable(client):
    locs = client.get("/api/v1/localities?q=Sector+62").json()["items"]
    sec62_id = locs[0]["id"]
    detail = client.get(f"/api/v1/localities/{sec62_id}").json()

    sm = detail["summary_metrics"]
    assert sm["avg_asking_price_sqft_inr"] > sm["median_registered_psf_inr"]
    assert sm["available_property_count"] > 0
    assert sm["registered_transaction_count"] > 0
    assert sm["rental_indicator"]["available"] is False
    assert sm["rental_indicator"]["yield_pct"] is None
    assert len(detail["sources"]) >= 1
