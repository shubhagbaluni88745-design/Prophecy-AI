# PROPHECY AI — PHASE D4.2: ACQUISITION DECISION REPORT (MUMBAI PILOT)

**Branch:** `main`
**Baseline HEAD:** `4be9e0433305e93b6ab923079325bb98558f2dfe`
**Alembic Head:** `f1a2b3c4d5e6` (`phase_d4_1_mumbai_thane_locality_fix`)
**Status:** **STOPPED AT AUTHORIZATION BOUNDARY** (No commercial agreement executed, no payment approved, no `.env` credentials supplied, zero external unauthorized downloads)

---

## 1. Recommended First Provider

**Primary Recommendation:** **CRE Matrix / IndexTap** (Bhugol Analytics Pvt. Ltd.) — specifically requesting a bounded Mumbai City / Mumbai Suburban pilot data-feed agreement (starting with Bandra West & 2–4 core suburban localities across `>= 24` continuous months).

### Evidence-Backed Rationale
1. **Verified Registered Transactions + Leave & License Rents:** Unlike classified-only portals, CRE Matrix / IndexTap directly structures official Maharashtra Department of Registration & Stamps (IGR) Index II sale deeds AND registered residential Leave & License rental deeds (`carpet area`, `monthly rent`, `security deposit`, `tenure`, `escalation`, `effective date`).
2. **Depth & Provenance Exceed Readiness Thresholds:** Maintains `5–10+` years of Mumbai archival history (exceeding `MIN_CONTINUOUS_VERIFIED_MONTHS = 24`) grounded in Section 57 Indian Registration Act public registry filings and MahaRERA project references.
3. **Daily Refresh Cadence:** Updated daily with a `10–15` day registration processing lag behind state IGR batching.
4. **Enterprise API & Custom Feed Readiness:** Supports programmatic B2B enterprise data-feed / API integration into internal analytics and risk/valuation pipelines once a contract is signed.

**Strongest Alternative / Supplement:** **Square Yards Data Intelligence** — recommended if the project requires **paired active asking listings (`PropertyListing`) + registered IGR deeds (`Transaction`) + dual asking/registered rents (`RentalObservation`)** from a single vendor, or if Square Yards offers more favourable pilot-stage pricing/academic research terms. **PropEquity** is ranked #3 for this specific property-level valuation/yield pilot because its primary strength is macro developer supply/absorption tracking since 2006/2007 rather than secondary unit-level resale deeds & tenant Leave & License agreements.

---

## 2. Acquisition Feasibility Breakdown (By Legal & Operational Gate)

| Requirement Category | Exact Items Covered | Current Status |
|---|---|---|
| **Obtainable Without a Contract** | • Public macro/statistical series already acquired (`RBI DBIE HPI` Mumbai `95` rows; `MoSPI CPI` Maharashtra `179` rows; `LGD`/`Census`/`MoHUA` reference datasets)<br>• Public marketing descriptions & Terms of Use review<br>• Interactive single-record human lookup on IGR Free Search / MahaRERA web UI (NOT bulk/automated ingestion) | **Available / Already Ingested** for aggregate indices only; **zero unit-level property records obtainable lawfully in bulk without a contract** |
| **Requires a Paid Subscription / Commercial Agreement** | • CRE Matrix / IndexTap B2B data licence or enterprise portal seats<br>• Square Yards Data Intelligence commercial data feed<br>• PropEquity (*PE Plus* / *Data Buffet* / enterprise API) subscription<br>• IGR Maharashtra Paid e-Search per-search/per-document fees (manual session only; not a bulk API) | **Not Authorized / No Payment Made** (custom enterprise quote required; undisclosed publicly) |
| **Requires Explicit Written Permission** | • Local persistent database storage (`allow_storage = True`) in `prophecy_dev.db` / PostgreSQL<br>• Training Engine A (Valuation), Engine B (Forecasting), and Engine C (Surveillance) ML models on provider data<br>• Displaying derived outputs / valuations / market reports externally (`allow_commercial_use = True`)<br>• Retaining bulk CSV/API extracts beyond interactive UI viewing | **Mandatory Rider Required in MSA** (all 3 providers explicitly bar unauthorized scraping, competing database creation, or unapproved external redistribution) |
| **Requires API Credentials / Transport Setup** | • `.env` variables: `LICENSED_LISTINGS_API_URL`, `LICENSED_LISTINGS_API_KEY` (plus any IP allowlisting / SFTP keys agreed with vendor) | **Unconfigured** (`LICENSED_LISTINGS_API_URL=False`, `LICENSED_LISTINGS_API_KEY=False`) |
| **Requires Human / Legal Authority Review** | • Reviewing vendor Master Services Agreement (MSA), licensing scope (`storage`, `ml_training`, `commercial_redistribution`), indemnity & attribution clauses, and pricing budget<br>• Admin execution of `POST /api/v1/system/official-datasets/licensed_residential_listings_and_rentals/review-authorization` recording `evidence_reference`, `allow_storage`, `allow_commercial_use`, and `license_expires_at` | **Required Before Any Pilot Contact or Import** |

---

## 3. Hard Stop at Authorization Boundary & Next Steps Requiring User Approval

Per PROPHECY AI Phase D4.2 rules, execution stopped **before** contacting vendors, accepting portal/API agreements, configuring paid subscriptions, or importing any unapproved dataset.

To unlock Stage 5 (previewing & importing the first authorized Mumbai sample), **explicit user/human authorization is required** for one of two paths:

1. **Option A — Commercial Vendor Pilot Outreach & Contract Approval:** User authorizes contacting **CRE Matrix / IndexTap** (and/or **Square Yards Data Intelligence**) for a bounded Mumbai micro-market pilot quote explicitly permitting **local database storage**, **ML model training**, and **derived analytics outputs** (`allow_storage=True`, `allow_commercial_use` per product scope), followed by configuring `LICENSED_LISTINGS_API_*` in `.env` and logging the signed contract reference in `dataset_authorization_reviews`.
2. **Option B — User-Supplied Authorized Dataset File:** User supplies a legally licensed CSV/JSON/XLSX Mumbai residential extract formatted per `PHASE_D4_2_MUMBAI_DATASET_SPECIFICATION.md`, together with written licence evidence for admin review via `review-authorization`, dry-run preview, explicit user confirmation, and controlled import.
