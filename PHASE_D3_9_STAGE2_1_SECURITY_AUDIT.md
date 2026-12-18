# PROPHECY AI — Phase D3.9 Stage 2.1 Security Hardening Audit Report

**Repository:** `E:\Real Estate AI\Real-Estate-AI`  
**Branch:** `main`  
**Current Verified `HEAD`:** `9c549a48223044ab60dfd64680252195522f943e` (previous D3.9 Stage 2 baseline commit: `4ca3132`)  
**Alembic Revision:** `e5f6a7b8c9d0`  
**Audit Scope:** Focused Stage 2.1 security & provenance hardening without architectural redesign (manual import security, preview tokens, file/MIME/content safety, source authorization, UI security, secret redaction).

---

## 1. Executive Audit Summary

All 5 Stage 2.1 hardening domains were inspected line-by-line against the actual codebase (`manual_import.py`, `system.py`, `bulk_parsers.py`, `official_registry.py`, `d3_readiness.py`, `validator.py`, `logging.py`, and `DataReliabilityModule.tsx`). All Critical/High-severity findings discovered during the audit were remediated in place and independently verified via `tests/integration/test_phase_d3_9_stage2_1_hardening.py`, `tests/integration/test_phase_d3_9_property_ingestion.py`, `tests/integration/test_phase_d3_7_activation_and_manual_import.py`, and `frontend/src/modules/DataReliabilityModule.test.tsx`.

| Severity | Finding | Status | Files Modified |
|---|---|---|---|
| **HIGH** | Preview confirmation tokens lacked expiration (`exp`), user/session binding (`uid`), and single-use replay prevention (`jti`), plus used a static fallback string when `SECRET_KEY` was unset. | **FIXED & VERIFIED** | `data_engine/pipeline/manual_import.py`, `backend/app/api/v1/routes/system.py` |
| **HIGH** | `POST /api/v1/system/d3/manual-import` could accept `dry_run=false` imports on existing files without preview-token confirmation. | **FIXED & VERIFIED** | `backend/app/api/v1/routes/system.py` |
| **HIGH** | Uploaded CSV/XLSX/XML payloads lacked spreadsheet formula/DDE injection blocking, XLSX macro (`vbaProject.bin` / `activeX`) blocking, worksheet `<f>` formula rejection, XML `<!DOCTYPE`/`<!ENTITY` XXE defense, ZIP-bomb entry/ratio limits, magic-byte/MIME validation, and row-count limits (`MAX_IMPORT_ROWS = 25,000`). | **FIXED & VERIFIED** | `data_engine/connectors/bulk_parsers.py`, `data_engine/pipeline/manual_import.py`, `backend/app/api/v1/routes/system.py` |
| **HIGH** | Category/type spoofing (`dataset_type` overriding aggregate `official_price_index` / `cpi_housing_macro` datasets) and CSV-level `verification_status="verified_official"` spoofing on commercial datasets. | **FIXED & VERIFIED** | `data_engine/pipeline/d3_readiness.py` |
| **HIGH** | Source authorization did not enforce `license_expires_at` expiration or track explicit `revoked_at` / `allow_storage` vs `allow_commercial_use` distinction + `http`/`https` `dataset_url` validation. | **FIXED & VERIFIED** | `data_engine/pipeline/official_registry.py`, `backend/app/api/v1/routes/system.py` |
| **MEDIUM** | Early exit paths in `run_controlled_backfill` called `db.commit()` even when `req.commit=False` (breaking `/preview` savepoint isolation), and `execute_manual_official_import` exception handler omitted `db.rollback()`. | **FIXED & VERIFIED** | `data_engine/pipeline/d3_readiness.py`, `data_engine/pipeline/manual_import.py` |
| **MEDIUM** | `DataReliabilityModule.tsx` did not validate extensions/MIME/size/JSON syntax client-side, did not accept `.xlsx`, kept stale preview tokens when source/dataset/type or user changed, and lacked storage vs commercial authorization flags. | **FIXED & VERIFIED** | `frontend/src/modules/DataReliabilityModule.tsx` |
| **LOW/DEFENSE** | `redact_secrets()` in `backend/app/core/logging.py` expanded to mask `preview_token=` and URL query API/token params (`?api_key=`, `&token=`). | **FIXED & VERIFIED** | `backend/app/core/logging.py` |

---

## 2. Detailed Control Verification Matrix

### 2.1 Manual Import & Preview Token Security
- **Signed Structured Preview Tokens (`_compute_preview_token` & `verify_and_consume_preview_token` in `data_engine/pipeline/manual_import.py`):**
  - Token format `<base64url(payload)>.<hmac_sha256_hex>` signed using `get_settings().SECRET_KEY` (or per-process CSPRNG `_EPHEMERAL_PREVIEW_SECRET` if unset — zero static fallback secret).
  - Binds: `src` (`source_slug`), `ds` (`dataset_key`), `dtype` (`dataset_type`), `sha` (`sha256_checksum`), `uid` (`current_user.id`), `iat`, `exp` (`DEFAULT_PREVIEW_TTL_SECONDS = 1800`s), and `jti` (`secrets.token_hex(12)`).
  - **Replay Prevention:** Consumed `jti` values are atomically recorded under `_CONSUMED_PREVIEW_LOCK` in `_CONSUMED_PREVIEW_JTIS` inside `verify_and_consume_preview_token(..., consume=True)` before execution. Replaying an already-consumed token returns HTTP `400` (`confirmation_required`).
  - **Cross-User Isolation:** An admin cannot confirm a preview token issued to an analyst (`"Preview confirmation token is bound to a different user session."`).
  - **HTTP Confirmation Enforcement:** Both `/api/v1/system/d3/manual-import/confirm` and non-dry-run `/api/v1/system/d3/manual-import` require valid `confirmed=true`, bound `preview_token`, and matching `current_user.id` (`require_roles("analyst", "admin")`).

