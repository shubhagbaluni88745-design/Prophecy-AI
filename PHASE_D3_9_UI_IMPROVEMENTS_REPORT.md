# PROPHECY AI — Phase D3.9 Data Reliability & Overview UI Report

**Date:** 2026-12-18

---

## 1. Backend Telemetry Extensions

- **[trust_report.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/trust_report.py):**
  - Updated `inventory` to expose verified vs synthetic counts across all 4 market tables (`verified_transactions`, `verified_market_observations`, `synthetic_market_observations`, `verified_rental_observations`, `synthetic_rental_observations`) alongside official aggregate indicators (`verified_official_indices = 1,143`, `cpi_housing_indicators_count = 6,580`) and `quarantined_table_records = 12,634`.
  - Fixed `indicator_attribution` to count verified non-synthetic `MarketObservation`s in Asking/Registered `verified_count` and populated `latest_observation_date` / `latest_collection_timestamp` for MoSPI CPI Housing (`2025-12-01`) and Rentals.
- **[market.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/backend/app/api/v1/routes/market.py):**
  - Added `data_separation` ledger object inside `GET /api/v1/market/overview` reporting exact live counts on `prophecy_dev.db`: `official_aggregate_indicators: 7,723`, `verified_property_listings: 0`, `verified_transactions: 0`, `verified_market_observations: 0`, `verified_rental_observations: 0`, `synthetic_demo_rows: 4,725`, `quarantined_rows: 12,634`.

---

## 2. Frontend UI Improvements

- **[DataReliabilityModule.tsx](file:///e:/Real%20Estate%20AI/Real-Estate-AI/frontend/src/modules/DataReliabilityModule.tsx):**
  - Added the **A–G Separated Data Category Ledger** card grid explicitly separating `A. Official Aggregate` (`RBI HPI` + `MoSPI CPI`), `B. Verified Listings`, `C. Verified Transactions`, `D. Verified Market Obs`, `E. Verified Rentals`, `F. Synthetic Demo`, and `G. Quarantined`.
  - Added the **Controlled Property-Level Dataset Import (Preview -> Explicit Confirmation)** workflow panel supporting registered source/dataset selection, dataset type (`property_listing`, `transaction`, `market_observation`, `rental_observation`), `.csv`/`.json` upload, pre-ingestion validation preview, and token-verified confirmation.
  - Enriched the **City-Wise & Locality-Wise Coverage Matrix** with per-city D3 readiness (`HPI / CPI` counts, `historical_months_verified / 24m` badge, `training_eligibility_status`, and `primary_blocker` explanations).
- **[OverviewModule.tsx](file:///e:/Real%20Estate%20AI/Real-Estate-AI/frontend/src/modules/OverviewModule.tsx):**
  - Added the 7-tile **Data Separation Posture (A–G)** disclosure strip showing exact official aggregate vs verified unit vs synthetic vs quarantined totals with an explicit notice that HPI/CPI indices never count toward verified unit transactions.

*(Verified via Vitest in [DataReliabilityModule.test.tsx](file:///e:/Real%20Estate%20AI/Real-Estate-AI/frontend/src/modules/DataReliabilityModule.test.tsx) (`5/5` passing) and `npm run build`.)*
