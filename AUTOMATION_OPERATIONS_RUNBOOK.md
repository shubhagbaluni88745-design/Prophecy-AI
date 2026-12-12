# PROPHECY AI — AUTOMATION OPERATIONS RUNBOOK

## 1. Environment Configuration (`backend/app/core/config.py`)

| Variable | Default | Description |
|---|---|---|
| `ENABLE_SCHEDULER` | `True` | Master switch. Set `False` for read/manual API-only operation. |
| `AUTOMATION_SCHEDULER_MODE` | `in_process` | `in_process` (single-process dev), `dedicated` (multi-worker API paired with dedicated scheduler process), or `disabled`. |
| `AUTOMATION_SCHEDULER_LOCK_DIR` | OS temp (`prophecy_ai_scheduler_locks`) | Directory holding OS single-owner lock & owner metadata JSON. |
| `AUTOMATION_HISTORY_RETENTION_DAYS` | `30` | Maximum retention age for terminal execution rows. |
| `AUTOMATION_HISTORY_MAX_ROWS_PER_JOB` | `500` | Maximum retained execution rows per job (`last_execution_id` and `RUNNING` rows are always preserved). |
| `FRESHNESS_CHECK_INTERVAL_MINUTES` | `60` | Interval for `data_source_health_check`. |
| `ANOMALY_SCAN_INTERVAL_MINUTES` | `120` | Interval for `market_surveillance`. |
| `LLM_PROVIDER` | `none` | Optional Operational/Research AI synthesis provider (`none`, `openai`, or `gemini`). Falls back deterministically when `none` or unavailable. |
| `LLM_API_KEY` | empty | Optional API key for `LLM_PROVIDER` (never logged or returned in diagnostic evidence). |
| `LLM_MODEL` | provider default | Target model name when `LLM_PROVIDER` is configured. |

---

## 2. Database Migration & Backup / Recovery (Windows PowerShell)

### Backup Existing SQLite Database
```powershell
.\scripts\backup_db.ps1
```

### Verify / Upgrade Alembic Revision (`d4e5f6a7b8c9`)
```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
```

### Roll Back Phase A2 Schema Only (Preserving Phase A1 Data)
```powershell
.\.venv\Scripts\python.exe -m alembic downgrade c3d4e5f6a7b8
```

### Restore From Backup (if needed)
1. Stop running FastAPI / scheduler processes (`Ctrl+C`).
2. Copy desired backup file from `.\backups\prophecy_dev_<timestamp>.db` back to `.\prophecy_dev.db`.
3. Verify schema revision: `.\.venv\Scripts\python.exe -m alembic current`.

---

## 3. Running PROPHECY AI Locally (Windows PowerShell)

### Mode A: Single-Process Development Mode (Default)
Starts FastAPI + in-process `APScheduler` (`ENABLE_SCHEDULER=True`, `AUTOMATION_SCHEDULER_MODE=in_process`, 1 worker):
```powershell
# Terminal 1 — Backend API + single-owner APScheduler
.\.venv\Scripts\uvicorn.exe backend.app.main:app --host 127.0.0.1 --port 8000

# Terminal 2 — Frontend UI
Set-Location frontend
npm run dev
```

### Mode B: Dedicated Scheduler Production / Multi-Worker Mode
Use when running multiple API workers (`--workers > 1`) or `docker-compose.yml`:
```powershell
# Terminal 1 — Dedicated single-owner scheduler process
$env:ENABLE_SCHEDULER="true"
.\.venv\Scripts\python.exe -m backend.app.automation.scheduler

# Terminal 2 — Multi-worker API (scheduler disabled in API workers)
$env:AUTOMATION_SCHEDULER_MODE="dedicated"
.\.venv\Scripts\uvicorn.exe backend.app.main:app --host 0.0.0.0 --port 8000 --workers 2
```
Stop either process cleanly with `Ctrl+C` (`SIGINT`/`SIGTERM`). Cooperative running workflows receive `cancel_event`, interrupted `RUNNING` states are marked `FAILED`, and the scheduler lock is released cleanly.

