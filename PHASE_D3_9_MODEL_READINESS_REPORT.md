# PROPHECY AI — Phase D3.9 Model Readiness Report

**Date:** 2026-12-18  
**Live Verification Result (`GET /api/v1/system/d3/readiness`):**
- **Verified property-level observations:** **`0`**
- **Cities ready for real-data training:** **`0` of `89`**

---

## 1. Preserved Eligibility Thresholds ([d3_readiness.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/d3_readiness.py))

All existing real-data model readiness thresholds were preserved unchanged:
- `min_verified_unit_observations`: **`100`**
- `min_continuous_verified_months`: **`24`**
- `max_missingness_pct`: **`15.0%`**
- `require_verified_provenance`: **`True`**
- `require_out_of_sample_eval`: **`True`**

`compute_d3_geographic_and_state_coverage` now aggregates verified temporal continuity across all four property-level tables (`PropertyListing`, `Transaction`, `MarketObservation`, `RentalObservation`) excluding `is_synthetic=True`, invalid validation rows, and `data_origin == "fixture_test"`, and counts `verified_listings + verified_transactions + verified_rentals + verified_market_observations` toward `v_unit_obs` while keeping official RBI HPI (`1,059` city rows) and MoSPI CPI Housing (`6,580` state rows) strictly separate.

---

## 2. 89-City Coverage Breakdown (`prophecy_dev.db`)

| Coverage Classification | Cities | Unit Observations | Eligible for Real Training |
|---|---:|---:|---:|
| `verified_market_data` | **0** | 0 | 0 |
| `licensed_provider_data` | **0** | 0 | 0 |
| `official_reference_only` | **17** | 0 (`12` RBI HPI + `5` infra) | 0 |
| `synthetic_demo_only` | **8** | 0 (`4,725` synthetic baseline rows) | 0 |
| `blocked_by_access` | **20** | 0 (NHB RESIDEX licence restricted) | 0 |
| `geographic_only` | **44** | 0 | 0 |
| **Total** | **89** | **0 verified** | **0 / 89** |
