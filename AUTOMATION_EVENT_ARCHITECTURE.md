# PROPHECY AI — PHASE A2: EVENT-AWARE AUTOMATION & ORCHESTRATION ARCHITECTURE

## 1. Architectural Overview

Phase A2 extends PROPHECY AI's Phase A1/A1.5 APScheduler + SQLAlchemy Automation Engine with a transactional event outbox, controlled event rules, sequential dependency-aware workflow orchestration, and an in-app Notification Centre — using existing PostgreSQL/SQLite persistence cleanly without Kafka, RabbitMQ, Redis, or Celery.

---

## 2. Database Schema & Migration (`d4e5f6a7b8c9` revising `c3d4e5f6a7b8`)

- **New Tables (`backend/app/db/models.py`):**
  1. `automation_events` (`AutomationEvent`): transactional outbox storing `event_uid`, `event_type`, `event_source`, `correlation_id`, unique `idempotency_key`, sanitized `payload_json`, `processing_status` (`PENDING`, `PROCESSING`, `PROCESSED`, `FAILED`), `retry_count`, `max_retries`, `next_retry_at`, `processed_at`, `processing_duration_ms`, secret-redacted `error_details`, `result_summary_json`, and `source_execution_id`.
  2. `automation_event_rules` (`AutomationEventRule`): controlled rule registry storing `rule_key`, `event_type`, `severity`, `is_enabled`, `cooldown_minutes`, `dedup_window_minutes`, `action_type` (`notify` / `trigger_workflow` / `notify_and_workflow`), `target_workflow_key`, `notification_category`, `threshold_note`, and `last_triggered_at`.
  3. `automation_workflows` (`AutomationWorkflow`): multi-step orchestration definitions (`data_intelligence_pipeline`, `platform_resilience_sweep`) referencing existing `AutomationJob` keys via `steps_json` (`step_key`, `job_key`, `depends_on`, `condition`, `required`).
  4. `automation_workflow_runs` (`AutomationWorkflowRun`): parent pipeline runs recording `correlation_id`, `trigger_event_id`, `status` (`RUNNING`, `SUCCESS`, `PARTIAL_SUCCESS`, `FAILED`), `step_results_json` (child `execution_id`, status, skip reasons), and `summary_json`.
- **Extended Existing Tables (Non-Duplicating & Reversible):**
  - `automation_executions`: added nullable `correlation_id`, `parent_workflow_run_id`, and `trigger_event_id`.
  - `notifications`: added `category`, `source_event_id`, `related_execution_id`, `city_id`, `locality_id`, `dedup_key`, `acknowledged_at`, `acknowledged_by_user_id`, `delivery_channel` (`in_app`), and `email_delivery_status` (`disabled_not_configured`).
  - `user_preferences`: added `notify_system_failures`, `notify_data_quality`, `notify_automation_events`, `minimum_notification_severity`, `in_app_notifications_enabled`, and `email_notifications_enabled`.

---

## 3. Event Lifecycle & Loop Prevention

```
Condition Observed (Job / Workflow)
   │
   ▼  enqueue_event(idempotency_key, payload [sanitized])
automation_events [PENDING]  ──(duplicate idempotency_key)──▶ Return existing row
   │
   ▼  Background _event_tick (5s) / process_pending_events / Admin Retry
automation_events [PROCESSING]  ──(stale timeout recovery)──▶ PENDING / FAILED
   │
   ├─► Cooldown check (`cooldown_minutes`)
   ├─► Rule action = notify ──► create_notification (in-app, dedup_window, secret-redacted)
   └─► Rule action = trigger_workflow ──► Loop Guard (`loop_depth < MAX_EVENT_CHAIN_DEPTH=1`
                                          & non-self-triggering) ──► WorkflowOrchestrator
   │
   ▼ Commit succeeds?
   ├─ Yes ──► [PROCESSED] (`event_processed: true`, `notifications_persisted`, `external_email: 0`)
   └─ No  ──► Rollback, increment `retry_count`, exponential backoff (`next_retry_at`), else [FAILED]
```

### Supported Event Types
`DATA_SOURCE_UNAVAILABLE`, `DATA_SOURCE_RECOVERED`, `DATA_QUALITY_DEGRADED`, `DATA_QUALITY_RECOVERED`, `MODEL_DRIFT_WARNING`, `MODEL_DRIFT_CRITICAL`, `MARKET_ANOMALY_DETECTED`, `AUTOMATION_JOB_FAILED`, `AUTOMATION_JOB_RECOVERED`, `SYSTEM_HEALTH_DEGRADED`, `SYSTEM_HEALTH_RECOVERED`.

---

## 4. Orchestration Pipelines & Dependencies

1. **`data_intelligence_pipeline` ("Data Intelligence Pipeline"):**
   - Step 1: `data_source_health_check` (`required: true`)
   - Step 2: `data_quality_monitoring` (`depends_on: ["source_health"]`, `condition: "dependency_completed"`, `required: true`)
   - Step 3: `model_reliability_monitoring` (`depends_on: ["data_quality"]`, `condition: "quality_passed_and_data_present"`, `required: false`) — skipped cleanly if data quality failed or returned `INSUFFICIENT_DATA`; never retrains/promotes models.
   - Step 4: `market_surveillance` (`depends_on: ["data_quality"]`, `condition: "quality_passed_and_data_present"`, `required: false`) — skipped cleanly if data quality failed or returned `INSUFFICIENT_DATA`.
2. **`platform_resilience_sweep` ("Platform Resilience & Surveillance Sweep"):**
   - Step 1: `automated_system_health_check` (`required: true`)
   - Step 2 & 3: `data_source_health_check` and `market_surveillance` (`depends_on: ["system_health"]`, `condition: "dependency_succeeded"`) — skipped cleanly (`SKIPPED`) when Step 1 fails.

---

## 5. Notification Channels & Honest Email Posture

- **In-App Channel:** Active (`delivery_channel="in_app"`), searchable, filterable by severity/unread/category, deduplicated via `dedup_key`, supports Read, Mark All Read, and Critical Alert Acknowledgement (`acknowledged_at`, `acknowledged_by_user_id`).
- **Email Channel:** Explicitly disabled (`email_delivery_status="disabled_not_configured"`) because SMTP/provider credentials are not configured. Attempts to enable email in `PUT /api/v1/notifications/preferences` keep `email_notifications_enabled: false` and return an explanatory warning. In-app notifications are never marked as emailed.

---

## 6. Security, Privacy & RBAC

- All `/api/v1/automation/*` and `/api/v1/notifications/*` routes enforce `get_current_user` (`401` unauthenticated).
- Admin-only actions (`POST /automation/jobs/{id}/run|enable|disable`, `POST /automation/workflows/{id}/run`, `POST /automation/events/{id}/retry`, `PUT /automation/rules/{id}`) strictly enforce `require_roles("admin")` (`403` for viewer/analyst) and record `AuditLog` rows.
- User notifications and preferences enforce strict per-user isolation (`Notification.user_id` ownership check returns `403` across users; `UserPreference` is scoped strictly to `current_user.id`).
- `redact_secrets` + `sanitize_secret_text` scrub JWTs, Bearer tokens, API keys, DB connection-string passwords, and runtime secrets before persisting events, summaries, error details, notifications, and audit logs.
