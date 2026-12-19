# PROPHECY AI — Phase D4.0 Pilot City Selection Report

**Repository:** `E:\Real Estate AI\Real-Estate-AI`  
**Branch:** `main`  
**Verified Baseline `HEAD`:** `4a73325d9b4d7c035f58d7a1c428f8a2a8e361f6`  
**Alembic Revision:** `f0a1b2c3d4e5`  
**Registered Cities Audited:** `89` across `36` States/UTs (`0` model-ready today)

---

## 1. Executive Decision

**Recommended First Pilot City:** **Mumbai** (`city_id=6`, State: `Maharashtra`, District: `Mumbai City / Mumbai Suburban`, Tier-1)  
**Cost-Bounded Alternate Pilot:** **Pune** (`city_id=7`, State: `Maharashtra`, District: `Pune`, Tier-1)  
**Civic-Context Alternate:** **Bengaluru** (`city_id=8`, State: `Karnataka`, District: `Bengaluru Urban`, Tier-1)

**Selection Rationale Summary:**  
Mumbai was **NOT** selected because it has 95 RBI HPI rows or 179 MoSPI state CPI rows (aggregate indices are never treated as property-level transactions). Mumbai ranks `#1` because Maharashtra's digitized **IGR Index II** deed structure and **MahaRERA** project identifiers provide the clearest row-level `source_record_id` / `source_reference` traceability, multi-year (`>= 24` continuous months) historical depth for both registered sales and residential leases across all major licensed B2B PropTech providers (`CRE Matrix`, `Square Yards ULI`, `PropEquity`), existing seed locality geometry (`Bandra West`), and verified public transport infrastructure (`Mumbai Metro`).

---

## 2. Structural Readiness Constraint Across All 89 Cities

Database inspection (`prophecy_dev.db`) confirms two hard prerequisites before selecting any pilot:
1. **Verified unit observations = `0` nationwide:** All `955` `property_listings`, `450` `transactions`, and `3,320` `market_observations` currently in `prophecy_dev.db` are `synthetic_baseline` (`is_synthetic=1`).
2. **Locality mapping gap:** Of `89` registered cities, only **8 cities** (`Delhi`, `Noida`, `Gurugram`, `Ghaziabad`, `Greater Noida`, `Mumbai`, `Bengaluru`, `Pune`) currently have `localities` table rows (`23` localities total). The remaining `81` cities (`Hyderabad`, `Chennai`, `Kolkata`, `Ahmedabad`, etc.) have `0` mapped localities and therefore fail `_resolve_property_geography` unless curated locality records are added first.

---

## 3. Ranked Pilot-City Shortlist (Evidence Matrix)

Each shortlisted city is scored on the six Stage 1 criteria (`1–5` qualitative ordinal scale backed strictly by observed source availability and database schema metadata—**excluding** RBI HPI and MoSPI CPI weights):

