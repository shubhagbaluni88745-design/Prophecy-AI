# PROPHECY AI — PHASE A1 + A1.5: AUTOMATION ARCHITECTURE

## 1. Architectural Overview

PROPHECY AI runs a centralized **APScheduler 3.11.3 + SQLAlchemy** automation engine integrated with FastAPI, PostgreSQL/SQLite persistence, RBAC security, and the React management UI—without introducing external message brokers (Celery/Redis/Kafka).

### Core Components
1. **ORM Persistence (`backend/app/db/models.py`):**
   - `AutomationJob` (`automation_jobs`): stores unique `job_key`, `job_name`, `job_type`, `description`, `is_enabled`, `schedule_type` (`interval` / `cron`), `schedule_config_json`, `max_retries`, `timeout_seconds`, `last_execution_id`, `last_execution_status` (`PENDING`, `RUNNING`, `SUCCESS`, `SKIPPED`, `FAILED`, `DISABLED`), `last_execution_at`, `last_success_at`, and `next_execution_at`.
   - `AutomationExecution` (`automation_executions`): stores `job_id` (FK `automation_jobs.id` `ON DELETE CASCADE`), `triggered_by_user_id` (FK `users.id`), `execution_status`, `trigger_type` (`scheduled` / `manual`), `attempt_number`, `started_at`, `completed_at`, `duration_ms`, secret-redacted `error_message`, `execution_summary_json`, and index `ix_automation_exec_job_started`.
2. **Database Migration (`backend/alembic/versions/c3d4e5f6a7b8_phase_a1_automation_foundation.py`):**
   - Reversible Alembic revision extending `b2c3d4e5f6a7` -> `c3d4e5f6a7b8` non-destructively.
3. **Central Engine (`backend/app/automation/engine.py`):**
   - Manages idempotent registration, crash recovery for stale `RUNNING` executions, future-shifted initial scheduling (`coalesce=True`, `misfire_grace_time=30`), single-owner deployment locking (`SchedulerOwnershipLock`), non-blocking timeouts, retry classification, fallback DB recovery sessions, secret redaction, and bounded history retention.
4. **Dedicated Scheduler Runner (`backend/app/automation/scheduler.py`) & Worker Unification (`monitoring/worker.py`):**
   - `python -m backend.app.automation.scheduler` runs `AutomationEngine` cleanly in single-owner dedicated mode for multi-worker deployments (`monitoring/worker.py:main` delegates directly to `run_dedicated_scheduler`, preserving `evaluate_alert_rules`).
5. **Workflow Registry (`backend/app/automation/workflows.py`):**
   - Five workflows reusing PROPHECY AI ingestion, trust, drift, surveillance, and health checks.
6. **REST APIs (`backend/app/api/v1/routes/automation.py`) & UI (`frontend/src/modules/AutomationModule.tsx`):**
   - Versioned `/api/v1/automation/*` endpoints with RBAC, strict `Path`/`Query` validation, pagination, filtering, and `AuditLog` persistence.

---

## 2. Deployment Topologies & Multi-Worker Safety

APScheduler 3.x is **not safe** when multiple concurrent scheduler processes share the same scheduling responsibility (`https://apscheduler.readthedocs.io/en/3.x/faq.html`).

### Supported Modes (`Settings.AUTOMATION_SCHEDULER_MODE`)
1. **`in_process` (Single-Process Development Default):**
   - FastAPI `lifespan` starts APScheduler `BackgroundScheduler` inside the API process (`ENABLE_SCHEDULER=True`).
   - Protected by TWO runtime deployment guards:
     - Multi-worker env guard: `WEB_CONCURRENCY > 1` or `UVICORN_WORKERS > 1` blocks in-process APScheduler (`scheduler_state="blocked_multi_worker"`, `/api/v1/automation/health` returns `"degraded"`).
     - `SchedulerOwnershipLock`: non-blocking OS file lock (`msvcrt.locking` on Windows, `fcntl.flock` on POSIX) keyed to canonical `DATABASE_URL`, plus `pg_try_advisory_lock` on PostgreSQL.
2. **`dedicated` (Multi-Worker / Container Production Mode):**
   - API processes run with `AUTOMATION_SCHEDULER_MODE=dedicated` (`scheduler_state="delegated_to_dedicated_worker"`): FastAPI serves reads and authorized manual runs (`execute_job` guarded by DB `RUNNING` check + lock) **without** starting an in-process APScheduler.
   - Exactly **one** dedicated scheduler process runs `python -m backend.app.automation.scheduler`, acquires `SchedulerOwnershipLock`, and polls DB job enable/disable sync every 15s (`_internal_job_sync`) so API-side enable/disable changes propagate cleanly across processes.
   - Configured in `docker-compose.yml` (`backend` sets `AUTOMATION_SCHEDULER_MODE=dedicated`, paired with single `worker` container).
