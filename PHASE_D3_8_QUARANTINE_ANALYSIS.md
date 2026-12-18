# PROPHECY AI — Phase D3.8 Quarantine Audit & Root-Cause Analysis

**Audit Date:** 2026-12-18  
**Database:** `prophecy_dev.db` (`quarantined_records` total = `12,634` across all historical D1/D2/D3 runs; `6,407` rows created by D3.8 Runs `#17`, `#18`, `#19`).

---

## 1. Summary of D3.8 Quarantined Records (`6,407` Total)

| Ingestion Run | Source / Dataset | Records Quarantined | `check_name` | Exact Root Cause | Verdict | Safe Reprocessing Policy |
|---|---|---:|---|---|---|---|
| **Run #17** | `rbi_dbie` / `rbi_dbie_hpi_18_cities` | **18** | `invalid_geographic_mapping` | Official workbook header uses `'Gautam Buddha Nagar'` (district, FY `2022-23 = 100`, `Q1.2022-23` through `Q2.2026-27(P)**`), which has no 1:1 city row in `cities` (`Noida` and `Greater Noida` are separate city rows). | **Expected behaviour** (validator guardrail working properly) | **DO NOT auto-split** a district-level HPI series across `Noida` and `Greater Noida`. Retain quarantined unless a district-level HPI entity or RBI city-disaggregation table is explicitly introduced. |
| **Run #17** | `rbi_dbie` / `rbi_dbie_hpi_18_cities` | **4** | `conflicting_observation` | `RBI_HPI_ALL_INDIA_2022_23` quarters `Q2.2025-26` (`2025-09-01`), `Q4.2025-26` (`2026-03-01`), `Q1.2026-27` (`2026-06-01`), and `Q2.2026-27(P)**` (`2026-09-01`) had already been ingested from RBI quarterly press releases (`112.7`, `115.9`, `117.5`, `120.5`), whereas the DBIE workbook contains unrounded floats (`114.166452177185`, `116.195088279988`, `118.306946614741`, `120.496002245653`) differing by `> 1e-4` (including revised `Q2.2025-26` / `Q1.2026-27`). | **Expected behaviour** (non-overwriting conflict protection) | **Keep existing immutable**; review manually if RBI's unrounded DBIE workbook values should formally supersede press-release rounded provisional figures in a controlled revision run. (`All-India` historical DBIE quarters `2010–2025` with no prior entry accepted cleanly: `80` rows.) |
| **Run #18** | `mospi` / `mospi_cpi_housing_urban_combined` | **4,761** | `missing_required_indicator_field` | `index: None` (`"Missing 'value'."`) in raw API records with `sector: "Combined"`, `group: "Housing"`, `subgroup: "Housing-Overall"` for individual States/UTs (e.g., `Andaman & Nicobar Islands`, `Punjab`). | **Expected behaviour** (MoSPI statistical schema) | **Not reprocessable / do not impute.** Under MoSPI CPI (Base `2012=100`), CPI Housing index is officially compiled for **Urban** (and `All India` Combined), whereas State-level `Combined` Housing is intentionally published as `NULL`. |
| **Run #19** | `mospi` / `mospi_cpi_housing_urban_combined` | **1,444** | `missing_required_indicator_field` | Remainder (`10,000 -> 12,970` batch) of the same `sector: "Combined"`, state-level `index: None` MoSPI CPI Housing records (`4,761 + 1,444 = 6,205` total null Combined Housing rows). | **Expected behaviour** | Same as above: structural `NULL` from MoSPI; permanently excluded from numeric CPI table. |
| **Run #19** | `mospi` / `mospi_cpi_housing_urban_combined` | **180** | `conflicting_observation` | Overlapping `Jan–May 2013` observations (`2013-01-01` .. `2013-05-01` across `36` geographies = `5 x 36 = 180` rows): MoSPI `getCPIData?base_year=2012` returns both the spliced `2010` back-series and the `2012` base series with identical keys `(baseyear='2012', year=2013, month_code=1..5, state, sector='Urban')` (e.g., `All India May 2013`: existing `100.5` vs incoming `106.7`). | **Audit Defect #1 detected & resolved** | Initial pre-fix run leaked `185` duplicate `(indicator_code, geography, period_date)` rows because `SessionLocal` uses `autoflush=False`. Fixed in [d3_readiness.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/d3_readiness.py) with intra-batch `seen_cpi_indicator` conflict detection, restored from backup `backups/prophecy_dev_20261218_135848.db`, and re-ran cleanly (`180` quarantined + `5` exact matches deduplicated = `0` duplicate DB keys). |

---

## 2. Detailed Inspection Evidence

### 2.1 Sample Quarantined Payloads (`QuarantinedRecord`)
- **RBI District Mapping (`Run #17`):**  
  - Check: `invalid_geographic_mapping`  
  - Reason: `Invalid geographic mapping for city 'Gautam Buddha Nagar' in rbi_dbie_hpi_18_cities`  
  - Sample payload: `{'quarter': 'Q1.2022-23', 'city': 'Gautam Buddha Nagar', 'index_value': '100.594993269091', 'base_period': 'FY 2022-23 = 100', 'index_series': 'RBI_HPI_GAUTAM_BUDDHA_NAGAR_2022_23'}`
- **RBI Press-Release vs DBIE Conflict (`Run #17`):**  
  - `Q2.2025-26`: existing `112.7` vs incoming `114.166452177185`  
  - `Q4.2025-26`: existing `115.9` vs incoming `116.195088279988`  
  - `Q1.2026-27`: existing `117.5` vs incoming `118.306946614741`  
  - `Q2.2026-27(P)**`: existing `120.5` vs incoming `120.496002245653`
- **MoSPI Structural Null (`Runs #18 & #19`):**  
  - Sample payload: `{'baseyear': '2012', 'year': 2025, 'month_code': 12, 'month': 'December', 'state': 'Andaman & Nicobar Islands', 'sector': 'Combined', 'group': 'Housing', 'subgroup': 'Housing-Overall', 'index': None, 'inflation': None, 'status': 'F'}`
- **MoSPI Intra-Batch Conflict (`Run #19`):**  
  - Sample payload: `{'baseyear': '2012', 'year': 2013, 'month_code': 5, 'month': 'May', 'state': 'All India', 'sector': 'Urban', 'group': 'Housing', 'subgroup': 'Housing-Overall', 'index': '106.7', 'inflation': '7.45', 'status': 'F'}` (against `existing=100.5`).

---

## 3. Conclusion

No parser failure caused unintended data loss in Runs `#17–#19`. After fixing the intra-batch `autoflush=False` oversight in `d3_readiness.py` and re-running from the atomic backup, all `6,407` quarantined records match documented domain, disaggregation, or conflict-prevention invariants, and **`0` duplicate keys** exist in `market_indices` or `economic_indicators`.
