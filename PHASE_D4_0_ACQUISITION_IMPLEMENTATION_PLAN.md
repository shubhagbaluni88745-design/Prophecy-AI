# PROPHECY AI — Phase D4.0 Acquisition & Quality Controls Implementation Plan

**Pilot City:** Mumbai (`city_id=6`, Maharashtra)  
**Architectural Principle:** Reuse 100% of existing D3.9 + Stage 2.1.1 pipelines (`bulk_parsers.py`, `normalizer.py`, `validator.py`, `d3_readiness.py`, `manual_import.py`, `official_registry.py`, `system.py`) with **zero duplicate ingestion frameworks** and **zero synthetic-as-verified promotion**.

---

## Phase Step Sequence (Controlled Execution Roadmap)

### Step A — Pre-Acquisition Geo & Secret Readiness (Before Any File Import)
1. **Replace Local `.env` Placeholder Secret:** Populate a 64-char hex cryptographic key in `.env` (`SECRET_KEY` and optionally `PREVIEW_TOKEN_SIGNING_KEY`) so manual import confirmation exits Stage 2.1.1's intentional placeholder `503` guard cleanly.
2. **Audit Mumbai `localities` Mapping (Non-Destructive Geo Expansion):**
   - Currently `Mumbai (city_id=6)` has `Bandra West` (`400050`) and `Thane West` (`400601`).
   - Prior to ingesting Mumbai ward data, curate canonical Greater Mumbai localities (`Mumbai City / Mumbai Suburban` district `id=7`), e.g., `Andheri West`, `Lower Parel`, `Powai`, `Chembur`, `Borivali West`, and resolve `Thane West` boundary alignment with `Thane (city_id=28)` cleanly via migration or seeded geo dictionary—without deleting historical synthetic IDs.

### Step B — Lawful Source Onboarding & Human Review Approval
1. Procure either:
   - **Primary B2B Route:** Signed pilot schedule for 4–6 Mumbai wards with `CRE Matrix`, `Square Yards ULI`, or `PropEquity` (`registered_transactions` and/or `market_observations` / `rental_observations`), **OR**
   - **Holder-Supplied Authorized Route:** Written data-release addendum + anonymized CSV/JSON/XLSX archive from an authorized partner.
2. Execute **Step 1 Registration** (`POST /api/v1/system/official-datasets/register-authorized`) with explicit `data_category` matching the payload (`registered_transactions` separate from `asking_listings` / `rental_observations`). Dataset enters `authorization_review_status="pending_review"` (blocked from import).
3. Execute **Step 2 Admin Governance Review** (`POST /api/v1/system/official-datasets/{dataset_key}/review-authorization`) citing executed agreement schedule ID in `evidence_reference`, recording reviewer identity, expiry date (`license_expires_at`), and explicit `allow_storage` / `allow_commercial_use` booleans.

### Step C — Controlled Staging, Validation, Preview & Atomic Confirmation
1. Stage authorized CSV/JSON/macro-free XLSX payload via UI (`DataReliabilityModule` -> `Controlled Property-Level Dataset Import`) or CLI (`python -m data_engine.pipeline.manual_import` with safe `data/raw/` path).
2. Inspect `/preview` metrics before writing a single row:
   - File magic-byte/MIME/XXE/macro/DDE security validation passes.
   - Normalized `INR` currency and `sqft` areas verified.
   - Any missing `source_reference`, malformed/future dates, unmapped localities, district mismatches, or non-finite/out-of-range values surface cleanly under `sample_issues`.
   - Confirm that preview leaves `property_listings` / `transactions` / `quarantined_records` counts unchanged (savepoint rolled back).
3. Analyst executes `/confirm` using the single-use `preview_token` (or fails closed on replay/mismatch/expiry).
   - Concurrent per-dataset locking (`_get_dataset_lock`) and atomic `PreviewConfirmationToken` claim prevent double-ingestion.
   - All commit failures roll back cleanly to `IngestionRun(status="failed_rolled_back")` and transition token `status="failed"` so retry requires an explicit fresh `/preview`.

### Step D — Incremental Backfill Toward Readiness Thresholds (`>= 100` obs & `>= 24` continuous months)
1. Repeat controlled batch imports across historical months (`>= 24` distinct calendar months) covering Mumbai pilot localities, tracking quarantined records and resolving genuine locality aliases cleanly (never silently dropping rejected rows).
2. Re-run `GET /api/v1/system/d3/readiness` and `GET /api/v1/system/data-health` to verify:
   - `verified_transactions + verified_listings + verified_market_observations + verified_rentals >= 100`
   - `historical_months_verified >= 24`
   - `provenance_score >= 70.0`
3. Only after all three verified gates pass and out-of-sample backtesting validates performance against baseline does `Mumbai` transition to `READY_FOR_MODEL_RESEARCH`.
