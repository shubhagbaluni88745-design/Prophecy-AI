# PROPHECY AI — PRODUCTION & DEPLOYMENT READINESS ASSESSMENT

**Audit Date:** 2026-12-12  
**Alembic Revision:** `d4e5f6a7b8c9 (head)`  
**Active Local Database:** `sqlite:///./prophecy_dev.db` (`39` tables: `38` SQLAlchemy models + `alembic_version`, `0` schema diffs)

---

## 1. Environment Readiness Verdict Matrix

| Target Environment | Verdict | Rationale |
|---|---|---|
| **Local Development** | **GO (READY)** | Full backend test suite, TypeScript, Vite build, Vitest UI tests, Alembic migrations, local SQLite backups (`scripts/backup_db.ps1` with 5 verified `.db` backups in `backups/`), and `uvicorn` + `vite` workflows verified. |
| **Controlled Demo (NCR Pilot)** | **GO WITH STRICT DISCLOSURES** | Clearly differentiates synthetic NCR baselines (`Delhi`, `Noida`, `Greater Noida`, `Ghaziabad`, `Gurugram`) from unavailable real-world feeds, enforces `"unavailable"` gating on unmodeled cities/commercial segments, and demonstrates full UX/automation/AI diagnostics. Requires fixing the trivial PDF `localStorage` key bug before live interactive PDF demos. |
| **External Pilot (Real Users / Multi-Tenant)** | **NO-GO (CONDITIONAL)** | Blocked on live external real-estate feeds (`0` verified property listings/transactions/rentals in DB), unverified CVE scan (`pip-audit`/`npm audit` blocked), hardcoded demo login defaults in `App.tsx`, broken `prophecy_token` PDF download header key, and missing JWT refresh revocation. |
| **Production Deployment (Cloud / Postgres)** | **NO-GO** | Blocked by critical Docker worker entrypoint mismatch (`worker.Dockerfile` runs legacy `monitoring.worker` instead of `backend.app.automation.scheduler`), missing `COPY data ./data` in `backend.Dockerfile`, zero live PostgreSQL/PostGIS runtime/CI verification (`pg_try_advisory_lock` & Alembic on Postgres untested in CI), SMTP email unconfigured, and zero live market feeds. |
| **Mass 89-City Model Rollout** | **NO-GO** | **0 / 89** cities have verified transaction or listing training datasets (`45` cities have `0` market records; `39` have only aggregate index flags pending RBI/NHB files; `5` NCR cities are `synthetic_demo` only). |

---

## 2. Infrastructure & Operations Inspection

### Docker & Containerization ([docker-compose.yml](file:///e:/Real%20Estate%20AI/Real-Estate-AI/docker-compose.yml))
- **Multi-Service Stack Defined:** `postgres` (`postgis/postgis:16-3.4` + `infrastructure/postgres/init.sql`), `backend` ([backend.Dockerfile](file:///e:/Real%20Estate%20AI/Real-Estate-AI/infrastructure/docker/backend.Dockerfile)), `worker` ([worker.Dockerfile](file:///e:/Real%20Estate%20AI/Real-Estate-AI/infrastructure/docker/worker.Dockerfile)), `frontend` ([frontend.Dockerfile](file:///e:/Real%20Estate%20AI/Real-Estate-AI/infrastructure/docker/frontend.Dockerfile) + [nginx.conf](file:///e:/Real%20Estate%20AI/Real-Estate-AI/infrastructure/docker/nginx.conf)), and optional `mlflow` profile.
- **Critical Compose / Dockerfile Defects Found:**
  1. `docker-compose.yml` configures `backend` with `AUTOMATION_SCHEDULER_MODE=dedicated`, turning off in-process APScheduler and expecting a single dedicated Phase A1.5 scheduler process (`python -m backend.app.automation.scheduler`). However, [worker.Dockerfile](file:///e:/Real%20Estate%20AI/Real-Estate-AI/infrastructure/docker/worker.Dockerfile#L32) still specifies `CMD ["python", "-m", "monitoring.worker"]` (legacy Phase 1 scheduler that bypasses `AutomationJob`, `AutomationExecution`, `AutomationEvent`, `AutomationWorkflowRun`, and `SchedulerOwnershipLock`).
  2. [backend.Dockerfile](file:///e:/Real%20Estate%20AI/Real-Estate-AI/infrastructure/docker/backend.Dockerfile#L21-L27) copies `backend`, `data_engine`, `ml_engine`, `ai_agent`, `monitoring`, `scripts`, and `alembic.ini`, but **omits `COPY data ./data`** (so `data/national/*.csv` and `data/national/*.json` are absent inside the built image unless mounted).

### CI/CD ([.github/workflows/ci.yml](file:///e:/Real%20Estate%20AI/Real-Estate-AI/.github/workflows/ci.yml))
- Runs two jobs on `ubuntu-latest`:
  - `backend-ml-tests` (`python-version: "3.12"`, `pip install -r requirements.txt`, `alembic upgrade head`, `pytest -v`). Note local Python is `3.14.0` while CI uses `3.12`, and `ci.yml` uses `actions/checkout@v4` / `actions/setup-python@v5` / `actions/setup-node@v4`.
  - `frontend-build-and-test` (`node-version: "22"`, `npm ci`, `npm run build`, `npm test`).
- **Missing from CI:** No PostgreSQL service container test job (Allembic migrations, `SchedulerOwnershipLock` advisory locks, and PostGIS geography queries have not been exercised in CI against PostgreSQL).

### Database, Migrations & Backups
- **Alembic Integrity:** 8 clean linear migrations (`ae292b550e0e` -> `d4e5f6a7b8c9`), supporting reversible downgrade verified in SQLite tests (`test_automation_alembic_upgrade_and_downgrade_reversibility`, `test_a2_alembic_upgrade_and_downgrade_preserving_a1_records`).
- **Live DB Discrepancy Observed:** In `prophecy_dev.db`, `automation_jobs` has 5 rows, `automation_executions` has 1 row, while `automation_event_rules` (`0` rows) and `automation_workflows` (`0` rows) have not yet been populated by a live FastAPI startup lifespan on `prophecy_dev.db` (those were tested cleanly inside isolated pytest DB fixtures).
- **Backup Strategy:** [scripts/backup_db.ps1](file:///e:/Real%20Estate%20AI/Real-Estate-AI/scripts/backup_db.ps1) and [scripts/backup_db.sh](file:///e:/Real%20Estate%20AI/Real-Estate-AI/scripts/backup_db.sh) exist (`5` timestamped SQLite backups present in `backups/`), plus Postgres `pg_dump` instructions in runbooks. No automated cloud/off-site backup scheduler or PostgreSQL PITR is configured.

### Persistence, Monitoring & Notifications
- **Observability:** Structured JSON logs with `request_id` (`backend/app/core/logging.py`), `/health` checking DB + `alembic_version`, `/api/v1/automation/health` reporting scheduler lock & event outbox backlog.
- **Notifications:** `in_app` notifications persisted cleanly; `email` channel is explicitly disabled (`disabled_not_configured`, no SMTP integration configured).

