# PROPHECY AI — Comprehensive City-Wise ML Model Coverage Audit

**Audit Date:** 2026-12-11 | **Mode:** Strictly Read-Only Audit (`prophecy_dev.db`, `models/artifacts/`, Backend APIs, Frontend Components)

---

## 1. Executive Summary

- **Total Registered Cities Audited:** **89** (all 27 original cities + **62** national expansion additions; `0` duplicates, `0` orphaned records)
- **Total States & Union Territories Represented:** **36** (28 States + 8 Union Territories)
- **Cities with All Three Engines `OPERATIONAL` (Verified Non-Synthetic):** **0 / 89**
- **Cities Requiring Attention / Remediation:** **89 / 89** (`5` are `DEMO_ONLY` synthetic residential-only pilot cities with `UNVALIDATED` Engine C registry gaps; `3` are `INSUFFICIENT_DATA`; `81` are `NO_MODEL` / `GEOGRAPHIC ONLY`)
- **Valuation Engine (Engine A):** **5** cities (`DEMO_ONLY`: Delhi, Noida, Greater Noida, Ghaziabad, Gurugram via `LightGBMValuation_v20261210.101638.joblib`) | **84** cities `NO_MODEL` (`CatBoostValuation` unavailable — wheel not installed; `plot` & `commercial` unsupported even in NCR)
- **Forecasting Engine (Engine B):** **5** cities `DEMO_ONLY` (`42`m synthetic apartment asking series, dynamic `HoltWintersETS` fit with `artifact_path=None`; only Noida has a persisted `ModelEvaluation` row in DB) | **3** cities `INSUFFICIENT_DATA` (`8`m synthetic obs: Mumbai, Pune, Bengaluru) | **81** cities `NO_MODEL` (`0`m obs)
- **Surveillance Engine (Engine C):** **0** `engine_type='anomaly'` rows registered in `model_registry` in `prophecy_dev.db` -> **8** cities `UNVALIDATED` (cities `1..5` have `21` flagged synthetic anomalies; cities `6..8` have `8`m synthetic history with `0` anomalies) | **81** cities `NO_MODEL`
- **Frontend/Backend Status Discrepancies Identified:** **3** structural reporting mismatches (`monitor.py` labeling Mumbai/Pune/Bengaluru Engine C surveillance as `"trained"` despite 0 Engine C registry entries and 100% synthetic observations; Valuation dropdown displaying `"(Model Ready)"` without `"Demo Only"`/`"Residential Only"`; `monitor.py` marking 4 NCR cities forecasting as `"demonstration-only"` without persisted per-city `ModelEvaluation` rows).

---

## 2. City Discovery & Highlighted UI Cities Verification

- Database (`prophecy_dev.db`) has **exact 1:1 parity** with `data_engine/geography/national_catalog.py` (`INDIA_NATIONAL_CITIES`, 89 cities) and `data_engine/geography/india_geo.py` (`INDIA_CITIES`, 89 cities), exposed identically across `/api/v1/market/states`, `/api/v1/market/cities`, `/api/v1/property/coverage`, `/api/v1/market/forecast/coverage`, and `/api/v1/system/model-health`.
- **0** duplicate city names, **0** duplicate `(state_id, name)` pairs, **0** cities missing between database and frontend selectors.

### Verification of Highlighted Interface Cities