| Rank | City (`city_id`, State) | Seeded Localities | Lawful Sale/Rent Feed Availability | Source Reference Reliability | Continuous `>=24m` Historical Potential | Geo & Infra Readiness | Licence / Commercial Clarity | Pilot Cost & Acquisition Effort | Overall Assessment |
|---:|---|---:|---|---|---|---|---|---|---|
| **1** | **Mumbai** (`6`, Maharashtra) | `2` (`Bandra West`, `Thane West`*) | **5/5** — Flagship CRE Matrix, PropEquity & Square Yards MMR residential deed + lease archives | **5/5** — Statutory IGR Maharashtra Index II SRO/Doc No. + MahaRERA (`P518...`/`P519...`) | **5/5** — 10+ yrs digitized SRO monthly archives | **4/5** — `2` localities seeded (`Thane West` requires city-boundary hygiene vs `Thane #28`); verified `Mumbai Metro` | **4/5** — Scraping barred cleanly; single B2B storage licence path (`allow_commercial_use` negotiable) | **3/5** — Full MMR pricing high, mitigated by scoping pilot to 4–6 Mumbai wards | **Recommended Primary Pilot** |
| **2** | **Pune** (`7`, Maharashtra) | `1` (`Baner`) | **5/5** — Same IGR MH Index II + MahaRERA B2B ecosystem | **5/5** — Index II Document No. + MahaRERA IDs | **5/5** — Deep multi-year monthly archives | **3/5** — `1` locality seeded (`Baner`); verified `Pune Metro` | **4/5** — Clear MH B2B licensing boundaries | **4/5** — Lower sub-market dispersion & smaller narrow-ward pilot dataset cost | **Best Alternate (Lower Budget Risk)** |
| **3** | **Bengaluru** (`8`, Karnataka) | `1` (`Whitefield`) | **4/5** — CRE Matrix, PropEquity, Square Yards + active IT-corridor rental feeds | **4/5** — Kaveri 2.0 deed refs + K-RERA + OpenCity civic circulars/zone metadata (non-price context) | **4/5** — Multi-year corridor coverage | **3/5** — `1` locality seeded (`Whitefield`); verified `Namma Metro` | **4/5** — Civic ward PDFs open (CC-BY); unit feeds require B2B contract | **3/5** — Kaveri 2.0 digitization historically noisier than MH Index II | **Strong Alternate #2** |
| **4** | **Noida** (`2`, Uttar Pradesh) | `4` (`Sector 62`, `75`, `137`, `150`) | **3/5** — B2B feeds + UP-RERA project context | **3/5** — Authority vs IGRS UP deed split + Gautam Buddha Nagar district ambiguity | **3/5** — Authority allotment vs resale lease transfers vary historically | **4/5** — `4` localities already mapped cleanly | **3/5** — IGRS UP lookup CAPTCHA-gated | **4/5** — Easy geo lookup, weaker statutory deed clean room | **Deferred to Wave 2** |
| **5** | **Gurugram** (`5`, Haryana) | `4` (`Golf Course Rd`, `Sohna Rd`, `DLF Ph IV`, `Sec 82`) | **3/5** — Commercial broker/PropTech listings + Jamabandi B2B | **3/5** — Web-HALRIS/Jamabandi mutation structure less uniform for high-rise condos | **3/5** — Leasehold/cooperative transfer variances | **4/5** — `4` localities mapped cleanly | **3/5** — B2B contract required | **3/5** — High ticket variance across Dwarka Exp vs DLF | **Deferred to Wave 2** |
| **6** | **Delhi** (`1`, Delhi NCT) | `5` (`Dwarka`, `Rohini`, `Saket`, `Vasant Kunj`, `Mayur Vihar`) | **3/5** — Portal asking feeds; shallower open deed digitization | **2/5** — DORIS deed depth & pervasive GPA/leasehold conversions degrade price-per-sqft truth | **2/5** — Discontinuous registered price-per-sqft series | **5/5** — Dense (`5`) localities already mapped | **3/5** — B2B contract required | **2/5** — High legal cleaning overhead (freehold vs GPA) | **Deferred to Wave 2** |
| **7** | **Hyderabad** (`9`, Telangana) | `0` | **3/5** — Dharani/IGR TS B2B + TG-RERA | **3/5** — Registration portal gated (`no public bulk CSV`) | **3/5** — Strong modern tower supply since 2018 | **1/5** — **0 localities mapped** in `prophecy_dev.db` | **3/5** — B2B contract required | **2/5** — Requires geo buildout + Census Telangana check | **Deferred Pending Geo Seed** |

*\*Note on Mumbai Locality Hygiene:* `localities.id=21` (`Thane West`, PIN `400601`) is currently linked to `city_id=6` (`Mumbai`), whereas `Thane` is also registered separately as `city_id=28` (`Maharashtra`). During D4.1 Mumbai pilot preparation, either keep Thane West strictly scoped to Thane (`city_id=28`) or add dedicated Greater Mumbai localities (`Andheri West`, `Lower Parel`, `Powai`, `Chembur`, `Borivali West`) under `Mumbai (city_id=6)` so `Mumbai City / Mumbai Suburban` observations never mix with Thane District deeds.

---

## 4. Why Mumbai Wins Over Noida / Delhi Despite Existing NCR Locality Counts
- Noida (`4` localities) and Delhi (`5` localities) currently hold the largest synthetic baseline datasets (`672` and `840` synthetic `market_observations`), **not** verified real data.
- Selecting a pilot city by synthetic count or RBI HPI would optimize for legacy demo fixtures rather than **verifiable real-world unit-level deed & lease truth**.
- Mumbai provides statutory **IGR Index II** document traceability (`SRO/Year/DocumentNumber`), highest institutional B2B vendor density for both closed sale transactions (`Transaction`) and institutional/residential leases (`RentalObservation`), and clean separation between asking feeds and closed registered deeds.
