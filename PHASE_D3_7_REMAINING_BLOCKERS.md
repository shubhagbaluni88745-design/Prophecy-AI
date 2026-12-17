# PROPHECY AI — Phase D3.7 Remaining Blockers & Action Plan

**Generated:** 2026-12-17

---

1. **`DATA_GOV_IN_API_KEY` Unset (`blocked_missing_credentials`):** Automated REST queries to `api.data.gov.in` remain disabled safely until you register an OGD key in `.env` and select target housing Resource UUIDs.
2. **`MOSPI_API_TOKEN` Unset & Outbound Proxy Block (`blocked_missing_credentials` / `HTTP 403`):** Programmatic REST pulls from `api.mospi.gov.in/api/cpi/getCPIIndex` require signup + token in `.env` (or manual browser downloads placed in `data/raw/mospi/` via the new D3.7 public CSV/XLSX/JSON workflow).
3. **RBI DBIE Portal Access (`blocked_access_restricted`):** City-level 18-city HPI Excel/CSV files require interactive export from `https://data.rbi.org.in/DBIE/` into `data/raw/rbi/` followed by `manual_import`.
4. **NHB RESIDEX Legal Terms (`blocked_licence_review`):** Remains intentionally locked (`approved_for_ingestion=False`) until explicit NHB written permission / redistribution review clears.
5. **Commercial Listings, Transactions & Rentals (`blocked_missing_credentials` / `blocked_licence_review`):** `0` verified listings/transactions/rentals acquired until an enterprise contract (CRE Matrix / PropEquity / Square Yards / Housing.com) supplies `LICENSED_LISTINGS_API_URL` & `LICENSED_LISTINGS_API_KEY`.
6. **State RERA Portals (`blocked_access_restricted`):** CAPTCHA/anti-bot controls prevent automated retrieval; manual or authorized extracts only.
7. **Binary `.xls` Support & PostgreSQL CI:** Legacy binary BIFF `.xls` requires `.xlsx`/`.csv` conversion without `xlrd`; PostgreSQL/PostGIS tests remain skipped locally (`TEST_POSTGRES_URL` unset) and must run in CI or Docker with PostGIS.
