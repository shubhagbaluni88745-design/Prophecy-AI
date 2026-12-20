# PROPHECY AI — DEPLOYMENT H0 REPOSITORY AUDIT

**Audit Date:** 2026-12-20  
**Git Branch / HEAD:** `main` @ `56b3ed431694aa4e8ca13a92a081da754ccf7265`  
**Target ₹0 Public Demo Architecture:**  
- **Frontend:** Cloudflare Pages (`prophecy-ai.pages.dev` — subdomain availability unverified offline; verify in Cloudflare dashboard)  
- **Backend:** Render Free Python Web Service (`prophecy-ai-api.onrender.com` — subdomain availability unverified offline; verify in Render dashboard)  
- **Database:** Supabase Free PostgreSQL + PostGIS (`500 MB` limit, pauses after inactivity; IPv4-compatible Session Pooler required for Render)  

> **Scope Notice:** This is a strictly factual pre-deployment audit. No files, configs, migrations, or database records were modified during H0.

---

## A. Frontend Audit (`frontend/`)

- **Framework & Package Manager:** React `18.3.1`, TypeScript `5.6.3`, Vite `6.0.3`, Tailwind CSS `3.4.16`, Recharts `2.14.1`, Leaflet `1.9.4`, Lucide icons; `npm` (`package-lock.json` present).
- **Build Command & Output Directory:** `npm run build` (`tsc -b && vite build`) -> outputs static assets to **`frontend/dist/`** (`sourcemap: false` configured in `frontend/vite.config.ts`).
- **API Base URL Configuration (`frontend/src/api/client.ts:1`):**
  - Uses `const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api/v1";`.
  - **Finding:** Ready for environment injection (`VITE_API_BASE_URL=https://prophecy-ai-api.onrender.com/api/v1`), with zero hardcoded `localhost` or `127.0.0.1` URLs in production application code (`frontend/src/`). `http://127.0.0.1:8000` appears only in `vite.config.ts` dev-server `server.proxy` (stripped from `dist/`), and `VITE_DEV_DEMO_EMAIL` / `VITE_DEV_DEMO_PASSWORD` autofill in `frontend/src/App.tsx:571-583` is strictly gated on `import.meta.env.DEV`.
- **Routing & SPA Fallback Requirements:**
  - Uses single-page client state with URL query-parameter sync (`?module=...&city_id=...`) in `App.tsx`, plus lazy module chunks.
  - **Gap:** `frontend/public/` is currently empty — there is **no `_redirects` file** (`/* /index.html 200`) or `_headers` file for Cloudflare Pages edge security headers and SPA fallback.
- **Leaflet & Map Tile Dependencies (`frontend/src/components/LeafletMap.tsx:10-16`):**
  - Street View: `https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png` (no API key required; attribution present; subject to OSM tile usage limits).
  - Satellite View: `https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}` (no API key required; attribution present).
- **Demo Notice Status (`frontend/src/App.tsx:419, 483`):**
  - Header shows `<Badge label="SYNTHETIC DEMO MODE" tone="amber" />`, and sidebar footer still reads `"Pilot: Delhi NCR"`, with no dedicated persistent top-level **Public Beta / ₹0 Hosting & Data-Limitations** notice explaining synthetic NCR baseline vs `0/89` verified real-data model readiness.

---

## B. Backend Audit (`backend/`, `data_engine/`, `ml_engine/`, `ai_agent/`)

- **FastAPI Entrypoint & App Structure:** `backend/app/main.py:app` (registers 14 routers under `/api/v1` + `/health`).
- **Python Version & Dependencies (`requirements.txt`):**
  - Local dev runs **Python `3.14.0`**; CI & Dockerfile target **Python `3.12`**. Pinning `3.12.x` for Render is essential because scientific wheels (`lightgbm`, `scikit-learn`, `scipy`, `shap`, `psycopg-binary`) are proven on Python `3.12`.
  - `requirements.txt` contains `127` lines including heavy ML/visualization packages (`mlflow==3.18.1`, `lightgbm==4.7.0`, `shap==0.54.1`, `scikit-learn==1.10.0`, `matplotlib==3.11.2`, `docker==7.2.0`, `pytest==9.2.0`), increasing cold build time and RAM footprint.
- **Startup & Port Binding:**
  - Currently `infrastructure/docker/backend.Dockerfile` hardcodes `--port 8000`. There is **no `render.yaml`** at repo root binding `uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-10000}`.
- **Health Check Endpoint (`backend/app/main.py:139-160`):**
  - `GET /health` executes `SELECT 1` + reads `alembic_version`, returning `status`, `database_connected`, `schema_revision`, `app`, `app_env`, `version`, `demonstration_mode` cleanly without exposing secrets.
- **CORS (`backend/app/core/config.py:17, 79, 128`):**
  - Reads `CORS_ORIGINS` comma-separated string; `validate_runtime_security()` fails fast if wildcard `*` or empty in `production`/`staging`. Must be set to `https://prophecy-ai.pages.dev` (plus optional preview origin only if needed).
