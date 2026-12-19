# PROPHECY AI — PHASE D4.2: PROVIDER COMPARISON REPORT (MUMBAI PILOT)

**Baseline Branch:** `main`
**Baseline HEAD:** `4be9e0433305e93b6ab923079325bb98558f2dfe`
**Alembic Head:** `f1a2b3c4d5e6` (`phase_d4_1_mumbai_thane_locality_fix`)
**Pilot City Scope:** Mumbai (`city_id=6`, `Mumbai City / Mumbai Suburban`)

---

## 1. Purpose & Evidence Discipline

This report evaluates the three principal Indian commercial real-estate data intelligence providers for sourcing Mumbai property-level sale deeds, asking listings, and rental data:
1. **CRE Matrix / IndexTap** (Bhugol Analytics Pvt. Ltd.)
2. **Square Yards Data Intelligence** (Square Yards)
3. **PropEquity** (P.E. Analytics Ltd.)

Every capability, restriction, and pricing statement below is restricted strictly to publicly verified provider documentation and Terms of Use. Where commercial rate cards, minimum seat/API commitments, or custom model-training clauses are undisclosed publicly, they are explicitly flagged as **Undisclosed / Custom Enterprise Quote**. No quotations, API capabilities, or permissions have been fabricated, and no providers were contacted.

---

## 2. Side-by-Side Comparison Matrix

| Evaluation Dimension | CRE Matrix / IndexTap | Square Yards Data Intelligence | PropEquity (P.E. Analytics Ltd.) |
|---|---|---|---|
| **Mumbai Geographic Coverage** | **Comprehensive Mumbai & MMR:** Micro-market, building/project, and unit-level coverage across Mumbai City, Mumbai Suburban, Thane, and Navi Mumbai | **Comprehensive Mumbai & MMR:** Building, society, project, and micro-market coverage across Mumbai suburbs (e.g., Andheri West, Powai, BKC, Bandra) | **Core Tier-1 Coverage:** Detailed Mumbai & MMR sub-market, developer, and project-level coverage within `55+` tracked Indian cities |
| **Historical Transaction Coverage (IGR Deeds)** | **Yes — Primary Strength:** Structured Maharashtra IGR Index II registered sale deeds (`5–10+` years historical depth in core markets, well over `24` continuous months) | **Yes:** Aggregated state IGR registered sale deeds mapped to buildings and micro-markets; also used in institutional benchmarks (e.g., IIMB housing index collaboration) | **Project/Micro-market Analytics Focus:** Historical residential/commercial supply, absorption, inventory, and pricing trends dating back structurally to **2006/2007** (`100+` months); primary emphasis is organized project/micro-market analytics rather than open unit-level secondary resale deed feeds |
| **Listing Coverage (Asking Prices)** | **Partial / Secondary:** Built primarily around registered government records (`IndexTap` / `CRE Matrix` transaction stack), rather than high-volume consumer broker classifieds | **Yes — Strong Asking + Deed Pairing:** Combines active marketplace asking listings (owner/broker feeds) with registered IGR execution values to surface ask-vs-deed divergence | **Primary Project Inventory / Developer Pricing:** Developer-launched project pricing, unsold inventory, and micro-market PSFs rather than multi-broker resale classifieds |
| **Rental Data Availability** | **Yes — Registered Leave & License Deeds:** Tracks Maharashtra IGR registered residential & commercial Leave & License agreements (carpet area, monthly rent, security deposit, tenure, escalation, effective date) | **Yes — Dual Registered + Asking:** Combines IGR registered Leave & License deeds with active rental listings across Mumbai micro-markets | **Aggregate Market / Asset-Class Trends:** Monitors residential rental yields and commercial/retail rental trends (anchor vs vanilla) rather than raw tenant-by-tenant registered Leave & License feeds |
| **Row-Level Source References** | **Yes (Statutory Basis):** Grounded in Maharashtra Department of Registration & Stamps records (published under Section 57 of the Indian Registration Act, 1908) and MahaRERA project filings | **Yes (Statutory Basis for IGR/RERA modules):** Links registered transactions/leases to IGR deed records and RERA project disclosures; portal listing IDs for marketplace listings | **Research-Verified Provenance:** Primary research database tracking developers & RERA/project milestones; less focused on raw row-level SRO deed identifiers |
| **Data Freshness & Update Frequency** | **Daily ingestion** with typical **10–15 day lag** behind official Maharashtra IGR registration batching | **Daily / near-real-time** for marketplace asking listings; **~weekly to monthly lag** for official IGR registry syncs | **Periodic research updates** (quarterly/monthly micro-market supply, absorption & price-trend refresh cycles) |
| **Authorized Delivery Options (API / CSV)** | **Web portals + B2B Enterprise APIs / custom data feeds** (CRE Matrix enterprise integrations into CRM/ERP/analytics; IndexTap portal UI) | **Consumer/Intelligence UI + B2B Enterprise API / Data Intelligence Partnerships** (`squareyards.com`; custom API/feed scoping for banks, NBFCs, PropTechs) | **Web portals (*PE Plus*, *Data Buffet*) + tier-gated CSV/Excel reports;** enterprise API/custom feeds by bilateral arrangement (no public self-serve REST API) |
| **Pricing & Minimum Contract Commitments** | **Undisclosed / Custom Enterprise Quote:** Tailored B2B pricing based on geography scope, UI vs API feed, user seats, and licensee category (bank/NBFC, PE fund, developer, broker) | **Undisclosed / Custom Enterprise Quote:** Institutional API/bulk feed pricing scoped per geography (MMR vs Pan-India), volume, and refresh cadence | **Undisclosed / Custom Enterprise Quote:** B2B subscription pricing scales by single-city vs Pan-India scope, modules (*PE Plus*, *PropEdge*), user seats, and API vs UI tier |
| **Storage & Commercial-Use Rights** | **Contract-Gated:** Proprietary compilations owned by Bhugol Analytics Pvt. Ltd.; local persistent DB caching and external SaaS display require explicit commercial licence schedules | **Contract-Gated:** Predictive analytics & structured datasets are proprietary; commercial redistribution requires explicit enterprise syndication/partner terms | **Internal Business Use by Default:** Standard Terms restrict access to internal business/personal evaluation; external commercial use requires explicit written agreement |
| **Model-Training & Derived-Output Rights** | **Contract-Negotiable:** Must be explicitly authorized in B2B agreement; standard Terms prohibit unauthorized harvesting, reverse-engineering, or building competing products | **Contract-Negotiable:** Institutional/academic precedent exists (e.g., IIMB benchmark partnership), but ML training & commercial derived-output rights must be explicitly written into the MSA | **Restricted Without Written Consent:** Terms strictly forbid extracting/modifying content to build a competing database, product, or service without prior written consent of P.E. Analytics Ltd. |
| **Restrictions on Redistribution & Retention** | Strict prohibition on automated scraping, bulk exporting without licence, shared logins, and unauthorized commercial redistribution | Terms forbid bulk scraping or external commercial redistribution outside contracted scope; third-party Apify scrapers violate intended commercial licensing | Wholesale exporting, reselling, republishing raw CSVs, and automated crawling/scraping strictly prohibited under copyright/ToS |

