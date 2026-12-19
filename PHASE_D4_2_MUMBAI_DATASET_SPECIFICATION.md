# PROPHECY AI — PHASE D4.2: MUMBAI RESIDENTIAL DATASET SPECIFICATION

**Pilot City:** `Mumbai` (`city_id = 6`, State: `Maharashtra`, District: `Mumbai City / Mumbai Suburban`, District ID: `7`)
**Approved Anchor Locality Currently Registered:** `Bandra West` (`locality_id = 20`, `PIN 400050`) *(Additional verified Mumbai City/Suburban localities—never Thane or Navi Mumbai—may be seeded prior to production ingestion.)*
**Parser & Validator Targets:** [bulk_parsers.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/connectors/bulk_parsers.py), [validator.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/validator.py), [d3_readiness.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/d3_readiness.py), [models.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/backend/app/db/models.py)

---

## 1. Non-Negotiable Separation Rule (Asking vs. Registered vs. Rental)

PROPHECY AI **never** merges asking prices, registered sale-deed consideration values, and monthly rental amounts into a single interchangeable price field or table:

1. **Asking Listings (`dataset_type = "property_listing"` -> `property_listings` table):** Seller/broker asking prices (`asking_price_inr`).
2. **Registered Sale Deeds (`dataset_type = "transaction"` -> `transactions` table):** Executed IGR Maharashtra Index II deed consideration values (`registered_price_inr`, `registration_date`).
3. **Rental Observations (`dataset_type = "rental_observation"` -> `rental_observations` table):** Monthly rents (`monthly_rent_inr`, `rent_per_sqft_inr`) tagged explicitly as `observation_type = "rental_asking"` or `"rental_registered"` (e.g., IGR registered Leave & License).

If a combined vendor file contains both asking listings and registered deeds, it must be split at ingestion into separate `dataset_type` passes under compatible `OfficialDataset.data_category` governance.

---

## 2. Common Mandatory Identity, Geography & Provenance Schema (All 3 Streams)

| Field | Accepted Input Column Synonyms (`bulk_parsers.py`) | Type & Units / Constraints | Validation / Quarantine Rule (`validator.py` & `d3_readiness.py`) |
|---|---|---|---|
| **Property Identity (`source_record_id`)** | `source_record_id`, `listing_id`, `deed_number`, `document_no`, `transaction_id`, `rental_id`, `external_id`, `id` | `string` (up to `120` chars), unique within `source_id` | Conflicting price/area/date under an existing `source_record_id` is **quarantined** (`records_conflicting`); never silently overwrites. |
| **Deduplication Hash (`record_hash`)** | Computed server-side via SHA-256 (`_row_hash`) | `64`-hex SHA-256 string | Cross-batch & intra-batch identical hashes deduplicated cleanly (`records_deduplicated`). |
| **City (`city`)** | `city`, `city_name` | Must resolve to `"Mumbai"` (`city_id = 6`) | Unmapped cities or non-Mumbai MMR names like `"Thane"`/`"Navi Mumbai"` are rejected (`invalid_geographic_mapping` or cross-city guard). |
| **District (`district_name`)** | `district`, `district_name` | Optional, but if supplied **must** match `"Mumbai City / Mumbai Suburban"` | Cross-district mismatches (e.g., `"Thane"`) are **quarantined** (`invalid_district_mapping`). |
| **Locality (`locality`)** | `locality`, `locality_name`, `village`, `sub_registrar_zone`, `micro_market` | Required `string`; must exist in `localities` under `city_id = 6` (e.g., `"Bandra West"`) | Cross-city localities (e.g., `"Thane West"` under `"Mumbai"`) or unknown localities are **quarantined** (`invalid_locality_mapping`). |
| **PIN Code (`pin_code`)** | Recommended metadata (`pin_code`, `pin`) in `raw_payload` / `Locality.pin_code` | `6`-digit Indian postal code (e.g., `"400050"` for Bandra West; never `4006xx` Thane PINs) | Cross-checked against locality registry before expanding Mumbai Suburban locality coverage. |
| **Property Type (`property_type` / `property_category`)** | `property_type`, `property_category` | Normalized via `normalize_property_type`: `apartment`, `independent_house`, `villa`, `builder_floor`, `plot`, `commercial` | Required on `property_listing` and `transaction`. |
| **Property Segment (`property_segment`)** | `property_segment`, `segment` | `string` (default `"residential"`) | Preserved for city/segment model stratification. |
| **Measurement Units (`area_unit` / `measurement_unit`)** | `area_unit`, `measurement_unit`, `unit` | Input `"sqft"`, `"sqm"`, `"sqyd"`, etc. normalized to canonical `sqft` via `convert_area_to_sqft`; stored `currency="INR"`, `measurement_unit="sqft"` | Built-up area constrained to `[150, 50000]` `sqft`; `carpet_area_sqft` must be `> 0` and `<= 1.02 * built_up_area_sqft` (`invalid_area`, `inconsistent_area_ratio`). |
| **Source Reference (`source_reference`)** | `source_reference` | Required non-empty `string` (e.g., `IGR:MUM:<SRO>:<Year>:<DocNo>` or `CREMATRIX:TX:<ID>`) | Empty/missing `source_reference` is **quarantined** (`missing_provenance`). |
| **Verification Evidence & Origin** | `verification_status`, `data_origin`, `is_synthetic`, `publication_timestamp`/`publication_date` | Non-synthetic (`is_synthetic=false`); origin e.g. `official_registration_extract` or `licensed_partner_feed`; `verification_status="verified_licensed"` (or `"fixture_only"` for isolated tests) | Any row with `is_synthetic=true` (when `is_fixture=False`) or `data_origin`/`verification_status` containing `synthetic`, `hypothetical`, `simulated`, or `unverified` is **quarantined** (`synthetic_or_unlicensed_promotion_blocked`). |
| **Licensing Classification** | `license_classification`, `license_status` (plus parent `OfficialDataset` row) | Parent `OfficialDataset` must have `license_status='verified'`, `approved_for_ingestion=True`, `authorization_review_status='approved'`, `allow_storage=True`, unexpired `license_expires_at` | Blocked upstream by `is_ingestion_permitted()` before any row is parsed; row-level `restricted` / `unverified` / `synthetic_demo` is **quarantined**. |

