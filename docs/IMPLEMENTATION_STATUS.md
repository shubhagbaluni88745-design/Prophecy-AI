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
| **Locality Explorer & Map** | **COMPLETE (M2)** | Searchable 27-city selector (`CitySelector.tsx`), region/state grouping, honest availability badges, city-switch map navigation (`focusCenter`), synchronized segment/category/price/infra/growth filters, enriched locality detail panel (separated asking vs registered & unavailable rental indicator), and preserved OSM Street / Esri Satellite switcher verified via Vitest (`3/3`) & integration tests (`18/18` pytest). | Markers & medians in NCR come from `synthetic_demo`. | Authoritative GeoJSON boundaries are `null` until ingested; heatmaps & facility layers belong to Milestone 8. |
| **Market Intelligence & Comparison** | **COMPLETE (M3)** | `/market/overview`, `/market/trends` (asking vs registered separated), upgraded `/market/compare` (up to 3 cross-city localities, uniqueness check, aligned historical chart, Haversine infra access, comparability warnings, evidence-based differences with `overall_ranking_applied=false`) + [LocalityComparisonModule.tsx](file:///e:/Real%20Estate%20AI/Real-Estate-AI/frontend/src/modules/LocalityComparisonModule.tsx) wired with Explorer `+ Compare`. | `3,320` monthly observations & `70` index rows are `synthetic_demo`. | Rental yield explicitly reported unavailable until verified rental feed is integrated. |
| **Property Valuation (Engine A)** | **COMPLETE (M4)** | Chronological 80/20 training (Ridge baseline, RandomForest, XGBoost, LightGBM), MLflow tracking, per-city & per-property-type holdout metrics, strict city-aware & segment/type gating (refuses unmodeled cities & unsupported types like `plot`/`commercial`), conformal 80% intervals, SHAP explanations with non-causation disclaimers, `GET /api/v1/property/coverage`, and upgraded UI. | Trained on `757` synthetic NCR listings (`5` modeled NCR cities). | `CatBoost` absent on Py3.14 (supported in Py3.12 Docker); `prediction_evaluations` realized-outcome loop planned for Milestone 8/10; non-NCR cities gated until verified data is ingested. |
| **Market Forecasting (Engine B)** | **COMPLETE (M5)** | Rolling-origin backtested `NaiveDriftBaseline` vs `HoltWintersETS`, `ARIMABaseline` (SARIMAX), & `XGBoostTimeSeries` with `MAE`/`RMSE`/`MAPE`/`WAPE`/directional accuracy, segment filtering (`residential`/`commercial`), gap & staleness detection, 27-city coverage endpoint (`/market/forecast/coverage`), per-geography/horizon `ModelEvaluation` persistence, strict `unavailable` gating, and upgraded interactive UI. | Trained/evaluated on 42-month `synthetic_demo` NCR series; Mumbai/Pune/Bengaluru (`8m`) & commercial/pending cities explicitly gated `unavailable`. | Analytical `1.2816 * std * sqrt(h)` 80% intervals (conformal horizon calibration & macro exogenous feeds remain for Milestones 8/10). |
| **AI Research Assistant** | **COMPLETE (M6)** | 12 Pydantic-validated allowlisted backend tools (including 27-city search, cross-city/locality comparison, city-aware valuation/forecast, infra/news, & freshness), `session_id` multi-turn context resolution, `GET /agent/tools` & `GET /agent/sessions/{session_id}`, OpenAI/Gemini tool-calling loop with automatic deterministic fallback, anti-injection & secret redaction guards, and upgraded citations/session UI. | Tool outputs read synthetic NCR data; deterministic synthesis runs offline when `LLM_API_KEY` is unset. | Live OpenAI/Gemini API execution depends on setting `LLM_PROVIDER` + `LLM_API_KEY`; verified via mocked LLM tool/failure resilience tests. |
| **Market Surveillance & Anomalies (Engine C/D)** | **COMPLETE (M7)** | Multi-detector Engine C (`IsolationForest+RobustMADZScore`, `DeduplicationMatcher`, `DBSCANSpatialCluster`, historical `ChangePointQoQThreshold`, `ListingVolumeDeviationDetector`, `AskingRegisteredSpreadChecker`, `FreshnessMonitor`) + `ModelRegistry`/`ModelEvaluation` cohort validation, emerging trend classification, neighbour divergence, non-causal infra proximity (`GET /surveillance/intelligence`), `[DEMO SIGNAL]` alerts, audited anomaly acknowledge/dismiss, AI tool integration, and upgraded UI. | Computed & benchmarked on synthetic NCR listings/observations; `[DEMO SIGNAL]` prefix attached to synthetic alerts. | Live verified news sentiment & multi-city ground-truth feed calibration require real ingested portals (Milestone 10). |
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
