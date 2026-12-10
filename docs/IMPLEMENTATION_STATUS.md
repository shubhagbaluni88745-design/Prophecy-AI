# PROPHECY AI — Current Implementation Status (Milestone 0 Audit)

**Audit Date:** 2026-12-10  
**Git HEAD:** `7c976d0` (`feat: add LeafletMap component with street and satellite layer switcher and tests`)  
**Uncommitted Working Tree Changes (Preserved):**
- Modified: `frontend/src/components/LeafletMap.tsx`, `frontend/src/index.css`, `frontend/src/testSetup.ts`, `frontend/tsconfig.tsbuildinfo`
- Untracked: `frontend/src/components/LeafletMap.test.tsx`

---

## 1. Functional Inventory & Status

| Module / Capability | Status | Verified State in Codebase | Synthetic Data Dependency | Remaining Gaps for Multi-City Scale |
|---|---|---|---|---|
| **Geography (`State → City → Locality`)** | **COMPLETE (M1)** | **16 states/UTs**, **27 cities** (Groups A: 7 NCR, B: 8 Metros, C: 12 Tier-2), and **23 localities** seeded with standardized availability statuses, `region`, `city_group`, `forecast_available`, `last_data_update_at`, and `/api/v1/market/cities` filtering. | Pilot NCR localities flagged `demonstration_data_only`; 3 metros `partial_data_available`; 19 cities `data_collection_pending`. | No fake localities or market statistics generated for pending cities; real feeds pending Milestone 10. |
| **Database & Migrations** | **PARTIAL (M1 updated)** | 22 SQLAlchemy tables + Alembic migrations (`ae292b550e0e`, `25179cb51965`) verified on SQLite; `boundary_geojson` & `property_segment` columns added. | Contains synthetic demo rows (`is_synthetic=True`). | PostgreSQL + PostGIS Docker stack unverified locally (Docker daemon stopped); user watchlist/saved-locality tables planned for Milestone 9. |
| **Locality Explorer & Map** | **PARTIAL** | OpenStreetMap Street + Esri Satellite switcher, markers, infra buffers, popups, tile error banner verified via Vitest (`2/2`) & `vite build`. | Markers & medians in NCR come from `synthetic_demo`. | Lacks searchable state/region city selector, city switch fly-to, synchronized map filters (residential/commercial, price, infra), GeoJSON boundary data, heatmaps, and live Chrome visual check. |
| **Market Intelligence & Comparison** | **PARTIAL** | `/market/overview`, `/market/trends` (asking vs registered separated), `/market/compare` verified via pytest. | `3,320` monthly observations & `70` index rows are `synthetic_demo`. | UI comparison currently limited to 2 localities in Market Intelligence; needs dedicated 3-locality cross-city comparison with rental yield & comparability flags. |
| **Property Valuation (Engine A)** | **PARTIAL** | Chronological 80/20 training (Ridge, RF, XGBoost, LightGBM), MLflow logging, SHAP & 80% intervals verified (`LightGBMValuation` promoted). | Trained on `757` synthetic NCR listings. | Applies single NCR model fallback to other cities via global median; needs city-aware gating/refusal for unmodeled cities; `CatBoost` absent on Py3.14; `prediction_evaluations` unpopulated. |
| **Market Forecasting (Engine B)** | **PARTIAL** | ETS, SARIMAX, XGBoost Lag + rolling-origin backtest + strict `insufficient_data` gate (Mumbai 8m refused, Noida 12m passes). | Historical series are `synthetic_demo`. | Needs LightGBM lag model, macro exogenous features, and city-level `forecast_unavailable` status indicators. |
| **AI Research Assistant** | **PARTIAL** | 10 backend tools, Pydantic schema, prompt-injection neutralization, transaction refusal verified via pytest. | Tool outputs read synthetic NCR data; offline template synthesis active. | Multi-turn `session_id` memory not re-read; saved sessions UI missing; optional LLM synthesis unverified without `LLM_API_KEY`. |
| **Market Surveillance & Anomalies (Engine C/D)** | **PARTIAL** | Isolation Forest + Z-score + QoQ change-point + volume + staleness (`21` anomalies) + PSI drift (`model-health`) verified. | Computed on synthetic NCR listings/observations. | Missing spatial clustering detector, news sentiment scoring, trend classification, and per-geography evaluation breakdown. |
| **Data Ingestion & Sources** | **PARTIAL / BLOCKED** | Normalization, quarantine (`3` bad rows logged), deduplication (`8` duplicates) work; 7 external connectors honestly report `adapter_only` / `auth_required` / `configured_ready`. | Synthetic generator provides pilot data. | Missing RBI DBIE / NHB RESIDEX CSV/XLSX bulk parsers; `DataGovIn` & `LicensedListings` lack keys; `NewsRSSConnector` not yet synced live. |
| **Backend API & Security** | **PARTIAL** | 25+ endpoints under `/api/v1`, JWT auth, RBAC (`401`/`403`), XSS sanitization, live Uvicorn `/health` verified. | Demo accounts seeded for local dev. | `POST /auth/refresh` uses query param; `GET /alerts` unscoped; `429` rate limit disabled in `tests/conftest.py`. |
| **Worker & Automation** | **UNVERIFIED** | `monitoring/worker.py` (APScheduler) and `evaluate_alert_rules` exist (`1` notification generated during seed). | Evaluates synthetic observations. | Standalone worker daemon and scheduled job functions have no automated tests. |
| **Frontend UX & Build** | **PARTIAL** | 12 modules build cleanly (`tsc -b && vite build`) and pass 2 Vitest suites. | Displays `SYNTHETIC DEMO` badges. | `825.61 kB` main bundle (>500 kB Vite warning); lacks Registration UI, PDF reports, saved watchlists, PIN search, and live-browser E2E tests. |

---

## 2. Identified Technical Debt & Known Workspace Issues

1. **`README.md` Merge Conflict Markers:** Commit `ffbe0f0` left `<<<<<<< HEAD` / `=======` / `>>>>>>> 2a711e8` markers inside `README.md`.
2. **Test Artifact Pollution:** `tests/conftest.py` writes `.joblib` artifacts into `models/artifacts/` and leaves `test_mlflow.db` in root on Windows teardown.
3. **Host Limitations:** Docker Desktop engine is not running locally; Chrome remote debugging is disabled (`DevToolsActivePort` missing).

---

## 3. Data Transparency Summary

- **Real / Curated Reference Data Currently in DB:** 6 Delhi NCR infrastructure projects (`curated_public_reference`), 1 system notice in `news_articles`.
- **Synthetic Demonstration Data Currently in DB:** All `3,320` `market_observations`, `955` `property_listings`, `450` `transactions`, `70` `market_indices`, and `economic_indicators` (`is_synthetic=True`, `data_origin="synthetic_demo"`).
- **External Live APIs:** None actively connected without credentials/bulk files; all statuses are reported honestly in `/api/v1/system/data-health`.
