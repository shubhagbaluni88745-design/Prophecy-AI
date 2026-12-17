# PROPHECY AI — Phase D3 Acquisition & Controlled Backfill Report

**Generated:** 2026-12-17  
**Backfill Engine Version:** `parser_version=d3-1.0`, `schema_version=2026.12`

---

## 1. Controlled Backfill Execution Summary on `prophecy_dev.db`

| Run ID | Dataset Key | Geo Scope | Status | Fetched | Accepted | Deduped | Quarantined | Conflicting | SHA-256 Checksum |
|---:|---|---|---|---:|---:|---:|---:|---:|---|
| 8 | `rbi_hpi_all_india_quarterly` | `national` | `completed` | 4 | 0 | 4 | 0 | 0 | `ade4f5980c4c3252...` |
| 9 | `lgd_states_uts_master` | `national` | `completed` | 36 | 0 | 36 | 0 | 0 | `b0f9d9deea5d6a42...` |
| 10 | `census_2011_state_populations` | `national` | `completed` | 32 | 0 | 32 | 0 | 0 | `cd28220f41e7a596...` |
| 11 | `mohua_metro_corridors_ref` | `national` | `completed` | 23 | 0 | 23 | 0 | 0 | `e6ca190685ce0947...` |
| 12 | `nhb_residex_50_cities` | `national` | `licence_review_required` | 0 | 0 | 0 | 0 | 0 | — (Blocked by licence gate) |
| 13 | `data_gov_in_pmay_urban_housing` | `national` | `auth_required` | 0 | 0 | 0 | 0 | 0 | — (`DATA_GOV_IN_API_KEY` missing) |

---

## 2. Genuine Records Acquired vs. Pending Sources

- **Priority 1 Official Approved Datasets:** Validated idempotently with zero duplicate insertions (`4` RBI All-India quarterly index rows `Q2:2025-26`..`Q2:2026-27`, `36` LGD States/UTs, `85` Districts, `32` Census 2011 State population indicators, `17` non-NCR MoHUA metro corridors + `6` NCR curated reference corridors).
- **Priority 2 Official Economic & Housing Indices:** `0` city-level RBI DBIE HPI rows (`access_restricted` / interactive DBIE SPA + HTTP 403), `0` NHB RESIDEX index values (`licence_review_required`), `0` MoSPI CPI Housing rows (`auth_required` / HTTP 403).
- **Priority 3 Live Real-Estate Market Feeds:** `0` verified asking listings, `0` registered deed transactions, `0` verified rental leases, and `0` State RERA project extracts (`auth_required` / `access_restricted`).

## 3. Backfill Engine Controls Implemented & Tested

- Explicit dataset selection, geographic scope filtering (`national` / `state` / `city`), date window filtering (`start_date`, `end_date`), bounded `batch_size` (`1..500`), bounded `max_batches` (`1..20`), HTTP 429 `Retry-After` backoff (`base.py`), resumable `cursor_offset` across interrupted runs (`interrupted_resumable`), schema-drift detection, and `conflicting_observation` quarantine without overwriting historical verified records.
