<<<<<<< HEAD
# PROPHECY AI — Property Intelligence, Forecasting & Market Surveillance System (India)

PROPHECY AI is a full-stack Indian real-estate intelligence and predictive analytics platform built with **FastAPI**, **SQLAlchemy / Alembic**, **PostgreSQL + PostGIS** (with local SQLite fallback), **Scikit-learn / XGBoost / LightGBM / Statsmodels / SHAP / MLflow**, **APScheduler**, and **React + TypeScript + Tailwind CSS + Recharts + Leaflet**.

> **Data Transparency Policy:** PROPHECY AI strictly separates asking listing prices, registered transaction prices, official market indices, model estimates, and synthetic demonstration data (`is_synthetic=True`, `data_origin="synthetic_demo"`). Unavailable or unauthenticated external connectors (RBI DBIE, NHB RESIDEX, UP RERA, MOSPI, OGD India without API key) are reported honestly as `adapter_only` or `auth_required`.

## Core Capabilities

1. **12-Module Financial Intelligence UI (`frontend/`)**: Overview, Market Intelligence, Price Forecasting, Property Valuation, Locality Explorer (interactive Leaflet map), Market Surveillance, News & Infrastructure, AI Research Assistant, Alerts & Notifications, Data Reliability, Model Performance, and Settings.
2. **India-Wide Geographical Hierarchy (`data_engine/`)**: India → State/UT → City/District → Locality → Property, seeded with a **Delhi NCR pilot** (Delhi, Noida, Greater Noida, Ghaziabad, Gurugram) and expansion placeholders (Mumbai, Pune, Bengaluru, Hyderabad, Chennai, Jaipur, Lucknow) with explicit coverage indicators.
3. **Data Engineering Pipeline (`data_engine/pipeline/`)**: Unit normalization (`sqm`/`sqyd` → `sqft`), validation & quarantine (`data_quality_results`), exact & near-duplicate listing detection, and provenance tracking.
4. **Four Independent ML Engines (`ml_engine/`)**:
   - **Engine A (Property Valuation)**: Linear Regression (Ridge baseline), Random Forest, XGBoost, and LightGBM/CatBoost trained with chronological 80/20 splits, conformal 80% prediction intervals, SHAP feature attribution, and MLflow experiment tracking.
   - **Engine B (Market Forecasting)**: Holt-Winters Exponential Smoothing, SARIMAX/ARIMA, and XGBoost lag models evaluated via rolling-origin backtesting with strict data-sufficiency gates (3–36 months).
   - **Engine C (Market Surveillance)**: Isolation Forest + locality Z-scores + QoQ change-point + listing-volume & staleness detectors distinguishing genuine market shifts from data-quality anomalies.
   - **Engine D (Model Reliability & Drift)**: MAE, RMSE, MAPE, WAPE, R², directional accuracy, interval coverage, and PSI feature drift tracking.
5. **Tool-Grounded AI Research Assistant (`ai_agent/`)**: Deterministic orchestrator executing 10 backend tools (market observations, housing indices, locality info, valuation, validated forecasts, news search, locality comparison, freshness check, model metrics, and market report generation) with Pydantic validation, prompt-injection sanitization, and autonomous-transaction refusal safeguards.

## Quick Start

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md).

```powershell
# 1. Apply migrations, seed demo data & train ML models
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
=======
# PROPHECY AI 🏙️

### Property Intelligence, Forecasting & Market Surveillance System

**PROPHECY AI** is an AI-powered real-estate intelligence platform envisioned to transform how property markets are researched, analysed, and understood across India.

The project aims to bring together Machine Learning, Artificial Intelligence, data engineering, and predictive analytics to make real-estate market intelligence more accessible, transparent, and data-driven.

From estimating property values and analysing locality-level price trends to forecasting potential market movements and monitoring emerging developments, PROPHECY AI is designed to provide a unified view of India's evolving real-estate landscape.

### 🎯 Our Vision

The vision behind PROPHECY AI is to move beyond traditional property listings and static market reports by developing an intelligent system that can identify patterns, interpret market signals, and generate meaningful insights from real-estate data.

### 🔍 What We Aim to Build

- **Intelligent Property Valuation:** Estimate property values using relevant property characteristics and market data.
- **Market Trend Forecasting:** Apply statistical and machine-learning techniques to study historical trends and forecast potential price movements.
- **Locality Intelligence:** Analyse property markets at city and neighbourhood levels.
- **Market Surveillance:** Monitor emerging market trends, unusual price movements, and relevant developments.
- **AI-Powered Research Assistant:** Allow users to explore real-estate information through natural-language queries grounded in verified data.
- **Data-Driven Insights:** Bring together relevant economic indicators, infrastructure developments, and property-market information.

### 🇮🇳 India-First Approach

PROPHECY AI is being designed with an India-wide vision, beginning with Delhi NCR as its initial pilot region. The architecture is intended to support expansion into other major Indian property markets as reliable data sources become available.

### ⚙️ Technology & Innovation

The project explores the integration of Machine Learning, predictive modelling, data pipelines, backend engineering, geospatial analytics, and AI-agent technologies to create a scalable real-estate intelligence ecosystem.

### 🚀 The Bigger Picture

PROPHECY AI is more than a property price prediction project. It is an attempt to build a comprehensive real-estate intelligence system that helps transform fragmented market information into structured, explainable, and actionable insights.

**The goal is simple: understand the property market through data, not guesswork.**

*Currently under active development.*
>>>>>>> 2a711e880be021db863fea1ffe0297bf2b181a70