---

## 3. Architectural Fit with PROPHECY AI

- **Engine A (Valuation) & Engine B (Forecasting):** Need `>= 24` continuous months of **verified property-level transactions (`Transaction`)** and **asking listings (`PropertyListing`)** anchored to Mumbai localities (`city_id=6`, starting with `Bandra West` PIN `400050` plus Mumbai Suburban expansion), strictly keeping asking prices separate from registered deed prices.
- **Phase 4 Investment & Rental Yield Intelligence:** Requires verified monthly rent / rent-per-sqft (`RentalObservation`) calibrated separately from sale prices.
- **Phase 1 Data Trust & D3.9 Provenance:** Requires verifiable `source_reference` strings (such as IGR SRO / Year / Document No or RERA ID) and explicit `allow_storage` + `allow_commercial_use` audit trails in `dataset_authorization_reviews`.

**Key Architectural Finding:** **CRE Matrix / IndexTap** aligns closest with PROPHECY AI's statutory provenance and historical continuity needs in Mumbai because its core dataset is registered Maharashtra IGR Index II sale deeds + registered Leave & License rental deeds updated daily (10–15 day registration lag) with 5–10+ years of historical continuity. **Square Yards Data Intelligence** is the strongest complementary/alternative option if combined **asking listings + registered deeds + registered/asking rents** are desired under a single vendor contract. **PropEquity** excels at organized developer project supply/absorption macro trends since 2006/2007, making it better suited as a supply-intelligence supplement than a unit-level secondary resale & lease feed.