- **ML Model Artifacts & Startup Loading:**
  - `.joblib` files in `models/artifacts/` are gitignored and currently weigh `~82 MB` across `5` timestamps (`RandomForestValuation_*.joblib` ~`15.5 MB` each; `LightGBMValuation_*.joblib` ~`365 KB` each).
  - **Finding:** Startup does **not** eagerly load `.joblib` models into RAM (good for Render `512 MB` limit). However, `predictor.py:173` loads `prod_model.artifact_path` on demand (`/api/v1/property/valuation` & `/coverage`), and `prophecy_dev.db` stores **Windows absolute paths** (`E:\Real Estate AI\...`). On ephemeral Render disk, missing `.joblib` files cause `HTTP 503` on `/property/valuation` & `/coverage` unless fallback path resolution (`MODEL_ARTIFACTS_DIR / basename`) or lightweight production demo artifact generation is configured cleanly.
- **Background Jobs (`backend/app/main.py:42-53`):**
  - APScheduler (`automation_engine.start`) launches `5` scheduled jobs + `2` internal polling ticks (`5s` and `15s`) whenever `ENABLE_SCHEDULER=true` (the default!). On Render Free (`512 MB` RAM, sleeps after idle, restarts cleanly on HTTP wake), background schedulers risk memory pressure and unwanted DB churn unless set to `ENABLE_SCHEDULER=false` / `AUTOMATION_SCHEDULER_MODE=disabled` for the ₹0 demo.
- **Local Filesystem Dependencies:**
  - `DATA_RAW_DIR`, `DATA_PROCESSED_DIR`, `MODEL_ARTIFACTS_DIR`, `MLFLOW_TRACKING_URI` (`sqlite:///./mlflow.db`) default to local container disk, which is ephemeral on Render Free.

---

## C. Database Audit (`prophecy_dev.db`, Alembic, Supabase PostgreSQL/PostGIS)

- **Current Engine & Revision:** SQLite (`prophecy_dev.db`, **`19.35 MB`**, `43` tables, `PRAGMA integrity_check = ok`). Alembic head: **`f1a2b3c4d5e6`** (`10` migrations, clean linear chain).
- **PostgreSQL & PostGIS Compatibility:**
  - `backend/app/db/models.py` uses **`GeoAlchemy2` = False**; geometries are stored cleanly via `latitude`, `longitude`, and `geom_wkt` (`Text`) while proximity calculations use Python Haversine (`_haversine_km`). Thus, PostgreSQL migrations (`ae292b550e0e -> f1a2b3c4d5e6`) and PostGIS extension (`CREATE EXTENSION IF NOT EXISTS postgis`) are **already CI-verified** on `postgis/postgis:16-3.4` (`test_postgres_postgis_h1.py`).
  - **Connection Pooling Gap (`backend/app/db/session.py:13-18`):** Uses SQLAlchemy defaults (`pool_size=5`, `max_overflow=10`) with no configurable `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` / `pool_recycle` — overly generous for Supabase Free tier's shared pooler connections. Also Supabase Free direct connections on `db.<ref>.supabase.co:5432` are often IPv6-only, requiring Supabase's **IPv4-compatible Session Pooler** (`aws-0-<region>.pooler.supabase.com:5432`) with `?sslmode=require` from Render.
- **`prophecy_dev.db` Size, Provenance & Data-Safety Classification (`43` Tables):**
  - **Exclude from Public Demo DB:** `quarantined_records` (`12,634` rows — bulk of `19.35 MB` DB!), `data_quality_results` (`12,637` rows), `users` (`3` dev users with hardcoded seed passwords), `audit_logs` (`19`), `agent_conversations` (`5`), `user_preferences` (`1`), `saved_searches` (`1`), `ingestion_runs` (`19`), `acquisition_attempts` (`18`), `preview_confirmation_tokens` (`0`), `notifications` (`1`), `automation_executions` (`1`).
  - **Safe Public Reference + Official Aggregate + Labeled Synthetic Demo Baseline:** `states` (`36`), `districts` (`85`), `cities` (`89`), `localities` (`23`), `infrastructure_projects` (`23`), `data_sources`, `official_datasets`, `dataset_authorization_reviews` (`8` baseline official seeds), official `market_indices` (`RBI DBIE` / `MoSPI`), official `economic_indicators`, and clearly labeled `synthetic_baseline` rows (`market_observations`, `property_listings`, `transactions`, `anomalies`, `predictions`, `model_registry` — keeping `verified` unit-level observations strictly **`0`** and thresholds `100` obs / `24` months unchanged).

---

## D. Security Audit

