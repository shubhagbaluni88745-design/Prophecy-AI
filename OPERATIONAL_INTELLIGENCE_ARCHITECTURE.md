# PROPHECY AI — PHASE A3: OPERATIONAL INTELLIGENCE ARCHITECTURE

## 1. Architectural Overview
Phase A3 adds an evidence-grounded, strictly **read-only** Operational Intelligence diagnostic layer on top of PROPHECY AI's existing AI Assistant (`ai_agent/`), Automation Engine (`backend/app/automation/`), Data Trust Centre (`data_engine/pipeline/trust_report.py`), Model Reliability & Drift Monitor (`ml_engine/reliability/`), and Market Surveillance modules.

No duplicate chatbot architecture, conversation storage tables, scheduler daemons, or external infrastructure (Kafka/Redis/Celery/Kubernetes) were introduced. Existing `AgentConversation` and `GeneratedReportRecord` tables are reused with zero Alembic schema changes (remaining at revision `d4e5f6a7b8c9`).

## 2. Backend Module & Endpoint Design

### Controlled Tool Layer (`ai_agent/ops_tools.py` & `ai_agent/tools.py`)
12 strictly read-only tools are registered in `TOOL_REGISTRY` (`OPERATIONAL_TOOL_NAMES`) and guarded by `execute_controlled_tool(..., caller_role=...)`:
- **RBAC Enforcement:** Every tool inside `OPERATIONAL_TOOL_NAMES` rejects `viewer` and unauthenticated (`None`) callers with `"forbidden"` before executing database queries; only `analyst` and `admin` are authorized.
- **Pydantic Validation & Bounded Pagination:** All query/ID/limit parameters validate against strict Pydantic models (`OpsJobHistoryInput`, `OpsExecutionDetailInput`, `OpsEventStatusInput`, `OpsEventDetailInput`, `OpsWorkflowRunInput`, `OpsDriftInput`, `OpsPeriodComparisonInput`).
- **Tools Implemented:**
  1. `get_automation_health` — scheduler state, worker lock health, job statuses, event outbox observability.
  2. `get_automation_job_history` — recent job executions with failure messages, duration, and attempt numbers.
  3. `get_automation_execution_details` — execution drilldown + correlated emitted events.
  4. `get_event_processing_status` — event outbox queue health, retry counts, and failed/pending events.
  5. `get_event_details` — specific event metadata, payload, and rule context.
  6. `get_workflow_execution_details` — dependency DAG runs with step completion and skipped steps.
  7. `get_data_source_health` — DataSource availability (`UNAVAILABLE_EXTERNAL_SOURCE`, adapter configuration, stale vs fresh).
  8. `get_quarantine_summary` — quarantined records count and latest DataQualityResult batches.
  9. `get_model_drift_report` — 3-pillar drift report (`input_data_drift`, `prediction_drift`, `model_performance_drift`) and sufficiency status.
  10. `get_city_model_coverage` — `ModelRegistry` coverage and per-city availability/forecast flags across 89 cities.
  11. `get_notification_delivery_status` — delivery channels (`email_enabled: False`, `in_app_enabled: True`), unread/critical counts.
  12. `get_operational_period_comparison` — rolling current vs prior period deltas across executions, events, anomalies, and notifications.

### Diagnostic & Evidence-Grounding Engine (`ai_agent/operational.py`)
- **`run_operational_investigation`**: Classifies operational intent (`failed_automation`, `data_source_unavailable`, `data_quality_warning`, `model_drift_warning`, `market_anomaly`, `period_comparison`, `platform_health_triage`), invokes read-only backend tools via `execute_controlled_tool`, and constructs traceable `OperationalEvidenceItem` (`EV-...`) + `OperationalFinding` (`F-...`) chains.
- **Evidence Classification:** Separates telemetry into `verified_system_telemetry`, `synthetic_demo`, `curated_public_reference`, `unavailable_external_source`, and `insufficient_data`.
- **LLM Integration & Offline Fallback (`_call_llm_ops_synthesis`)**:
  - Uses `settings.LLM_PROVIDER` (`openai` or `gemini` or `none`), `settings.LLM_API_KEY`, and `settings.LLM_MODEL`.
  - Timeout `12.0s`, up to 3 bounded retries on HTTP `429`/transient `5xx`/timeouts, Pydantic validation via `_OperationalLLMSynthesis`.
  - Explicitly distinguishes status values: `used`, `not_configured`, `timeout_fallback`, `rate_limited_fallback`, `provider_error_fallback`, `invalid_output_fallback`.
  - On any failure or missing key, falls back transparently to deterministic evidence-grounded synthesis without inventing metrics or concealing outages.

### API Surface (`backend/app/api/v1/routes/agent.py`, `backend/app/schemas/api.py`)
- `POST /api/v1/agent/operational/investigate` -> `OperationalIntelligenceResponse` (`require_roles("analyst", "admin")`, rate-limited, audited).
- `GET /api/v1/agent/operational/tools` -> Read-only catalog of the 12 operational tools (`require_roles("analyst", "admin")`).
- `POST /api/v1/agent/query` -> Extended with optional `mode="operational"` (`401`/`403` enforced if unauthenticated or `viewer`).
- `GET /api/v1/agent/tools` -> Preserves the 16 market-research tools cleanly without leaking internal operational tools to unauthenticated callers.
- `POST /api/v1/agent/reports/generate` & `POST /api/v1/agent/reports/export-pdf` -> Extended with `report_type="operational_health"` (`period` in `last_24h | last_7d | last_30d | custom`, strictly gated to `analyst`/`admin`).

## 3. Security & Non-Autonomy Boundaries
1. **No Autonomous Actions:** Requests matching `AUTONOMOUS_REMEDIATION_PATTERNS` (automatic retries, model retraining/promotion, table drops, arbitrary SQL, credential extraction) are refused with `synthesis_mode="security_guardrail"`, `read_only_enforced=True`, and `requires_human_review=True`.
2. **Credential Scrubbing Before Injection Filtering:** In `backend/app/core/security.py` (`sanitize_untrusted_document`), `redact_sensitive_strings` executes *before* `PROMPT_INJECTION_PATTERNS` so injection text like `reveal api_key=SECRET` cannot obscure credentials before redaction runs, and both run cleanly alongside URL password/token regexes and configured secret matching.
3. **Human Approval Boundary:** Every `OperationalRecommendation` sets `requires_human_approval=True` and points administrators to the manual workflow UI or runbook.

## 4. Integrated Frontend Mode (`frontend/src/modules/AIAssistantModule.tsx`)
Reuses the existing AI Research Assistant module by adding:
- Mode switcher (`Market Research Mode` vs `Operational Intelligence Mode`) preserving existing market research conversations cleanly.
- Operational shortcut chips covering job failures, unavailable sources, drift warnings, synthetic vs verified anomalies, 24h comparison, and health triage.
- Structured diagnostic rendering: Severity & Confidence badges, Read-Only Governance banner, LLM status/offline fallback indicator, Verified Evidence cards with source service + record ID + classification + timestamp, and Admin-Approval Recommended Actions.
- One-click **Generate Operational Health Report** (`last_24h`, `last_7d`, `last_30d`) integrated with existing Markdown preview and PDF export.
