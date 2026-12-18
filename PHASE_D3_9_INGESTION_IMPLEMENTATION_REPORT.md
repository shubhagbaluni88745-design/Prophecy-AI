# PROPHECY AI — Phase D3.9 Property-Level Ingestion Implementation Report

**Date:** 2026-12-18  
**Architecture Policy:** Zero duplicate frameworks; reuses existing D1–D3 ORM tables, `normalizer.py`, `validator.py`, `deduplicator.py`, `bulk_parsers.py`, `manual_import.py`, `official_registry.py`, and `d3_readiness.py`.

---

## 1. Parsers & Normalizers ([bulk_parsers.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/connectors/bulk_parsers.py))

Reused `read_tabular_file` (supporting `.csv`, `.json`, stdlib `.xlsx` via `zipfile`/`xml`, and `.xml`) plus Indian unit/currency helpers in [normalizer.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/normalizer.py) (`convert_area_to_sqft`, `normalize_indian_currency_to_inr`, `normalize_period_date`, `normalize_property_type`):
- `parse_property_listing_rows` -> `PropertyListing` candidate records + SHA-256 `record_hash`.
- `parse_transaction_rows` -> `Transaction` candidate records (`registered_price_inr`, `registration_date`, SHA-256 `record_hash`).
- `parse_market_observation_rows` -> `MarketObservation` locality-period (`asking_price` / `registered_transaction`) candidates.
- `parse_rental_observation_rows` -> `RentalObservation` (`rental_asking` / `rental_registered`) candidates.
- Fixed `_row_provenance_fields` so when a `source_reference` column is present in an input file, blank/empty cells remain `""` rather than falling back to the filename (catching missing per-row provenance cleanly).

---

## 2. Controlled Backfill & Transactional Safety ([d3_readiness.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/d3_readiness.py))

- Extended `BackfillRequest` with `dataset_type: Optional[str] = None` and `commit: bool = True`.
- Added schema drift requirements (`PROPERTY_SCHEMA_REQUIREMENTS`) for all four property-level entities.
- Extracted single-purpose helpers `_resolve_property_geography`, `_near_dup_match_in_db`, and `_process_property_level_row` to route validated rows cleanly into `PropertyListing`, `Transaction`, `MarketObservation`, or `RentalObservation` while enforcing:
  - Licence verification gate (`is_ingestion_permitted(ds_row)` on all non-fixture runs).
  - Intra-batch and cross-batch duplicate detection & `conflicting_observation` quarantine.
  - Rollback guard around batch commit (`db.rollback()` + `failed_rolled_back` `IngestionRun` status if a DB error occurs mid-batch).
- Fixed cross-batch timezone bug in [deduplicator.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/deduplicator.py) (`e_ts.date() - r_ts.date()`) because SQLite returns naive `datetime` objects whereas parsed CSV/JSON timestamps are UTC-aware.

---

## 3. Controlled Manual Import Workflow & APIs ([manual_import.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/manual_import.py), [system.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/backend/app/api/v1/routes/system.py), [official_registry.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/official_registry.py))

1. **`POST /api/v1/system/official-datasets/register-authorized` (Admin RBAC):** Registers or authorizes partner/official property-level datasets with mandatory `license_name`, `permitted_use`, and `attribution_text` (refuses `restricted` or `unverified` auto-approval).
2. **`POST /api/v1/system/d3/manual-import/preview` (Analyst/Admin RBAC):**
   - Safely saves uploaded `.csv`/`.json`/`.xlsx` content under `data/raw/manual_uploads/<source_slug>/` (`save_uploaded_manual_file`, 10 MB cap, path-traversal protected).
   - Runs `preview_manual_dataset_import` inside an isolated SQLAlchemy nested transaction (`commit=False` + `savepoint.rollback()`), leaving **zero permanent DB rows** during preview.
   - Returns headers, preview rows, estimated accepted/deduplicated/quarantined/conflicting counts, sample quarantine reasons, and an HMAC-SHA256 `preview_token`.
3. **`POST /api/v1/system/d3/manual-import/confirm` (Analyst/Admin RBAC):**
   - Requires `confirmed=true` and verifies the exact `preview_token` (`hmac.compare_digest`) over `(source_slug, dataset_key, dataset_type, sha256_checksum)` before writing records, logging an `AuditLog` entry.
