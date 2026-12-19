# PROPHECY AI — PHASE D4.3: READINESS REPORT

**Branch:** `main`
**HEAD Verified:** `4376ba9c2423568d2a792c3503b80489aaae7097`
**Alembic Head:** `f1a2b3c4d5e6` (`phase_d4_1_mumbai_thane_locality_fix`)
**Database Integrity (`prophecy_dev.db`):** `ok`

---

## 1. Preserved Model-Readiness Thresholds

Unchanged across all 89 registered cities (`MIN_VERIFIED_UNIT_OBSERVATIONS = 100`, `MIN_CONTINUOUS_VERIFIED_MONTHS = 24`, `MAX_MISSINGNESS_PCT = 15.0%`, `require_verified_provenance = true`, `require_out_of_sample_eval = true`):
- No thresholds were relaxed.
- No synthetic demonstration rows (`is_synthetic=1`, `verification_status='synthetic_baseline'`) were promoted to verified.
- No quarantined records were promoted.

---

## 2. Live Recalculated Mumbai & Thane Readiness (`prophecy_dev.db`)

Recalculated from live `prophecy_dev.db` via `compute_d3_geographic_and_state_coverage(db)` and `compute_d3_readiness_summary(db)`:

| Metric | Mumbai (`city_id = 6`) | Thane (`city_id = 28`) | Threshold / Target |
|---|---|---|---|
| **State / District** | Maharashtra / `Mumbai City / Mumbai Suburban` (`id=7`) | Maharashtra / `Thane` (`id=15`) | Verified geographic mapping |
| **Verified Property Listings (`is_synthetic=0`)** | `0` | `0` | Unit-level stream |
| **Verified Transactions (`is_synthetic=0`)** | `0` | `0` | Registered IGR deeds |
| **Verified Rentals (`is_synthetic=0`)** | `0` | `0` | Registered Leave & License / rentals |
| **Total Verified Unit Observations** | **`0`** | **`0`** | **`>= 100`** (`MIN_VERIFIED_UNIT_OBSERVATIONS`) |
| **Continuous Verified Historical Months** | **`0`** | **`0`** | **`>= 24`** (`MIN_CONTINUOUS_VERIFIED_MONTHS`) |
| **Official City HPI Rows (`rbi_dbie_hpi_18_cities`)** | `95` | `18` | Aggregate macro index (NOT unit-level) |
| **State Economic Indicators (`Maharashtra`)** | `179` | `179` | MoSPI CPI Housing macro series |
| **Verified Infrastructure Corridors** | `1` | `0` | MoHUA metro reference |
| **Synthetic Demo Rows (`market_observations`)** | `32` (`Bandra West`) | `32` (`Thane West`) | Strictly segregated (`synthetic_baseline`) |
| **Coverage Classification** | `synthetic_demo_only` | `synthetic_demo_only` | — |
| **Training Eligibility Status** | **`NOT_READY_SYNTHETIC_DEMO_ONLY`** | **`NOT_READY_SYNTHETIC_DEMO_ONLY`** | — |
| **`real_data_training_ready`** | **`false`** | **`false`** | Requires `100+` verified obs & `24+` months |
| **Primary Blocker** | Commercial listings / IGR transactions unconfigured & unreviewed | Commercial listings / IGR transactions unconfigured & unreviewed | Legal MSA + `.env` creds + admin review |

---

## 3. National Portfolio Readiness Summary (`prophecy_dev.db`)

- **States / UTs:** `36` (`32` with Census 2011; `4` post-2011 formations — Andhra Pradesh, Jammu and Kashmir, Ladakh, Telangana)
- **Districts / Cities / Localities:** `85` districts, `89` cities, `23` localities (`0` orphan districts/cities/localities)
- **Coverage Breakdown (`89` cities):**
  - `verified_market_data`: `0`
  - `licensed_provider_data`: `0`
  - `official_reference_only`: `16`
  - `synthetic_demo_only`: `9`
  - `blocked_by_access`: `20`
  - `geographic_only`: `44`
- **Cities Ready for Real-Data Property Model Training:** **`0 / 89`**

---

## 4. Exact Gap to Unlock Mumbai Model Readiness

To move Mumbai (`city_id = 6`) from **`NOT_READY_SYNTHETIC_DEMO_ONLY`** to **`READY`**:
1. Acquire a legally reviewed licence and credentials (`CRE Matrix / IndexTap` primary or `Square Yards Data Intelligence` alternative) authorizing local storage, ML model training, and `source_reference` retention.
2. Record written licence evidence via `POST /api/v1/system/official-datasets/licensed_residential_listings_and_rentals/review-authorization` (or a new registered dataset key per feed stream).
3. Ingest **`>= 100`** verified Mumbai City / Mumbai Suburban unit-level observations (`Transactions`, `PropertyListings`, and/or `RentalObservations`) spanning **`>= 24` continuous calendar months** with `<= 15.0%` missingness via `/d3/manual-import/preview` -> explicit approval -> `/d3/manual-import/confirm`.
4. Re-run readiness recalculation and execute chronological out-of-sample model validation before enabling real-data Mumbai valuation/forecasting models.
