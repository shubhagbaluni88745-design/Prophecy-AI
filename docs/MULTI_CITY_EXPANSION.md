# PROPHECY AI — India Multi-City Expansion Plan & Architecture

**Created:** 2026-12-10  
**Scope:** Evolving the existing Delhi NCR pilot architecture into an India-wide, transparent, multi-city real-estate intelligence platform without replacing working modules.

---

## 1. Existing Architecture Assessment

- **Database Schema (`backend/app/db/models.py`):** Already models `State → City → Locality → Property`, with unique constraints `uq_city_state_name` and `uq_locality_city_name`, plus separated tables for `property_listings` (asking), `transactions` (registered), `market_observations`, `market_indices`, `infrastructure_projects`, `predictions`, `model_registry`, `model_evaluations`, `data_sources`, `alerts`, and `users`.
- **Current Seed Coverage (`data_engine/geography/india_geo.py`):**
  - **8 States/UTs:** Delhi (NCT), Uttar Pradesh, Haryana, Maharashtra, Karnataka, Telangana, Tamil Nadu, Rajasthan.
  - **12 Cities:** 5 NCR pilot (`Delhi`, `Noida`, `Greater Noida`, `Ghaziabad`, `Gurugram`) + 7 expansion (`Mumbai`, `Pune`, `Bengaluru`, `Hyderabad`, `Chennai`, `Jaipur`, `Lucknow`).
  - **23 Localities:** 19 NCR `synthetic_demo` localities (42 months synthetic history) + 4 sparse `insufficient_data` expansion placeholders (`Bandra West`, `Thane West`, `Baner`, `Whitefield`).
- **Frontend Map (`frontend/src/components/LeafletMap.tsx`):** Working OpenStreetMap Street View + Esri World Imagery Satellite View switcher, locality circle markers, infrastructure buffer circles & markers, popups, optional `boundaryGeoJson` support, and tile-error handling.

---

## 2. Target 27-City India Expansion Matrix

Cities are grouped by rollout phase and region. Every city carries an explicit `data_availability_status`, `forecast_status`, `data_coverage_score`, and `last_updated_at` timestamp — **never** implying full operational coverage where data is missing.

### Group A — Delhi NCR (7 Cities)
| City | State / UT | Region | Current Status | Target Expansion Action |
|---|---|---|---|---|
| Delhi | Delhi (NCT) | North | Seeded (`pilot_synthetic`, 5 localities) | Retain pilot synthetic baseline; label clearly until live sources replace |
| Noida | Uttar Pradesh | North | Seeded (`pilot_synthetic`, 4 localities) | Retain pilot synthetic baseline |
| Greater Noida | Uttar Pradesh | North | Seeded (`pilot_synthetic`, 3 localities) | Retain pilot synthetic baseline |
| Ghaziabad | Uttar Pradesh | North | Seeded (`pilot_synthetic`, 3 localities) | Retain pilot synthetic baseline |
| Gurugram | Haryana | North | Seeded (`pilot_synthetic`, 4 localities) | Retain pilot synthetic baseline |
| **Faridabad** | Haryana | North | **Missing** | Add city centroid & `data_collection_pending` status |
| **Meerut** | Uttar Pradesh | North | **Missing** | Add city centroid & `data_collection_pending` status |

### Group B — Major Metropolitan Cities (8 Cities)
| City | State / UT | Region | Current Status | Target Expansion Action |
|---|---|---|---|---|
| Mumbai | Maharashtra | West | Seeded (`expansion_limited`, 2 sparse localities) | Update status taxonomy (`partial_data_available` / `forecast_unavailable`) |
| Pune | Maharashtra | West | Seeded (`expansion_limited`, 1 sparse locality) | Update status taxonomy; preserve insufficient-data gate |
| Bengaluru | Karnataka | South | Seeded (`expansion_limited`, 1 sparse locality) | Update status taxonomy; preserve insufficient-data gate |
| Hyderabad | Telangana | South | Seeded (`pending_connector`, 0 localities) | Map to `data_collection_pending` + `forecast_unavailable` |
| Chennai | Tamil Nadu | South | Seeded (`pending_connector`, 0 localities) | Map to `data_collection_pending` + `forecast_unavailable` |
| **Kolkata** | West Bengal (`WB`) | East | **Missing** | Add State `WB` + city coordinates + `data_collection_pending` |
| **Ahmedabad** | Gujarat (`GJ`) | West | **Missing** | Add State `GJ` + city coordinates + `data_collection_pending` |
| **Surat** | Gujarat (`GJ`) | West | **Missing** | Add city coordinates under `GJ` + `data_collection_pending` |

