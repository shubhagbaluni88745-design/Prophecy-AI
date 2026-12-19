# PROPHECY AI — PHASE D4.1: MUMBAI SOURCE VERIFICATION REPORT

**Baseline Branch:** `main`
**Baseline HEAD:** `a2d06265571c5a6c5412e37bba0cc3049404bb3d`
**Alembic Head:** `f1a2b3c4d5e6` (`phase_d4_1_mumbai_thane_locality_fix`)
**Pilot Scope:** Mumbai (Maharashtra — `city_id=6`, district `Mumbai City / Mumbai Suburban`), plus MMR hygiene check for Thane (`city_id=28`)

---

## 1. Executive Summary

Independent verification of public government portals, statutory housing regulators, and commercial Indian property-data vendors for Mumbai confirms a sharp divide between **human-facing web lookup portals** and **lawfully ingestible, commercially usable bulk property-level feeds**:

- **IGR Maharashtra** and **MahaRERA** publish genuine statutory records through interactive web portals, **neither offers a free open bulk REST API or downloadable CSV/JSON bulk feed**, and Free Search deploys CAPTCHA + manual per-query watermarks. Neither source can be automatically ingested without a direct government/institutional data-sharing agreement or manual paid per-document licensing.
- **Licensed Indian B2B Providers** (**CRE Matrix / IndexTap**, **Square Yards Data Intelligence**, and **PropEquity**) distribute cleaned Mumbai IGR Index II deed transactions, registered leave-and-license rental agreements, and project/listing feeds with `>= 24` continuous historical months and retained `source_reference` identifiers — gated strictly behind negotiated B2B contracts, custom enterprise pricing, and NDA/licensing schedules.
- **Zero Mumbai commercial API credentials or signed dataset licences** are currently configured locally (`.env`: `LICENSED_LISTINGS_API_URL=unset`, `LICENSED_LISTINGS_API_KEY=unset`, `DATA_GOV_IN_API_KEY=unset`, `MOSPI_API_TOKEN=unset`). Consistent with D3.9/D4.0 controls, portals are **not** treated as open bulk datasets simply because their websites exist.

---

## 2. Source-by-Source Verification Matrix (Mumbai)