- **Secrets & `.gitignore`:** `.env`, `*.db`, `*.pem`, `*.key`, `backups/`, `models/artifacts/*`, `frontend/dist/` are properly gitignored. `.env.example` contains placeholder markers only. Zero live third-party secrets found in Python/TS code (`LLM_API_KEY`, `DATA_GOV_IN_API_KEY`, `MOSPI_API_TOKEN`, `LICENSED_LISTINGS_*` unset in local `.env`).
- **Committed Test/Seed Passwords (HIGH BLOCKER):** `data_engine/pipeline/demo_generator.py:290-306` hardcodes `"ProphecyAdmin!2026"`, `"ProphecyAnalyst!2026"`, and `"ProphecyViewer!2026"` for `admin@prophecy.ai`, `analyst@prophecy.ai`, and `viewer@prophecy.ai` whenever `User.count() == 0` — publicly visible in GitHub repository history! **Must NOT seed default admin/analyst accounts in public/production DBs!**
- **JWT & Production Startup Validation (`backend/app/core/config.py:92-135`):** `APP_ENV=production` fails fast on weak `SECRET_KEY` (`<32` chars or placeholder), weak `PREVIEW_TOKEN_SIGNING_KEY`, or wildcard `CORS_ORIGINS=*`; `docs_enabled` automatically disables `/docs`, `/redoc`, `/openapi.json` in `production`/`staging`.
- **Upload Validation & Rate Limiting:** Manual uploads restricted to `analyst`/`admin`, `<= 10 MB`, `<= 25,000` rows, MIME/extension + magic-byte + XXE/macro/formula checks (`bulk_parsers.py`). Global `SlowAPIMiddleware` defaults to `RATE_LIMIT_DEFAULT=120/minute` and `/agent/query` limits to `25/minute` (tightening public demo limits + auth endpoint throttling recommended). `MAX_REQUEST_BODY_BYTES=2097152` (`2 MiB`) enforced in `main.py`.
- **Unauthenticated Sensitive Info Exposure (MEDIUM):**
  1. `GET /api/v1/system/data-health` (`system.py:72-112`) is public and returns up to `30` `DataQualityResult` rows including `raw_payload_json` (whereas `/system/quarantine` requires `analyst`/`admin`).
  2. `GET /api/v1/system/model-health` (`system.py:121-125`) returns raw `settings.MLFLOW_TRACKING_URI` unauthenticated.

---

## E. Prioritized Deployment Blockers Summary

| Severity | ID | Blocker / Gap | Impact on Public ₹0 Demo |
|---|---|---|---|
| **CRITICAL** | `BLK-01` | Hardcoded default `admin@prophecy.ai` / `analyst@prophecy.ai` passwords in `demo_generator.py:290-306` | Public visitors could log in as `admin` or `analyst` if seeded cleanly into Supabase without env overrides. |
| **CRITICAL** | `BLK-02` | Missing `render.yaml` / Render `$PORT` start command & production env template (`.env.production.example`) | Cannot deploy backend cleanly to Render Free Python Web Service. |
| **HIGH** | `BLK-03` | Ephemeral Render filesystem vs gitignored `models/artifacts/` + Windows absolute `artifact_path` in `prophecy_dev.db` | `/api/v1/property/valuation` & `/coverage` fail with `503` if artifacts are missing or paths don't fallback to `MODEL_ARTIFACTS_DIR`. |
| **HIGH** | `BLK-04` | Blind SQLite (`19.35 MB`) migration risk (`12.6k` quarantine rows, dev `users`, `audit_logs`, local `agent_conversations`) | Copying `prophecy_dev.db` verbatim would expose dev state/credentials and waste Supabase Free `500 MB` quota. |
| **HIGH** | `BLK-05` | Missing Cloudflare Pages SPA fallback (`frontend/public/_redirects`) & edge security headers (`_headers`) | Direct browser reloads on sub-routes or missing `CORS_ORIGINS` cause broken SPA/API requests. |
| **HIGH** | `BLK-06` | Render `512 MB` RAM + APScheduler enabled by default + unconfigured Supabase Session Pooler / `DB_POOL_SIZE` | Risk of OOM kills, duplicate scheduler churn on sleep/wake, or Supabase pool exhaustion. |
| **MEDIUM** | `BLK-07` | Unauthenticated `/system/data-health` exposes `quarantined_records[].raw_payload` and `/model-health` leaks `MLFLOW_TRACKING_URI` | Exposes internal paths/raw quarantined payloads to anonymous visitors. |
| **MEDIUM** | `BLK-08` | Missing public-demo UX notice (`Beta / ₹0 Demo` + `0/89` model-readiness explanation) & auth rate-limit hardening | Public visitors could misinterpret synthetic NCR demo metrics or spam `/auth/register`. |
| **LOW** | `BLK-09` | Subdomain availability (`prophecy-ai.pages.dev`, `prophecy-ai-api.onrender.com`) cannot be verified from offline environment | Requires user verification inside Cloudflare Pages and Render dashboards during manual setup. |
