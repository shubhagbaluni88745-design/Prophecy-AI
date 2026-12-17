# PROPHECY AI — Phase D3.7 Source Activation Report

**Date:** 2026-12-17  
**Baseline:** Branch `main`, commit `a1efc05` (with D3 preservation), Alembic `e5f6a7b8c9d0`

---

| Priority | Source | Official Portal / Docs | Access Paths Evaluated | Activation Status | Records Acquired in D3.7 | Blocker / Notes |
|---|---|---|---|---|---|---|
| **Priority 1** | `data_gov_in` (OGD India) | `https://data.gov.in/`, `https://data.gov.in/help` | REST API (`DataGovInConnector.fetch` w/ `offset` & error taxonomy) + Manual JSON/CSV staging (`data/raw/data_gov_in/`) | **`blocked_missing_credentials`** | 0 | `DATA_GOV_IN_API_KEY` is unset; key registration required on `data.gov.in` + target Resource UUID selection |
| **Priority 2** | `mospi` (eSankhyiki) | `https://esankhyiki.mospi.gov.in/`, `WPI API User Manual.pdf` | Dual paths implemented cleanly: **(A)** Public CSV/XLSX/JSON download ingestion (`MOSPIConnector.fetch` — no token needed) + **(B)** Authenticated REST (`MOSPIConnector.fetch_api` using `MOSPI_API_TOKEN`) | **Manual path operational** (`no_relevant_records` — `data/raw/mospi/` empty); API path **`blocked_missing_credentials`** | 0 live files placed | Under Base 2012=100, Rural Housing is not compiled (Urban & Combined only); outbound sandbox HTTP blocked (`403`) |
| **Priority 3** | `rbi_dbie` (RBI DBIE & Press Releases) | `https://data.rbi.org.in/DBIE/`, `https://www.rbi.org.in/` | National aggregate HPI validated (`4` rows `Q2:2025-26`..`Q2:2026-27`, `city_id=NULL`); City 18-city manual XLSX/CSV/JSON import workflow active (`data/raw/rbi/`) | **National active** (4 rows verified); City HPI **`blocked_access_restricted`** | 4 historical All-India quarters already present (0 new city rows placed) | DBIE uses interactive SPA exports; outbound sandbox HTTP `403` |
| **Priority 4** | Commercial Providers (`licensed_listings_api`) | See [PHASE_D3_7_PROVIDER_EVALUATION.md](file:///e:/Real%20Estate%20AI/Real-Estate-AI/PHASE_D3_7_PROVIDER_EVALUATION.md) | Evaluated CRE Matrix, PropEquity, Square Yards, Housing.com/PropTiger, Magicbricks/99acres; safe adapter `LicensedListingsConnector` | **`blocked_missing_credentials` / `blocked_licence_review`** | 0 | Requires executed B2B contract (`LICENSED_LISTINGS_API_URL`, `LICENSED_LISTINGS_API_KEY`); no web scraping performed |
| **Priority 5** | `nhb_residex` & `up_rera` | `https://nhb.org.in/`, `https://www.up-rera.in/` | Licence gate & portal policy inspection | **`blocked_licence_review`** (NHB) / **`blocked_access_restricted`** (RERA) | 0 | NHB IP notice prohibits unauthorized redistribution; State RERA uses CAPTCHA/session controls |