### Mode C: Disabled Scheduler Mode (`ENABLE_SCHEDULER=False`)
Disables automatic background ticks while keeping read APIs, health checks, and Admin manual `POST /run` controls active:
```powershell
$env:ENABLE_SCHEDULER="false"
.\.venv\Scripts\uvicorn.exe backend.app.main:app --host 127.0.0.1 --port 8000
```

---

## 4. Verification & Test Commands (Windows PowerShell)

```powershell
# Compile Python bytecode
.\.venv\Scripts\python.exe -m compileall -q backend data_engine ml_engine monitoring ai_agent

# Run Automation Foundation, Hardening, Event Orchestration, and Operational Intelligence tests
.\.venv\Scripts\pytest.exe tests/integration/test_automation_phase_a1.py tests/integration/test_automation_phase_a1_hardening.py tests/integration/test_automation_phase_a2.py tests/integration/test_operational_intelligence_phase_a3.py -v

# Run full Backend Pytest suite
.\.venv\Scripts\pytest.exe -v

# Run Frontend TypeScript check, Vite production build, and Vitest suite
Set-Location frontend
npx tsc --noEmit
npm run build
npm test
```

---

## 5. Security, RBAC & Troubleshooting

- **RBAC Boundaries:**
  - `viewer` / unauthenticated: Read-only automation views (`GET /api/v1/automation/jobs`, `/executions`, `/health`); **401/403 Forbidden** on all Operational Intelligence endpoints (`/agent/operational/investigate`, `/agent/operational/tools`, `/agent/query?mode=operational`, and `operational_health` report generation/PDF export).
  - `analyst`: Permitted to query Operational Intelligence diagnostics (`read_only: True`), read the 12 operational tools, and generate `operational_health` reports; cannot trigger, enable, or disable automation jobs (`403 Forbidden`).
  - `admin`: Full Operational Intelligence + automation mutation controls (`POST /run`, `/enable`, `/disable`, `/events/retry`); every admin mutation and operational investigation writes a secret-sanitized `AuditLog` record.
- **Operational Intelligence Safety & Offline Behaviour:**
  - Requests attempting autonomous retries, model retraining/promotion, table drops, or arbitrary SQL are blocked immediately (`synthesis_mode: "security_guardrail"`, `read_only_enforced: True`, `requires_human_review: True`).
  - When `LLM_PROVIDER=none` or `LLM_API_KEY` is absent (or OpenAI/Gemini returns timeout/`429`/`5xx`/invalid JSON), Operational Intelligence returns verified deterministic findings with explicit `llm_status` (`not_configured`, `timeout_fallback`, `rate_limited_fallback`, `provider_error_fallback`, `invalid_output_fallback`).
- **Troubleshooting Common States:**
  - **`SCHEDULER BLOCKED` / `blocked_multi_worker`:** Multi-worker (`WEB_CONCURRENCY > 1` or `UVICORN_WORKERS > 1`) detected in `in_process` mode. Switch API workers to `AUTOMATION_SCHEDULER_MODE=dedicated` and start one `python -m backend.app.automation.scheduler`.
  - **Exit code `2` from `backend.app.automation.scheduler` (`blocked_lock_held`):** Another scheduler process already holds `SchedulerOwnershipLock` for `DATABASE_URL`. Inspect lock metadata in `%TEMP%\prophecy_ai_scheduler_locks` or verify running processes before restarting.
  - **`409 Conflict` on `POST /jobs/{id}/run`:** Job already has an active `RUNNING` execution; wait for completion or restart if truly orphaned.
  - **`UNAVAILABLE_EXTERNAL_SOURCE` outcome on `Data Source Health Check`:** Expected when RBI/NHB/MOSPI/OGD live APIs or workbooks are unconfigured; confirm `market_data_validated: false` rather than treating it as live market-data validation.
  - **Timeout behavior (`hard_thread_kill_supported: false`):** Workflows exceeding `timeout_seconds` return `FAILED` promptly without blocking the API, while non-cooperative Python threads finish asynchronously on isolated sessions.
