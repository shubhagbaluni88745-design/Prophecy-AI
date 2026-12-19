# PROPHECY AI — PHASE D4.4: PROVIDER QUESTIONNAIRE (CRE MATRIX / INDEXTAP)

**Purpose:** Structured commercial, legal, and technical due-diligence questionnaire accompanying the D4.4 outreach package.  
**Usage Rule:** Prepared for review only. Do not mark any item `CONFIRMED` until answered in writing and verified against the executed Master Services Agreement (MSA) / Data Licence Schedule.

---

## 1. Coverage, Depth & Provenance
1. Does your Mumbai feed provide full micro-market and building/locality coverage across both **Mumbai City** and **Mumbai Suburban** districts with 6-digit PIN mapping, strictly separated from Thane and Navi Mumbai?
2. What is the earliest start date of continuous historical coverage (`>= 24` continuous months required) for:
   - Registered residential IGR Index II sale deeds?
   - Registered residential Leave & License rental deeds?
   - Asking listings (if offered separately)?
3. Do all transaction and Leave & License rows retain invariant **`source_record_id`** values and statutory **`source_reference`** fields (e.g., SRO / Registration Year / Document No / MahaRERA ID)?
4. Are carpet area (`RERA carpet` vs `built-up`) and unit definitions (`sqft` / `sqm`) normalized consistently across all historical months?

## 2. Delivery, Freshness & Data Corrections
5. Which authorized programmatic delivery channels are supported for API/data-feed licensees (REST API, SFTP CSV/Parquet/JSON, signed cloud bucket)?
6. What is your ingestion cadence and typical registration-to-delivery lag (e.g., daily syncs vs `10–15` day state registry lag), and are both `registration_date`/`effective_date` and `publication_date` explicitly included?
7. How are upstream IGR rectifications, cancelled deeds, or schema changes communicated (changelog, revision flags, SHA-256 manifests)?

## 3. Evaluation Sample Conditions
8. Do you provide a small, legally usable **Mumbai evaluation sample** (e.g., `25–150` rows covering 1–2 Mumbai localities or synthetic-free redacted schema sample) under evaluation/NDA terms prior to full annual contract execution?
9. What retention period, testing scope, and confidentiality constraints apply to the evaluation sample?

## 4. Storage, Retention, ML Training & Commercial Rights
10. Does the proposed licence explicitly grant **persistent local database storage rights** (`allow_storage`) in our PostgreSQL/SQLite backend for ongoing analytics?
11. What **data deletion or post-termination retention obligations** apply if the subscription expires or is not renewed?
12. Does the licence explicitly authorize using the raw datasets to **train, evaluate, and validate machine learning models** (hedonic property valuation, locality forecasting, anomaly detection)? If the contract ends, may trained model weights and historical validation metrics be retained?
13. Does the agreement authorize **internal analytics only** (`allow_commercial_use = False`) or **commercial client-facing SaaS display** (`allow_commercial_use = True`) for:
    - Model-generated property valuations?
    - Aggregated locality PSF / rental yield indices?
    - Comparable transaction/lease summaries as model evidence?
14. What **external display restrictions, PII masking rules, mandatory attribution text, and anti-redistribution clauses** govern user-facing outputs and exports?

## 5. Commercial Pricing & Contract Terms
15. Please specify pricing tiers and quotes for a **bounded Mumbai residential pilot** vs full **Mumbai/MMR**:
    - One-time onboarding / setup fee
    - Historical backfill (`>= 24` months) fee
    - Recurring monthly/annual subscription fee
    - API call / volume overage or export fees
    - Minimum contract period, seat/API limits, renewal notice window, and termination terms.
