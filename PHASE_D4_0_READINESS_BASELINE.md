# PROPHECY AI — Phase D4.0 Readiness Baseline Report (Pilot City: Mumbai)

**Repository:** `E:\Real Estate AI\Real-Estate-AI`  
**Branch:** `main`  
**Verified `HEAD`:** `4a73325d9b4d7c035f58d7a1c428f8a2a8e361f6`  
**Alembic Revision:** `f0a1b2c3d4e5`  
**Database Integrity (`prophecy_dev.db`):** `PRAGMA integrity_check = ok` (pre-D4.0 backup: `backups/prophecy_dev_pre_d4_0.db`)

---

## 1. Stage 0 Audit Discovery & Non-Destructive Classification Repair

During Stage 0 inspection of `prophecy_dev.db`, an attribution-label mismatch was identified in two aggregate tables:
- **`market_indices`:** `70` synthetic rows (`is_synthetic=1`, `data_origin='synthetic_demo'`) carried `verification_status='verified_official'` because `demo_generator.py` omitted explicit `verification_status="synthetic_baseline"` (falling back to the D1 SQL `server_default`).
- **`economic_indicators`:** `26` synthetic rows (`is_synthetic=1`, `data_origin='synthetic_demo'`) carried the same default `'verified_official'` label.

**Resolution:**
1. Updated [demo_generator.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/demo_generator.py) to explicitly assign `verification_status="synthetic_baseline"` on synthetic `MarketIndex` and `EconomicIndicator` seeds.
2. Backed up `prophecy_dev.db` -> `backups/prophecy_dev_pre_d4_0.db` (`integrity = ok`), corrected all `70 + 26` mislabeled rows non-destructively to `'synthetic_baseline'`, and recorded an immutable `audit_logs` entry (`action='d4_0_classification_audit_fix'`).
3. Post-fix verified table breakdown:
   - `market_indices`: `(is_synthetic=0, 'verified_official', 1143)`, `(is_synthetic=1, 'synthetic_baseline', 70)`
   - `economic_indicators`: `(is_synthetic=0, 'verified_official', 6612)`, `(is_synthetic=1, 'synthetic_baseline', 26)`

---

## 2. Selected Pilot City Readiness Baseline: Mumbai (`city_id=6`, Maharashtra)

Observed directly from `compute_geographic_coverage_matrix(db)` and `compute_d3_readiness_summary(db)` on `prophecy_dev.db`:

| Readiness Dimension | Observed Baseline (`Mumbai`) | Required Threshold | Status |
|---|---:|---:|---|
| **Verified Property Listings (`PropertyListing`, non-synthetic)** | **`0`** | — | **Missing** |
| **Verified Sale Transactions (`Transaction`, non-synthetic)** | **`0`** | — | **Missing** |
| **Verified Market Observations (`MarketObservation`, non-synthetic)** | **`0`** | — | **Missing** |
| **Verified Rental Observations (`RentalObservation`, non-synthetic)** | **`0`** | — | **Missing** |
| **Distinct Verified Unit Observations (Combined)** | **`0`** | **`>= 100`** | **FAIL (`0 / 100`)** |
| **Continuous Verified Historical Months** | **`0`** | **`>= 24`** | **FAIL (`0 / 24`)** |
| **Quarantined / Rejected Records (`city_id=6`)** | **`0`** (`12,634` open system-wide macro/RBI) | Tracked cleanly | Clean |
| **Synthetic Demo Rows (`Mumbai`)** | **`64`** (`market_observations` only; `0` listings/tx/rentals) | Never promoted to verified | Segregated |
| **Official Aggregate Context (`Mumbai`, NON-unit)** | `95` RBI HPI rows + `1` MoHUA Mumbai Metro + `179` MH state CPI | Reference only | **Fresh** (`2026-09-01`) |
| **Mapped Localities in `prophecy_dev.db`** | **`2`** (`Bandra West` `400050`, `Thane West` `400601`) | Expand Greater Mumbai wards before bulk ingest | Partial (Boundary note on Thane West) |
| **Provenance Score (`d3_readiness`)** | **`70.0 / 100`** (`35` State Census + `35` Official RBI/Infra + `0` Unit Obs) | `>= 70.0` | Reference-only score |
| **Training Eligibility Status** | **`NOT_READY_SYNTHETIC_DEMO_ONLY`** (`real_data_training_ready = False`) | `READY_FOR_MODEL_RESEARCH` | **NOT MODEL-READY** |

---

## 3. National Portfolio Baseline Across All 89 Cities

- **Cities with verified property-level market data (`verified_market_data`):** **`0 / 89`**
- **Cities ready for real-data ML model training (`READY_FOR_MODEL_RESEARCH`):** **`0 / 89`** (`min_verified_unit_observations=100`, `min_continuous_verified_months=24` preserved unchanged).
- **Remaining Readiness Blockers for Mumbai Pilot Activation:**
  1. **Human / Legal Data Licensing:** Commercial B2B feed contract (`CRE Matrix`, `Square Yards ULI`, or `PropEquity`) or written holder data-release authorization pending; subsequent admin sign-off via `POST /system/official-datasets/{dataset_key}/review-authorization` required.
  2. **Environment Secret Replacement:** Local `.env` placeholder `SECRET_KEY` must be replaced with a cryptographic `>=32`-byte random secret before live manual import confirmations outside `pytest`.
  3. **Mumbai Locality Expansion & Thane Hygiene:** Add canonical Greater Mumbai localities (`Andheri West`, `Lower Parel`, `Powai`, `Chembur`, `Borivali West`) under `city_id=6` and align `Thane West` (`400601`) with `Thane (city_id=28)` prior to bulk ingestion.
