# PROPHECY AI — PHASE D4.4: LICENSING REVIEW CHECKLIST

**Purpose:** Pre-ingestion legal and engineering verification checklist that MUST be completed and signed off by an authorized human/legal reviewer before enabling any `OfficialDataset` row for ingestion in PROPHECY AI.

**Enforcing Code Gates:**
- `official_registry.get_dataset_authorization_state()` ([official_registry.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/official_registry.py#L818-L876))
- `POST /api/v1/system/official-datasets/{dataset_key}/review-authorization` ([system.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/backend/app/api/v1/routes/system.py#L582-L614))

---

## Mandatory Legal & Commercial Pre-Checks

- [ ] **1. Signed Written Agreement Verified:** Executed Master Services Agreement (MSA), Order Form, or written Evaluation/Sample Licence on file with vendor entity name verified (e.g., *Bhugol Analytics Pvt. Ltd.*). *Bare portal URLs or public marketing brochures fail review.*
- [ ] **2. Exact Geographical & Dataset Scope Documented:** Written schedule explicitly covers **Mumbai City & Mumbai Suburban** residential records (IGR sale deeds and/or registered Leave & License agreements, and optional separate asking listings).
- [ ] **3. Historical Continuity Confirmed:** Contract covers at least **`24` continuous calendar months** without unannounced monthly gaps.
- [ ] **4. Database Storage Permission Confirmed (`allow_storage`):** Written agreement explicitly authorizes persistent storage in PROPHECY AI's PostgreSQL / SQLite database (`allow_storage = True`).
- [ ] **5. ML Training & Evaluation Rights Confirmed:** Written agreement explicitly authorizes training, backtesting, and monitoring statistical/ML models (Engine A Valuation, Engine B Forecasting, Engine C Surveillance) and defines post-termination model-weight handling.
- [ ] **6. Derived Outputs & Commercial SaaS Classification (`allow_commercial_use`):**
  - [ ] Set `allow_commercial_use = False` if the contract restricts PROPHECY AI to **internal analytics / R&D only**.
  - [ ] Set `allow_commercial_use = True` **only** if written SaaS / external commercial display rights are expressly granted, and record any attribution string or comparable masking rules.
- [ ] **7. Redistribution & Export Safeguards:** Verify raw vendor records cannot be bulk-exported or resold via public/unauthenticated endpoints (RBAC enforced on `/api/v1/system/*`).
- [ ] **8. Retention, Deletion & Expiry Recorded (`license_expires_at`):** Record exact contract end date into `official_datasets.license_expires_at` and document post-termination purge requirements in `review_notes`.
- [ ] **9. Provenance & Stream Separation Checked:** Sample/schema confirms non-empty `source_reference`, invariant `source_record_id`, explicit `registration_date`/`effective_date` vs `publication_date`, and strict separation between `registered_price_inr`, `monthly_rent_inr`, and `asking_price_inr`.
- [ ] **10. `.env` Credentials Stored Securely:** `LICENSED_LISTINGS_API_URL` and `LICENSED_LISTINGS_API_KEY` added strictly to local `.env` (gitignored; never logged or committed).

---

## Final Governance Recording Command (Admin Only — After Sign-off)

Record written contract reference (`evidence_reference`), expiry (`license_expires_at`), and explicit boolean permissions via:
- `POST /api/v1/system/official-datasets/{dataset_key}/review-authorization`
  - `decision`: `"approve"`
  - `allow_storage`: `true`
  - `allow_commercial_use`: `true | false` (strictly matching written contract)
  - `evidence_reference`: Signed contract / PO identifier
  - `license_expires_at`: ISO-8601 expiry timestamp
