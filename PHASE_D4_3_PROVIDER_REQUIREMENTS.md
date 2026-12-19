# PROPHECY AI — PHASE D4.3: PROVIDER TECHNICAL REQUIREMENTS SPECIFICATION (MUMBAI PILOT)

**Prepared For:** Primary Candidate — **CRE Matrix / IndexTap** (Bhugol Analytics Pvt. Ltd.) | Alternative Candidate — **Square Yards Data Intelligence**
**Target Platform:** PROPHECY AI (India Real Estate Intelligence & Predictive AI Platform)
**Pilot Jurisdiction:** Mumbai (`Mumbai City` & `Mumbai Suburban` Districts, PIN range `400001–400107`; strictly segregated from Thane `4006xx` and Navi Mumbai `4007xx`)
**Status:** Preparation Package Only — *Not Sent; Pending User Commercial & Legal Approval*

---

## 1. Objective & Pilot Scope

PROPHECY AI requires a **legally licensed, verifiable, historical unit-level dataset** for residential real estate in Mumbai to power out-of-sample property valuation (Engine A), locality price forecasting (Engine B), market surveillance (Engine C), and rental yield intelligence.

- **Minimum Historical Depth:** At least **`24` continuous calendar months** of historical observations (ideally `36–60` months to support rolling-origin out-of-sample backtesting).
- **Minimum Pilot Volume:** At least **`100+` verified unit-level observations** (`120+` recommended in the pilot slice to absorb deduplication/quarantine filtering), across 1–5 anchor Mumbai City/Suburban localities (e.g., Bandra West `400050`, Andheri West, Lower Parel, Worli, Powai).
- **Zero Synthetic Promotion Policy:** All delivered rows must originate from verified public registration filings or audited commercial market feeds; no modeled/extrapolated/interpolated estimates may be labeled as registered transactions.

---

## 2. Dataset Stream 1 — Mumbai Residential Registered Sale Transactions (Primary Priority)

Grounded in Maharashtra Department of Registration & Stamps (**IGR Index II**) sale deed filings:

| Field Group | Required Fields & Technical Specification |
|---|---|
| **Unique Record Identity** | Stable upstream `source_record_id` (e.g., IGR SRO Code + Year + Document Number) that remains invariant across incremental updates unless a statutory correction/rectification deed is filed. |
| **Record-Level Provenance** | Non-empty `source_reference` permitting audit back to official filing metadata (e.g., `IGR:<SRO_Code>:<Registration_Year>:<Document_No>` or MahaRERA Registration ID where linked). |
| **Dates** | `registration_date` (`YYYY-MM-DD`, mandatory), plus `execution_date` and vendor `publication_date` where available. |
| **Geographic Hierarchy** | Explicit separation of `city = "Mumbai"`, `district_name` (`"Mumbai City"` or `"Mumbai Suburban"`), granular `locality` / micro-market / CTS village, **`6`-digit `pin_code`**, and building/project name. Thane and Navi Mumbai records must carry their respective city/district labels cleanly. |
| **Property Classification** | Canonical `property_type` (`apartment`, `independent_house`, `villa`, `builder_floor`, `plot`, `commercial`) and `property_segment` (`residential`). |
| **Area & Units** | Explicit numeric `carpet_area` and/or `built_up_area` with explicit measurement unit (`sqft` preferred, or `sqm` clearly declared—never mixed within a column). |
| **Consideration / Price** | `registered_price_inr` in exact Indian Rupees (INR — full integer/decimal currency, explicitly distinguished from Lakhs/Crores shorthand) plus derived `price_per_sqft_inr`. **Must never be mixed with seller asking prices.** |
| **Unit Attributes (where in Index II)** | Floor number, wing/building name, parking allocation, primary sale vs resale indicator (where identifiable from developer vs individual seller flags). |

---

## 3. Dataset Stream 2 — Registered Leave & License Residential Rental Records

Grounded in Maharashtra IGR **registered Leave & License agreements** (and/or clearly flagged active verified rental listings where explicitly contracted):

| Field Group | Required Fields & Technical Specification |
|---|---|
| **Record Identity & Source Reference** | Unique `source_record_id` and `source_reference` referencing registered Leave & License document metadata (strictly distinguishable from unverified classified asking rents). |
| **Rental Type Classification** | Explicit indicator separating **`rental_registered`** (executed IGR Leave & License deeds) from **`rental_asking`** (active market listings). |
| **Dates & Tenure** | `registration_date`, `effective_date` / commencement date (`period_date` YYYY-MM-DD), and total agreement tenure in months (e.g., `11`, `22`, `33`, `36` months). |
| **Financial Terms (where licensed)** | `monthly_rent_inr` (average or base monthly rent in INR), `security_deposit_inr`, escalation percentage/schedule (if staggered across tenure), and `rent_per_sqft_inr`. |
| **Geography & Physical Attributes** | `city`, `district_name`, `locality`, `6`-digit `pin_code`, project/building name, `property_type`, `carpet_area` + explicit unit, furnishing status (`furnished` / `semi_furnished` / `unfurnished`) where recorded. |

---

## 4. Dataset Stream 3 — Verified Asking Listings (Optional Supplement — Alternative / Dual Feed)

Where asking-listing feeds are also included (e.g., Square Yards Data Intelligence):
- Delivered in a **separate table/endpoint/file stream** (`asking_price_inr`, `event_timestamp`, `bedrooms`, `bathrooms`, `property_age_years`, `floor_number`, `total_floors`, `source_reference`) so asking prices are never conflated with executed IGR deed consideration values.

---

## 5. Delivery Formats, Refresh Cadence & Correction Policy

1. **Authorized Delivery Mechanisms:**
   - **Preferred (Production):** Authenticated HTTPS REST JSON API (Bearer token / mutual TLS / IP allowlisting) or SFTP scheduled CSV/Parquet/JSON drop with deterministic pagination/cursoring and SHA-256 manifest checksums.
   - **Pilot Onboarding:** Structured `.csv`, `.json`, or `.xlsx` sample delivery (`<= 10 MB` / `<= 25,000` rows per batch) accompanied by a SHA-256 checksum and written licence schedule. Spreadsheet deliverables must contain raw data values only (no macros, embedded binaries, or dynamic formulas).
2. **Update Frequency & Lag Transparency:** Explicit SLA documenting ingestion cadence (e.g., daily incremental syncs with disclosed `10–15` day IGR batching lag, or monthly backfill drops) and explicit distinction between **`registration_date`** (event date) and **`publication_timestamp`** (vendor delivery date).
3. **Correction & Restatement Policy:** Explicit mechanism for handling rectified/cancelled deeds or restated area/price fields: corrections must either emit a replacement record linked via invariant `source_record_id` with an updated `revision_timestamp` or explicit cancellation tombstone rather than silently mutating historical dumps without notification.