---

## 3. Stream-Specific Schema Definitions

### Stream A — Registered Sale Transactions (`Transaction`, `dataset_type = "transaction"`)
*Minimum required fields (`validate_transaction_record`):* `locality_id`, `property_type`, `registered_price_inr`, `built_up_area_sqft`, `registration_date`, plus `source_reference`.

| Canonical Field | Input Synonyms | Type / Unit | Validation Bounds |
|---|---|---|---|
| `registered_price_inr` | `registered_price_inr`, `consideration_inr`, `sale_price_inr`, `price_inr`, `price` | `float` (INR, Indian Lakh/Crore strings normalized) | `> 0`; derived INR/sqft within `[1000, 250000]`; must agree within `3%` if `price_per_sqft_inr` supplied |
| `built_up_area_sqft` | `built_up_area_sqft`, `built_up_area`, `area_sqft`, `area` | `float` (`sqft`) | `[150, 50000]` `sqft` |
| `carpet_area_sqft` | `carpet_area_sqft`, `carpet_area` | `float` (`sqft`, optional) | `> 0` and `<= 1.02 * built_up_area_sqft` |
| `registration_date` | `registration_date`, `deed_date`, `observation_date`, `period_date`, `date` | ISO `date` (`YYYY-MM-DD`) | `1990-01-01 <= date <= today + 1d`; flagged `is_stale=True` if `> 365` days old (`severity="low"`, still valid for historical training) |

### Stream B — Property Asking Listings (`PropertyListing`, `dataset_type = "property_listing"`)
*Minimum required fields (`validate_listing_record`):* `locality_id`, `property_type`, `asking_price_inr`, `built_up_area_sqft`, `bedrooms`, plus `event_timestamp` and `source_reference`.

| Canonical Field | Input Synonyms | Type / Unit | Validation Bounds |
|---|---|---|---|
| `asking_price_inr` | `asking_price_inr`, `asking_price`, `price_inr`, `price` | `float` (INR) | `> 0`; derived INR/sqft within `[1000, 250000]`; 3% check vs `price_per_sqft_inr` |
| `built_up_area_sqft` / `carpet_area_sqft` | Same as Stream A (`super_area` also accepted) | `float` (`sqft`) | `[150, 50000]` `sqft`; carpet `<= 1.02 * built_up` |
| `bedrooms` | `bedrooms`, `bhk` | `int` | Required (`>= 0`) |
| `event_timestamp` | `event_timestamp`, `observation_date`, `listing_date`, `period_date`, `date` | UTC `datetime` | `1990-01-01 <= date <= today + 1d` (`stale_days_threshold = 180`) |

### Stream C — Rental Observations (`RentalObservation`, `dataset_type = "rental_observation"`)
*Minimum required fields (`validate_rental_observation`):* `city_id`, `observation_type`, `period_date`, (`monthly_rent_inr` or `rent_per_sqft_inr`), plus `source_reference`.

| Canonical Field | Input Synonyms | Type / Unit | Validation Bounds |
|---|---|---|---|
| `observation_type` | `observation_type` | `"rental_asking"` \| `"rental_registered"` | Any other value quarantined (`invalid_rental_type`) |
| `monthly_rent_inr` | `monthly_rent_inr`, `monthly_rent`, `rent_inr` | `float` (INR/month) | `(500, 25_000_000]` INR |
| `rent_per_sqft_inr` | `rent_per_sqft_inr`, `rent_psf`, `rent_per_sqft` | `float` (INR/sqft/month) | `[5.0, 2500.0]` INR/sqft |
| `period_date` | `period_date`, `observation_date`, `month`, `date` | ISO `date` (`YYYY-MM-DD`) | `1990-01-01 <= date <= today + 1d` |
| `sample_count` | `sample_count` | `int` (default `1`) | `1` for individual registered Leave & License leases |

---

## 4. Minimum Viable Mumbai Pilot Sample Volume (Preserved Readiness Thresholds)

- **Minimum Verified Observations:** **`100`** (`MIN_VERIFIED_UNIT_OBSERVATIONS = 100`, recommended initial import batch `120+` rows to absorb duplicates/quarantine).
- **Minimum Continuous Historical Depth:** **`24` calendar months** (`MIN_CONTINUOUS_VERIFIED_MONTHS = 24`).
- **Maximum Missingness:** **`<= 15.0%`** (`MAX_MISSINGNESS_PCT = 15.0`).
- **Allowed Formats & Ingestion Caps (`bulk_parsers.py`):** `.csv`, `.json`, `.xlsx` (`<= 10 MB`, `<= 25,000` rows/file; macro/XXE/formula-injection rejected).
