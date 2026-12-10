from datetime import date, datetime, timedelta, timezone
from fastapi.testclient import TestClient

from data_engine.pipeline.validator import validate_listing_record, validate_market_observation_record


def test_phase1_validation_checks_unit_price_quartiles_and_staleness():
    bad_listing = validate_listing_record(
        {
            "locality_id": 1,
            "property_type": "apartment",
            "asking_price_inr": 10000000,
            "built_up_area_sqft": 1000,
            "price_per_sqft_inr": 15000,  # 50% mismatch vs 10000000/1000
            "bedrooms": 3,
            "event_timestamp": datetime.now(timezone.utc),
        },
        known_locality_ids={1},
    )
    check_names = {i.check_name for i in bad_listing.issues}
    assert "inconsistent_unit_price" in check_names

    bad_obs = validate_market_observation_record(
        {
            "locality_id": 1,
            "city_id": 1,
            "property_category": "apartment",
            "observation_type": "asking_price",
            "period_date": date.today() - timedelta(days=120),
            "median_price_sqft_inr": 9000,
            "p25_price_sqft_inr": 9500,  # invalid p25 > median
            "p75_price_sqft_inr": 8800,  # invalid p75 < median
            "listing_count": -2,
        },
        known_locality_ids={1},
    )
    obs_checks = {i.check_name for i in bad_obs.issues}
    assert not bad_obs.is_valid
    assert "inconsistent_quartile_bounds" in obs_checks
    assert "negative_activity_count" in obs_checks
    assert "stale_market_observation" in obs_checks


def test_phase1_data_trust_and_provenance_endpoint(client: TestClient):
    res = client.get("/api/v1/system/data-health")
    assert res.status_code == 200
    body = res.json()

    inv = body["inventory"]
    assert inv["total_registered_sources"] == 8
    assert inv["verified_official_sources"] == 0  # registered adapters must NOT be marked verified
    assert inv["real_listings"] == 0
    assert inv["synthetic_listings"] > 0
    assert inv["duplicate_listings_flagged"] >= 1
    assert inv["quarantined_records_logged"] >= 3

    # Sources carry explicit verification & freshness separation
    by_slug = {s["slug"]: s for s in body["sources"]}
    assert by_slug["nhb_residex"]["verification_status"] == "adapter_pending"
    assert by_slug["nhb_residex"]["connection_status"] == "adapter_only"
    assert by_slug["synthetic_demo_engine"]["verification_status"] == "synthetic_baseline"
    assert by_slug["india_real_estate_rss"]["verification_status"] == "rss_syndicated"

    # Quality scorecard refuses to inflate Verification Integrity for synthetic data
    sc = body["quality_scorecard"]
    ver_dim = next(d for d in sc["dimensions"] if "Verification Integrity" in d["name"])
    assert ver_dim["score"] == 0.0
    assert sc["overall_data_trust_score"] < 80.0
    assert len(body["quality_checks"]) >= 6

    # Indicator attribution separates asking vs registered vs estimates vs forecasts
    cats = {a["category"] for a in body["indicator_attribution"]}
    assert {
        "asking_prices",
        "registered_transactions",
        "official_indices",
        "valuation_estimates",
        "market_forecasts",
    }.issubset(cats)

    # National city and locality coverage matrix
    assert len(body["city_coverage"]) == 89
    assert len(body["locality_coverage"]) >= 23
    city_map = {c["city_name"]: c for c in body["city_coverage"]}
    assert city_map["Noida"]["asking_months"] == 42
    assert city_map["Mumbai"]["asking_months"] == 8
    assert city_map["Kochi"]["asking_months"] == 0
    assert "asking_price_history" in city_map["Kochi"]["missing_dimensions"]


def test_market_trends_exposes_freshness_and_source_verification(client: TestClient):
    res = client.get("/api/v1/market/trends?property_category=apartment")
    assert res.status_code == 200
    body = res.json()
    assert body["freshness"]["latest_observation_period"] is not None
    assert body["freshness"]["latest_collection_timestamp"] is not None
    assert body["freshness"]["months_available"] >= 1
    assert all("verification_status" in s for s in body["sources"])