### Group C — Emerging Tier-2 Markets (12 Cities)
| City | State / UT | Region | Current Status | Target Expansion Action |
|---|---|---|---|---|
| Jaipur | Rajasthan | North | Seeded (`pending_connector`) | Map to `data_collection_pending` |
| Lucknow | Uttar Pradesh | North | Seeded (`pending_connector`) | Map to `data_collection_pending` |
| **Chandigarh** | Chandigarh (`CH`) | North | **Missing** | Add UT `CH` + city coordinates + `data_collection_pending` |
| **Indore** | Madhya Pradesh (`MP`) | Central | **Missing** | Add State `MP` + city coordinates + `data_collection_pending` |
| **Bhopal** | Madhya Pradesh (`MP`) | Central | **Missing** | Add city coordinates under `MP` + `data_collection_pending` |
| **Nagpur** | Maharashtra (`MH`) | West | **Missing** | Add city coordinates under `MH` + `data_collection_pending` |
| **Coimbatore** | Tamil Nadu (`TN`) | South | **Missing** | Add city coordinates under `TN` + `data_collection_pending` |
| **Kochi** | Kerala (`KL`) | South | **Missing** | Add State `KL` + city coordinates + `data_collection_pending` |
| **Bhubaneswar** | Odisha (`OR`) | East | **Missing** | Add State `OR` + city coordinates + `data_collection_pending` |
| **Visakhapatnam** | Andhra Pradesh (`AP`) | South | **Missing** | Add State `AP` + city coordinates + `data_collection_pending` |
| **Dehradun** | Uttarakhand (`UK`) | North | **Missing** | Add State `UK` + city coordinates + `data_collection_pending` |
| **Nashik** | Maharashtra (`MH`) | West | **Missing** | Add city coordinates under `MH` + `data_collection_pending` |

**Total Target Initial Coverage:** 16 States/UTs, 27 Cities across North, West, South, East, and Central India.

---

## 3. Proposed Database & API Extensions (Incremental via Alembic)

1. **`cities` table extensions:**
   - `region` (`String(64)` via `State` or denormalized on `City` for fast grouping)
   - Standardized `data_availability_status`: `verified_data_available`, `partial_data_available`, `demonstration_data_only`, `data_collection_pending`, `forecast_unavailable`
   - `forecast_available` (`Boolean`) & `last_data_update_at` (`DateTime`)
   - `boundary_geojson` (`JSON`, nullable — populated only from verified sources, never invented)
2. **`localities` table extensions:**
   - `boundary_geojson` (`JSON`, nullable)
   - `property_segment` support (`residential` | `commercial`) on `market_observations`, `property_listings`, `transactions`
   - Dual-dialect PostGIS `Geometry("POINT", srid=4326)` support when running on PostgreSQL
3. **`user_workspace` tables (Milestone 9):**
   - `saved_localities`, `property_watchlists`, `saved_comparisons`, `dashboard_preferences`
4. **City-Aware Valuation Registry (Milestone 4):**
   - `model_registry.city_id` (nullable for regional/shared models) + `geography_scope` enforcement so Delhi NCR weights are **never** blindly applied to unmodeled cities without explicit warning or refusal.

---

## 4. Milestone-by-Milestone Implementation Roadmap

- **Milestone 0 — Project Audit and Implementation Plan (`COMPLETE`)**
  - Full codebase, database, ML, map, and Git audit; create `docs/MULTI_CITY_EXPANSION.md` and `docs/IMPLEMENTATION_STATUS.md`.
- **Milestone 1 — Multi-City and Geographical Data Architecture (`COMPLETE`)**
  - Expanded `india_geo.py` to 16 States/UTs and 27 cities (Groups A, B, C) with real coordinates, Alembic migration `25179cb51965` for standardized availability statuses, `region`, `city_group`, `forecast_available`, `last_data_update_at`, `boundary_geojson`, and `property_segment`; added `/api/v1/market/cities` and PIN-code search; isolated pytest artifacts to temp directories and resolved `README.md` conflict markers.