| City | City ID | State / UT (Code) | District | Tier | DB Availability Status | Real Coverage | Verified Localities / Listings / Obs | Audit Status (Val / Fc / Surv) |
|---|---:|---|---|---|---|---:|---|---|
| Shimla | 47 | Himachal Pradesh (HP) | Shimla | Tier-2 | `data_collection_pending` | 0.0 | 0 / 0 / 0m | `NO_MODEL` / `NO_MODEL` / `NO_MODEL` |
| Siliguri | 80 | West Bengal (WB) | Darjeeling / Jalpaiguri | Tier-2 | `data_collection_pending` | 0.0 | 0 / 0 / 0m | `NO_MODEL` / `NO_MODEL` / `NO_MODEL` |
| Solapur | 58 | Maharashtra (MH) | Solapur | Tier-2 | `data_collection_pending` | 0.0 | 0 / 0 / 0m | `NO_MODEL` / `NO_MODEL` / `NO_MODEL` |
| Sri Vijaya Puram | 83 | Andaman and Nicobar Islands (UT) (AN) | South Andaman | Tier-3 | `data_collection_pending` | 0.0 | 0 / 0 / 0m | `NO_MODEL` / `NO_MODEL` / `NO_MODEL` |
| Srinagar | 85 | Jammu and Kashmir (UT) (JK) | Srinagar | Tier-2 | `data_collection_pending` | 0.0 | 0 / 0 / 0m | `NO_MODEL` / `NO_MODEL` / `NO_MODEL` |
| Surat | 17 | Gujarat (GJ) | Surat | Tier-2 | `data_collection_pending` | 0.0 | 0 / 0 / 0m | `NO_MODEL` / `NO_MODEL` / `NO_MODEL` |
| Thane | 28 | Maharashtra (MH) | Thane | Tier-1 | `data_collection_pending` | 0.0 | 0 / 0 / 0m | `NO_MODEL` / `NO_MODEL` / `NO_MODEL` |

---

## 3. ML Engines, Artifacts & Validation Audit

### Engine A — Property Valuation (`ml_engine/valuation/`)
- **Registered Models in `prophecy_dev.db`:** 8 rows (`id=1..4` from `v20261210.081139` with empty `trained_city_ids=[]` and `id=4` `archived`; `id=6..9` from `v20261210.101638` with `trained_city_ids=[1, 2, 3, 4, 5]`).
- **Active Production Artifact:** `models/artifacts/LightGBMValuation_v20261210.101638.joblib` — exists on disk, loads cleanly via `joblib.load()`, trained on `757` **synthetic (`synthetic_demo`)** Delhi NCR residential listings across `apartment` (410), `builder_floor` (260), `independent_house` (147), `villa` (138). `plot` and `commercial` segments have **0** training samples.
- **Holdout Metrics (`by_city_metrics`, 80/20 split, synthetic_demo):**
  - Delhi (`id=1`): MAE ₹1,320.07/sqft, RMSE ₹1,729.80, MAPE 7.43%, R² 0.8628 (`n=48`)
  - Noida (`id=2`): MAE ₹978.41/sqft, RMSE ₹1,119.13, MAPE 9.32%, R² 0.5655 (`n=38`)
  - Greater Noida (`id=3`): MAE ₹724.31/sqft, RMSE ₹869.69, MAPE 9.73%, R² 0.4115 (`n=31`)
  - Ghaziabad (`id=4`): MAE ₹356.18/sqft, RMSE ₹460.16, MAPE 4.98%, R² 0.9323 (`n=29`)
  - Gurugram (`id=5`): MAE ₹1,887.39/sqft, RMSE ₹2,173.55, MAPE 10.71%, R² 0.8913 (`n=44`)
- **Missing/Unavailable Algorithm:** `CatBoostValuation` (`CatBoostRegressor`) — `HAS_CATBOOST = False` because `catboost` wheel is not installed in `.venv` or `requirements.txt`.

### Engine B — Market Forecasting (`ml_engine/forecasting/`)
- **Registered Models in `prophecy_dev.db`:** 1 row (`id=5`, `HoltWintersETS`, `version='v1.0.0'`, `status='validated'`, `training_data_origin='dynamic-time-series-fit'`, **`artifact_path=None`**). Models fit dynamically per API request against `MarketObservation` rows rather than loading a saved file artifact.
- **Evaluations in DB:** Only **Noida** (`MAE=132.49, RMSE=164.23, MAPE=1.46%, WAPE=1.46%, directional_accuracy=73.91%, origins=8`) has persisted `ModelEvaluation` records (`id=5, 10`). Delhi, Greater Noida, Ghaziabad, and Gurugram have `42`m synthetic asking data supporting `3..36m` horizons (`DEMO_ONLY`), but `0` persisted Engine B evaluation rows in DB.
- **Insufficient Data:** Mumbai (`id=6`), Pune (`id=7`), Bengaluru (`id=8`) have `8` months (`2026-05-01` to `2026-12-01`) of `is_synthetic=True` asking/registered series (`< 12`m minimum required) → `INSUFFICIENT_DATA`.

