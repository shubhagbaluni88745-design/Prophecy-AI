# PROPHECY AI — Phase D4.0 Canonical First-City Pilot Property Data Schema

**Selected Pilot City:** Mumbai (`city_id=6`, Maharashtra)  
**Compatible Parsers & Validators Reused:**
- [bulk_parsers.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/connectors/bulk_parsers.py): `parse_property_listing_rows`, `parse_transaction_rows`, `parse_market_observation_rows`, `parse_rental_observation_rows`
- [normalizer.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/normalizer.py): `convert_area_to_sqft`, `normalize_indian_currency_to_inr`, `normalize_period_date`, `normalize_property_type`, `resolve_city_mapping`
- [validator.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/validator.py): `validate_provenance_and_licensing`, `validate_listing_record`, `validate_transaction_record`, `validate_market_observation_record`, `validate_rental_observation`

**Strict Market Separation Rule:** Asking listing prices (`PropertyListing`, `MarketObservation.observation_type='asking_price'`) and registered closed sale deeds (`Transaction`, `MarketObservation.observation_type='registered_transaction'`) must NEVER be merged into the same dataset category or overwritten across tables.

---

## 1. Shared Normalization, Geography, Units & Provenance Contract

Every CSV / JSON / macro-free XLSX pilot file targeting Mumbai must obey:
- **Currency Normalization:** All prices stored canonically in `INR` (`currency="INR"`). Indian shorthand values (`"1.85 Cr"`, `"95 Lakh"`) are normalized via `normalize_indian_currency_to_inr()` into raw numeric INR.
- **Measurement Units:** All areas stored canonically in square feet (`measurement_unit="sqft"`). Supplying `area_unit="sqm"` / `"sq_m"` triggers deterministic conversion (`* 10.7639`) via `convert_area_to_sqft()`.
- **Date Normalization:** ISO `YYYY-MM-DD`, quarter strings, and Indian formats normalize to UTC date/timestamp; future dates (`> today + 1d`) and pre-1990 dates are **quarantined** (`future_observation_date` / `implausible_historical_date`).
- **Locality Mapping:**
  - `city` must resolve strictly to `Mumbai` (`city_id=6`, `Maharashtra`).
  - `district` (when provided) must match `Mumbai City / Mumbai Suburban`; cross-city mismatches (e.g., `Pune` or `Thane`) are **quarantined** (`invalid_district_city_mapping`).
  - `locality` must match a curated Mumbai record in `localities` (e.g. `Bandra West` currently seeded; additional Mumbai wards such as `Andheri West`, `Powai`, `Lower Parel`, `Chembur`, `Borivali West` must be seeded cleanly before bulk ingestion).
- **Authoritative Provenance (Non-Spoofable):**
  - Every row requires non-empty `source_reference` and original observation date.
  - Rows carrying `"synthetic"`, `"hypothetical"`, `"simulated"`, or `is_synthetic=true` are quarantined on any non-fixture import (`synthetic_or_unlicensed_promotion_blocked`).
  - `verification_status` and `license_classification` are assigned authoritatively from the reviewed `OfficialDataset` & `DataSource` governance record (never trusted from CSV columns).

---

## 2. Entity 1 — Property Listings (`data_category='asking_listings'`, `dataset_type='property_listing'`)

Target ORM Model: `PropertyListing` (`property_listings`)

| Field | Mandatory | Accepted Input Aliases | Canonical Type / Unit / Bounds | Deduplication / Conflict Rule |
|---|---|---|---|---|
| `source_record_id` | **YES** | `source_record_id`, `listing_id`, `external_id`, `id` | `str <= 160` | Conflict check on `(source_id, source_record_id)` vs `(locality_id, asking_price_inr, built_up_area_sqft)` |
| `city` | **YES** | `city`, `city_name` | Must map to `Mumbai` (`city_id=6`) | Geography resolution |
| `district` | Optional | `district`, `district_name` | Must match `Mumbai City / Mumbai Suburban` if supplied | Mismatch quarantined |
| `locality` | **YES** | `locality`, `locality_name`, `micro_market` | Must exist in Mumbai `localities` | Unmapped locality quarantined |
| `property_segment` | Default `residential` | `property_segment`, `segment` | `residential` \| `commercial` | Normalized lowercase |
| `property_type` | **YES** | `property_type`, `property_category` | `apartment`, `builder_floor`, `independent_house`, `villa`, `plot`, etc. | Part of `record_hash` |
| `asking_price_inr` | **YES** | `asking_price_inr`, `asking_price`, `price_inr`, `price` | Finite float `> 0`; derived `price/sqft` within `[1000, 250000]` INR | Part of `record_hash` + near-dup check |
| `built_up_area_sqft` | **YES** | `built_up_area_sqft`, `built_up_area`, `super_area`, `area_sqft`, `area` | Finite float in `[150, 50000]` sqft | Part of `record_hash` |
| `carpet_area_sqft` | Optional | `carpet_area_sqft`, `carpet_area` | Must be `> 0` and `<= built_up_area_sqft * 1.02` | Validated by `_validate_area_and_price_bounds` |
| `bedrooms` | **YES** | `bedrooms`, `bhk` | Non-null int (`>= 0`) | Part of `record_hash` |
| `event_timestamp` | **YES** | `event_timestamp`, `observation_date`, `listing_date`, `period_date`, `date` | UTC `datetime` (`1990 <= yr <= today+1d`) | Part of `record_hash` |
| `source_reference` | **YES** | `source_reference`, `source_ref`, `deed_ref`, `reference_url` | Non-empty partner/feed attribution | Missing -> `missing_provenance` quarantine |

