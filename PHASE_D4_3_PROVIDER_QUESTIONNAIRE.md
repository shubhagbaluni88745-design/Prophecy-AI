# PROPHECY AI — PHASE D4.3: PROVIDER COMMERCIAL, LEGAL & TECHNICAL QUESTIONNAIRE

**Candidate Providers:**
1. **CRE Matrix / IndexTap** (Bhugol Analytics Pvt. Ltd.) — *Primary Candidate*
2. **Square Yards Data Intelligence** — *Alternative Candidate*

**Instructions:** To be sent only after user approval. All responses must be documented in writing and reviewed alongside the Master Services Agreement (MSA) before credential provisioning or ingestion into PROPHECY AI.

---

## Section A — Commercial Pricing & Minimum Commitments
1. What are the pricing options for a **bounded Mumbai City / Mumbai Suburban pilot** (e.g., 3–5 micro-markets with `24–36+` months historical depth) versus Mumbai-wide or MMR-wide coverage?
2. Is licensing priced by API call volume, record volume, number of localities, seat count, or enterprise flat tier?
3. What is the minimum contract term (monthly, quarterly, annual) and minimum annual commitment (INR/USD)?
4. Are there discounted **pilot / R&D / sandbox evaluation tiers** prior to full production deployment?
5. What fees apply for historical backfill (`>= 24` continuous months) versus ongoing incremental daily/monthly updates?

## Section B — Data Ownership & Permitted Usage
6. Which elements of the feed derive from statutory public records (e.g., Maharashtra IGR Index II / MahaRERA) versus proprietary vendor enrichments/mapping?
7. Does the licence explicitly permit **automated programmatic ingestion** via API/SFTP/scheduled CSV into PROPHECY AI's backend PostgreSQL/SQLite databases?
8. Are there restrictions on combining licensed vendor records with official government macro series (RBI DBIE HPI, MoSPI CPI, MoHUA infrastructure projects) for internal market analysis?

## Section C — Storage, Caching & Retention Rights
9. Does the contract explicitly grant **persistent local database storage rights** (`allow_storage = True` in PROPHECY AI) for the full contract duration?
10. What **data retention or deletion obligations** apply upon contract expiry, non-renewal, or termination (e.g., must raw vendor rows be purged, or may archived audit logs / derived aggregate statistics persist)?
11. What encryption, access-control, or IP-restriction controls are mandated for stored extracts?

## Section D — Machine Learning Training Rights
12. Does the agreement explicitly authorize using the historical transactions, listings, and Leave & License datasets to **train, validate, backtest, and monitor supervised ML models** (hedonic property valuation, locality price forecasting, anomaly detection)?
13. If agreement termination occurs, may **already-trained model weights and out-of-sample evaluation metrics** continue to be retained and served, or must trained models be retrained/decommissioned?

## Section E — Derived Outputs, Commercial Use & Redistribution Restrictions
14. Does the licence permit **internal commercial R&D only** (`allow_commercial_use = False`), or does it cover **client-facing SaaS display** (`allow_commercial_use = True`) of:
    - Estimated property valuations and prediction intervals?
    - Aggregated locality median PSF / rental yield trends (`p25`/`median`/`p75`)?
    - Individual comparable deed/lease records shown as valuation evidence?
15. What **attribution string** (e.g., *"Source: CRE Matrix / IGR Maharashtra"*) must be displayed alongside outputs, and are any fields (such as party names or exact flat numbers) masked or barred from external display?
16. Confirm exact boundaries prohibiting raw data redistribution, bulk CSV export by end users, resale, or competing raw-database syndication.

## Section F — Auditability, Delivery & Source Provenance
17. Does every sale deed and Leave & License record include an immutable **`source_record_id`** and statutory **`source_reference`** (IGR SRO / Year / Document No or MahaRERA ID)?
18. How are **`registration_date` / `effective_date`** distinguished from vendor **`publication_date`**, and what is the expected registration-to-API lag?
19. What delivery protocol is supported (REST API with OAuth2/Bearer tokens, SFTP drop, signed S3 pre-signed URLs) and are checksum manifests (`SHA-256`) provided?
20. How are upstream IGR corrections, cancellations, or deduplicated broker listings communicated so PROPHECY AI avoids duplicate or conflicting records?
21. Can you provide a **written schema dictionary + small authorized legal sample (`10–25` anonymized/permitted rows)** under NDA/eval terms for Stage 4 parser & quarantine verification before production contracting?
