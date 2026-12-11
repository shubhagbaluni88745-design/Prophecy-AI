# PROPHECY AI — National Data Ingestion Architecture (Phase C Blueprint)

**Prepared Against Repository State:** `prophecy_dev.db` (Alembic `a1b2c3d4e5f6`) | **Phase Gate Status:** Architecture Designed — Pending Approval Before Bulk Connector Execution

---

## 1. Existing Infrastructure Audit & Reuse Inventory

| Existing Component | Location | Current Capability | Gaps Identified for 89-City India Expansion |
|---|---|---|---|
| **HTTP / SSRF Connector Base** | [`data_engine/connectors/base.py`](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/connectors/base.py) | `validate_external_url()` SSRF guard, `robots.txt` check, rate-limiting (`1.0s`), retries | Needs structured CSV/XLSX file-drop ingestion helper (`local_bulk_adapter`) with SHA-256 file checksum deduplication so RBI/NHB/MoSPI bulk workbooks log provenance identically to HTTP connectors |
| **Indian Source Connectors** | [`data_engine/connectors/indian_sources.py`](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/connectors/indian_sources.py) | 7 connectors registered (`RBIDbieConnector`, `NHBResidexConnector`, `UPReraConnector`, `DataGovInConnector`, `MOSPIConnector`, `LicensedListingsConnector`, `NewsRSSConnector`) | `RBIDbie`, `NHBResidex`, `MOSPI`, and `UPRera` return `adapter_only` stubs; no parser yet for NHB RESIDEX / RBI HPI workbooks, state RERA extracts, or licensed rental feeds |
| **Ingestion Orchestrator** | [`data_engine/pipeline/ingestion_service.py`](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/ingestion_service.py) | Creates `IngestionRun`, updates `DataSource.last_checked_at` / `last_success_at`, persists `NewsRSSConnector` articles | `run_connector_sync()` currently routes ONLY `NewsRSSConnector` records to DB tables; does not route `PropertyListing`, `Transaction`, `MarketObservation`, or `MarketIndex` payloads through normalizer/validator/deduplicator |
| **Normalizer, Validator & Deduplicator** | [`normalizer.py`](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/normalizer.py), [`validator.py`](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/validator.py), [`deduplicator.py`](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/deduplicator.py) | Normalizes units (`sqft`/`sqm`/`sqyd`/`acre`/`hectare`/`sq_m`), validates INR ranges & carpet <= built-up, computes SHA-256 `record_hash`, logs `DataQualityResult` | Needs Indian numeric/area extensions (`Crore`/`Lakh`, `cent`/`gunta`/`bigha` regional unit tables where verified), rental yield/rent-range rules (`price_per_sqft_rent_inr`), and explicit quarantine persistence table |
| **Provenance & Trust Reporting** | [`data_engine/pipeline/trust_report.py`](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/trust_report.py) | Computes 5-dimension Data Trust Scorecard, distinguishes `synthetic_demo` (`0/30` verification penalty), checks 90-day freshness | Needs explicit category rows for `rental_asking`, `rental_transactions`, `commercial_prices`, and `plot_land` alongside asking & registered sales |
| **ORM & Migrations** | [`backend/app/db/models.py`](file:///e:/Real%20Estate%20AI/Real-Estate-AI/backend/app/db/models.py) & `backend/alembic/versions/` | Alembic head `a1b2c3d4e5f6` has `states`, `districts`, `cities`, `localities`, `data_sources`, `ingestion_runs`, `data_quality_results`, `property_listings`, `transactions`, `market_observations`, `market_indices`, `economic_indicators`, `infrastructure_projects` | Missing dedicated fields on observation/transaction tables for `currency` (`INR`), `area_unit` (`sqft`), `publication_date`, `source_reference`, `license_classification`, `is_verified`, plus separate `rental_observations` (or strict `observation_type` partitioning) & `quarantined_records` table |

---

## 2. Target Scalable National Ingestion Pipeline Architecture

```
  [External Verified Sources]
   ├─ Track 1: Authorized Bulk Downloads (RBI DBIE XLSX/CSV, NHB RESIDEX CSV/XLSX, MoSPI eSankhyiki)
   ├─ Track 2: Credentialed APIs (data.gov.in OGD w/ DATA_GOV_IN_API_KEY, Licensed Listings/Rent/CRE API)
   ├─ Track 3: Authorized Government / Regulatory Extracts (RERA QPR CSVs, IGR Circle Rates / NGDRS)
   └─ Track 4: Permitted Geospatial & News Feeds (PM Gati Shakti UGI, IUDX, RSS Feeds)
          │
          ▼  (SSRF Check + Robots Check + Credential Check + Raw Snapshot Hash)
  [1. Raw Landing & Checksum Layer]  (data/raw/<source_slug>/<YYYY-MM-DD>_<sha256>.*)
          │
          ▼
  [2. Schema Validation & Unit Normalization]
   - Validate required fields against Pydantic per-source contract
   - Normalize currency -> INR (Lakh = 1e5, Crore = 1e7) and area -> sqft
   - Map State -> District -> City ID -> Locality ID (never auto-invent unknown coordinates)
          │
          ├──► Invalid / Missing Required Fields / Extreme Outlier ──► [Quarantine Log + DataQualityResult]
          │
          ▼
  [3. Deduplication & Provenance Enrichment]
   - Compute canonical SHA-256 record_hash + fuzzy area/price near-dup window
   - Attach: source_id, source_reference, license_classification, observation_date,
     publication_date, ingestion_timestamp, verification_status, data_origin, is_synthetic=False
          │
          ▼
  [4. Strict 7-Bucket Persistence Layer (Never Mixed Into One Price Series)]
   1. Asking Prices              -> property_listings + market_observations(observation_type="asking_price")
   2. Registered Transactions    -> transactions      + market_observations(observation_type="registered_transaction")
   3. Rental Asking Prices       -> market_observations(observation_type="rental_asking") + listing rent table
   4. Verified Rental Leases     -> market_observations(observation_type="rental_registered")
   5. Official Market Indices    -> market_indices (RBI HPI / NHB RESIDEX — never converted to unit Rs/sqft)
   6. Model Estimates            -> predictions (valuation point estimate + conformal bounds)
   7. Market Forecasts           -> predictions (forecast horizon points + backtest metrics)
```

---

## 3. Mandatory Record Provenance Contract (All Non-Synthetic Ingestion)

Every ingested price, transaction, rental, or index row MUST populate:
- `source_id` (FK → `data_sources.id`)
- `city_id` (FK → `cities.id`) and `locality_id` (FK → `localities.id`, nullable **only** for city-level `MarketIndex` / `InfrastructureProject`)
- `property_segment` (`residential` | `commercial`) and `property_category` (`apartment` | `builder_floor` | `independent_house` | `villa` | `plot` | `office` | `retail` | `warehouse`)
- `observation_type` (`asking_price` | `registered_transaction` | `rental_asking` | `rental_registered` | `market_index`)
- `price_inr` and `price_per_sqft_inr` (`currency = 'INR'`, `measurement_unit = 'sqft'`)
- `observation_date` (period / event date — **never** overwritten by `ingestion_timestamp`)
- `publication_date` (when authority/partner published the record)
- `ingestion_timestamp` (UTC timestamp recorded by `IngestionRun`)
- `source_reference` (bulletin ID / resource_id / portal URL / SHA-256 filename)
- `verification_status` (`verified_official` | `verified_licensed` | `partial_unverified` | `synthetic_demo`)
- `data_origin` (explicit source tag, e.g., `nhb_residex_bulletin`, `rbi_dbie_hpi`, `maharera_qpr`, `licensed_partner_feed`)
- `is_synthetic` (`False` for all imported real records; `True` strictly isolated to pilot baseline)
- `license_classification` (`open_gov_ndsap` | `public_authority_attribution` | `commercial_licensed` | `restricted_extract`)

---

## 4. Schema Migration Plan Required Before Phase D Execution

1. **Extend Provenance Columns (Reversible Alembic Migration building on `a1b2c3d4e5f6`):**
   - Add `currency` (`INR`), `measurement_unit` (`sqft`), `publication_date`, `source_reference`, `verification_status`, and `license_classification` to `property_listings`, `transactions`, `market_observations`, and `market_indices` (preserving existing rows cleanly via nullable / safe defaults).
   - Update `MarketObservation.observation_type` validation constraints cleanly to partition `asking_price`, `registered_transaction`, `rental_asking`, and `rental_registered`.
   - Add `quarantined_records` table (or link raw rejected payloads cleanly from `DataQualityResult`) so invalid rows never silently drop without auditability.
2. **Locality Master Expansion Rules (Phase E):**
   - Import locality coordinates/PIN codes strictly from verified postal (`data.gov.in` All-India PIN Code Directory with lat/lon where verified), municipal ward GIS, or RERA project coordinates — never fabricate polygon boundaries or centroid coordinates.
   - Preserve all existing `cities.id` (`1..89`) and `localities.id` (`1..23`) when adding localities or Tier-3 towns (`Bhiwadi`, `Panvel`, `Chakan`, `Bidhan Nagar`, `New Town Kolkata`, `Mira-Bhayandar`, plus fixing `Visakhapatnam.nhb_residex_covered = True`).

---

## 5. Required Credentials & Approved-Scope Recommendation for Phase D

No credentials should be invented or hardcoded. To unlock live API ingestion in Phase D:
- **`DATA_GOV_IN_API_KEY`**: Free NDSAP API key from `data.gov.in` (unlocks OGD PIN-code / Smart City / municipal datasets).
- **`LICENSED_LISTINGS_API_URL` & `LICENSED_LISTINGS_API_KEY`**: Commercial partner feed required for unit-level residential/commercial asking prices, plot listings, and ₹/month rental data.
- **Official Bulk Workbook Path (`data/raw/rbi/`, `data/raw/nhb/`, `data/raw/mospi/`)**: Approved offline/scheduled parser adapters for official downloaded RBI DBIE HPI (18 cities), NHB RESIDEX (50 cities), and MoSPI CPI Housing files — zero scraping, full attribution.
- **Blocked Until Authorized Extract / MOU:** State RERA CAPTCHA-protected portals and State IGR / NGDRS deed portals (`ACCESS_RESTRICTED` — never bypassed or scraped against ToS).
