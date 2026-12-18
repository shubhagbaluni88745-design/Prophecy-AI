# PROPHECY AI — Phase D3.8 ML Model Readiness & Scorecard Report

**Audit Date:** 2026-12-18  
**Policy Confirmation:** No models were trained, fine-tuned, or promoted, and existing D3 readiness thresholds were left unmodified.

---

## 1. 89-City Training Eligibility Summary (`compute_d3_geographic_and_state_coverage`)

| Eligibility Status / Threshold Check | Value | Notes |
|---|---:|---|
| **Total Registered Cities** | **89** | Across `36` States/UTs and `85` districts (`23` localities). |
| **`cities_ready_for_real_data_training`** | **0** | Zero Indian cities qualify for production model training on verified unit data. |
| `NOT_READY_GEOGRAPHIC_ONLY` | **44** | Administrative geography only (no live unit observations, city HPI, or infra feed). |
| `NOT_READY_BLOCKED_BY_ACCESS` | **20** | Listed in RBI 18-city / NHB 50-city target rosters, no city HPI/unit values ingested yet. |
| `NOT_READY_OFFICIAL_REF_ONLY` | **17** | `12` with ingested official RBI HPI (`Ahmedabad`, `Chandigarh`, `Chennai`, `Hyderabad`, `Jaipur`, `Kanpur`, `Kochi`, `Kolkata`, `Lucknow`, `Nagpur`, `Thane`, `Thiruvananthapuram`) + `5` infra-reference only (`Agra`, `Bhopal`, `Indore`, `Navi Mumbai`, `Patna`). |
| `NOT_READY_SYNTHETIC_DEMO_ONLY` | **8** | `Bengaluru`, `Delhi`, `Ghaziabad`, `Greater Noida`, `Gurugram`, `Mumbai`, `Noida`, `Pune` (including `5` cities that also gained official RBI HPI series: `Bengaluru`, `Delhi`, `Ghaziabad`, `Mumbai`, `Pune`). |

### Unchanged Eligibility Gate Thresholds
- `min_verified_unit_observations`: **`100`** (Max observed across 89 cities: **`0`**)
- `min_continuous_verified_months`: **`24`** (Max observed across 89 cities: **`0`**)
- `max_missingness_pct`: **`15.0%`**
- `require_verified_provenance`: **`True`**
- `require_out_of_sample_eval`: **`True`**

### Separated Readiness Scores (Mean Across 89 Cities)
- Mean City Data Quality Score: **`40.6 / 100`**
- Mean City Data Coverage Score: **`6.7 / 100`**
- Mean City Data Freshness Score: **`17.0 / 100`**
- Mean City Provenance Score: **`41.9 / 100`**
- Quarantined Open Records: **`12,634`**

---

## 2. Why RBI HPI + MoSPI CPI Do NOT Unlock Production Training

Although RBI DBIE HPI (`1,059` city rows across `17` cities, `2009-03-01` to `2026-09-01`) and MoSPI CPI Housing (`6,580` rows across `36` geographies, `2011-01-01` to `2025-12-01`) significantly strengthen **macro/index provenance** and reference analytics:
1. Both datasets are **aggregate quarterly/monthly index series** (`FY 2008-09 / 2010-11 / 2022-23 = 100` for RBI HPI; `Base 2012 = 100` for MoSPI CPI Housing), NOT unit-level INR/sqft asking listings, registered sale deeds, or residential rent leases.
2. Valuation (`Engine A`) and Locality Forecasting (`Engine B`) require unit-level verified listings/transactions/rentals (`verified_listings + verified_transactions + verified_rentals >= 100` and `>= 24` continuous verified months), all of which remain `0` across all `89` cities due to the paused `data.gov.in` CAPTCHA/OTP flow (`DATA_GOV_IN_API_KEY` unset), unconfigured commercial feed (`LICENSED_LISTINGS_API_KEY` unset), and NHB RESIDEX licence restriction.

---

## 3. Model Reliability Scorecard Status (`evaluate_model_drift_and_health`)

- **City-Wise Model Status Counts (`89` cities):**
  - **Valuation (Engine A):** `5` `demonstration-only` (`Delhi NCR` pilot synthetic cohort), `84` `unavailable`. (Waitlist baseline `LightGBMValuation` `production` holdout: `757` synthetic rows, `RMSE = 1502.06`, `WAPE = 8.98%`, `R² = 0.9392`, `data_drift_psi = 1.2816` (`drift_detected`).)
  - **Forecasting (Engine B):** `5` `demonstration-only`, `81` `untrained`, `3` `unavailable`. (`XGBoostTimeSeries` / `HoltWintersETS` validated solely on synthetic NCR series.)
  - **Surveillance (Engine C):** `8` `unvalidated`, `81` `unavailable`. Zero cities are misclassified as `TRAINED`.
- **Phase 1 Data Trust Link:** `overall_data_trust_score = 36.0`, `pipeline_hygiene_score = 63.1`, `trust_tier = "demonstration_and_partial"`, `verified_official_sources = 2`, `real_listings = 0`, `synthetic_listings = 955`.
