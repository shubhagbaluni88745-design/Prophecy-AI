# PROPHECY AI — Phase D3 Data Quality & Training Readiness Report

**Generated:** 2026-12-17  
**Companion Matrix:** [PHASE_D3_TRAINING_READINESS_MATRIX.csv](file:///e:/Real%20Estate%20AI/Real-Estate-AI/PHASE_D3_TRAINING_READINESS_MATRIX.csv) (89 cities)

---

## 1. Strictly Separated Readiness Dimensions Across 89 Cities

| Dimension (0–100 Scale) | Observed Mean (89 Cities) | Separation Policy |
|---|---:|---|
| `data_quality_score` | **36.7 / 100** | Schema, completeness, and conflict checks; synthetic-only cities capped at 45.0, geographic-only at 20.0 |
| `data_coverage_score` | **2.9 / 100** | Reflects genuine non-synthetic market/rental/index/infra series only (0 for synthetic/demographic layers) |
| `data_freshness_score` | **0.0 / 100** | Non-synthetic city observation freshness; synthetic observations receive 0.0 on verified freshness |
| `provenance_score` | **39.9 / 100** | State Census attribution + verified official infra/HPI + unit provenance |
| `model_validation_score` | **0.0 / 100** | Real-data out-of-sample model validation score (`synthetic_demo` NCR pilot excluded by policy) |

- **Open `QuarantinedRecord` rows (`prophecy_dev.db`):** `0` (plus `3` historical `DataQualityResult` quarantine records preserved).
- **Quarantine Triggers Verified in D3 Integration Tests:** Conflicting observation values (`conflicting_observation`), invalid city mappings (`invalid_geographic_mapping`), schema drift (`schema_drift_missing_column`), and unapproved licence gates (`licence_verification_gate`).

---

## 2. Documented Model-Training Eligibility Gate (Zero Model Training Executed in D3)

| Eligibility Requirement | Threshold |
|---|---|
| Minimum Verified Non-Synthetic Unit Observations per City | **`>= 100`** (`property_listings` + `transactions` + `rental_observations` where `is_synthetic=False`) |
| Minimum Continuous Verified Monthly History (Forecasting) | **`>= 24` distinct months** |
| Provenance & Licence Verification Score | **`>= 70.0 / 100`** (`license_status='verified'`, SHA-256 traceable) |
| Out-of-Sample Chronological / Spatial Evaluation | Required prior to any production status |

### 89-City Training Readiness Result
- **`READY_FOR_MODEL_RESEARCH`:** **0 / 89 cities**
- **`NOT_READY_SYNTHETIC_DEMO_ONLY`:** **8 / 89 cities** (`Delhi`, `Noida`, `Greater Noida`, `Ghaziabad`, `Gurugram`, `Mumbai`, `Pune`, `Bengaluru`)
- **`NOT_READY_OFFICIAL_REF_ONLY`:** **14 / 89 cities** (non-NCR cities with verified MoHUA metro corridors only)
- **`NOT_READY_BLOCKED_BY_ACCESS`:** **23 / 89 cities** (RBI DBIE / NHB RESIDEX cities lacking acquired numeric indices)
- **`NOT_READY_GEOGRAPHIC_ONLY`:** **44 / 89 cities** (Tier-2/3 cities with geographic coordinates/state links only)
