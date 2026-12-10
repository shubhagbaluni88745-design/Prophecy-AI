# PROPHECY AI — Property Intelligence, Forecasting & Market Surveillance System

**PROPHECY AI** is an India-focused real-estate intelligence, valuation, forecasting, geospatial analytics, investment analysis, scenario simulation, and AI research platform built with **FastAPI**, **SQLAlchemy / Alembic**, **PostgreSQL + PostGIS** (with SQLite dev fallback), **Scikit-learn / XGBoost / LightGBM / Statsmodels / SHAP / MLflow**, **APScheduler**, and **React + TypeScript + Tailwind CSS + Recharts + Leaflet**.

> **Data Transparency Policy:** PROPHECY AI strictly separates asking listing prices, registered transaction prices, official market indices, model estimates, hypothetical scenario simulations, and synthetic demonstration data (`is_synthetic=True`, `data_origin="synthetic_demo"`). Across the 27 tracked Indian cities, only the 5 Delhi NCR pilot cities currently contain 42-month synthetic demonstration series; remaining cities honestly display `partial_data_available` or `data_collection_pending` (`Forecast Unavailable`).

## Core Platform Modules (15 Views)

1. **Overview**: Personalized hub (city context, model & data health summary, watchlists, saved searches, saved scenarios, and recent research reports), market indices, historical charts, and recent observations.
2. **Market Intelligence**: City/locality trend analysis separating asking vs registered transactions and source attribution.
3. **Price Forecasting (Engine B)**: ETS, SARIMAX, and XGBoost rolling-origin backtesting with baseline skill comparisons and data-sufficiency gates.
4. **Property Valuation (Engine A)**: City-aware valuation across 5 modeled NCR cities (with explicit gating for 22 non-modeled cities), conformal intervals, and SHAP attribution.
5. **Investment & Rental Yield**: Gross/net rental yield, EMI financing breakdown, and sensitivity matrices separating user assumptions from observations.
6. **Scenario-Based Market Simulation**: Multi-variable stress simulator (rate bps, demand/supply, inflation, infrastructure timing, opex, vacancy) with preset comparisons, single-variable sensitivity decomposition, saved user scenarios, and hypothetical disclosures.
7. **Locality Explorer**: Interactive Leaflet map (OpenStreetMap Street + Esri World Imagery Satellite switcher), DBSCAN clusters, price heatmaps, proximity radius analysis, and watchlist starring.
8. **Locality Comparison**: Side-by-side cross-city comparison of up to 3 localities without arbitrary rankings.
9. **Market Surveillance (Engine C)**: Isolation Forest & statistical anomaly detectors separating genuine market shifts from data-quality issues.
10. **News & Infrastructure**: Tracked RSS developments and verified infrastructure proximity metadata (with SSRF guards and sanitization).
11. **AI Research Assistant (`ai_agent/`)**: Evidence-grounded orchestrator executing 16 Pydantic-allowlisted backend tools, prompt-injection neutralization, saved report history archive, and PDF export.
12. **Alerts & Notifications**: Rule-based threshold alerts, unread filters, bulk mark-all-read, demo-signal labeling, and deep links.
13. **Data Reliability**: Data Source Registry, freshness tracking, quarantine audit, and weighted 5-dimension trust scorecard.
14. **Model Performance & Drift (Engine D)**: Model registry evaluation metrics plus PSI/KS feature, prediction, and performance drift monitoring.
15. **Settings & Personalization**: Account-synced default geography, theme contrast, density, notification preferences, saved searches, runtime posture, and env configuration reference.

## Quick Start & Operations

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for production hardening, Alembic migrations, secrets generation, Docker deployment, backup/recovery, and known limitations.

```powershell
# 1. Apply Alembic schema migrations, seed demo data & train ML models
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe scripts\seed_and_train.py

# 2. Start FastAPI backend (http://127.0.0.1:8000)
.\.venv\Scripts\uvicorn.exe backend.app.main:app --host 127.0.0.1 --port 8000

# 3. Start React frontend (http://127.0.0.1:5173)
cd frontend; npm run dev
```

### Demo Development Accounts
- Admin: `admin@prophecy.ai` / `ProphecyAdmin!2026`
- Analyst: `analyst@prophecy.ai` / `ProphecyAnalyst!2026`
- Viewer: `viewer@prophecy.ai` / `ProphecyViewer!2026`