| Source / Provider | Portal / Channel | Property-Level Records Available? | >= 24 Continuous Months Available? | Retains `source_reference`? | Storage & Commercial Use Status | Actual Access Requirements, Costs & Licensing Conditions | Current Registry Status in `prophecy_dev.db` |
|---|---|---|---|---|---|---|---|
| **IGR Maharashtra (Free Search & Paid e-Search)** | `freesearchigrservice.maharashtra.gov.in` | **Yes (via manual lookup only):** Registered Index II deeds, sale considerations, stamp duty, built-up/carpet area, society/village | **Yes** (multi-year deed archive on portal) | **Yes** (`SRO / Year / Document No`) | **Storage / Bulk Commercial Use Restricted:** Free Search marks outputs *"for information only"*; no bulk API redistribution licence | **No open bulk REST API or CSV export.** Free Search requires interactive browser form submission + image/arithmetic CAPTCHA. Paid e-Search requires portal registration, wallet top-up, and per-search/per-document fees (`Rs. 25/year` searched + certified/doc charges). Automated scraping violates portal controls/terms. | Covered under registry gap (`blocked_by_access`); not configured for automated ingestion |
| **MahaRERA Project Portal** | `maharera.maharashtra.gov.in` | **Project/Building Supply Only** (no secondary resale deed prices or residential rental leases) | **Yes** for project disclosures & QPR filings (since 2017) | **Yes** (`MahaRERA Registration ID`) | **Restricted / Unreviewed:** Public disclosure browsing permitted; bulk commercial redistribution unreviewed | **No official public bulk REST API or CSV export.** Individual project disclosure lookup only. Does not supply unit-level resale transactions or market rents required for valuation/rental yield models. | `state_rera_project_registry`: `license_status='restricted'`, `approved_for_ingestion=0`, `authorization_review_status='unreviewed'`, `allow_storage=0`, `allow_commercial_use=0`, `acquisition_status='access_restricted'` |
| **CRE Matrix / IndexTap** | Commercial B2B API / SFTP CSV (`crematrix.com`) | **Yes:** Cleaned IGR Maharashtra Index II sale deeds, registered residential & commercial lease agreements, building-level comps | **Yes** (`5–10+` years continuous Mumbai & MMR historical archive) | **Yes** (`IGR SRO / Doc No / Year` provenance maintained) | **Contract-Dependent:** Local storage and internal vs commercial product display governed by signed B2B schedule | Requires executed commercial MSA/NDA, institutional/enterprise onboarding, IP allowlisting or API key, and recurring B2B licence fee (custom enterprise quote). `LICENSED_LISTINGS_API_URL` / `KEY` not configured. | `licensed_residential_listings_and_rentals`: `license_status='unverified'`, `approved_for_ingestion=0`, `authorization_review_status='unreviewed'`, `allow_storage=0`, `allow_commercial_use=0`, `acquisition_status='auth_required'` |
| **Square Yards Data Intelligence / PropEquity** | Commercial B2B API / Data Feeds | **Yes:** Transaction registries, project inventory/supply, asking listings, rental estimates | **Yes** (`>= 24` continuous months across Mumbai & MMR) | **Yes** (RERA ID / deed ref where statutory; partner record ID otherwise) | **Contract-Dependent:** External redistribution / client-facing SaaS requires explicit commercial syndication rights | Requires enterprise agreement, custom pricing, strict anti-redistribution clauses unless commercial SaaS rider is executed. Zero credentials configured locally. | Tracked under `licensed_residential_listings_and_rentals` (`unverified`, `auth_required`) |
| **RBI DBIE HPI (Mumbai)** | Official Regulator Statistical Portal | **No** (aggregate city-level quarterly House Price Index only, base `2010-11=100`) | **Yes** (aggregate quarterly index series) | **Yes** (`RBI DBIE` publication series) | Storage `allow_storage=1`, Commercial Use `allow_commercial_use=0` (`official_regulator` attribution) | Already acquired via official RBI DBIE statistical tables (`rbi_dbie_hpi_18_cities`, `1,059` nationwide rows; **Mumbai has `95` official HPI rows**). Useful as macro trend reference only; **cannot** substitute for unit-level property records. | `rbi_dbie_hpi_18_cities`: `license_status='verified'`, `approved_for_ingestion=1`, `authorization_review_status='approved'` |
| **MoSPI eSankhyiki CPI (Maharashtra)** | Official Government Statistical API | **No** (state-level Consumer Price Index macro indicator only) | **Yes** | **Yes** (`MoSPI` series key) | Storage `allow_storage=1`, Commercial Use `allow_commercial_use=0` (`official_government`) | Already ingested (`mospi_cpi_housing_urban_combined`, `6,580` nationwide rows; **Maharashtra has `179` rows**). Macro inflation context only. | `mospi_cpi_housing_urban_combined`: `license_status='verified'`, `approved_for_ingestion=1`, `authorization_review_status='approved'` |
| **Consumer Listing Portals (Magicbricks / 99acres / Housing.com / NoBroker)** | Public Web Portals | Asking listings only (unverified duplicates/broker spam unless B2B feed) | Not via public lawful export | Portal listing ID only | **Scraping Prohibited:** ToS disallow automated harvesting & commercial reuse without B2B contract | Requires commercial partner API contract; public web scraping strictly rejected under D3.9/D4.0 controls. | Blocked / Rejected for unapproved scraping |

---

## 3. Compliance Verification Against Local `.env` & Governance State

Checked via boolean presence inspection (zero secret values logged or exposed):

- `DATA_GOV_IN_API_KEY`: **not configured** (`False`)
- `MOSPI_API_TOKEN`: **not configured** (`False`)
- `LICENSED_LISTINGS_API_URL`: **not configured** (`False`)
- `LICENSED_LISTINGS_API_KEY`: **not configured** (`False`)

In `official_datasets` (verified directly in `prophecy_dev.db`), **no property-level residential dataset (`licensed_residential_listings_and_rentals` or `state_rera_project_registry`) currently holds `authorization_review_status='approved'` or `license_status='verified'`**, so both ingestion preview/confirm gates and backfill gates properly block property-level ingestion unless and until an actual licence & credentials are reviewed and approved.

---

## 4. Next Lawful Path to Mumbai Property-Level Coverage

1. **Recommended Lawful Primary Path (Fastest to >=24 Continuous Months + `source_reference`):** Execute a pilot commercial B2B evaluation/production licence with **CRE Matrix (IndexTap)** or **Square Yards Data Intelligence** covering a bounded Mumbai locality subset (e.g., Bandra West / Andheri / Lower Parel) with explicit contractual clauses for:
   - Storage (`allow_storage=True`) inside PROPHECY AI database.
   - Product/commercial display rights (`allow_commercial_use=True` if public-facing, else `False` for internal analytics).
   - Retained row-level provenance (`source_record_id`, `source_reference` = IGR SRO/Doc No or Partner ID, `event_timestamp`).
2. **Governance Step Before Any Import:** Admin records the signed contract reference and expiry via `dataset_authorization_reviews` (`POST /api/v1/system/official-datasets/{dataset_key}/review-authorization`) and configures `LICENSED_LISTINGS_API_URL` + `LICENSED_LISTINGS_API_KEY` in `.env`.
