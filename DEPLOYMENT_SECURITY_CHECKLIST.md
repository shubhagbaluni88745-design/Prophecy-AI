# PROPHECY AI — DEPLOYMENT SECURITY CHECKLIST (PUBLIC DEMO / BETA)

Review and verify every control before exposing `prophecy-ai.pages.dev` and `prophecy-ai-api.onrender.com` publicly:

## 1. Secrets & Repository Hygiene
- [ ] `.env`, `*.db`, `backups/`, `*.pem`, `*.key`, and `frontend/dist/` remain listed in `.gitignore`.
- [ ] Zero real API keys, passwords, JWT secrets, or Supabase connection URIs exist in Git history or frontend `dist/` bundles.
- [ ] Strong `SECRET_KEY` (`>= 32` bytes random hex) and distinct `PREVIEW_TOKEN_SIGNING_KEY` configured in Render Secret Env Vars.
- [ ] `APP_ENV=production` enforced (triggers fail-fast `validate_runtime_security()` on weak secrets or wildcard CORS).

## 2. Database & Credential Isolation
- [ ] Local `prophecy_dev.db` is **NOT** uploaded or mirrored verbatim to Supabase (`12,634` local quarantine records, local `users`, `audit_logs`, and `agent_conversations` remain excluded).
- [ ] Public demo DB seeded strictly via `scripts/prepare_public_demo_db.py` with `APP_ENV=production`, confirming `admin@prophecy.ai` (`ProphecyAdmin!2026`) and `analyst@prophecy.ai` (`ProphecyAnalyst!2026`) do **not** exist in the public DB.
- [ ] `DATABASE_URL` uses TLS (`?sslmode=require`) and minimal pool bounds (`DB_POOL_SIZE=3`, `DB_MAX_OVERFLOW=5`).

## 3. API Access Control, Docs & Rate Limiting
- [ ] Interactive Swagger/OpenAPI docs disabled (`ENABLE_API_DOCS=false` -> `/docs`, `/redoc`, `/openapi.json` return `404`).
- [ ] CORS restricted exclusively to exact frontend origin (`CORS_ORIGINS=https://prophecy-ai.pages.dev`, never `*`).
- [ ] Anonymous visitors cannot access `/api/v1/system/audit-logs`, `/system/quarantine`, `/system/train`, `/system/d3/*`, `/automation/*`, `/agent/operational/*`, or `POST /alerts`.
- [ ] Public `/api/v1/system/data-health` strips `raw_payload` for unauthenticated/viewer callers, and `/system/model-health` redacts `MLFLOW_TRACKING_URI`.
- [ ] Self-registration (`POST /api/v1/auth/register`) assigns strictly `role="viewer"` and is rate-limited (`RATE_LIMIT_AUTH=15/minute`); `/agent/query` is limited (`RATE_LIMIT_AGENT=15/minute`); global default limit (`60/minute`) and `MAX_REQUEST_BODY_BYTES=2097152` active.

## 4. Data Provenance & Upload Safeguards
- [ ] Synthetic NCR data, official aggregate `RBI DBIE`/`MoSPI` indicators, and unconfigured `0/89` property-level readiness remain transparently disclosed in the Public Beta UI banner.
- [ ] File uploads restricted to authenticated `analyst`/`admin` users, `<= 10 MB`, `<= 25,000` rows, MIME/magic-byte validation, XXE/macro/formula blocking, and admin-reviewed dataset licences.

## 5. Edge Security Headers
- [ ] Cloudflare Pages serves `frontend/public/_headers` (`X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy`, strict `CSP`) and `frontend/public/_redirects` SPA fallback.
- [ ] FastAPI returns `X-Request-ID`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, and `Cache-Control: no-store` on `/auth/*`, with `redact_secrets()` applied to JSON logs.
