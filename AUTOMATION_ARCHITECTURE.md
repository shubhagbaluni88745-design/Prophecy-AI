# PROPHECY AI — PHASE A1: AUTOMATION ARCHITECTURE

## 1. Architectural Overview

Phase A1 introduces a centralized, in-process **APScheduler + SQLAlchemy** automation engine inside the existing FastAPI backend, avoiding unnecessary distributed broker infrastructure (Celery/Redis) while maintaining strict reliability, database isolation, RBAC enforcement, and non-fabrication guarantees.

### Key Components
1. **ORM Persistence (`backend/app/db/models.py`):**
   - `AutomationJob` (`automation_jobs`): stores unique `job_key`, `job_name`, `job_type`, `description`, `is_enabled`, `schedule_type` (`interval` / `cron`), `schedule_config_json`, `max_retries`, `timeout_seconds`, `last_execution_id`, `last_execution_status` (`PENDING`, `RUNNING`, `SUCCESS`, `FAILED`, `DISABLED`), `last_execution_at`, `last_success_at`, and `next_execution_at`.
   - `AutomationExecution` (`automation_executions`): stores `job_id` (FK `automation_jobs.id` `ON DELETE CASCADE`), `triggered_by_user_id` (FK `users.id`), `execution_status`, `trigger_type` (`scheduled` / `manual`), `attempt_number`, `started_at`, `completed_at`, `duration_ms`, `error_message` (secret-redacted), `execution_summary_json`, and composite index `ix_automation_exec_job_started`.
2. **Database Migration (`backend/alembic/versions/c3d4e5f6a7b8_phase_a1_automation_foundation.py`):**
   - Reversible Alembic revision extending `b2c3d4e5f6a7` -> `c3d4e5f6a7b8` non-destructively with table existence checks.
3. **Central Engine (`backend/app/automation/engine.py`):**
   - Backed by `apscheduler.schedulers.background.BackgroundScheduler` (`APScheduler==3.11.3`), governed by `Settings.ENABLE_SCHEDULER`.
   - Hooked cleanly into FastAPI `lifespan` (`backend/app/main.py`): startup is wrapped in exception isolation so scheduler errors never prevent FastAPI from booting, and shutdown calls `scheduler.shutdown(wait=False)`.
4. **Workflow Registry (`backend/app/automation/workflows.py`):**
   - Connects directly to existing PROPHECY AI services without duplicating pipelines or auto-promoting models.
5. **REST APIs (`backend/app/api/v1/routes/automation.py`) & UI (`frontend/src/modules/AutomationModule.tsx`):**
   - Versioned `/api/v1/automation/*` endpoints with RBAC, pagination, and audit logging.
   - Integrated `Automation` tab inside the existing dark-navy React dashboard (`frontend/src/App.tsx`).

---

## 2. Registered Workflows & Reused Services

| Job Key | Display Name | Default Interval | Existing Services Reused | Strict Boundaries |
|---|---|---:|---|---|
| `data_source_health_check` | Data Source Health Check | `FRESHNESS_CHECK_INTERVAL_MINUTES` (60 min) | `RBIDbieConnector`, `NHBResidexConnector`, `MOSPIConnector`, `DataGovInConnector`, `UPReraConnector`, `LicensedListingsConnector`, `compute_data_trust_and_provenance_report` | Offline/credential connector checks only; never claims unverified sources are live |
| `data_quality_monitoring` | Data Quality Monitoring | 120 min | `compute_data_trust_and_provenance_report`, `QuarantinedRecord`, `DataQualityResult` | Reports scorecard, duplicates, staleness, and quarantine counts read-only |
| `model_reliability_monitoring` | Model Reliability Monitoring | 180 min | `ml_engine.reliability.drift.run_drift_alert_scan` | Never retrains, replaces, or promotes models (`auto_promotion_attempted=False`) |
| `market_surveillance` | Market Surveillance Scan | `ANOMALY_SCAN_INTERVAL_MINUTES` (120 min) | `ml_engine.anomaly.detector.run_anomaly_detection`, `Anomaly` | Separates `synthetic_anomaly_records` vs `verified_anomaly_records` |
| `automated_system_health_check` | Automated System Health Check | 15 min | SQLAlchemy `SELECT 1`, `alembic_version`, `AutomationEngine.get_scheduler_status` | Verifies DB connectivity, migration head, and active scheduler state |

---

## 3. Reliability, Overlap Prevention & Security Controls

1. **Duplicate Job Prevention on Repeated Startups:** `ensure_default_jobs(db)` upserts strictly by unique `job_key`, and APScheduler registers each job with `id=job.job_key, replace_existing=True`.
2. **Startup Replay Prevention:** On `sync_scheduler_jobs`, any missing or past `next_execution_at` is scheduled into the future (`_compute_next_run(job, now)`) with `coalesce=True` and `misfire_grace_time=30`, preventing missed-tick replay bursts across restarts. Any orphaned `RUNNING` rows from an abrupt crash are recovered to `FAILED`.
3. **Overlapping Execution Prevention:** Non-blocking per-job `threading.Lock` + `_active_job_keys` + DB query for active `RUNNING` executions + APScheduler `max_instances=1`. Concurrent manual triggers return HTTP `409 Conflict` (`AlreadyRunningError`), while concurrent scheduled ticks log and skip cleanly.
4. **Retries, Timeouts & Error Redaction:** Configurable `max_retries` and `ThreadPoolExecutor` timeout (`timeout_seconds`) isolate failures per attempt; errors pass through `redact_secrets(...)` before persistence.
5. **Offset-Naive / Offset-Aware Normalization:** `_ensure_utc(...)` guarantees SQLite naive timestamps compare safely with UTC-aware `datetime.now(timezone.utc)`.
6. **RBAC & Audit Logging:**
   - All `/api/v1/automation/*` read endpoints require authentication (`get_current_user` -> `401` unauthenticated).
   - `POST .../run`, `.../enable`, `.../disable` strictly require `role == "admin"` (`403` for `viewer` and `analyst`) and persist `AuditLog` rows (`automation_job_manual_run`, `automation_job_enabled`, `automation_job_disabled`).

---

## 4. Local Run & Configuration Commands

- **Environment Flags (`backend/app/core/config.py`):**
  - `ENABLE_SCHEDULER=True`
  - `FRESHNESS_CHECK_INTERVAL_MINUTES=60`
  - `ANOMALY_SCAN_INTERVAL_MINUTES=120`
- **Apply Migration:**
  - `.\.venv\Scripts\python.exe -m alembic upgrade head`
- **Start Backend Server Locally:**
  - `.\.venv\Scripts\uvicorn.exe backend.app.main:app --reload`
- **Start Frontend Locally:**
  - `Set-Location frontend; npm run dev`
- **Run Phase A1 Tests:**
  - Backend: `.\.venv\Scripts\pytest.exe tests/integration/test_automation_phase_a1.py -v`
  - Frontend: `Set-Location frontend; npx vitest run src/modules/AutomationModule.test.tsx`
