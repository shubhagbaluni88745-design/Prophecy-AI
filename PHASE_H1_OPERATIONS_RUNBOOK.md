# PROPHECY AI — PHASE H1 OPERATIONS RUNBOOK

**Alembic Head:** `d4e5f6a7b8c9`  
**Updated:** 2026-12-12 (Phase H1 Hardening)

---

## 1. Local Authentication & Development Login

- Production and development builds start with **empty Email and Password fields** in the UI Sign-In modal; demo credentials are never embedded in `frontend/dist/`.
- For local opt-in convenience in `npm run dev` ONLY, a developer may define non-committed `VITE_DEV_DEMO_EMAIL` and `VITE_DEV_DEMO_PASSWORD` inside `frontend/.env.local` (ignored by Git).
- **Mandatory Password Rotation Reminder:** Before deploying to any shared staging or external environment, replace or disable seeded test users (`analyst@prophecy.ai`, `admin@prophecy.ai`) whose historical development passwords existed in earlier Git commits.

---

## 2. Database Backup, Migration & Phase A2 Rule Initialization

### Backup Local SQLite Database (Mandatory Before Schema/Seed Operations)
```powershell
.\scripts\backup_db.ps1
```
Verify latest atomic backup integrity:
```powershell
$latest = Get-ChildItem .\backups\*.db | Sort-Object LastWriteTime -Descending | Select-Object -First 1
.\.venv\Scripts\python.exe -c "import sqlite3, sys; c=sqlite3.connect(sys.argv[1]); print(c.execute('PRAGMA integrity_check').fetchone()[0]); c.close()" $latest.FullName
```

### Verify / Upgrade Alembic Schema
```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
```

### Idempotent Phase A1/A2 Initialization (`AutomationJob`, `AutomationEventRule`, `AutomationWorkflow`)
- Both FastAPI startup (`backend/app/main.py`) and `AutomationEngine.start()` (`backend/app/automation/engine.py`) idempotently seed:
  - `5` default jobs (`AutomationJob`)
  - `11` default event rules (`AutomationEventRule`)
  - `2` default DAG workflows (`AutomationWorkflow`)
- Initialization preserves existing user-modified rules/workflows (`is_enabled`, `cooldown_minutes`, custom keys) and runs safely regardless of `ENABLE_SCHEDULER=False`, `in_process`, or `dedicated` mode.

---

## 3. Running Backend, Frontend & Dedicated Scheduler

### Local Single-Process Mode (Windows PowerShell)
```powershell
.\.venv\Scripts\uvicorn.exe backend.app.main:app --host 127.0.0.1 --port 8000
# Separate terminal:
Set-Location frontend
npm run dev
```

### Multi-Worker / Container Dedicated Scheduler Mode
- API Workers (`AUTOMATION_SCHEDULER_MODE=dedicated`) expose HTTP endpoints in `delegated_to_dedicated_worker` state without running APScheduler.
- Dedicated Worker runs **exclusively one** single-owner process:
  ```powershell
  $env:ENABLE_SCHEDULER="true"
  .\.venv\Scripts\python.exe -m backend.app.automation.scheduler
  ```
- Note: [infrastructure/docker/worker.Dockerfile](file:///e:/Real%20Estate%20AI/Real-Estate-AI/infrastructure/docker/worker.Dockerfile) now launches `python -m backend.app.automation.scheduler`, acquires `SchedulerOwnershipLock` (OS file lock + PostgreSQL `pg_try_advisory_lock` committed immediately to avoid `idle in transaction`), and exits with code `2` if a duplicate owner holds the lock.

---

## 4. Docker Compose & PostgreSQL/PostGIS Notes

- `docker-compose.yml` uses:
  - `postgres` (`postgis/postgis:16-3.4` + `infrastructure/postgres/init.sql`)
  - `backend` (copies `data/national/` and `alembic.ini`; `.dockerignore` blocks `.env`, `*.db`, `backups/`, `data/raw/*`, dev `.joblib`)
  - `worker` (runs `backend.app.automation.scheduler` with `AUTOMATION_SCHEDULER_MODE=dedicated`)
  - `frontend` (builds from root `.` context using `infrastructure/docker/frontend.Dockerfile` + `infrastructure/docker/nginx.conf`)
- **PostGIS Runtime Scope:** Spatial distance calculations in [localities.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/backend/app/api/v1/routes/localities.py) use Python Haversine + centroid coordinates across both SQLite and PostgreSQL so SQLite dev/CI works cleanly; PostgreSQL `postgis/postgis:16-3.4` extension + `ST_Distance` verification is exercised in CI by `postgres-postgis-tests` ([.github/workflows/ci.yml](file:///e:/Real%20Estate%20AI/Real-Estate-AI/.github/workflows/ci.yml)).

---

## 5. Verification Commands (Windows PowerShell)

```powershell
# Python compilation, Alembic & full backend test suite (SQLite; Postgres tests skip cleanly unless TEST_POSTGRES_URL is set)
.\.venv\Scripts\python.exe -m compileall -q backend data_engine ml_engine monitoring ai_agent
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\pytest.exe -v

# Optional live PostgreSQL/PostGIS verification (when Postgres container is running):
$env:TEST_POSTGRES_URL="postgresql+psycopg://prophecy:REPLACE_PASSWORD@localhost:5432/prophecy_ai"
.\.venv\Scripts\pytest.exe tests/integration/test_postgres_postgis_h1.py -v

# Frontend typecheck, build, bundle credential check & Vitest suite
Set-Location frontend
npx tsc --noEmit
npm run build
npm test
```
