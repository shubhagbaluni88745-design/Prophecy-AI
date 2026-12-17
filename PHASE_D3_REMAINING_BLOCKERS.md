# PROPHECY AI — Phase D3 Remaining Blockers & Legitimate Next Actions

**Generated:** 2026-12-17

---

| Blocked Source / Dataset | Category | What Was Attempted | Exact Blocker | Credential / Permission Required | Legitimate Next Action Required from Owner |
|---|---|---|---|---|---|
| `rbi_dbie_hpi_18_cities` | Official Regulator HPI | Local directory scan (`data/raw/rbi/` empty) + HTTP `HEAD` check | Sandboxed HTTP returns `HTTP 403`; DBIE portal (`#/dbie/home`) is an interactive JS SPA | Manual browser export or network-permitted host download | Export city-level XLSX/CSV manually from `https://data.rbi.org.in/DBIE/` (`Statistics > Real Sector > Prices & Wages`) into `data/raw/rbi/` and trigger `POST /api/v1/system/d3/backfill` |
| `nhb_residex_50_cities` | Official Housing Bank Index | Registry licence gate + D3 backfill dry check | NHB Terms & Copyright Disclaimer prohibit unauthorized reproduction/commercial distribution; blocked with `licence_review_required` (`approved_for_ingestion=False`) | Formal NHB permission or written redistribution clearance | Obtain written NHB clarification/permission if institutional deployment redistributes indices; until approved, keep disabled from serving tables |
| `mospi_cpi_housing_urban_combined` | Macro Housing CPI | Token check + directory scan (`data/raw/mospi/` empty) + HTTP `HEAD` check | `MOSPI_API_TOKEN` unset; `api.mospi.gov.in` requires signup + 15-min bearer token & outbound HTTP returns `HTTP 403`; Rural Housing excluded under Base 2012=100 | Free eSankhyiki API signup token (`MOSPI_API_TOKEN`) or manual CSV/XLS download | Register at `esankhyiki.mospi.gov.in` / set `MOSPI_API_TOKEN` outside sandbox or place CSV/XLS files in `data/raw/mospi/` |
| `data_gov_in_pmay_urban_housing` | OGD Open Gov API | Credential presence check & D3 backfill gate | `DATA_GOV_IN_API_KEY` is unset (`False`); Resource UUID selection needed | Free OGD API key (`DATA_GOV_IN_API_KEY`) under GODL-India | Register at `https://data.gov.in/` My Account, set `DATA_GOV_IN_API_KEY` in `.env`, and supply verified OGD Resource UUIDs |
| `state_rera_project_registry` | Regulatory RERA Portals | Portal health check | Protected by interactive CAPTCHAs, session tokens & anti-bot controls; no public bulk API | Official RERA bulk API / open data dump release | Do NOT scrape; ingest only if state authority releases signed public extracts |
| `licensed_residential_listings_and_rentals` | Commercial Property & Rental Feed | Credential & contract check | `LICENSED_LISTINGS_API_URL` and `LICENSED_LISTINGS_API_KEY` unset; `license_status='unverified'` | Executed commercial partner data agreement & bearer key | Contract an authorized Indian property/rental data provider and set `LICENSED_LISTINGS_API_URL` + `LICENSED_LISTINGS_API_KEY` |
