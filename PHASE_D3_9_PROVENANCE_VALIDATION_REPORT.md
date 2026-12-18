# PROPHECY AI — Phase D3.9 Provenance, Licensing & Quarantine Validation Report

**Date:** 2026-12-18

---

## 1. Provenance & Anti-Promotion Safeguards ([validator.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/validator.py))

- Extracted shared `_validate_area_and_price_bounds` helper across `validate_listing_record` and the new `validate_transaction_record` (INR bounds, built-up area `[150, 50000]` sqft, `carpet <= 1.02 * built_up`, `price/sqft` in `[1000, 250000]`, 3% supplied unit-price consistency check).
- Added `validate_provenance_and_licensing`:
  - Rejects missing `source_reference` (`missing_provenance`).
  - Rejects missing original observation/event/registration date (`missing_observation_date`).
  - Blocks `is_synthetic=True` (when not `is_fixture`), `synthetic*`/`hypothetical*`/`simulat*` `data_origin`, and `unverified`/`restricted` verification or licence flags (`synthetic_or_unlicensed_promotion_blocked`).
- Enforced mandatory `source_record_id` on unit-level `PropertyListing` and `Transaction` records.
- Enhanced `validate_rental_observation` with optional `locality_id` validation against registered locality IDs.

---

## 2. Geographic & Hierarchy Integrity Checks (`_resolve_property_geography`)

- **City Validation:** Rejects empty, unmapped, or national (`All-India`) scopes for unit-level property records (`invalid_geographic_mapping`).
- **District Cross-Check:** When a row supplies `district` / `district_name`, validates it against the matched city's registered `district_name` (quarantines mismatches as `invalid_district_mapping`).
- **Locality Resolution:** Resolves `locality` strictly within `(city_id, lower(locality_name))`; unmapped or missing localities for `PropertyListing`/`Transaction`/`MarketObservation` (and unmapped supplied localities for `RentalObservation`) quarantine cleanly as `invalid_locality_mapping`.

---

## 3. Quarantine & Deduplication Verification (Isolated Pytest Results)

Verified in [test_phase_d3_9_property_ingestion.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/tests/integration/test_phase_d3_9_property_ingestion.py):
- `LST-D39-01` -> accepted (`1`)
- `LST-D39-DUP` (same locality, bedrooms, area, price within 1 day) -> deduplicated intra-batch (`1`)
- `LST-D39-SYN` (`is_synthetic=true`, `data_origin=synthetic_demo`), `LST-D39-NOPROV` (blank `source_reference`), `LST-D39-BADLOC` (unknown locality), `LST-D39-DISTBAD` (`Pune District` under `Noida`) -> all **4 quarantined** (`QuarantinedRecord`)
- Re-confirming the identical file cross-batch -> `0` accepted, `>=1` deduplicated.
- Re-ingesting `LST-D39-01` with conflicting asking price -> quarantined as `conflicting_observation` (`records_conflicting=1`, existing DB value preserved).
- Unlicensed default dataset (`licensed_residential_listings_and_rentals`) -> blocked cleanly by Gate 1 (`licence_review_required`, `accepted=0`).
- Simulated batch `db.commit()` exception -> rolled back cleanly (`Transaction` count unchanged, `IngestionRun.status == "failed_rolled_back"`).
