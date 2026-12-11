# INDIA DATA QUALITY & PROVENANCE REPORT — PHASE D1

## 1. Executive Summary

Phase D1 establishes the Alembic database schema, validation rules, deduplication keys, quarantine logging (`quarantined_records` + `data_quality_results`), and strict provenance separation required before ingesting verified Indian real-estate datasets.

Because `data/raw/` currently contains only `.gitkeep` (zero downloaded RBI, NHB, or MoSPI bulk files) and `DATA_GOV_IN_API_KEY` is unset, `prophecy_dev.db` still contains **zero newly ingested verified property listings, zero rental observations, zero MoSPI CPI records, and zero synthetic pollution from test fixtures**. All Phase D1 parsers, validators, and quarantine paths were exercised and verified against controlled test fixtures in `tests/fixtures/` inside an isolated pytest database (`tests/conftest.py`).

## 2. Live Development Database Snapshot (`prophecy_dev.db`, Read-Only)

- **Active Alembic Revision:** `b2c3d4e5f6a7` (head)
- **Cities Registered:** `89` (`Visakhapatnam` verified at `id = 25`, `data_availability_status = data_collection_pending`)
- **Localities Registered:** `23`
- **Data Sources Registered:** `8`
- **Backup Created Prior to Migration:** `backups/prophecy_dev_20261211_122312.db`

| Table | Total Rows | Synthetic Rows (`is_synthetic=1`) | Verified / Non-Synthetic Rows | Data Separation Role |
|---|---:|---:|---:|---|
| `property_listings` | 955 | 955 | 0 | Unit asking listings only |
| `transactions` | 450 | 450 | 0 | Unit registered transactions only |
| `market_observations` | 3,320 | 3,320 | 0 | Aggregated asking vs registered series |
| `market_indices` | 74 | 70 (`synthetic_demo`) | 4 (`official_rbi_press_release`) | Official city/national aggregate HPI |
| `economic_indicators` | 58 | 26 (`synthetic_demo`) | 32 (`census_of_india_2011`) | Macro & MoSPI CPI Housing indicators |
| `rental_observations` | 0 | 0 | 0 | Rental asking & registered lease series |
| `quarantined_records` | 0 | N/A | 0 | Rejected records & validation diagnostics |
| `data_quality_results` | 3 | N/A | 3 | Check execution audit trail |

## 3. Data Quality Rules Enforced in Phase D1

Implemented in `data_engine/pipeline/normalizer.py`, `data_engine/pipeline/validator.py`, and `data_engine/pipeline/ingestion_service.py`:

1. **Unit & Period Normalization:**
   - `normalize_indian_currency_to_inr`: parses inline Indian multipliers (`Cr`/`Crore`, `Lac`/`Lakh`, `K`) or explicit unit arguments, strips `₹`/`Rs.`/commas, and rejects non-positive or malformed strings.
   - `normalize_period_date`: normalizes Indian fiscal quarters (`Q1 FY2024-25` -> `2024-06-01`, `Q4 2024-25` -> `2025-03-01`), calendar quarters, `YYYY-MM`, and `YYYY-MM-DD`.
   - `resolve_city_mapping`: maps historical/alternate Indian city aliases (`Bangalore` -> `Bengaluru`, `Vizag` -> `Visakhapatnam`, `All-India` -> national row with `city_id=None`, etc.) against canonical `cities.id`, quarantining unknown/unmapped cities cleanly.
2. **Official Housing / Commercial Index Validation (`validate_index_observation`):**
   - Requires `index_series`, `period_date`, `index_value`, and explicit `index_category` (`official_residential_index` or `official_commercial_index`).
   - Enforces unit-aware plausibility bounds: `(0, 5000]` for `index_points` and `(100, 300000]` for `INR_per_sqft` (e.g., NHB RESIDEX `HPI@Market Prices`).
3. **MoSPI CPI Housing Validation (`validate_cpi_indicator`):**
   - Requires `indicator_code`, `geography`, `period_date`, `value`, `unit` within `(0, 2000]`.
   - Stored strictly inside `economic_indicators` and never combined with `market_observations`, `property_listings`, or `rental_observations`.
4. **Rental Observation Validation (`validate_rental_observation`):**
   - Accepts only `observation_type in {'rental_asking', 'rental_registered'}`.
   - Validates `city_id` existence, monthly rent bounds `(500, 25000000] INR`, and rent/sqft bounds `[5, 2500] INR`.
5. **Quarantine & Serialization Safety:**
   - Every rejected row writes both a `QuarantinedRecord` row (with `rejection_reason`, `validation_issues_json`, `source_record_id`, and JSON-safe raw payload) and a matching `DataQualityResult(status='quarantined')` record.
   - Analysts/admins can inspect quarantined rows at `GET /api/v1/system/quarantine` (`401` unauthenticated, `403` viewer).

## 4. Controlled Fixture Test Results (`tests/integration/test_phase_d1_ingestion.py`)

Using fixtures in `tests/fixtures/{rbi,nhb,mospi}` inside the isolated pytest database:

- **RBI DBIE HPI (`rbi_hpi_fixture_long.csv` + `rbi_hpi_fixture_wide.csv`):**
  - Fetched: `10` parsed rows (`3` long + `6` wide valid + `1` invalid/unmapped `ImaginaryCity` `-10.0`).
  - Accepted: `9` (residential + commercial separated via `index_category`), Quarantined: `1`, Re-run Deduplicated: `9` (`0` new rows).
- **NHB RESIDEX (`nhb_residex_fixture.csv` + dynamic stdlib `.xlsx` workbook):**
  - CSV Fetched: `5` (`2` `Visakhapatnam` covering `HPI@Assessment` and `HPI@Market Prices` INR/sqft + `1` `Pune` + `1` unmapped `Unknown Township` + `1` out-of-bounds `9999999.0`).
  - Accepted: `3`, Quarantined: `2`, Re-run Deduplicated: `3` (`0` new rows).
  - Stdlib OOXML `.xlsx` parser verified `2` `Visakhapatnam` rows (`HPI@Assessment` and `HPI@Market Prices`) without requiring `openpyxl`.
- **MoSPI CPI Housing (`mospi_cpi_fixture.csv`):**
  - Fetched: `3` (`India Urban`, `Maharashtra Urban`, and negative outlier `-5.0`).
  - Accepted: `2` (`economic_indicators` only), Quarantined: `1`, Re-run Deduplicated: `2`.
- **Rental Batch (`ingest_rental_batch`):**
  - `1` valid `rental_asking` observation persisted in `rental_observations`; `1` invalid (`-999.0`) quarantined.
- **Provenance & Readiness Guardrails Verified:**
  - All fixture-ingested rows tagged `is_synthetic=True`, `data_origin='fixture_test'`, `verification_status='fixture_only'`.
  - No fixture run promoted `DataSource.verification_status` to `verified_official`, nor altered `Visakhapatnam.data_availability_status` or unit-level tables (`property_listings`, `transactions`, `market_observations`).

## 5. Known Gaps & Data Sourcing Blockers

1. No real RBI DBIE, NHB RESIDEX, or MoSPI bulk files are currently stored in `data/raw/{rbi,nhb,mospi}/`.
2. `DATA_GOV_IN_API_KEY` and `LICENSED_LISTINGS_API_URL` / `LICENSED_LISTINGS_API_KEY` are unconfigured.
3. UP RERA and state registration portals remain `adapter_only` / `adapter_pending` due to lack of public APIs and anti-bot controls (never bypassed).