- **Primary Deduplication Key:** `(source_id, source_record_id)` + SHA-256 `record_hash` over `{"kind":"property_listing","city","locality","property_type","asking_price_inr","built_up_area_sqft","bedrooms","event_date","source_record_id"}` + near-duplicate tolerance check (`_near_dup_match_in_db`).
- **Assigned Provenance Tags:** `verification_status='verified_licensed'` (commercial feed), `license_classification='storage_licensed_only'` or `'commercial_licensed'`, `is_synthetic=False`.

---

## 3. Entity 2 — Verified Sale Transactions (`data_category='registered_transactions'`, `dataset_type='transaction'`)

Target ORM Model: `Transaction` (`transactions`) — **Strictly isolated from `asking_listings` datasets (`_CATEGORY_TO_ALLOWED_UNIT_TYPES`)**.

| Field | Mandatory | Accepted Input Aliases | Canonical Type / Unit / Bounds | Deduplication / Conflict Rule |
|---|---|---|---|---|
| `source_record_id` | **YES** | `source_record_id`, `deed_number`, `document_no`, `transaction_id`, `id` | Statutory SRO/Deed ref (e.g. `IGR:MH:BOM:2026:1001`) | Conflict check on `(source_id, source_record_id)` vs `(locality_id, registered_price_inr, built_up_area_sqft, registration_date)` |
| `city` / `locality` | **YES** | `city`/`city_name`, `locality`/`locality_name`/`village`/`sub_registrar_zone` | Mapped Mumbai locality | Unmapped locality quarantined |
| `property_type` | **YES** | `property_type`, `property_category` | Normalized property type | Part of `record_hash` |
| `registered_price_inr` | **YES** | `registered_price_inr`, `consideration_inr`, `sale_price_inr`, `price_inr`, `price` | Finite float `> 0`; `price/sqft` in `[1000, 250000]` INR | Conflicting deed value quarantined without overwrite |
| `built_up_area_sqft` | **YES** | `built_up_area_sqft`, `built_up_area`, `area_sqft`, `area` | Finite float in `[150, 50000]` sqft | Validated with optional `carpet_area_sqft` |
| `registration_date` | **YES** | `registration_date`, `deed_date`, `observation_date`, `period_date`, `date` | Statutory deed execution/registration date | Part of `record_hash` |
| `publication_date` | Optional | `publication_date`, `release_date` | Date registry released record | Preserved separately from `registration_date` |
| `source_reference` | **YES** | `source_reference`, `source_ref`, `deed_ref` | Explicit IGR/Index II or licensed partner deed citation | Missing -> quarantined |

- **Primary Deduplication Key:** `(source_id, source_record_id)` + SHA-256 `record_hash` over `{"kind":"transaction","city","locality","property_type","registered_price_inr","built_up_area_sqft","registration_date","source_record_id"}`.

---

## 4. Entity 3 — Market Observations (`data_category='market_observations'`, `dataset_type='market_observation'`)

Target ORM Model: `MarketObservation` (`market_observations`)

| Field | Mandatory | Canonical Type / Unit / Bounds | Notes |
|---|---|---|---|
| `city` / `locality` | **YES** | Mapped Mumbai locality (`locality_id`, `city_id=6`) | Unmapped quarantined |
| `property_category` | **YES** | Normalized segment category (`apartment`, etc.) | Default `apartment` if normalized |
| `observation_type` | **YES** | **ONLY** `'asking_price'` OR `'registered_transaction'` | Keeps asking & deed series strictly separated |
| `period_date` | **YES** | Monthly/period `date` | Drives `historical_months_verified` |
| `median_price_sqft_inr` | **YES** | Finite float in `[1000, 250000]` INR/sqft | Bounds-checked (`extreme_price_outlier`) |
| `p25_price_sqft_inr`, `p75_price_sqft_inr` | Optional | Ordered `p25 <= median <= p75` | Violation -> `inconsistent_quartile_bounds` |
| `listing_count`, `transaction_count` | Optional | Integer `>= 0` | Negative count quarantined |
| `source_reference` | **YES** | Provider/publication micro-market ref | Mandatory |

- **Deduplication / Conflict Key:** `(locality_id, property_category, observation_type, period_date, data_origin)`. Identical `median_price_sqft_inr` deduplicates; divergent value quarantines as `conflicting_observation`.

---

## 5. Entity 4 — Rental Observations (`data_category='rental_observations'`, `dataset_type='rental_observation'`)

Target ORM Model: `RentalObservation` (`rental_observations`)

| Field | Mandatory | Canonical Type / Unit / Bounds | Notes |
|---|---|---|---|
| `city` | **YES** | Must resolve to `Mumbai` (`city_id=6`) | `locality` optional for city-level rent index, required for locality rent yield |
| `observation_type` | **YES** | `'rental_asking'` OR `'rental_registered'` | Separates listed ask rents vs registered Leave & License leases |
| `period_date` | **YES** | Observation `date` | Drives temporal continuity |
| `monthly_rent_inr` / `rent_per_sqft_inr` | **At least 1 YES** | Finite `monthly_rent_inr` in `(500, 25,000,000]`; `rent_per_sqft_inr` in `[5.0, 2500.0]` INR | Out-of-bounds quarantined |
| `sample_count` | Default `1` | Positive sample size integer | Provenance transparency |
| `source_reference` | **YES** | Leave & License / portal / partner reference | Mandatory |

- **Deduplication / Conflict Key:** `(city_id, locality_id, property_category, observation_type, period_date, data_origin)`.
