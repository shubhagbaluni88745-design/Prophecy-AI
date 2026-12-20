# PROPHECY AI — PHASE H5: AUTHENTICATION & SECURITY REVIEW

**Branch / Base HEAD:** `main` @ `97e840e08b1786004ff30b3672c36d65f73146c8` (+ H5 review hardening diffs)  
**Verification State:** Backend **`135 passed, 4 skipped`** (`TEST_POSTGRES_URL` unset locally); Frontend **`22` files / `46` tests passed**, `tsc --noEmit` passed, `vite build` passed (`5.34s`).

---

## 1. Security Control Verification

| Security Area | Implementation Reviewed | Verdict & Notes |
|---|---|---|
| **Registration & Login (`/api/v1/auth/*`)** | `auth.py`, `schemas/api.py:6-20`, `deps.py` | Self-registration enforces valid email format, password complexity (`>= 8` chars with letters + digits), assigns `role="viewer"` (least privilege), and checks `is_active` on login & refresh. |
| **Password Hashing** | `backend/app/core/security.py:13` (`CryptContext(schemes=["pbkdf2_sha256", "bcrypt"], deprecated="auto")`) | Strong salted password hashing; plaintext passwords never logged (`mask_email()` used in auth audit logs). |
| **JWT / Session Expiry & Type Binding** | `security.py:32-69`, `deps.py:16-39` | `HS256` tokens enforce `exp`/`iat` (`60` min access, `7` days refresh); `get_current_user` requires `type == "access"`, `/auth/refresh` requires `type == "refresh"`, and `validate_runtime_security` fails fast in `production`/`staging` if `SECRET_KEY` is `< 32` chars or contains placeholders. |
| **Role-Based Authorization (RBAC)** | `deps.py:57-66` (`require_roles`) | Strict hierarchical/explicit role enforcement (`viewer`, `analyst`, `admin`) via HTTP `401` (unauthenticated) / `403` (insufficient role). |
| **Default Demo Credentials Protection** | `data_engine/pipeline/demo_generator.py:287-320` | **Hardened in H1/H5:** In `production`/`staging`, refuses hardcoded dev passwords (`ProphecyAdmin!2026`, `ProphecyAnalyst!2026`, `ProphecyViewer!2026`); accounts are only created when distinct env vars (`>= 12` chars) are explicitly supplied. |
| **Authentication & Endpoint Rate Limiting** | `rate_limit.py`, `auth.py`, `agent.py`, `simulation.py` | `SlowAPIMiddleware` enforces global default (`60/minute` in `render.yaml`), tighter `RATE_LIMIT_AUTH` (`15/minute` in `render.yaml`) on `/register`, `/login`, `/refresh`, and `RATE_LIMIT_AGENT` (`15/minute`) on `/agent/*`. |
| **CORS & Interactive Docs Restrictions** | `config.py:79-91, 108-129`, `main.py:67-86` | `APP_ENV=production` forbids wildcard `*` or empty `CORS_ORIGINS`, disables `/docs`, `/redoc`, and `/openapi.json`, and returns `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, and `Cache-Control: no-store` on `/auth/*`. |
| **File Upload & Request Size Safeguards** | `main.py:92-100`, `bulk_parsers.py:23-100`, `system.py` | JSON payload size capped at `2 MiB` (`MAX_REQUEST_BODY_BYTES`); manual dataset uploads gated on `analyst`/`admin` + dataset licence review + single-use SHA-256 bound HMAC token (`PREVIEW_TOKEN_SIGNING_KEY`), `<= 10 MB`, `<= 25,000` rows, MIME/magic bytes, and XXE/macro/formula checks. |
| **Error Responses & Sensitive Logging** | `main.py:119-121`, `core/logging.py:7-45` | Unhandled server errors return generic `Internal server error` + `request_id`; `JsonFormatter` applies `redact_secrets()` to Bearer tokens, JWTs, API keys, passwords, and DB connection passwords in URLs. |

---

## 2. Vulnerabilities Identified & Fixed in H5 Review

1. **Fixed — Unauthenticated Reviewer Email & Server Path Disclosure (`GET /api/v1/system/official-datasets`):** Previously returned `approved_by_email` and `local_file_path` publicly. Now redacts both to `None` unless the caller holds `analyst` or `admin` credentials ([system.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/backend/app/api/v1/routes/system.py)), verified by `test_h5_official_datasets_redacts_reviewer_email_and_local_path_for_non_privileged`.
2. **Fixed — Cross-Visitor Anonymous Chat History Exposure (`GET /api/v1/agent/history`):** Previously returned all global `AgentConversation` rows where `user_id IS NULL` whenever `session_id` was omitted. Now returns `{"items": []}` anonymously without an explicit `session_id` and scopes logged-in calls without `session_id` to `current_user.id` ([agent.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/backend/app/api/v1/routes/agent.py)), verified by `test_h5_agent_history_blocks_anonymous_cross_visitor_listing`.
3. **Fixed — Local SQLite Protection Gate (`scripts/prepare_public_demo_db.py`):** Added `_assert_safe_target_database()` refusing execution against `prophecy_dev.db` or `backups/` ([prepare_public_demo_db.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/scripts/prepare_public_demo_db.py)), verified by `test_h5_prepare_public_demo_db_refuses_protected_sqlite_and_backups`.

---

## 3. Complete Endpoint Access Matrix

| Route Group / Endpoint | Anonymous | Viewer (`viewer`) | Analyst (`analyst`) | Admin (`admin`) | Notes |
|---|---|---|---|---|---|
| `GET /health` | Allow | Allow | Allow | Allow | DB connectivity + `schema_revision` only |
| `POST /auth/register`, `/login`, `/refresh` | Allow | Allow | Allow | Allow | Rate-limited (`RATE_LIMIT_AUTH`); register strictly creates `viewer` |
| `GET /auth/me` | `401` | Allow | Allow | Allow | Own user profile only |
| `GET /market/*`, `/localities/*`, `/news`, `/infrastructure`, `/investment/*` | Allow | Allow | Allow | Allow | Public market/geo/analytics read + stateless yield math |
| `GET /property/coverage`, `POST /property/valuation` | Allow | Allow | Allow | Allow | Returns `503` if model artifact missing on ephemeral Render disk |
| `POST /simulation/run` | Allow | Allow | Allow | Allow | Stateless hypothetical simulation (rate-limited) |
| `GET/POST/PATCH/DELETE /simulation/scenarios*` | `401` | Allow (own) | Allow (own) | Allow (own) | Strict `user_id` ownership isolation |
| `GET /surveillance/anomalies`, `/intelligence` | Allow | Allow | Allow | Allow | Read-only anomaly & intelligence summaries |
| `PATCH /surveillance/anomalies/{id}` | `401` | `403` | Allow | Allow | Anomaly review mutation |
| `GET /alerts` | Allow | Allow | Allow | Allow | Public read-only alert/notification feed |
| `PATCH /alerts/notifications/{id}/read`, `/read-all` | `401` | Allow | Allow | Allow | Notification read-state mutation |
| `POST /alerts` | `401` | `403` | Allow | Allow | Alert rule creation |
| `/notifications/*`, `/workspace/*` (`preferences`, `watchlist`, `searches`, `reports`) | `401` | Allow (own) | Allow (own) | Allow (own) | Note `/workspace/overview-context` uses `get_optional_user` cleanly (returns anonymous geo/news context when unauthenticated) |
| `POST /agent/query` (`mode != operational`), `GET /agent/tools` | Allow | Allow | Allow | Allow | Rate-limited deterministic research tools |
| `GET /agent/sessions/{sid}` | `sid` only (anon) | `sid` / own | `sid` / own | `sid` / own | Strict session ownership filter |
| `GET /agent/history` | `[]` unless `sid` | Own only | Own only | Own only | **Fixed in H5:** anonymous global prompt enumeration blocked |
| `POST /agent/reports/generate`, `/export-pdf` | `401` | Public types only | Allow (incl. ops) | Allow (incl. ops) | `operational_health` requires `analyst`/`admin` |
| `POST /agent/query?mode=operational`, `/operational/investigate`, `GET /operational/tools` | `401` | `403` | Allow | Allow | Operational diagnostics restricted |
| `GET /system/data-health`, `/model-health`, `/official-datasets` | Redacted | Redacted | Full | Full | **Hardened in H5/H3:** masks `raw_payload`, `mlflow_tracking_uri`, `approved_by_email`, `local_file_path` |
| `GET /system/model-drift`, `/location-inventory`, `/geographic-coverage`, `/d3/readiness` | Allow | Allow | Allow | Allow | Public transparency/readiness metrics only |
| `GET /system/quarantine`, `POST /drift-scan`, `/sync`, `/anomaly-scan`, `/d3/*`, `/official-datasets/acquire`, `PATCH /drift-alerts/{id}`, `GET /authorization-reviews` | `401` | `403` | Allow | Allow | Analyst/Admin operational & ingestion controls |
| `POST /system/train`, `GET /system/audit-logs`, `POST /official-datasets/register-authorized`, `/review-authorization` | `401` | `403` | `403` | Allow | Strictly Admin-only governance & training |
| `GET /automation/*` (`jobs`, `executions`, `events`, `rules`, `workflows`, `health`) | `401` | Allow | Allow | Allow | Authenticated read-only visibility (`get_current_user`) |
| `POST/PUT /automation/*` (`run`, `enable`, `disable`, `retry`, `rules/{id}`) | `401` | `403` | `403` | Allow | Strictly Admin-only scheduler & rule mutations |
