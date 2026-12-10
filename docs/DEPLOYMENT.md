# PROPHECY AI — Operations, Security & Deployment Guide

## 1. Architecture Overview & Technology Stack
- **Frontend:** React 18, TypeScript, Vite (code-split lazy bundles, `sourcemap: false`), Tailwind CSS, Recharts, Leaflet (OpenStreetMap Street + Esri World Imagery Satellite tiles). Served via Nginx with security headers & CSP in Docker.
- **Backend API:** Python 3.12+/3.14, FastAPI, Pydantic v2, SQLAlchemy 2, SlowAPI rate limiting, structured JSON logging with secret redaction and `X-Request-ID` tracing.
- **Database:** PostgreSQL 16 + PostGIS 3.4 in Docker/production, with SQLite fallback for local development and isolated pytest execution. Schema evolution is managed explicitly by **Alembic** (`backend/alembic/versions/`).
- **ML & Intelligence Engines (`ml_engine/`):** Engine A (Property Valuation: Ridge baseline, Random Forest, XGBoost, LightGBM, SHAP, conformal 80% intervals), Engine B (Forecasting: ETS, SARIMAX, XGBoost lag with rolling-origin backtesting), Engine C (Surveillance: Isolation Forest + statistical/DQ anomaly separation), Engine D (Monitoring: PSI, KS, prediction & performance drift alerts), plus Scenario Simulation & Investment Yield math.
- **AI Research Assistant (`ai_agent/`):** Deterministic orchestrator with 16 Pydantic-validated allowlisted backend tools, prompt-injection neutralization, structured citation attribution, and PDF research report persistence/export.
- **Worker (`monitoring/worker.py`):** APScheduler process running connector sync, freshness & threshold alert evaluation, and scheduled anomaly/drift monitoring with `try/except` structured error logging.

---

## 2. Secret Generation & Environment Configuration
Copy `.env.example` to `.env` (never commit `.env` to Git):

```powershell
# Generate a cryptographic 64-char hex SECRET_KEY
python -c "import secrets; print(secrets.token_hex(32))"
```

Mandatory variables when `APP_ENV=production` or `APP_ENV=staging`:
- `SECRET_KEY`: Must be `>= 32` chars and must not contain placeholder or dev markers (`dev-only-insecure`, `CHANGE_ME`, `secret`, `changeme`). Startup fails fast (`RuntimeError`) if missing or weak.
- `CORS_ORIGINS`: Comma-separated explicit origins (never `*` with credentials in production/staging).
- `DATABASE_URL`: PostgreSQL + PostGIS connection string in production (`postgresql+psycopg://user:password@host:5432/prophecy_ai`).
- `ENABLE_API_DOCS`: Automatically defaults to `false` when `APP_ENV` is `production` or `staging` (disables `/docs`, `/redoc`, `/openapi.json` unless explicitly set to `true`).
- `MAX_REQUEST_BODY_BYTES`: Defaults to `2097152` (2 MiB) to mitigate oversized JSON payload floods (`HTTP 413`).
- `ALLOW_SYNTHETIC_DEMO_DATA`: Set to `false` once verified live licensed/government connectors supply production feeds.

---

## 3. Database Initialization & Alembic Migrations
In development/testing (`APP_ENV=development|test`), `create_all` ensures local bootstrap convenience, whereas in `production`/`staging`/`docker`, automatic `create_all` is disabled and schema upgrades must run cleanly via Alembic:

```powershell
# Apply all migrations safely (preserves existing data)
.\.venv\Scripts\alembic.exe upgrade head

# Check active schema revision
.\.venv\Scripts\alembic.exe current

# Verify rollback on staging/test database before rollout
.\.venv\Scripts\alembic.exe downgrade -1
.\.venv\Scripts\alembic.exe upgrade head
```

---

## 4. Backup & Recovery Strategy
### Automated Backup Scripts
- **Windows / SQLite (atomic online backup API):**
  ```powershell
  .\scripts\backup_db.ps1 -BackupDir .\backups -RetentionDays 14
  ```
- **Linux / Docker / PostgreSQL (`pg_dump -Fc`):**
  ```bash
  POSTGRES_DB=prophecy_ai POSTGRES_USER=prophecy POSTGRES_HOST=localhost ./scripts/backup_db.sh
  # Or directly from Docker Compose:
  docker compose exec -T postgres pg_dump -U prophecy -Fc prophecy_ai > backups/prophecy_$(date +%Y%m%d_%H%M%S).dump
  ```

### Recovery Verification
- **PostgreSQL Restore:**
  ```bash
  docker compose exec -T postgres pg_restore -U prophecy -d prophecy_ai --clean --if-exists < backups/prophecy_YYYYMMDD_HHMMSS.dump
  ```
- **SQLite Restore:** Stop API/worker processes, verify backup integrity (`sqlite3 backups/prophecy_dev_YYYYMMDD_HHMMSS.db "PRAGMA integrity_check;"`), and replace `prophecy_dev.db`.

---

## 5. Development & Production Startup
### Local Development
```powershell
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe scripts\seed_and_train.py
.\.venv\Scripts\uvicorn.exe backend.app.main:app --host 127.0.0.1 --port 8000 --reload
# In a second terminal:
cd frontend; npm run dev
```

### Docker Compose Deployment (PostgreSQL + PostGIS + Backend + Worker + Nginx Frontend)
1. Create `.env` from `.env.example` with strong generated `SECRET_KEY`, `POSTGRES_PASSWORD`, explicit `CORS_ORIGINS`, and `APP_ENV=production` (or `staging`).
2. Start core services:
   ```bash
   docker compose up --build -d
   ```
   - `backend` and `worker` containers execute as non-root `appuser`.
   - `frontend` builds with relative `VITE_API_BASE_URL=/api/v1` and Nginx proxies `/api/` and `/health` cleanly to `backend:8000` with CSP, `X-Frame-Options: DENY`, and `client_max_body_size 2m`.
   - Set `AUTO_SEED_DEMO=true` only for initial sandbox/demo stacks; keep `false` for clean production deployments.

---

## 6. Health Checks, Auth & Known Limitations
- **Health Endpoint:** `GET /health` reports `database_connected`, active `schema_revision` from `alembic_version`, `app_env`, and `demonstration_mode` (never merely process-up).
- **Authentication & RBAC:** `pbkdf2_sha256` password hashing (with complexity validation on registration), signed HS256 JWT access (`60m`) + JSON-body `POST /api/v1/auth/refresh` tokens, role enforcement (`viewer`, `analyst`, `admin`), strict per-user HTTP `403` isolation across preferences, watchlists, saved searches, generated reports, and market scenarios, plus `audit_logs` tracking.
- **Data Coverage & Licensing Limitations:** Only 5 Delhi NCR pilot cities currently carry full 42-month `synthetic_demo` historical series (`demonstration_data_only`) for modeling/forecasting; the remaining 22 tier-1/tier-2 expansion cities honestly report partial or pending coverage (`Forecast Unavailable`) until verified OGD India (`DATA_GOV_IN_API_KEY`) or licensed commercial feeds are configured and synced respecting `robots.txt`, rate limits, and source licensing.
- **Security Reporting:** Report vulnerabilities or credential incidents to the system maintainer directly without opening public issues containing stack traces or tokens.
