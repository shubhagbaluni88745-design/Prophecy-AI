"""Integration tests for Phase 3 — Advanced Geospatial Intelligence API."""

from fastapi.testclient import TestClient


def _find_city(client: TestClient, name: str) -> dict:
    resp = client.get("/api/v1/market/cities")
    assert resp.status_code == 200
    cities = resp.json()["items"]
    match = next((c for c in cities if c["name"] == name), None)
    assert match is not None, f"City {name} not found in seeded cities"
    return match


def test_geospatial_analysis_noida_heatmap_proximity_and_national_dbscan(client: TestClient):
    noida = _find_city(client, "Noida")

    # Select first locality in Noida to anchor proximity + neighbour comparison
    locs_resp = client.get(f"/api/v1/localities?city_id={noida['id']}")
    assert locs_resp.status_code == 200
    locs = locs_resp.json()["items"]
    assert len(locs) >= 4
    anchor = locs[0]

    resp = client.get(
        "/api/v1/localities/geospatial/analysis",
        params={
            "city_id": noida["id"],
            "selected_locality_id": anchor["id"],
            "metric": "median_psf",
        },
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["metric"] == "median_psf"
    assert data["anchor_locality"]["id"] == anchor["id"]
    points = data["heatmap_points"]
    assert len(points) == len(locs)

    # Heatmap intensities must be strictly normalized in [0.0, 1.0] and preserve synthetic origin disclosure
    intensities = [p["intensity"] for p in points if p["metric_value"] is not None]
    assert len(intensities) >= 4
    assert min(intensities) >= 0.0
    assert max(intensities) <= 1.0
    assert all("is_synthetic" in p and "market_segment_band" in p for p in points)

    # Single-city Noida has 4 localities (< 5 min threshold), so DBSCAN honestly reports insufficient_points
    assert data["clustering"]["status"] == "insufficient_points"

    # Multi-city / nationwide view has >= 5 priced localities, so DBSCAN computes genuine clusters
    nat_resp = client.get("/api/v1/localities/geospatial/analysis", params={"metric": "median_psf"})
    assert nat_resp.status_code == 200
    nat_data = nat_resp.json()
    assert nat_data["clustering"]["status"] == "computed"
    assert "DBSCAN" in nat_data["clustering"]["algorithm"]
    assert sum(nat_data["clustering"]["summary"].values()) >= 5

    # Infrastructure proximity must compute real Haversine km distances and provenance
    infra = data["infrastructure_proximity"]
    assert len(infra) >= 1
    for item in infra:
        assert item["distance_km"] is not None and item["distance_km"] >= 0
        assert "verification_status" in item
        assert "source_url" in item

    # Neighbouring localities within 15 km excluding the anchor itself
    neighbours = data["neighbouring_localities"]
    assert len(neighbours) >= 1
    assert all(n["locality_id"] != anchor["id"] for n in neighbours)
    assert all(0 < n["distance_km"] <= 15.0 for n in neighbours)

    # Non-fabrication disclosures for unseeded GeoJSON polygons & external amenities
    prov = data["provenance"]
    assert prov["boundary_polygons_available"] == 0
    assert prov["boundary_status"] == "point_coordinates_only_no_polygons_ingested"
    assert prov["amenities_status"] == "verified_infrastructure_corridors_only_no_unverified_pois"
    assert len(prov["limitations"]) >= 1
    assert len(prov["sources"]) >= 1


def test_geospatial_analysis_yoy_withheld_for_insufficient_history_and_sparse_city(client: TestClient):
    # Mumbai has partial 8-month history (< 12 months required for YoY movement)
    mumbai = _find_city(client, "Mumbai")
    mumbai_resp = client.get(
        "/api/v1/localities/geospatial/analysis",
        params={"city_id": mumbai["id"], "metric": "yoy_movement"},
    )
    assert mumbai_resp.status_code == 200
    mumbai_data = mumbai_resp.json()
    assert mumbai_data["metric"] == "yoy_movement"
    for p in mumbai_data["heatmap_points"]:
        # Must NOT fabricate YoY percentages when < 12 observations exist
        assert p["yoy_change_pct"] is None
        assert p["metric_value"] is None
        assert p["intensity"] == 0.0

    # Kochi has data_collection_pending (0 localities) -> graceful insufficient_points without fake data
    kochi = _find_city(client, "Kochi")
    kochi_resp = client.get(
        "/api/v1/localities/geospatial/analysis",
        params={"city_id": kochi["id"], "metric": "median_psf"},
    )
    assert kochi_resp.status_code == 200
    kochi_data = kochi_resp.json()
    assert kochi_data["heatmap_points"] == []
    assert kochi_data["clustering"]["status"] == "insufficient_points"
    assert kochi_data["neighbouring_localities"] == []


def test_geospatial_activity_metric_and_locality_detail_route_preserved(client: TestClient):
    noida = _find_city(client, "Noida")
    locs = client.get(f"/api/v1/localities?city_id={noida['id']}").json()["items"]
    first_id = locs[0]["id"]

    # Route order check: /geospatial/analysis never collides with /{locality_id}
    act_resp = client.get(
        "/api/v1/localities/geospatial/analysis",
        params={"city_id": noida["id"], "metric": "listing_activity"},
    )
    assert act_resp.status_code == 200
    assert act_resp.json()["metric"] == "listing_activity"

    detail_resp = client.get(f"/api/v1/localities/{first_id}")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["locality"]["id"] == first_id
    for src in detail["sources"]:
        assert "verification_status" in src
        assert "source_attribution" in src