- **Milestone 2 — Interactive Locality Explorer & Searchable City Selector (`COMPLETE`)**
  - Implemented `CitySelector.tsx` (27 Indian cities grouped by state/region with coverage & forecast badges), upgraded `LeafletMap.tsx` with `focusCenter` city-switch navigation preserving Street/Satellite layers, synchronized filters on `GET /api/v1/localities` (`property_segment`, `property_category`, price bands, `infra_proximity_km`, `growth_category`), and enriched `GET /api/v1/localities/{id}` + `LocalityExplorerModule.tsx` with separated asking vs registered metrics and unavailable rental disclosure.
- **Milestone 3 — Locality Comparison Engine (Up to 3 Cross-City Localities) (`COMPLETE`)**
  - Upgraded `GET /api/v1/market/compare` (1–3 distinct localities across cities, duplicate rejection, aligned historical series, listing/transaction counts, Haversine infra access, source/freshness provenance, comparability warnings, and non-ranking evidence-based metric differences) and built `LocalityComparisonModule.tsx` wired into `App.tsx` and `LocalityExplorerModule.tsx`.
- **Milestone 4 — City-Aware Property Valuation (`COMPLETE`)**
  - Upgraded `trainer.py` with per-city and per-property-type/segment chronological holdout evaluations and strict `trained_city_ids` / `supported_property_types` tracking; upgraded `predictor.py` to prohibit cross-city transfer to unmodeled cities and unsupported types (`plot`, `commercial`), added `GET /api/v1/property/coverage`, human-readable SHAP summaries with non-causation disclosures, and upgraded `PropertyValuationModule.tsx`.
- **Milestone 5 — Market Forecasting Improvements (`COMPLETE`)**
  - Upgraded `ml_engine/forecasting/forecaster.py` with `NaiveDriftBaseline` comparison (`beats_baseline`, `skill_vs_baseline_pct`), WAPE & directional accuracy via rolling-origin backtesting, `property_segment` filtering, missing-month/staleness checks, `GET /api/v1/market/forecast/coverage` across all 27 cities, per-geography `ModelEvaluation` persistence, strict `unavailable` gating, and upgraded `PriceForecastingModule.tsx`.
- **Milestone 6 — AI Research Assistant Improvements (`COMPLETE`)**
  - Upgraded `ai_agent/` with 12 Pydantic-validated tools (`TOOL_REGISTRY`), multi-turn `session_id` geography inheritance, cross-city/locality comparisons (`compare_geographies`, `compare_localities`), OpenAI/Gemini function-calling support with graceful fallback, secret redaction + prompt-injection defenses, `GET /agent/tools` & `GET /agent/sessions/{session_id}`, and enhanced `AIAssistantModule.tsx`.
- **Milestone 7 — Market Surveillance & Advanced AI (`COMPLETE`)**
  - Upgraded `ml_engine/anomaly/detector.py` (DBSCAN spatial clustering, Robust MAD Z-score, historical change-point scan, asking/registered spread divergence, and benchmark precision/recall/FPR persisted in `ModelEvaluation`), added `ml_engine/surveillance/intelligence.py`, `GET /api/v1/surveillance/intelligence`, timeline & filter upgrades, `[DEMO SIGNAL]` alert tagging, `analyze_market_surveillance` AI tool, and upgraded `MarketSurveillanceModule.tsx`.
- **Milestone 8 — Geospatial Intelligence Extensions (`NEXT`)**
  - Price heatmap overlay, metro/transit/hospital/school proximity scoring, and authoritative land-use / environmental risk layer interfaces on Leaflet.
- **Milestone 9 — User Experience, Alerts & Reporting**
  - City-specific dashboards, saved localities, watchlists, PDF market report export, PIN-code search, and Vite lazy-loading bundle optimization.
- **Milestone 10 — Data Reliability, Security & Production Hardening**
  - RBI DBIE / NHB RESIDEX bulk file parsers, live RSS sync tests, JSON-body refresh token, user-scoped alerts, HTTP `429` rate-limit verification, standalone worker tests, and Docker Compose PostgreSQL/PostGIS deployment verification.
