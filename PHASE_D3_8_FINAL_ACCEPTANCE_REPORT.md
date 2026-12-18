# PROPHECY AI — Phase D3.8 Final Read-Only Acceptance Audit Report

**Audit Date:** 2026-12-18 (UTC `2026-12-18T08:42–08:52Z`)  
**Repository:** `E:\Real Estate AI\Real-Estate-AI`  
**Audit Scope:** Database verification, quarantine analysis, 89-city geographic coverage audit, model training readiness check, live application/API integration inspection (with narrowly scoped defect fixes), full backend/frontend regression suite, and Git/security hygiene check.  
**Model Training Policy:** Strictly **NO models trained** during D3.8 (`cities_ready_for_real_data_training = 0`).

---

## 1. Executive Acceptance Verdict

| Audit Dimension | Outcome | Summary Evidence |
|---|---|---|
| **SQLite Database Integrity** | **PASS** | `PRAGMA integrity_check` returned `ok` after re-ingestion and after full regression test execution. |
| **RBI DBIE City HPI Ingestion** | **PASS** | `IngestionRun #17`: `1,139` accepted (`1,059` across 17 cities + `80` All-India DBIE rows), `22` quarantined, `0` duplicate keys, `0` missing `source_reference`. |
| **MoSPI CPI Housing Ingestion** | **PASS (after defect fix #1)** | Initial pre-fix run allowed `185` intra-batch `Jan–May 2013` duplicate keys due to `autoflush=False`; fixed in `data_engine/pipeline/d3_readiness.py` and re-ingested cleanly from atomic backup `backups/prophecy_dev_20261218_135848.db`. Combined Runs `#18 + #19`: `12,970` fetched, `6,580` accepted across 36 geographies, `5` deduplicated, `6,385` quarantined (`0` duplicate keys). |
| **Quarantine Integrity** | **PASS** | All `22` RBI and `6,385` MoSPI quarantined rows reflect legitimate domain/mapping boundaries (`18` Gautam Buddha Nagar district rows kept unsplit; `4` conflicting RBI All-India 2022-23 series values vs press release; `6,205` null state-level `Combined` MoSPI rows; `180` MoSPI `Jan–May 2013` overlapping back-series revisions). |
| **89-City Coverage Matrix** | **PASS** | Generated [PHASE_D3_8_CITY_COVERAGE_MATRIX.csv](file:///e:/Real%20Estate%20AI/Real-Estate-AI/PHASE_D3_8_CITY_COVERAGE_MATRIX.csv) (`89` cities): `0` verified market transaction cities, `17` `official_reference_only`, `8` `synthetic_demo_only`, `20` `blocked_by_access`, `44` `geographic_only`. |
| **Model Readiness Gate** | **PASS** | `0 / 89` cities satisfy real-data training thresholds (`min_verified_unit_observations=100`, `min_continuous_verified_months=24`). |
| **Application & UI Integration** | **PASS (after defect fixes #2–5)** | Fixed stale `OfficialDataset` temporal/limitations metadata, `DataSource` verification/freshness sync for live RBI & MoSPI sources (`2 / 8` verified), D3 blocker text distinguishing ingested RBI HPI from HTTP 403/missing HPI, `/market/overview` indicator/index ordering, and RBI HPI rendering in Market Intelligence. |
| **Regression Suite & Build** | **PASS** | Backend: `110 passed, 4 skipped` (`test_postgres_postgis_h1.py` skipped because `TEST_POSTGRES_URL` is unset), `compileall` exit `0`. Frontend: `tsc --noEmit` exit `0`, Vitest `22 files / 44 tests passed`, `vite build` exit `0`. |
| **Git & Security Posture** | **PASS** | `.env`, `data/raw/`, `backups/`, and `prophecy_dev.db` confirmed ignored via `git check-ignore`; `DATA_GOV_IN_API_KEY` remains unset (pause at `data.gov.in` CAPTCHA); no credentials in `git diff`; no commits/pushes made. |

---

## 2. Database & Provenance Verification (`prophecy_dev.db`)

### 2.1 Ingestion Run Ledger (`IngestionRun` IDs `17`, `18`, `19`)

| Run ID | Source | Dataset Key | Status | Timestamp (`started_at` -> `completed_at` UTC) | Fetched | Accepted | Dedup | Quarantined | Final Cursor | File SHA-256 |
|---|---|---|---|---|---:|---:|---:|---:|---:|---|
| **17** | `rbi_dbie` | `rbi_dbie_hpi_18_cities` | `completed_with_quarantine` | `2026-12-18T08:42:02.76` -> `08:42:03.05` | 1,161 | 1,139 | 0 | 22 | 1,161 | `090587796a5a81c879d250d0406a3b8377b5d1dff33342f264efa2b5430ebeca` |
| **18** | `mospi` | `mospi_cpi_housing_urban_combined` | `completed_with_quarantine` | `2026-12-18T08:42:04.31` -> `08:42:06.68` | 10,000 | 5,239 | 0 | 4,761 | 10,000 | `8d3950e8d68edcbbc4f8eb974c0c2f9355778faad7b455cd5f544c5cf3479cb6` |
| **19** | `mospi` | `mospi_cpi_housing_urban_combined` (resumed from #18) | `completed_with_quarantine` | `2026-12-18T08:42:07.47` -> `08:42:08.84` | 2,970 | 1,341 | 5 | 1,624 | 12,970 | `8d3950e8d68edcbbc4f8eb974c0c2f9355778faad7b455cd5f544c5cf3479cb6` |

### 2.2 Table-Level Verification (`MarketIndex` & `EconomicIndicator`)

- **`MarketIndex` breakdown by `data_origin`:**
  - `official_rbi_dbie` (`is_synthetic=False`): **`1,139`** rows (`2009-03-01` to `2026-09-01`), consisting of **`1,059`** city-mapped rows across **`17` cities** + **`80`** All-India (`city_id IS NULL`) historical rows across 3 official RBI base series:
    - `FY 2008-09 = 100`: `159` rows (`2009-03-01` to `2013-03-01`)
    - `FY 2010-11 = 100`: `660` rows (`2010-06-01` to `2025-03-01`)
    - `FY 2022-23 = 100`: `320` rows (`2022-06-01` to `2026-09-01`)
  - `official_rbi_press_release` (`is_synthetic=False`): **`4`** All-India rows (`2025-09-01` to `2026-09-01`). Total `verified_official_indices = 1,143`.
  - `synthetic_demo` (`is_synthetic=True`): **`70`** NCR/demo rows (`2023-09-01` to `2026-12-01`, 5 cities).
- **`EconomicIndicator` breakdown by `data_origin`:**
  - `mospi_cpi_housing` (`is_synthetic=False`, `verification_status='verified_official'`): **`6,580`** rows (`2011-01-01` to `2025-12-01`, Base `2012 = 100`), spanning **`36`** geographies (`All India` + `35` pre-/current State/UT names; Urban `Group=Housing`, plus All-India `Combined` where non-null).
  - `census_of_india_2011` (`is_synthetic=False`): **`32`** state population rows (`2011-03-01`).
  - `synthetic_demo` (`is_synthetic=True`): **`26`** macro demo rows (`2025-12-01` to `2026-12-01`).
- **Key Uniqueness & Provenance Completeness:**
  - Duplicate `(index_series, period_date)` keys in `market_indices`: **`0`**.
  - Duplicate `(indicator_code, geography, period_date)` keys in `economic_indicators`: **`0`**.
  - Rows missing `source_reference`: **`0`** (`official_rbi_dbie`) and **`0`** (`mospi_cpi_housing`).

---

## 3. Defects Found & Narrowly Scoped Fixes Applied

During audit verification, five concrete defects were identified and fixed cleanly without changing model thresholds or retraining models:

1. **Intra-Batch Duplicate Bypass in Backfill (`data_engine/pipeline/d3_readiness.py`):** Because `SessionLocal` sets `autoflush=False`, uncommitted intra-batch duplicate keys (`Jan–May 2013` MoSPI back-series vs 2012-series overlaps) bypassed `db.query(...)` deduplication. Added in-memory `seen_market_index` and `seen_cpi_indicator` maps in `run_controlled_backfill`, restored `prophecy_dev.db` from `backups/prophecy_dev_20261218_135848.db`, re-ran Runs `#17–#19` (`0` duplicate keys), and added an intra-batch conflict regression test in [test_phase_d3_7_activation_and_manual_import.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/tests/integration/test_phase_d3_7_activation_and_manual_import.py).
2. **Stale `OfficialDataset` & `DataSource` Status After Ingestion ([official_registry.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/official_registry.py), [d3_readiness.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/d3_readiness.py)):** `rbi_dbie` and `mospi` still showed `adapter_only` / `adapter_pending` / `never_ingested` (`verified_official_sources = 0`) and `rbi_dbie_hpi_18_cities` still reported `temporal_coverage = "Pending DBIE export download"` even with `1,059` city HPI rows and `6,580` MoSPI CPI rows ingested. Synced `DataSource` verification/connection/freshness only when non-fixture `official_rbi_dbie` (`city_rbi_cnt > 0`) or `mospi_cpi_housing` (`cpi_cnt > 0`) records exist (preserving Phase 1 & Phase 2 fixture test expectations where `verified_official_sources == 0`), and computed dynamic temporal ranges and limitations. Live `GET /api/v1/system/data-health` now accurately reports `verified_official_sources: 2 / 8` and `overall_data_trust_score: 36.0` (`pipeline_hygiene_score: 63.1`, `demonstration_and_partial`).
3. **Misleading D3 City Blocker Text (`data_engine/pipeline/d3_readiness.py`):** All 17 `official_reference_only` cities (including 12 cities with ingested RBI HPI such as Ahmedabad, Chandigarh, Chennai, Hyderabad, Jaipur, Kolkata, Kochi, Lucknow) reported `"RBI DBIE city HPI HTTP 403 / NHB licence restricted"` and non-NCR synthetic cities (Mumbai, Bengaluru, Pune) reported `"Synthetic NCR baseline only"`. Split blocker wording truthfully so cities with ingested HPI state `"Official city HPI ingested (aggregate index only); NHB licence restricted; no verified unit listings"` and non-NCR cities state `"Synthetic demo baseline only; ..."`. *(Fixed transient `KeyError: 'is_pilot_ncr'` using `c_obj and c_obj.is_pilot`.)*
4. **Overview API Hiding Official Indicators Behind Synthetic Rows ([market.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/backend/app/api/v1/routes/market.py), [OverviewModule.tsx](file:///e:/Real%20Estate%20AI/Real-Estate-AI/frontend/src/modules/OverviewModule.tsx)):** `/api/v1/market/overview` ordered strictly by `desc(period_date)` (`limit=6` / `20`), so `2026-12-01` synthetic demo records hid all `2025-12-01` MoSPI CPI Housing and `2026-09-01` RBI HPI series. Ordered official non-synthetic rows first (`is_synthetic.asc(), desc(period_date)`) and added per-row `OriginBadge` rendering in `OverviewModule.tsx`.
5. **Market Intelligence Module Ignoring `market_indices` ([MarketIntelligenceModule.tsx](file:///e:/Real%20Estate%20AI/Real-Estate-AI/frontend/src/modules/MarketIntelligenceModule.tsx)):** `/api/v1/market/trends` returned `market_indices` scoped to the selected city/state, but the UI discarded it. Added a dedicated aggregate **City Reference Market Indices** table cleanly separated from unit ₹/sqft asking/registered series.

---

## 4. Notable Non-Blocking Observations

- **MoSPI UT/State Naming Mismatch (`&` vs `and`, `(NCT)`, and Ladakh Split):** MoSPI CPI Housing records store `'Andaman & Nicobar Islands'`, `'Dadra & Nagar Haveli'`, `'Daman & Diu'`, `'Jammu & Kashmir'`, and `'Delhi'`, whereas the `states` table uses `'and'` (`'Dadra and Nagar Haveli and Daman and Diu'`, `'Delhi (NCT)'`), plus `'Ladakh'` (created post-2019). Consequently, direct `row['state_name']` exact-string lookup in `compute_d3_geographic_and_state_coverage` reports only `Census 2011` (`1` row) or `0` rows (`Jammu`, `Srinagar`, `Leh`) for those states/UTs even though MoSPI CPI Housing records exist for all `35` pre-reorganization States/UTs plus `'All India'`. Normalizing those state aliases in a future state-mapping refinement is safe and reversible.
- **RBI Provisional Labels (`(P)**`):** In `House Price Index Publication.xlsx`, `Q2.2026-27(P)**` (`2026-09-01`) carries provisional notation on the quarter label (`Q2.2026-27(P)**`), which normalizes cleanly to `period_date = 2026-09-01`; the quarterly quarter string itself is preserved on `QuarantinedRecord.raw_payload_json` where applicable, while accepted `MarketIndex` rows follow the existing table schema (no provisional boolean column on `market_indices`).

---

## 5. Linked Audit Deliverables

- [PHASE_D3_8_CITY_COVERAGE_MATRIX.csv](file:///e:/Real%20Estate%20AI/Real-Estate-AI/PHASE_D3_8_CITY_COVERAGE_MATRIX.csv) — Updated 89-city geospatial, index, CPI, infrastructure, synthetic, and training readiness matrix.
- [PHASE_D3_8_QUARANTINE_ANALYSIS.md](file:///e:/Real%20Estate%20AI/Real-Estate-AI/PHASE_D3_8_QUARANTINE_ANALYSIS.md) — Detailed audit of all `22` RBI and `6,385` MoSPI quarantined records.
- [PHASE_D3_8_MODEL_READINESS_REPORT.md](file:///e:/Real%20Estate%20AI/Real-Estate-AI/PHASE_D3_8_MODEL_READINESS_REPORT.md) — 89-city ML training gate and Model Scorecard verification (`0` cities eligible).
- [PHASE_D3_8_REGRESSION_TEST_REPORT.md](file:///e:/Real%20Estate%20AI/Real-Estate-AI/PHASE_D3_8_REGRESSION_TEST_REPORT.md) — Exact post-edit test, build, DB integrity, and Git/security verification outputs.
