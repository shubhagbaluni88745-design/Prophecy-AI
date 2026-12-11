# PROPHECY AI — India City Data Source Research (Phase A)

**Research Date:** 2026-12-11 | **Scope:** All **89** registered Indian urban centres across **36 States & Union Territories** (plus 6 satellite NHB RESIDEX towns mapped to parent urban agglomerations)  
**Machine-Readable Matrix:** [`INDIA_CITY_DATA_SOURCE_MATRIX.csv`](file:///e:/Real%20Estate%20AI/Real-Estate-AI/INDIA_CITY_DATA_SOURCE_MATRIX.csv) | **Readiness Breakdown:** [`CITY_DATA_READINESS_REPORT.csv`](file:///e:/Real%20Estate%20AI/Real-Estate-AI/CITY_DATA_READINESS_REPORT.csv)

---

## 1. Authoritative Data Source Landscape & Coverage Reality

India does **not** have a single unified, free, open-access API covering locality-level residential asking prices, commercial real-estate transactions, plot rates, and monthly residential rents across all cities. Instead, verifiable data is fragmented across six institutional tiers with distinct access, licensing, and granularity boundaries:

| Source / Institution | Geographic Scope | Categories Covered | Granularity & Update Cadence | Access & Licensing | Acquired into `prophecy_dev.db` Today |
|---|---|---|---|---|---|
| **Reserve Bank of India (RBI DBIE HPI)** (`data.rbi.org.in/DBIE/`) | **All-India** aggregate + **18 cities** (19 DB rows: `Noida` + `Greater Noida` share Gautam Buddha Nagar) | Residential quarterly HPI (`2022-23 = 100`); Chennai HPI also includes commercial sample weightage | City-level aggregate quarterly index (not locality-level ₹/sqft) | Public statistical portal (RBI attribution required). Dynamic JS/SDMX UI — no public unauthenticated JSON REST endpoint; requires CSV/XLSX bulk workbook download | **4 All-India quarterly HPI points** (`Q2 FY26–Q2 FY27`, `is_synthetic=False`) imported in `market_indices`; `0` city-level HPI points ingested yet |
| **National Housing Bank (NHB RESIDEX)** (`residex.nhbonline.org.in`) | **50 Indian cities** (43 exact DB matches + `Visakhapatnam` [#50 in NHB list] + 6 satellite towns `Bhiwadi`, `Chakan`, `Mira-Bhayandar`, `Panvel`, `Bidhan Nagar`, `New Town Kolkata`) | **HPI @ Assessment Prices** (lender valuations) & **HPI @ Market Prices** (under-construction primary developer surveys), quarterly | City-level + select broad zone brackets (carpet ₹/sqft brackets, FY 2012-13 / 2017-18 / 2024-25 linked series) | Free public portal for viewing/exporting quarterly bulletins; no public JSON REST API (`adapter_only` bulk CSV/XLSX ingestion) | `0` city-quarter RESIDEX rows ingested yet (`nhb_residex_covered` metadata flags populated on `cities`) |
| **Ministry of Statistics (MoSPI)** (`mospi.gov.in`) | National + Urban / State-level CPI Housing baskets | **CPI Housing** (aggregate urban dwelling rent/maintenance index) | State/National macro index, monthly (`no locality Rs/month rental yields`) | Public Government Open Data / eSankhyiki exports | `0` CPI Housing rows ingested (`adapter_only`) |
| **Open Government Data (OGD) India** (`api.data.gov.in/resource/`) | National, State, and Smart City administrative datasets | Smart Cities OGD datasets, municipal demographics, public works (`no granular private deed sale prices or locality rents`) | Dataset-dependent JSON/CSV | **NDSAP — Government Open Data Licence - India**. Requires registered free `DATA_GOV_IN_API_KEY` | `0` records (`DATA_GOV_IN_API_KEY` unconfigured) |
| **State RERA Portals (28 States / UTs)** | Project & promoter registrations inside active RERA jurisdictions | Project master metadata, carpet-area inventory counts, promoter QPRs (`generally lacks resale prices & rental yields`) | Project/building level, updated quarterly (QPR) | Statutory public portals; **most lack open REST APIs** and enforce CAPTCHA / anti-bot / session gates (`ACCESS_RESTRICTED` — automated bypassing prohibited) | `0` RERA records ingested |
| **State Stamps & Registration (IGR / NGDRS)** | State-jurisdiction property deeds (`iSARITA MH`, `Kaveri KA`, `IGRSUP UP`, `DORIS DL`, `TNREGINET TN`, `Sampada MP`, `CARD AP`, `Garvi GJ`, `E-Panjiyan RJ`, `BhumiJankari BR`, `PEARL KL`, `WBRegistration`, `NGDRS`) | Registered sale deeds, ready-reckoner / circle rates, commercial & plot registrations | Parcel / sub-registrar office (SRO) level | Statutory public search portals, commonly behind CAPTCHA, paid search fees, or login/MOU requirements (`ACCESS_RESTRICTED`) | `0` verified registered transactions (`422` synthetic pilot txns in NCR only) |
| **MoHUA Metro, Smart Cities IUDX & PM Gati Shakti Public (UGI)** | **22** cities with verified Metro Rail rows + **68** Smart Cities + National highway/rail corridors | Transit stations/lines, public geospatial asset layers (`non-causal infrastructure context`) | City / corridor level | Open Government / Public Authority references & self-registration portal (`ugi.pmgatishakti.gov.in`, `iudx.org.in`) | **23 verified non-synthetic `infrastructure_projects`** (`is_synthetic=False`) imported across 22 cities |
| **LGD & Census of India 2011** | All **36 States/UTs**, **85 Districts**, **89 Cities/UAs** | Official administrative hierarchy, coordinates, Census 2011 populations | State / District / Statutory Town & UA | Public Government Reference | **36 States/UTs**, **85 Districts**, **89 Cities**, **32 State Census indicators** (`is_synthetic=False`) imported |
| **Licensed Real-Estate Portals & CRE Aggregators** | City & locality level (primarily Tier-1 & major Tier-2 cities) | Asking prices, unit property features (BHK/floor/age/parking), commercial office/retail prices & yields, residential/commercial ₹/month rentals | Property / locality listing level | **Commercial contract & API credentials required** (`LICENSED_SOURCE_REQUIRED`: `LICENSED_LISTINGS_API_URL`, `LICENSED_LISTINGS_API_KEY`) | `0` verified listings (`955` synthetic NCR pilot listings only) |

---

## 2. Exact Asset-Class Discovery Findings (Across All 89 Cities)

1. **Residential Property Prices:**
   - **43 DB cities** (`OFFICIAL_DATA_AVAILABLE`) have city-level aggregate residential indices published quarterly via **NHB RESIDEX** (`residex.nhbonline.org.in`) and/or **RBI HPI** (`data.rbi.org.in/DBIE/`) (`RBI HPI` covers 19 DB cities via its 18-city basket).
   - **46 DB cities** (`LICENSED_SOURCE_REQUIRED`, incl. Tier-2/3 hubs & smaller capitals such as `Shimla`, `Siliguri`, `Solapur`, `Sri Vijaya Puram`, `Srinagar`, `Leh`, `Gangtok`, `Itanagar`) have **no public city-level residential price index** and depend on either authorized State RERA/IGR circle-rate extracts or commercial listing APIs.
   - **Catalog Discrepancy Flagged:** `Visakhapatnam` (`city_id=25`) appears in NHB's official 50-city RESIDEX list but currently carries `nhb_residex_covered=False` in `prophecy_dev.db` (`national_catalog.py`), which should be reconciled during Phase D.
2. **Commercial Property Prices:**
   - **1 city (`Chennai`) — `PARTIAL_COVERAGE`:** RBI DBIE HPI notes Chennai's sample incorporates commercial property weightage alongside residential, but does not isolate commercial ₹/sqft or office cap rates.
   - **88 cities — `LICENSED_SOURCE_REQUIRED`:** Neither MoSPI, NHB RESIDEX, nor RBI publishes a dedicated commercial office/retail property price series; coverage requires commercial IGR extracts or institutional CRE research partners.
3. **Plot and Land Prices:**
   - State Registration/Stamps departments publish guideline values / circle rates / ready-reckoner rates per revenue village/survey (`ACCESS_RESTRICTED`), while locality asking plot prices per sq.ft/sq.yd require licensed listing APIs (`LICENSED_SOURCE_REQUIRED`). Currently **0** verified plot records exist in `prophecy_dev.db`.
4. **Registered Property Transactions:**
   - **84 cities — `ACCESS_RESTRICTED`:** Covered by state IGR portals (`iSARITA`, `Kaveri`, `IGRSUP`, `DORIS`, `TNREGINET`, `Sampada`, `Garvi`, `CARD`, `Dharani/Bhu Bharati`, `E-Panjiyan`, `BhumiJankari`, `PEARL`, `WBRegistration`, `NGDRS`) which require CAPTCHA/session/paid-search or formal data-sharing agreements.
   - **5 cities (`Itanagar`, `Shillong`, `Kohima`, `Gangtok`, `Kavaratti`) — `PENDING_VERIFICATION`:** State/UT public digital deed-search coverage requires official department verification.
5. **Rentals & Rental Yields:**
   - **89 / 89 cities — `LICENSED_SOURCE_REQUIRED`:** MoSPI publishes macro CPI Housing (urban rental index), not locality-wise ₹/month asking rents, verified lease registrations (e.g., Maharashtra e-Registration Leave & License fees-gated lookup), or property yields.
6. **Historical Market Observations:**
   - **43 cities (`OFFICIAL_DATA_AVAILABLE`):** Multi-year quarterly index depth exists externally at NHB RESIDEX / RBI HPI (city-aggregate only; requires Phase D bulk CSV/XLSX import).
   - **46 cities (`NO_SOURCE_IDENTIFIED`):** No public multi-year residential price time series exists without commercial licensing or State IGR historical deed archives.
7. **Infrastructure & Economic Indicators:**
   - **74 cities — `VERIFIED_SOURCE_AVAILABLE`** (MoHUA operational/approved Metro Rail networks already imported for **22** cities + **68** Smart Cities / IUDX / OGD feeds).
   - **15 cities — `PARTIAL_COVERAGE`** (PM Gati Shakti Public UGI national highway/rail GIS layers via self-registration portal + Census 2011 / LGD metadata).

---

## 3. Summary of Actual Data Currently Downloaded & Validated vs. Identified

| Dataset | Status in `prophecy_dev.db` | Geographic Coverage | Synthetic Flag |
|---|---|---|---|
| **Geographic Master (`states`, `districts`, `cities`)** | **Imported & Validated** | 36 States/UTs, 85 Districts, 89 Cities | `False` (`is_union_territory`, LGD, Census 2011) |
| **RBI All-India Quarterly HPI (`market_indices`)** | **Imported & Validated** (`4` quarters FY26–FY27) | All-India aggregate only (`city_id=NULL`) | `False` |
| **MoHUA Metro Reference (`infrastructure_projects`)** | **Imported & Validated** (`23` projects) | 22 cities (`5` NCR + `17` non-NCR) | `False` |
| **Census 2011 State Population (`economic_indicators`)** | **Imported & Validated** (`32` States/UTs) | State/UT demographic baseline (`2011-03-01`) | `False` |
| **Verified Property Listings / Registered Txns / Rentals** | **0 records acquired** | **0 / 89 cities** | N/A (955 NCR listings & 422 txns are strictly `is_synthetic=True`) |
| **Verified Locality Price Histories** | **0 records acquired** | **0 / 89 cities** | N/A (42m NCR & 8m Mumbai/Pune/BLR obs are strictly `is_synthetic=True`) |
