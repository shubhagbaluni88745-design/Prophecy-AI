# PROPHECY AI — PHASE D4.4: TECHNICAL REQUIREMENTS ANNEXURE (CRE MATRIX / INDEXTAP EVALUATION)

**Reference Baseline:** [PHASE_D4_3_PROVIDER_REQUIREMENTS.md](file:///e:/Real%20Estate%20AI/Real-Estate-AI/PHASE_D4_3_PROVIDER_REQUIREMENTS.md) | [PHASE_D4_2_MUMBAI_DATASET_SPECIFICATION.md](file:///e:/Real%20Estate%20AI/Real-Estate-AI/PHASE_D4_2_MUMBAI_DATASET_SPECIFICATION.md)
**Pilot Target Geography:** **Mumbai (`city_id = 6`)** — `Mumbai City` & `Mumbai Suburban` districts (`PIN 400001–400107`). Records from `Thane` (`city_id = 28`, `PIN 4006xx`) and `Navi Mumbai` (`city_id = 29`, `PIN 4007xx`) must remain strictly separated by city/district/PIN and never merged into Mumbai.
**Required Continuity:** Minimum **`24` continuous calendar months** (`>= 100` unit-level observations in the initial pilot validation scope; `120+` recommended).

---

## Dataset A — Registered Residential Transactions (Core Priority)

Each record represents an executed property sale registration (e.g., Maharashtra IGR Index II sale deed):

| Requirement | Technical Specification |
|---|---|
| **Registered Transaction Price** | Actual registered consideration / deed value in exact **`INR`** (currency clearly labeled; **never combined with asking prices**). |
| **Registration Date** | Official deed `registration_date` in ISO format (`YYYY-MM-DD`), kept distinct from vendor `publication_date` / delivery timestamp. |
| **Locality & PIN Code** | Micro-locality / CTS village name mapped cleanly to `Mumbai City` or `Mumbai Suburban`, accompanied by `6`-digit `pin_code`. |
| **Property Type** | Standardized residential classification (`apartment`, `independent_house`, `villa`, `builder_floor`, `plot`, plus segment indicator). |
| **Carpet / Built-up Area & Unit** | Explicit numeric `carpet_area` and/or `built_up_area` paired with explicit measurement unit (`sqft` canonical or `sqm` declared consistently). |
| **Source Record ID & Source Reference** | Stable upstream `source_record_id` plus non-empty `source_reference` traceable to official registration filings (e.g., `IGR:<SRO>:<Year>:<Document_No>` or linked MahaRERA ID). |

---

## Dataset B — Registered Leave & License Rentals (Core Priority)

Each record represents a registered Maharashtra IGR Leave & License residential lease (kept distinct from unverified classified asking rents):

| Requirement | Technical Specification |
|---|---|
| **Monthly Rent** | Contractual monthly rent in exact **`INR`** (`monthly_rent_inr`, plus `rent_per_sqft_inr` where area is present). |
| **Security Deposit** | Refundable / interest-free `security_deposit_inr` specified in the registered agreement. |
| **Effective Date** | Agreement commencement / `effective_date` (`YYYY-MM-DD`), paired with registration date where available. |
| **Tenure** | Agreement lease duration in months (e.g., `11`, `22`, `33`, `36`). |
| **Escalation Terms** | Annual or periodic rent escalation percentage/schedule, where captured in registered terms. |
| **Locality & PIN Code** | Standard Mumbai City / Mumbai Suburban locality and `6`-digit `pin_code`, plus `property_type` and `carpet_area` + unit. |
| **Source Record ID & Source Reference** | Unique upstream `source_record_id` and traceable `source_reference` identifying the registered Leave & License record. |

---

## Dataset C — Asking Listings (Optional, Strictly Separate Dataset)

If asking-listing feeds are also provided, they **must** be supplied in a separate endpoint/table/file and **never merged with Dataset A registered transaction prices**:

| Requirement | Technical Specification |
|---|---|
| **Asking Price** | Seller/broker listed `asking_price_inr` in exact **`INR`**. |
| **Publication / Event Date** | Listing observation/publication timestamp (`YYYY-MM-DD`). |
| **Property Characteristics** | `property_type`, `built_up_area` / `carpet_area` + unit, `bedrooms`, `bathrooms`, `floor_number`, `total_floors`, `property_age_years`, `condition`. |
| **Locality & PIN Code** | Mumbai locality and `6`-digit `pin_code`. |
| **Source Reference** | Non-empty upstream `source_record_id` and `source_reference`. |

---

## Delivery, Integrity & Correction Expectations

- **Authorized Delivery Formats:** Authenticated REST API (JSON), SFTP batch export, or authorized `.csv` / `.json` / `.xlsx` drops (`<= 10 MB` / `<= 25,000` rows per file; raw data only, zero embedded macros or dynamic formulas) with `SHA-256` checksums.
- **Restatement & Cancellation Handling:** Clear notification or delta key policy when upstream IGR deeds are rectified, corrected, or cancelled so incremental syncs do not create silent duplicate or conflicting records.
