# PROPHECY AI — PHASE D4.3: MUMBAI ACQUISITION REPORT

**Git Branch:** `main`
**Baseline HEAD Verified:** `4376ba9c2423568d2a792c3503b80489aaae7097`
**Alembic Head:** `f1a2b3c4d5e6` (`phase_d4_1_mumbai_thane_locality_fix`)
**Database Integrity (`prophecy_dev.db`):** `PRAGMA integrity_check` = `ok`

---

## 1. Stage 1 — Baseline & Preservation Verification

1. **D4.2 Deliverables Verified Present:**
   - [PHASE_D4_2_PROVIDER_COMPARISON.md](file:///e:/Real%20Estate%20AI/Real-Estate-AI/PHASE_D4_2_PROVIDER_COMPARISON.md)
   - [PHASE_D4_2_PROVIDER_LICENSING_MATRIX.csv](file:///e:/Real%20Estate%20AI/Real-Estate-AI/PHASE_D4_2_PROVIDER_LICENSING_MATRIX.csv)
   - [PHASE_D4_2_MUMBAI_DATASET_SPECIFICATION.md](file:///e:/Real%20Estate%20AI/Real-Estate-AI/PHASE_D4_2_MUMBAI_DATASET_SPECIFICATION.md)
   - [PHASE_D4_2_ACQUISITION_DECISION_REPORT.md](file:///e:/Real%20Estate%20AI/Real-Estate-AI/PHASE_D4_2_ACQUISITION_DECISION_REPORT.md)
   - [PHASE_D4_2_IMPORT_READINESS_REPORT.md](file:///e:/Real%20Estate%20AI/Real-Estate-AI/PHASE_D4_2_IMPORT_READINESS_REPORT.md)
2. **Geography Baseline Preserved:** Mumbai (`city_id=6`, District `7` `Mumbai City / Mumbai Suburban`, anchor `Bandra West` PIN `400050`), Thane cleanly separated (`city_id=28`, District `15` `Thane`, `Thane West` PIN `400601`).
3. **Database Records Preserved:** Zero schema edits or destructive operations executed in D4.3 (`verified` rows across `property_listings`, `transactions`, `rental_observations`, `market_observations` remain `0`).

---

## 2. Stage 2 — Provider Acquisition Package Prepared

Completed three procurement-ready governance & engineering deliverables prioritizing **CRE Matrix / IndexTap** (with **Square Yards Data Intelligence** as alternative), without inventing vendor pricing or contacting vendors:
- [PHASE_D4_3_PROVIDER_REQUIREMENTS.md](file:///e:/Real%20Estate%20AI/Real-Estate-AI/PHASE_D4_3_PROVIDER_REQUIREMENTS.md) — covers IGR residential registered deeds, registered Leave & License rentals, `>= 24` continuous months, `source_reference`, registration vs effective/publication dates, Mumbai locality/PIN hygiene, carpet/built-up area normalization, strict asking-vs-deed separation, Leave & License terms (`monthly_rent_inr`, `security_deposit_inr`, tenure, escalation where licensed), API/CSV delivery, update frequency & restatement policy.
- [PHASE_D4_3_PROVIDER_QUESTIONNAIRE.md](file:///e:/Real%20Estate%20AI/Real-Estate-AI/PHASE_D4_3_PROVIDER_QUESTIONNAIRE.md) — covers commercial pricing & minimum terms, ownership/usage, storage/retention, ML training rights, derived-output & SaaS display terms, redistribution prohibitions, and audit/provenance traceability.
- [PHASE_D4_3_LICENSING_DECISION_MATRIX.csv](file:///e:/Real%20Estate%20AI/Real-Estate-AI/PHASE_D4_3_LICENSING_DECISION_MATRIX.csv) — maps every commercial, legal, and technical requirement (`REQ-01`..`REQ-12`) to PROPHECY AI database gates.

---

## 3. Stage 3 — Authorization & Ingestion Mechanism Inspection

Verified directly in [official_registry.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/official_registry.py#L818-L876) and [system.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/backend/app/api/v1/routes/system.py#L540-L722):

1. **Dataset Authorization Review (`dataset_authorization_reviews` & `official_datasets`):**
   - Admin-only `POST /api/v1/system/official-datasets/register-authorized` creates/updates datasets in `pending_review` state (`approved_for_ingestion=False`).
   - Admin-only `POST /api/v1/system/official-datasets/{dataset_key}/review-authorization` writes an immutable `DatasetAuthorizationReview` record capturing `decision`, `approved_allow_storage`, `approved_allow_commercial_use`, `evidence_reference`, `review_notes`, and `license_expires_at`.
   - `get_dataset_authorization_state()` requires ALL of: `approved_for_ingestion=True`, `license_status='verified'`, `authorization_review_status='approved'`, non-empty `approved_by_email` + `approved_at`, `allow_storage=True`, `not is_expired`, `not is_revoked`.
   - Currently `dataset_authorization_reviews` has `8` rows (all `baseline_seed` reference/statistical series); `licensed_residential_listings_and_rentals` and `state_rera_project_registry` have `0` approved reviews.
2. **Environment Credentials Configuration:** Checked via `compute_d3_readiness_summary()`: `LICENSED_LISTINGS_API_URL=False`, `LICENSED_LISTINGS_API_KEY=False`, `DATA_GOV_IN_API_KEY=False`, `MOSPI_API_TOKEN=False`.
3. **Preview, Single-Use Confirmation & Rollback:**
   - `POST /api/v1/system/d3/manual-import/preview` enforces authorization review gating, stages sanitized uploads (`MAX_IMPORT_FILE_BYTES=10 MB`, `MAX_IMPORT_ROWS=25,000`), computes SHA-256 checksum, and issues HMAC-signed single-use DB-tracked `PreviewConfirmationToken` (`jti`) bound to `user_id`, `source_slug`, `dataset_key`, `dataset_type`, and `sha256_checksum`.
   - `POST /api/v1/system/d3/manual-import/confirm` consumes the token atomically, executes ingestion inside savepoint isolation (`begin_nested()`), and logs `AuditLog` + `IngestionRun`.

---

## 4. Remaining User Decisions (Authorization Boundary)

Execution stops here pending explicit user decision on:
1. **Vendor Outreach & Budget Approval:** Approve contacting **CRE Matrix / IndexTap** (and/or **Square Yards Data Intelligence**) with `PHASE_D4_3_PROVIDER_REQUIREMENTS.md` and `PHASE_D4_3_PROVIDER_QUESTIONNAIRE.md` to obtain formal pricing and an authorized NDA evaluation sample, **OR**
2. **Supply Authorized Sample Directly:** Provide an already-licensed Mumbai CSV/JSON/XLSX file + written licence terms (`allow_storage`, `allow_commercial_use`, `ml_training`, expiry, contract reference) for admin authorization review, Stage 4 preview, and Stage 5 readiness recalculation.
