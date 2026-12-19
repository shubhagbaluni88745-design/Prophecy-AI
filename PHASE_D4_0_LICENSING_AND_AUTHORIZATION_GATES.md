# PROPHECY AI — Phase D4.0 Licensing & Human Authorization Gates

**Repository:** `E:\Real Estate AI\Real-Estate-AI`  
**Governance Architecture:** Enforced by [official_registry.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/official_registry.py), [manual_import.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/manual_import.py), [system.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/backend/app/api/v1/routes/system.py), and Alembic migration `f0a1b2c3d4e5`.

---

## 1. Mandatory Pre-Ingestion Legal & Human Gates (No Exceptions)

No real Mumbai property-level dataset (`PropertyListing`, `Transaction`, `MarketObservation`, `RentalObservation`) may be imported until ALL six gates below are satisfied:

1. **Lawful Source Execution Gate (Human/Legal):**
   - Formal B2B commercial contract (CRE Matrix / Square Yards ULI / PropEquity / Housing.com / Magicbricks) **OR** signed institutional/holder authorization agreement with verified ownership/redistribution rights.
   - Automated scraping of IGR Maharashtra, MahaRERA, or consumer classifieds portals, CAPTCHA solving, OTP bypassing, or Terms-of-Use circumvention is permanently prohibited.
2. **Operator Metadata Registration (`POST /api/v1/system/official-datasets/register-authorized`, Admin):**
   - Registers `source_slug`, `dataset_key`, `data_category` (`asking_listings`, `registered_transactions`, `market_observations`, or `rental_observations`), `license_name`, `permitted_use`, `attribution_text`, and `dataset_url`.
   - Submission **strictly defaults** to `authorization_review_status="pending_review"`, `approved_for_ingestion=False`, `allow_storage=False`, `allow_commercial_use=False`.
   - Raw URLs or operator text in `licensing_evidence` are never accepted as proof of authorization.
3. **Independent Admin Review Sign-Off (`POST /api/v1/system/official-datasets/{dataset_key}/review-authorization`, Admin):**
   - Requires explicit `decision="approve"`, documented contract/gazette `evidence_reference` (`>=8` chars; bare URLs rejected with HTTP `400`), substantive `review_notes` (`>=10` chars), explicit separate `allow_storage` and `allow_commercial_use` flags, and optional `license_expires_at`.
   - Persists an immutable audit trail row in `dataset_authorization_reviews` (`reviewer_user_id`, `reviewer_email`, `reviewed_at`, granted permissions).
4. **Deployment Signing-Secret Gate (`_resolve_preview_signing_key()`):**
   - Production/staging or live local `.env` confirmations fail closed (HTTP `503` / `PreviewSigningConfigurationError`) if `SECRET_KEY` (or `PREVIEW_TOKEN_SIGNING_KEY`) is missing, `< 32` characters, contains placeholder markers (`CHANGE_ME`, `placeholder`), or uses the dev default outside `development`/`test`.
   - Local `.env` must have a generated cryptographic 64-char hex key prior to running live preview/confirm imports outside pytest.
5. **Category & Provenance Anti-Spoofing Gate (`d3_readiness.py`):**
   - `dataset_type` must match the registered `OfficialDataset.data_category` (`registered_transactions` cannot receive `property_listing`, `asking_listings` cannot receive `transaction`, and `official_price_index` / `cpi_housing_macro` cannot accept unit rows).
   - `verification_status` and `license_classification` are derived strictly from `OfficialDataset` / `DataSource` metadata, ignoring any user-supplied CSV column attempting to set `verified_official` on a third-party dataset.
6. **Two-Phase Preview & Single-Use Durable Confirmation (`preview_confirmation_tokens`):**
   - `POST /api/v1/system/d3/manual-import/preview` validates file magic bytes (`PK\x03\x04`/UTF-8), extension/MIME, size (`<= 10 MB`), row limit (`<= 25,000`), XLSX macro/formula/XXE/ZIP-bomb safety, CSV formula/DDE blocks, schema, geo, and quarantine preview inside a rolled-back DB savepoint before issuing a time-limited, user-bound, single-use DB `jti` token.
   - `POST /api/v1/system/d3/manual-import/confirm` atomically claims the `jti` via conditional SQL `UPDATE` (`status='issued' -> 'consumed'`) so replays, cross-user attempts, expired tokens, and multi-worker races fail closed (`400`).

---

## 2. Permission Matrix by Data Route

| Route | Default `allow_storage` | Default `allow_commercial_use` | Auth Gate Required Before Import |
|---|---|---|---|
| **Commercial B2B Licensed Feed (CRE Matrix / Square Yards / PropEquity)** | `False` until contract + admin review (`True` post-approval) | `False` unless enterprise syndication addendum explicitly reviewed | Executed contract + Admin `/review-authorization` + API key/SFTP file |
| **User / Institutional Partner Extract (`user_supplied_authorized_file`)** | `False` until written release + admin review | `False` unless commercial resale explicitly granted | Written holder release + PII redaction check + Admin `/review-authorization` |
| **Maharashtra ASR Ready Reckoner Circulars** | `False` (benchmark reference only) | Read-only statutory reference only | Gazette citation review; never stored in `Transaction` |
| **State IGR / MahaRERA Scraping** | **PROHIBITED** (`False`) | **PROHIBITED** (`False`) | Permanently blocked unless formal MoU or official open bulk release is published |
| **data.gov.in OGD API (`DATA_GOV_IN_API_KEY`)** | GODL-India attribution required | GODL-India terms | Human JanParichay/MeriPehchaan OTP + CAPTCHA login + Admin review (macro only) |