### Engine C — Market Surveillance / Anomaly Detection (`ml_engine/anomaly/`)
- **Registered Models in `prophecy_dev.db`:** **0** (`model_registry` has zero `engine_type='anomaly'` rows; `ml_engine/reliability/monitor.py` itself reports `Prophecy-Anomaly-Surveillance-v1` as `untrained` in `unavailable_catalog`!).
- **Database Anomalies Flagged:** 21 rows exist in `anomalies` across Delhi (7), Noida (6), Greater Noida (2), Ghaziabad (2), and Gurugram (4) — all generated from `synthetic_demo` records (`UNVALIDATED` due to missing registered Engine C model/evaluation record in `prophecy_dev.db`).
- **Mumbai, Pune, Bengaluru:** 8 months of `is_synthetic=True` series and `0` anomalies → `UNVALIDATED`. All other **81 cities** → `NO_MODEL`.

---

## 4. Trace of the `"No Model"` Frontend Display & Inconsistencies

- **Exact UI Source:** [`frontend/src/modules/PropertyValuationModule.tsx`](file:///e:/Real%20Estate%20AI/Real-Estate-AI/frontend/src/modules/PropertyValuationModule.tsx#L275-L283) renders:
  - `{name} {ready ? "(Model Ready)" : "(No Model)"}` inside the `Valuation City` `<select>`, where `ready = c.valuation_model_available ?? c.is_pilot`.
  - **Exact Backend API Path:** `GET /api/v1/property/coverage` → [`backend/app/api/v1/routes/property.py`](file:///e:/Real%20Estate%20AI/Real-Estate-AI/backend/app/api/v1/routes/property.py#L11-L14) → [`ml_engine/valuation/predictor.py`](file:///e:/Real%20Estate%20AI/Real-Estate-AI/ml_engine/valuation/predictor.py#L179-L237) (`get_city_valuation_coverage`). `has_model` is `c.id in trained_city_ids` from the active `joblib` bundle (`[1, 2, 3, 4, 5]`). For all 84 cities (`id=6..89`), `valuation_model_available` is `False` with `unavailable_reason = "No validated property listings ingested for <City>; valuation withheld."` — so **"No Model" genuinely means no trained/registered valuation model and zero city-specific listing training data**, NOT a broken mapping.
- **Observed UI/API Inconsistencies Requiring Future Fix:**
  1. **Engine C False `"TRAINED"` Status for Mumbai, Pune, Bengaluru:** In [`ml_engine/reliability/monitor.py`](file:///e:/Real%20Estate%20AI/Real-Estate-AI/ml_engine/reliability/monitor.py#L318-L322), `surveillance_status` becomes `"trained"` whenever `months >= 6` and `"demonstration" not in c.data_availability_status`. Because Mumbai/Pune/Bengaluru have `data_availability_status='partial_data_available'` and `8` **synthetic** observation months (`is_synthetic=1`), Model Reliability Scorecard displays **`TRAINED`** (`teal`) for their Engine C surveillance even though `0` Engine C models are registered and `0` verified observations exist.
  2. **Valuation Dropdown `"(Model Ready)"` Omits `"Demo Only"`:** Cities `1..5` display `(Model Ready)` in `PropertyValuationModule.tsx` line 281 without distinguishing `synthetic_demo` residential-only training data (user only sees the demo notice after running an estimate or opening details).
  3. **Forecasting Scorecard Status vs Persisted DB Evals:** `monitor.py` marks Delhi, Greater Noida, Ghaziabad, and Gurugram Engine B as `DEMONSTRATION-ONLY` while only Noida has persisted `ModelEvaluation` metrics in `prophecy_dev.db`.
  4. **Stale Docstrings/Comments:** `predictor.py:180`, `forecaster.py:170`, and `monitor.py:285` still mention `"27"` cities in comments/docstrings although the queries correctly return all 89 cities.

---

## 5. Summary Breakdown & Remediation Priorities

| Metric | Count |
|---|---:|
| Total Registered Cities | 89 |
| Original 27 Cities / Post-27 National Additions | 27 / 62 |
| Total States & Union Territories Represented | 36 (28 States + 8 UTs) |
| Cities with All 3 Engines `OPERATIONAL` (Verified Data) | 0 |
| Cities with Partial/Synthetic `DEMO_ONLY` Coverage (NCR Pilot) | 5 |
| Cities with `INSUFFICIENT_DATA` (`8`m Synthetic Only, `0` Valuation Model) | 3 (Mumbai, Pune, Bengaluru) |
| Cities with `NO_MODEL` (`0` Listings, `0` Obs, `0` Val/Fc/Surv Models) | 81 |
| Cities with Missing Artifacts (Registry exists, file absent) | 0 Valuation (`HoltWintersETS` is dynamic fit w/ `artifact_path=None`) |
| Cities with Verified Non-Synthetic Property Prices / Rents | 0 |
| Cities with Verified Non-Synthetic MoHUA Transit Reference Metadata | 22 (5 NCR + 17 Metro/Tier-2 cities) |
| Cities Showing Inconsistent `TRAINED` Surveillance Badge in Scorecard | 3 (Mumbai, Pune, Bengaluru) |

### Recommended Prioritized Rollout Order (Next Phase)
1. **Priority 1 — Fix Status Reporting Accuracy:** Patch `monitor.py` so `surveillance_status` checks `ModelRegistry` (`engine_type='anomaly'`) and `is_synthetic`, and label NCR `"(Model Ready - Demo)"` accurately in `PropertyValuationModule.tsx`.
2. **Priority 2 — High-Readiness Tier-1 Metros (`Mumbai`, `Pune`, `Bengaluru`):** Already have locality seed rows, GeoJSON/coordinates, 8 months of observations, NHB/RBI/Smart City inclusion, and MoHUA metro corridors — ingest verified/RERA/IGR listings (>=30+ per city) and >=12-18m historical observations first.
3. **Priority 3 — Remaining NHB RESIDEX & RBI HPI Covered Metros (35 cities with 0 property/price records today, e.g., `Hyderabad`, `Chennai`, `Kolkata`, `Ahmedabad`, `Surat`, `Thane`, `Jaipur`, `Lucknow`, `Kochi`, `Nagpur`, `Indore`, `Bhopal`):** Build verified RERA / IGR / NHB RESIDEX / RBI HPI data adapters city by city before training valuation and forecasting models.
4. **Priority 4 — Remaining Tier-2 / Capital / UT Urban Centres (46 additional cities incl. `Shimla`, `Siliguri`, `Solapur`, `Sri Vijaya Puram`, `Srinagar`):** Ingest state-level RERA/municipal registration feeds and baseline locality coordinates before enabling models.

---

## 6. Complete 89-City Model Coverage Matrix

| State / UT | City | City ID | Post-27 | Valuation Model | Forecasting Model | Surveillance Model | Training Data | Validation | Overall Status |
|---|---|---:|:---:|---|---|---|---|---|---|
| Delhi (NCT) (DL) | Delhi | 1 | No | `DEMO_ONLY` | `DEMO_ONLY` | `UNVALIDATED` | Loc=5, ValLst=249 (Verified=0), Txns=120, AskM=42, RegM=42, Rent=0, Infra=1(Real=1) | Engine A city holdout (RMSE 1729.8, MAPE 7.43%); Engine B no persisted DB eval; Engine C benchmark missing in DB | `DEMO_ONLY` |
| Uttar Pradesh (UP) | Noida | 2 | No | `DEMO_ONLY` | `DEMO_ONLY` | `UNVALIDATED` | Loc=4, ValLst=199 (Verified=0), Txns=96, AskM=42, RegM=42, Rent=0, Infra=1(Real=1) | Engine A city holdout (RMSE 1119.13, MAPE 9.32%); Engine B backtest MAE 132.49; Engine C benchmark missing in DB | `DEMO_ONLY` |
| Uttar Pradesh (UP) | Greater Noida | 3 | No | `DEMO_ONLY` | `DEMO_ONLY` | `UNVALIDATED` | Loc=3, ValLst=150 (Verified=0), Txns=72, AskM=42, RegM=42, Rent=0, Infra=1(Real=1) | Engine A city holdout (RMSE 869.69, MAPE 9.73%); Engine B no persisted DB eval; Engine C benchmark missing in DB | `DEMO_ONLY` |
| Uttar Pradesh (UP) | Ghaziabad | 4 | No | `DEMO_ONLY` | `DEMO_ONLY` | `UNVALIDATED` | Loc=3, ValLst=150 (Verified=0), Txns=70, AskM=42, RegM=42, Rent=0, Infra=1(Real=1) | Engine A city holdout (RMSE 460.16, MAPE 4.98%); Engine B no persisted DB eval; Engine C benchmark missing in DB | `DEMO_ONLY` |
| Haryana (HR) | Gurugram | 5 | No | `DEMO_ONLY` | `DEMO_ONLY` | `UNVALIDATED` | Loc=4, ValLst=199 (Verified=0), Txns=92, AskM=42, RegM=42, Rent=0, Infra=2(Real=2) | Engine A city holdout (RMSE 2173.55, MAPE 10.71%); Engine B no persisted DB eval; Engine C benchmark missing in DB | `DEMO_ONLY` |
| Maharashtra (MH) | Mumbai | 6 | No | `NO_MODEL` | `INSUFFICIENT_DATA` | `UNVALIDATED` | Loc=2, ValLst=0 (Verified=0), Txns=0, AskM=8, RegM=8, Rent=0, Infra=1(Real=1) | None (no model trained or evaluated for city) | `INSUFFICIENT_DATA` |
| Maharashtra (MH) | Pune | 7 | No | `NO_MODEL` | `INSUFFICIENT_DATA` | `UNVALIDATED` | Loc=1, ValLst=0 (Verified=0), Txns=0, AskM=8, RegM=8, Rent=0, Infra=1(Real=1) | None (no model trained or evaluated for city) | `INSUFFICIENT_DATA` |
| Karnataka (KA) | Bengaluru | 8 | No | `NO_MODEL` | `INSUFFICIENT_DATA` | `UNVALIDATED` | Loc=1, ValLst=0 (Verified=0), Txns=0, AskM=8, RegM=8, Rent=0, Infra=1(Real=1) | None (no model trained or evaluated for city) | `INSUFFICIENT_DATA` |
| Telangana (TS) | Hyderabad | 9 | No | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=1(Real=1) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Tamil Nadu (TN) | Chennai | 10 | No | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=1(Real=1) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Rajasthan (RJ) | Jaipur | 11 | No | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=1(Real=1) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Uttar Pradesh (UP) | Lucknow | 12 | No | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=1(Real=1) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Haryana (HR) | Faridabad | 13 | No | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Uttar Pradesh (UP) | Meerut | 14 | No | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| West Bengal (WB) | Kolkata | 15 | No | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=1(Real=1) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Gujarat (GJ) | Ahmedabad | 16 | No | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=1(Real=1) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Gujarat (GJ) | Surat | 17 | No | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Chandigarh (CH) | Chandigarh | 18 | No | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Madhya Pradesh (MP) | Indore | 19 | No | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=1(Real=1) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Madhya Pradesh (MP) | Bhopal | 20 | No | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=1(Real=1) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Maharashtra (MH) | Nagpur | 21 | No | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=1(Real=1) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Tamil Nadu (TN) | Coimbatore | 22 | No | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Kerala (KL) | Kochi | 23 | No | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=1(Real=1) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Odisha (OR) | Bhubaneswar | 24 | No | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Andhra Pradesh (AP) | Visakhapatnam | 25 | No | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Uttarakhand (UK) | Dehradun | 26 | No | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Maharashtra (MH) | Nashik | 27 | No | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Maharashtra (MH) | Thane | 28 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Maharashtra (MH) | Navi Mumbai | 29 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=1(Real=1) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Maharashtra (MH) | Pimpri-Chinchwad | 30 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Maharashtra (MH) | Kalyan-Dombivli | 31 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Maharashtra (MH) | Vasai-Virar | 32 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| West Bengal (WB) | Howrah | 33 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Andhra Pradesh (AP) | Amaravati | 34 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Andhra Pradesh (AP) | Vijayawada | 35 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Andhra Pradesh (AP) | Tirupati | 36 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Arunachal Pradesh (AR) | Itanagar | 37 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Assam (AS) | Guwahati | 38 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Bihar (BR) | Patna | 39 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=1(Real=1) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Chhattisgarh (CG) | Raipur | 40 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Chhattisgarh (CG) | Bilaspur | 41 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Chhattisgarh (CG) | Bhilai | 42 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Goa (GA) | Panaji | 43 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Gujarat (GJ) | Vadodara | 44 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Gujarat (GJ) | Rajkot | 45 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Gujarat (GJ) | Gandhinagar | 46 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Himachal Pradesh (HP) | Shimla | 47 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Jharkhand (JH) | Ranchi | 48 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Karnataka (KA) | Mysuru | 49 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Karnataka (KA) | Mangaluru | 50 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Karnataka (KA) | Hubballi-Dharwad | 51 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Kerala (KL) | Thiruvananthapuram | 52 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Kerala (KL) | Kozhikode | 53 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Kerala (KL) | Thrissur | 54 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Madhya Pradesh (MP) | Jabalpur | 55 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Madhya Pradesh (MP) | Gwalior | 56 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Maharashtra (MH) | Chhatrapati Sambhajinagar | 57 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Maharashtra (MH) | Solapur | 58 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Manipur (MN) | Imphal | 59 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Meghalaya (ML) | Shillong | 60 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Mizoram (MZ) | Aizawl | 61 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Nagaland (NL) | Kohima | 62 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Odisha (OR) | Rourkela | 63 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Punjab (PB) | Ludhiana | 64 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Punjab (PB) | Amritsar | 65 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Punjab (PB) | Jalandhar | 66 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Rajasthan (RJ) | Jodhpur | 67 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Rajasthan (RJ) | Kota | 68 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Rajasthan (RJ) | Udaipur | 69 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Sikkim (SK) | Gangtok | 70 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Tamil Nadu (TN) | Madurai | 71 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Tamil Nadu (TN) | Tiruchirappalli | 72 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Tamil Nadu (TN) | Salem | 73 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Tamil Nadu (TN) | Tiruppur | 74 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Tripura (TR) | Agartala | 75 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Uttar Pradesh (UP) | Kanpur | 76 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=1(Real=1) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Uttar Pradesh (UP) | Varanasi | 77 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Uttar Pradesh (UP) | Agra | 78 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=1(Real=1) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Uttar Pradesh (UP) | Prayagraj | 79 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| West Bengal (WB) | Siliguri | 80 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| West Bengal (WB) | Asansol | 81 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| West Bengal (WB) | Durgapur | 82 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Andaman and Nicobar Islands (AN) | Sri Vijaya Puram | 83 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Dadra and Nagar Haveli and Daman and Diu (DN) | Daman | 84 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Jammu and Kashmir (JK) | Srinagar | 85 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Jammu and Kashmir (JK) | Jammu | 86 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Ladakh (LA) | Leh | 87 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Lakshadweep (LD) | Kavaratti | 88 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
| Puducherry (PY) | Puducherry | 89 | Yes | `NO_MODEL` | `NO_MODEL` | `NO_MODEL` | Loc=0, ValLst=0 (Verified=0), Txns=0, AskM=0, RegM=0, Rent=0, Infra=0(Real=0) | None (no model trained or evaluated for city) | `NO_MODEL` |
