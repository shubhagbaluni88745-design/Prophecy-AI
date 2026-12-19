# PROPHECY AI — PHASE D4.1: AUTHORIZED SAMPLE ASSESSMENT

**Baseline Branch:** `main`
**Baseline HEAD:** `a2d06265571c5a6c5412e37bba0cc3049404bb3d`
**Alembic Head:** `f1a2b3c4d5e6`
**Decision:** **NO EXTERNAL PROPERTY-LEVEL SAMPLE IMPORTED IN D4.1** (Blocked by absence of executed commercial licence / bulk official API; zero synthetic promotion permitted)

---

## 1. Outcome Summary

No real property-level listing, transaction, or rental dataset was downloaded or imported during Phase D4.1 because **zero legally authorized, licence-reviewed, bulk-accessible Mumbai property-level sources exist in the current environment**:

1. **IGR Maharashtra:** Captcha-protected Free Search (`freesearchigrservice.maharashtra.gov.in`) and paid manual e-Search do not expose a lawful automated bulk API/CSV download, and automated scraping is strictly prohibited.
2. **MahaRERA:** Interactive project disclosure web pages only (`maharera.maharashtra.gov.in`); no public bulk API/CSV export and no secondary unit-level resale deeds or residential rental leases; `state_rera_project_registry` remains `license_status='restricted'`, `authorization_review_status='unreviewed'`, `approved_for_ingestion=0`.
3. **Commercial B2B Providers (CRE Matrix, Square Yards Data Intelligence, PropEquity):** Capable of supplying compliant Mumbai deed, listing, and rental feeds covering `>= 24` continuous months, but require executed B2B commercial contracts, payment/enterprise agreements, and API credentials (`LICENSED_LISTINGS_API_URL`, `LICENSED_LISTINGS_API_KEY` are both unset in `.env`), followed by admin review (`dataset_authorization_reviews`).

Under PROPHECY AI D3.9–D4.1 rules:
- We **never** bypass CAPTCHA, authentication, OTP, or portal rate controls.
- We **never** fabricate or promote synthetic demonstration rows (`synthetic_baseline`, `is_synthetic=1`) into `verified_*` tables.
- Therefore, the only honest action in D4.1 is to leave Mumbai's verified unit-level count at **`0`** and specify the exact smallest useful lawful sample ready for preview & import once authorization is granted.

---

## 2. Specification of Smallest Useful Lawful Mumbai Sample (Pre-Import Blueprint)

When an authorized partner dataset or institutional IGR extract is obtained and approved by an admin in `dataset_authorization_reviews`, the minimum viable Mumbai verification sample is:

- **Geography Scope:** Mumbai City / Mumbai Suburban (`city_id=6`, Mumbai) starting with 1–3 core localities (`Bandra West` PIN `400050`, plus newly registered verified Mumbai Suburban localities such as Andheri West / Powai — **strictly excluding Thane / Navi Mumbai**).
- **Minimum Sample Volume for Pilot Validation:**
  - **120+ unit-level records** (exceeding `MIN_VERIFIED_UNIT_OBSERVATIONS = 100` to allow quarantine/deduplication headroom) spanning:
    - Registered residential sale deeds (`Transaction`: `registered_price_inr`, `built_up_area_sqft`, `transaction_date`, `property_type`, `source_reference` = `IGR:<SRO>:<Year>:<DocNo>`), OR
    - Verified asking listings (`PropertyListing`) + registered leave-and-license rentals (`RentalObservation`).
  - **>= 24 continuous calendar months** (`MIN_CONTINUOUS_VERIFIED_MONTHS = 24`) with `<= 15.0%` missingness on core valuation fields.
- **Mandatory Row-Level Provenance Fields:**
  - `source_record_id` (unique per upstream record)
  - `city` (`"Mumbai"`), `district_name` (`"Mumbai City / Mumbai Suburban"` — validated against `city_objs[6].district_name`)
  - `locality` (registered under `city_id=6`; cross-city locality names like `"Thane West"` are auto-quarantined)
  - `event_timestamp` / `transaction_date` (parsed ISO date, rejecting future or malformed timestamps)
  - `source_reference` (non-empty statutory/partner audit key)

---

## 3. Exact Ingestion & Authorization Workflow Once Approved

1. Admin executes commercial licence / institutional data agreement and populates `.env`:
   - `LICENSED_LISTINGS_API_URL`
   - `LICENSED_LISTINGS_API_KEY`
2. Admin records legal licence evidence via `POST /api/v1/system/official-datasets/licensed_residential_listings_and_rentals/review-authorization` (`authorization_review_status='approved'`, `allow_storage=True`, explicit `allow_commercial_use`, non-empty `evidence_reference`, `license_expires_at`).
3. Operator calls `POST /api/v1/system/d3/manual-import/preview` to inspect schema validation, cross-city quarantine counts, and duplicate detection, obtaining a single-use HMAC-signed DB-persisted `preview_token` (using configured `PREVIEW_TOKEN_SIGNING_KEY` / `SECRET_KEY`).
4. Operator confirms with `POST /api/v1/system/d3/manual-import/confirm` to ingest verified records atomically with full `IngestionRun`, `QuarantinedRecord`, and `DataQualityResult` provenance.
