# PROPHECY AI — Phase D2 Data Quality, Provenance & Separation Report

**Generated:** 2026-12-12  
**Database Engine:** SQLite (`prophecy_dev.db`) at Alembic revision `e5f6a7b8c9d0`

---

## 1. Strict Data Category & Synthetic vs. Verified Separation

| Category / Table | Verified Non-Synthetic Rows | Synthetic Demo Rows | Resolution & Boundary Guarantee |
|---|---:|---:|---|
| Administrative Geography (`states` / `districts` / `cities` / `localities`) | 36 / 85 / 89 / 23 | 0 | Foreign keys verified (`0` orphan districts, `0` orphan cities, `0` orphan localities). |
| Official Aggregate Indices (`market_indices`) | 4 (`RBI_HPI_ALL_INDIA_2022_23`) | 70 (`synthetic_demo`) | National All-India aggregate (`city_id = NULL`) never expanded into city or locality INR/sqft targets. |
| Macroeconomic & Demographic Indicators (`economic_indicators`) | 32 (`census_of_india_2011`) | 26 (`synthetic_demo`) | State-level only; AP, Telangana, J&K, and Ladakh intentionally NULL due to post-2011 reorganization. |
| Infrastructure Corridors (`infrastructure_projects`) | 17 MoHUA + 6 NCR curated = 23 | 0 | Transit corridor status & proximity metadata only; no causal appreciation claims. |
| Asking Listings (`property_listings`) | 0 | 955 (`synthetic_demo`) | Strictly isolated (`is_synthetic = True`); 5 NCR pilot cities only. |
| Registered Transactions (`transactions`) | 0 | 450 (`synthetic_demo`) | Strictly isolated (`is_synthetic = True`); never mixed with asking prices. |
| Monthly Locality Series (`market_observations`) | 0 | 3,320 (`synthetic_demo`) | 1,660 asking + 1,660 registered rows (89 - 5 = 84 non-NCR cities have zero property series). |
| Rental Observations (`rental_observations`) | 0 | 0 | Dedicated table isolated from capital prices and MoSPI CPI Housing indices. |
| Quarantined Quality Logs (`DataQualityResult` quarantined / `quarantined_records`) | 3 / 0 (dev DB) | Tested in integration | Failed schema/bounds/geography checks quarantined before entering serving tables. |

---

## 2. D2 Validation, Normalization & Quarantine Extensions

1. **Multi-Format Parser Support (`data_engine/connectors/bulk_parsers.py`):**
   - `read_tabular_file()` supports `.csv`, `.xlsx` (zero-dependency OOXML reader), `.json` (`list[dict]` or `{records|data|rows|items|series}`), and `.xml`.
   - Every local/raw bulk artifact undergoes `file_sha256()` computation before parsing and duplicate-download detection in `AcquisitionAttempt`.
2. **Licence & Schema Drift Gates (`data_engine/pipeline/validator.py`):**
   - `validate_dataset_licence_gate()` blocks non-fixture ingestion unless `license_status == "verified"` and `approved_for_ingestion is True` (confirmed active against `nhb_residex_50_cities`).
   - `validate_schema_drift()` verifies required synonym column groups before mapping rows.
3. **True-Resolution Geographic Normalization (`data_engine/pipeline/normalizer.py`):**
   - `resolve_state_mapping()` resolves canonical State/UT synonyms (`Delhi (NCT)`, `Orissa`, `Uttaranchal`, etc.) strictly to `State.id`.
   - `resolve_district_mapping()` resolves district aggregates (e.g., `Gautam Buddha Nagar`) strictly to `District.id` without splitting across Noida and Greater Noida.
   - `resolve_city_mapping()` keeps national aggregates (`All-India`) at `city_id = None` and routes unmapped names straight to `QuarantinedRecord`.
4. **Trust Scorecard Snapshot (`compute_data_trust_and_provenance_report`):**
   - Overall Data Trust Score: **`54.2 / 100`** (`demonstration_and_partial`).
   - Pipeline Hygiene Score: **`96.1 / 100`** (`0` Verification Integrity points out of `30.0` by policy because verified live property/transaction records = `0`).
   - Registered Sources: `8` total (`0` verified live external feeds).
   - Official Datasets Registry: `11` total (`8` licence-verified, `8` approved-for-ingestion metadata, `5` locally verified & ingested reference/national datasets, `3` access-restricted, `3` auth-required).
