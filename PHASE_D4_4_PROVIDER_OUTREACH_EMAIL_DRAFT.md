# PROPHECY AI — PHASE D4.4: PROVIDER OUTREACH EMAIL DRAFT (PREPARATION ONLY)

> **DO NOT SEND AUTOMATICALLY:** This file is an internal repository draft prepared for human review only. No email, web form, or message has been sent to CRE Matrix, IndexTap, or Bhugol Analytics Pvt. Ltd., and no personal or repository credentials are included.

---

**To:** `[Recipient Name / Enterprise Data Partnerships & Licensing Team]` — CRE Matrix / IndexTap (Bhugol Analytics Pvt. Ltd.)  
**Verified Public Corporate Channels (confirm preferred licensing address before sending):** `business@crematrix.com` (CRE Matrix) / `hello@indextap.com` (IndexTap) — *Lodha Supremus, Powai, Mumbai - 400072*  
**From:** `[Your Name]`, `[Your Title]` — PROPHECY AI (`[Return Contact Email]`, `[Phone Placeholder]`)  
**Subject:** Partnership & Licensing Enquiry — Historical Mumbai Residential IGR Transaction & Leave and License Data Pilot (PROPHECY AI)  
**Attachments (if approved to attach):** `PHASE_D4_4_TECHNICAL_REQUIREMENTS_ANNEXURE.md`, `PHASE_D4_4_PROVIDER_QUESTIONNAIRE.md`

---

Dear `[CRE Matrix / IndexTap Partnerships & Licensing Team]`,

I am reaching out regarding a potential commercial data licensing evaluation for **PROPHECY AI**, an India-focused real-estate market intelligence and analytics platform currently in development and preparing its first verified-data pilot in **Mumbai**.

At this stage, we are auditing lawful data partners prior to production model training and would like to explore licensing historical, property-level residential datasets from **CRE Matrix / IndexTap** covering **Mumbai City and Mumbai Suburban**.

### 1. Intended Mumbai Use Case
Our immediate pilot goal is to build an evidence-backed residential market intelligence, property valuation, locality trend forecasting, and rental yield analytics workflow grounded in verifiable Maharashtra registration filings rather than unverified web classifieds.

### 2. Datasets & Historical Scope Requested
We would like to evaluate commercial licensing options for:
1. **Registered Residential Sale Transactions (IGR Index II):** Executed deed price (`INR`), registration date, micro-locality and 6-digit PIN code, property type, carpet/built-up area with explicit unit, and record-level provenance identifiers. *(We keep registered deed prices strictly separate from asking prices.)*
2. **Registered Leave & License Residential Rentals:** Monthly rent, security deposit, agreement effective date and tenure, escalation terms (where captured), locality and PIN code, and record-level provenance identifiers.
3. **Optional Separate Asking Listings Stream (if available):** Offered strictly as a separate dataset/endpoint from registered sale deeds.

For statistical evaluation and time-series validation, we require **continuous historical coverage of at least 24 calendar months** (and welcome pricing options for 36+ months).

### 3. Technical, Commercial & Licensing Clarifications Needed
To assess technical compatibility and legal compliance before entering an agreement, could your team please share documentation or proposals addressing the following:

1. **Coverage & Historical Continuity:** Granular coverage across **Mumbai City and Mumbai Suburban** (distinguished cleanly from Thane and Navi Mumbai), historical start date, and continuous monthly completeness (`>= 24` months).
2. **Record-Level Provenance:** Availability of immutable `source_record_id` keys and statutory `source_reference` identifiers (such as IGR SRO / Year / Document Number or MahaRERA references).
3. **Authorized Delivery Options:** Supported programmatic delivery methods — e.g., authenticated **REST API**, **SFTP drop**, or scheduled **CSV/JSON/Parquet** feeds — along with file checksums (`SHA-256`) and schema dictionaries.
4. **Update Frequency & Data Corrections:** Standard update cadence, typical registration-to-delivery lag, explicit separation between `registration_date`/`effective_date` and `publication_date`, and how rectified/cancelled deeds or restatements are handled.
5. **Evaluation Sample & Terms:** Whether a bounded, legally licensed **Mumbai evaluation sample** (or sandbox API) is available under NDA/pilot terms prior to committing to an annual enterprise contract.
6. **Commercial Pricing & Minimums:** Pricing structure for a bounded **Mumbai pilot scope** vs city-wide scope, one-time onboarding/historical backfill fees, recurring subscription fees, API/export charges, minimum contract duration, and renewal/termination terms.
7. **Permitted Usage & Legal Rights (Explicit Confirmation Requested):**
   - **Database Storage & Retention:** Explicit permission to ingest and persist licensed records in PROPHECY AI's backend databases, plus deletion or archival obligations upon contract termination.
   - **ML Model Training:** Explicit permission to use historical transaction and Leave & License datasets to train, backtest, and validate statistical/ML valuation, forecasting, and market-surveillance models, and rules governing trained model weights upon expiry.
   - **Derived Outputs & Commercial SaaS Display:** Whether outputs are restricted to internal business/R&D use only or whether client-facing commercial SaaS display (estimated valuations, aggregated locality medians/rental yields, or anonymized/attributable comparables) is permitted.
   - **Redistribution & External Display Restrictions:** Exact prohibitions around raw extract exports, bulk CSV downloads by end users, PII masking, mandatory attribution text, and prohibited competitive uses.

We have attached a brief **Technical Requirements Annexure** and a structured **Provider Questionnaire** for convenience. Thank you for your time—we would appreciate scheduling an introductory scoping call or receiving a written licensing/commercial response at your convenience.

Sincerely,  
`[Your Name]`  
`[Your Role / Organization — PROPHECY AI]`  
`[Official Business Email Placeholder]` | `[Phone Placeholder]`