3. **`disabled` (`ENABLE_SCHEDULER=False` or `AUTOMATION_SCHEDULER_MODE=disabled`):**
   - Scheduler threads are never started (`scheduler_state="disabled"`).
   - API read endpoints, health diagnostics, and authorized manual triggers remain operational; `/api/v1/automation/health` explicitly discloses `scheduler_enabled: false`.

---

## 3. Registered Workflows, Outcome Classification & Reused Services

| Job Key | Display Name | Default Interval | Max Retries | Timeout | Existing Services Reused |
|---|---|---:|---:|---:|---|
| `data_source_health_check` | Data Source Health Check | `FRESHNESS_CHECK_INTERVAL_MINUTES` (60 min) | 2 | 60s | `RBIDbieConnector`, `NHBResidexConnector`, `MOSPIConnector`, `DataGovInConnector`, `UPReraConnector`, `LicensedListingsConnector`, `compute_data_trust_and_provenance_report` |
| `data_quality_monitoring` | Data Quality Monitoring | 120 min | 2 | 90s | `compute_data_trust_and_provenance_report`, `QuarantinedRecord`, `DataQualityResult` |
| `model_reliability_monitoring` | Model Reliability Monitoring | 180 min | 1 | 120s | `ml_engine.reliability.drift.run_drift_alert_scan` |
| `market_surveillance` | Market Surveillance Scan | `ANOMALY_SCAN_INTERVAL_MINUTES` (120 min) | 1 | 120s | `ml_engine.anomaly.detector.run_anomaly_detection`, `Anomaly` |
| `automated_system_health_check` | Automated System Health Check | 15 min | 1 | 30s | SQLAlchemy `SELECT 1`, `alembic_version`, `prune_execution_history`, `get_scheduler_status` |

### Outcome & Availability Discrimination
Workflow summaries distinguish:
- `SUCCESS` (all checks passed with verified data/connectivity)
- `SUCCESS_WITH_WARNINGS` (execution succeeded, e.g., synthetic-only baseline or drift alerts present)
- `INSUFFICIENT_DATA` (required records absent)
- `UNAVAILABLE_EXTERNAL_SOURCE` (`verified_live_sources == 0` / external feeds offline/adapter-only; `market_data_validated: False`)
- `SKIPPED` (`WorkflowSkippedError`, execution skipped cleanly without error)
- `FAILED` (database connectivity failure, total connector crash, unhandled exception, or timeout)

---

## 4. Retry, Timeout, Recovery & Security Guarantees
- **Retry Classification & Backoff:**
  - Non-retryable (`NonRetryableWorkflowError`, `WorkflowSkippedError`, `ValueError`, `TypeError`, `KeyError`, `PermissionError`, `JobDisabledError`, `FuturesTimeoutError`) stop immediately on attempt 1.
  - Retryable exceptions (`RuntimeError`, `OperationalError`, `ConnectionError`, `TimeoutError`, `OSError`) retry up to `max_retries` with bounded exponential backoff.
- **Timeout Behavior & Explicit Limitation:**
  - `ThreadPoolExecutor` is managed without blocking `__exit__`: on `FuturesTimeoutError`, `cancel_event.set()` signals cooperative termination and `pool.shutdown(wait=False, cancel_futures=True)` returns control cleanly to mark `FAILED`.
  - **Honest Python Limitation:** Python OS threads executing blocking/C-extension code cannot be forcefully killed from outside (`hard_thread_kill_supported: False`); non-cooperative timed-out threads finish asynchronously on isolated DB sessions while the engine marks the job `FAILED` at timeout.
- **Failure Recovery & Retention:**
  - Isolated per-attempt DB sessions protect the parent control-plane session; if final status persistence fails, `_persist_terminal_state` falls back to a fresh recovery session (`_session_factory` or `db.get_bind()`).
  - Both graceful `shutdown()` and startup `ensure_default_jobs()` recover stale `RUNNING` rows cleanly to `FAILED`.
  - `prune_execution_history` bounds history via `AUTOMATION_HISTORY_RETENTION_DAYS` (30) and `AUTOMATION_HISTORY_MAX_ROWS_PER_JOB` (500) while preserving `RUNNING` rows and each job's `last_execution_id`.
- **Security & Validation:**
  - `get_current_user` (HTTP `401`) on reads; `require_roles("admin")` (HTTP `403`) + `AuditLog` on `run`/`enable`/`disable`; `Path(ge=1)` & strict `Query` validators (HTTP `422`); recursive secret redaction across `error_message` and `execution_summary_json` (covering JWTs, Bearer headers, API keys, passwords, DB URLs, and runtime secrets).
