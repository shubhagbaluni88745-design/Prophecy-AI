# PROPHECY AI — Phase D3.9 Stage 2.1 Ingestion Reliability & Data Integrity Report

**Repository:** `E:\Real Estate AI\Real-Estate-AI`  
**Branch:** `main`  
**Verified `HEAD`:** `9c549a48223044ab60dfd64680252195522f943e`  
**Database Integrity (`prophecy_dev.db`):** `PRAGMA integrity_check` = `ok`  
**Alembic Head:** `e5f6a7b8c9d0`

---

## 1. Transactional Integrity & Concurrency Protections

### 1.1 Preview Savepoint Isolation Fix (`d3_readiness.py`)
- **Defect Found:** `preview_manual_dataset_import` wraps `run_controlled_backfill(..., commit=False)` inside `savepoint = db.begin_nested()`, yet 5 early-exit branches in `run_controlled_backfill` (licence gate block, missing artifact, missing file, zero rows, and schema drift) previously called `db.commit()` unconditionally, prematurely terminating the savepoint and persisting preview-stage `IngestionRun` / `QuarantinedRecord` rows.
- **Fix Applied:** Introduced `_commit_or_flush(db, req.commit)` across all early-exit paths in `_run_controlled_backfill_locked` (`data_engine/pipeline/d3_readiness.py`). Preview calls (`commit=False`) now flush within the nested savepoint and cleanly roll back without mutating permanent tables.

### 1.2 Rollback Safety on Failure (`d3_readiness.py`, `manual_import.py`)
- **Backfill Commit Failure (`d3_readiness.py`):** When `db.commit()` fails inside `_run_controlled_backfill_locked`, `db.rollback()` reverts all staged `PropertyListing`, `Transaction`, `MarketObservation`, `RentalObservation`, `MarketIndex`, `EconomicIndicator`, `QuarantinedRecord`, and `AcquisitionAttempt` writes atomically, then records an explicit `IngestionRun(status="failed_rolled_back")` with sanitized `error_message` (verified by `test_d3_9_backfill_rollback_on_commit_error`).
- **Exception Path Cleanup (`manual_import.py`):** `execute_manual_official_import`'s `except Exception` handler now calls `db.rollback()` prior to logging a `quarantined` `AcquisitionAttempt`, preventing `PendingRollbackError` or orphaned partial flushed objects.

### 1.3 Concurrent Import Serialization & Token Atomicity
- **Per-Dataset Locking (`_get_dataset_lock` in `d3_readiness.py`):** `run_controlled_backfill` acquires a re-entrant-safe per-`dataset_key` `threading.Lock` so simultaneous imports targeting the same dataset serialize cleanly and query committed deduplication state sequentially rather than racing into duplicate rows or integrity errors.
- **Concurrent Single-Use Token Gate:** `_CONSUMED_PREVIEW_LOCK` in `manual_import.py` ensures that concurrent `/confirm` submissions presenting the same `preview_token` result in strictly one permitted execution and immediate replay rejection for subsequent requests.
- **Verification:** `test_stage2_1_concurrent_imports_no_duplicates` ran 3 concurrent worker threads importing `CONC-01` simultaneously and verified `sum(records_accepted) == 1` and `count == 1` in `property_listings`.

---

## 2. Data Integrity, Validation & Quarantine Coverage

All malformed, out-of-range, non-finite, conflicting, and provenance-deficient rows are deterministically routed to `QuarantinedRecord` with explicit check codes and never written into serving tables (`PropertyListing`, `Transaction`, `MarketObservation`, `RentalObservation`, `MarketIndex`, `EconomicIndicator`):

| Condition Tested | Check / Quarantine Behavior | Verified Outcome |
|---|---|---|
| Missing `source_reference` | `validate_provenance_and_licensing` -> `missing_provenance` | Quarantined; 0 accepted |
| Malformed observation date (e.g. `not-a-date`) | `normalize_period_date` -> `None` -> `missing_observation_date` | Quarantined; 0 accepted |
| Future observation date (e.g. `2099-12-31`) / pre-1990 date | `future_observation_date` / `implausible_historical_date` | Quarantined; 0 accepted |
| Negative / zero / non-finite price, area, or rent (`NaN`/`inf`) | `invalid_price`, `invalid_area`, `rent_out_of_bounds`, `extreme_price_outlier` | Quarantined; 0 accepted |
| Unknown locality or cross-city district mismatch | `invalid_geographic_mapping` / `_resolve_property_geography` | Quarantined; 0 accepted |
| Attempted synthetic promotion on non-fixture run (`synthetic`, `simulated`, `unverified`, `is_synthetic=true`) | `synthetic_or_unlicensed_promotion_blocked` | Quarantined; 0 accepted |
| Identical record re-import | `source_record_id` + signature & `record_hash` SHA-256 check | `deduplicated`; 0 duplicates inserted |
| Same `source_record_id` or locality-period key with changed value | `conflicting_observation` | Quarantined; existing verified row preserved untouched |

---

## 3. Verified Database State Post-Hardening

- **`prophecy_dev.db` `PRAGMA integrity_check`:** `ok`
- **`alembic_version`:** `e5f6a7b8c9d0`
- **Post-Test Row Counts (clean teardown confirmed):**
  - `property_listings`: `955` (synthetic baseline)
  - `transactions`: `450` (synthetic baseline)
  - `market_observations`: `3320`
  - `rental_observations`: `0`
  - `official_datasets`: `11` (all temporary Stage 2.1 test datasets & `data/raw/manual_uploads/` test files cleaned up)