### 2.2 File, MIME, Path Traversal & Malicious Content Controls
- **Path Traversal Guard (`_resolve_safe_manual_path` & `save_uploaded_manual_file`):** Resolves canonical filesystem path via `.resolve()` (neutralizing `..` and symlink escapes) and requires `raw_root in resolved.parents` (`data/raw/`) unless internal fixture/local test flag is passed programmatically. Rejects null bytes (`\x00`) and invalid stems.
- **Extension, Size & Magic-Byte/MIME Validation (`validate_safe_tabular_bytes` in `data_engine/connectors/bulk_parsers.py`):**
  - Strict extension allowlist: `.csv`, `.json`, `.xlsx`.
  - Byte limit: `MAX_IMPORT_FILE_BYTES = 10 * 1024 * 1024` (10 MB).
  - MIME allowlist checks against `ALLOWED_UPLOAD_MIMES` and blocks cross-format mismatches (e.g. `text/html` or `application/x-msdownload` rejected).
  - Magic-byte checks: `.xlsx` must begin with OOXML ZIP signature (`PK\x03\x04` / `PK\x05\x06`); `.csv`/`.json` reject `NUL` bytes and binary headers (`PK\x03\x04`, `MZ`, `\x7fELF`, `%PDF-`) and require valid UTF-8 (`.json` also validates JSON dict/list syntax before staging). Supports base64 `.xlsx` upload via `is_base64=True`.
- **XLSX Macro, Formula, ZIP-Bomb & XXE Protections (`read_xlsx_rows`, `read_xml_rows`, `read_tabular_file`):**
  - `MAX_XLSX_ZIP_ENTRIES = 256`, `MAX_XLSX_UNCOMPRESSED_BYTES = 25 MB`, `MAX_XLSX_ZIP_RATIO = 50.0`.
  - `_MACRO_PART_RE` rejects `vbaProject.bin`, `vbaData.xml`, `activeX`, and `xl/embeddings/`.
  - Worksheet `<c>` elements containing `<f>` formula nodes are rejected (`"XLSX formula cells (<f>) are blocked; export static values only."`).
  - `_safe_xml_frombytes` rejects `<!DOCTYPE` and `<!ENTITY` declarations (XXE prevention).
  - `_FORMULA_PREFIX_RE` / `_FORMULA_EXEC_RE` block CSV/JSON/XLSX DDE/formula injection (`=`, `@`, `\t`, `\r`, `+cmd`, `-cmd`, `=HYPERLINK(...)`, etc.) while safely preserving standalone missing-data markers (`-`) and signed numeric percentages (`+12.5%`, `-3.4`).
  - `MAX_IMPORT_ROWS = 25,000` enforced across CSV, JSON, XML, and XLSX (`House Price Index Publication.xlsx` and `mospi_cpi_housing_2012_urban_combined.json` at `12,970` records remain well within bounds).

### 2.3 Source Authorization, Expiry/Revocation & Provenance Anti-Spoofing
- **Authorization State (`get_dataset_authorization_state` & `is_ingestion_permitted` in `data_engine/pipeline/official_registry.py`):**
  - Explicitly validates `license_status == "verified"`, `approved_for_ingestion == True`, absence of `revoked_at`, and non-expired `license_expires_at` (`> utcnow()`).
  - `register_authorized_dataset` enforces valid `license_status` (`verified`, `restricted`, `unverified`, `expired`, `revoked`), valid `http`/`https` `dataset_url`, non-empty licensing/attribution fields, and explicitly records `licensing_evidence`, `allow_storage`, `allow_commercial_use`, `license_expires_at`, and `revoked_at` / `revocation_reason` in `OfficialDataset.metadata_json` (surfaced in `/api/v1/system/official-datasets` and `register-authorized`).
- **Category Spoofing & Authoritative Origin Protection (`d3_readiness.py`):**
  - `_NON_UNIT_DATA_CATEGORIES` (`official_price_index`, `cpi_housing_macro`, `reference_inventory`, `official_transactions_aggregate`) strictly cannot accept `property_listing`, `transaction`, `market_observation`, or `rental_observation` imports on non-fixture runs.
  - Within property-level datasets, `_CATEGORY_TO_ALLOWED_UNIT_TYPES` prevents uploading registered sale deeds into an `asking_listings` dataset on non-fixture runs.
  - `_authoritative_ver_and_license` derives `verification_status` (`verified_official` vs `verified_licensed`) and `license_classification` (`public_authority_attribution`, `commercial_licensed`, `storage_licensed_only`, `authorized_import`) strictly from the registered `OfficialDataset` and `DataSource` metadata rather than allowing user CSV values (such as a CSV column `verification_status=verified_official`) to spoof authoritative provenance.

### 2.4 UI & Logging Hygiene
- **`frontend/src/modules/DataReliabilityModule.tsx`:** Validates file extension (`.csv`, `.json`, `.xlsx`), non-empty file, `<= 10 MB` size, and JSON parseability before sending `/preview`; resets `impPreview`/`impResult` automatically whenever source, dataset, dataset type, or authenticated user changes; clears `impFileContent` after confirm; displays live dataset authorization (`AUTH READY` vs `AUTH BLOCKED`), `Storage` vs `Commercial` permissions, and explicit `A–G` data-category guidance.
- **`backend/app/core/logging.py`:** `redact_secrets` masks `Bearer` tokens, JWTs, `api_key`, `password`, `preview_token=`, and query-string `?api_key=`/`&token=` values; manual import error summaries pass through `redact_secrets`.
