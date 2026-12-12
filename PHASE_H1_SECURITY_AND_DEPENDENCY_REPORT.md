# PROPHECY AI — PHASE H1 SECURITY & DEPENDENCY AUDIT REPORT

**Date:** 2026-12-12  
**Baseline Commit:** `b05dbba` (`main`)  
**Alembic Revision:** `d4e5f6a7b8c9 (head)`

---

## 1. H1.1 Security & Authentication Corrections Applied

1. **Removal of Hardcoded Demo Credentials (`SEC-01` — Resolved in Client Bundle):**
   - Updated [frontend/src/App.tsx](file:///e:/Real%20Estate%20AI/Real-Estate-AI/frontend/src/App.tsx) so `email` and `password` login modal state always initialize to empty strings (`""`), removed the hardcoded `"Use Demo Analyst"` (`analyst@prophecy.ai` / `ProphecyAnalyst!2026`) and `"Use Demo Admin"` (`admin@prophecy.ai` / `ProphecyAdmin!2026`) buttons from production bundles, and gated optional dev autofill strictly behind `import.meta.env.DEV && import.meta.env.VITE_DEV_DEMO_EMAIL && import.meta.env.VITE_DEV_DEMO_PASSWORD`.
   - Verified production bundle `frontend/dist/**/*.js` contains zero occurrences of `ProphecyAnalyst!2026`, `ProphecyAdmin!2026`, `analyst@prophecy.ai`, or `admin@prophecy.ai`.
   - **Credential Hygiene Notice:** Because `"analyst@prophecy.ai"` (`ProphecyAnalyst!2026`) and `"admin@prophecy.ai"` (`ProphecyAdmin!2026`) existed in historical Git commits prior to H1, **rotate/replace these passwords immediately** before exposing any shared or staging database seeded with default users. Git history was intentionally preserved (no rewrite).
2. **Authoritative PDF Export Authentication (`SEC-03` — Resolved):**
   - Added `apiFetchBlob` to [frontend/src/api/client.ts](file:///e:/Real%20Estate%20AI/Real-Estate-AI/frontend/src/api/client.ts) sharing the single `authorizedRequest()` transport path, `getStoredToken()` (`"prophecy_access_token"`), `Authorization: Bearer ...` injection, and `401 -> setStoredAuth(null, null)` cleanup without logging or surfacing JWTs in error messages.
   - Migrated [frontend/src/modules/AIAssistantModule.tsx](file:///e:/Real%20Estate%20AI/Real-Estate-AI/frontend/src/modules/AIAssistantModule.tsx) (`downloadSavedReportPdf`, `handleDownloadPdf`) and [frontend/src/modules/MarketSimulationModule.tsx](file:///e:/Real%20Estate%20AI/Real-Estate-AI/frontend/src/modules/MarketSimulationModule.tsx) (`handleExportPdf`) off the broken `"prophecy_token"` key onto `apiFetchBlob`.
   - Verified via [AuthSecurityH1.test.tsx](file:///e:/Real%20Estate%20AI/Real-Estate-AI/frontend/src/modules/AuthSecurityH1.test.tsx) and backend [test_agent_reports_phase5.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/tests/integration/test_agent_reports_phase5.py) (`401` when unauthenticated; `403` for `viewer` on operational reports).
3. **Authentication Storage Posture (Documented Unchanged Architecture):**
   - Access tokens are currently persisted in browser `localStorage` under `prophecy_access_token` ([client.ts](file:///e:/Real%20Estate%20AI/Real-Estate-AI/frontend/src/api/client.ts)); refresh tokens are issued by `/api/v1/auth/login` and `/refresh` ([auth.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/backend/app/api/v1/routes/auth.py)) without a server-side `jti` revocation denylist. Consequently, authentication is **not XSS-proof**, and migrating to `HttpOnly; Secure; SameSite=Lax` cookies + server-side refresh rotation remains scheduled as a dedicated future phase requiring full CSRF/CORS compatibility.

---

## 2. H1.5 Dependency Security & Supply-Chain Audit

### Tool Availability & Execution Status

| Tool / Target | Execution Status | Observed Output & Limitation |
|---|---|---|
| `python -m pip check` | **EXECUTED (PASS)** | `No broken requirements found.` across `.venv` (`127` pinned packages in [requirements.txt](file:///e:/Real%20Estate%20AI/Real-Estate-AI/requirements.txt)). |
| `pip-audit` | **NOT INSTALLED / NOT TESTED** | `pip-audit` is not installed in `.venv` (and packages were not installed per audit rules). Python CVE advisories cannot be verified against an online advisory DB in this offline environment. |
| `npm audit --json` (`frontend/`) | **BLOCKED (HTTP 403)** | `npm error audit endpoint returned an error: 403 Forbidden - POST https://registry.npmjs.org/-/npm/v1/security/advisories/bulk` under network-restricted environment policy. |

*Notice: Because live CVE database lookups (`pip-audit` and `npm audit`) could not execute online, the dependency tree MUST NOT be claimed vulnerability-free until an online CI/admin CVE scan completes.*

### Local Manifest, Lockfile, Container & CI Review Findings

| Severity | Target / Artifact | Evidence & Finding | Recommended Remediation (Approve Before Upgrading) |
|---|---|---|---|
| **Medium** | Python CVE Verification (`requirements.txt`, `127` pinned packages) | Unable to run `pip-audit` locally; key web/security/ML deps (`fastapi==0.166.0`, `starlette==1.10.0`, `PyJWT==2.15.1`, `cryptography==50.0.2`, `passlib==1.9.6`, `bcrypt==5.1.0`, `urllib3==2.8.0`, `requests==2.34.2`, `pillow==13.0.0`, `Jinja2==3.1.6`) are explicitly pinned, but upstream advisories are **unverified offline**. | Add `pip-audit -r requirements.txt` to networked GitHub Actions CI security job. |
| **Medium** | `requirements.txt:124` (`wrapt==2.6.0.dev1`) | Prerelease development version (`2.6.0.dev1`) pinned directly in production `requirements.txt`. | Replace with a stable released `wrapt` version once verified with `mlflow`/`opentelemetry` dependencies in a clean env. |
| **Medium** | Frontend CVE Verification (`frontend/package.json` & `package-lock.json`) | Lockfile present (`npm ci` supported in CI); core deps (`react@^18.3.1`, `vite@^6.0.3`, `leaflet@^1.9.4`, `recharts@^2.14.1`) could not be audited because `npm audit` returned `403` offline. | Run `npm audit --omit=dev` in GitHub Actions CI or networked workstation and patch any High/Critical advisories. |
| **Low** | GitHub Actions tags ([.github/workflows/ci.yml](file:///e:/Real%20Estate%20AI/Real-Estate-AI/.github/workflows/ci.yml)) | Uses `actions/checkout@v4`, `actions/setup-python@v5`, `actions/setup-node@v4`; older Node 20 action runtimes emit GitHub runner deprecation warnings (`Node.js 20 is deprecated`). | Upgrade official GitHub Actions to Node 24-compatible major versions when ready in CI. |
| **Low** | `ml_engine/valuation/predictor.py` (`joblib.load`) | Loads `.joblib` binaries from local `MODEL_ARTIFACTS_DIR` without SHA-256 signature verification against `ModelRegistry`. | Persist artifact SHA-256 in `ModelRegistry` and verify checksum before `joblib.load`. |
| **Informational** | Docker Base Images ([backend.Dockerfile](file:///e:/Real%20Estate%20AI/Real-Estate-AI/infrastructure/docker/backend.Dockerfile), [worker.Dockerfile](file:///e:/Real%20Estate%20AI/Real-Estate-AI/infrastructure/docker/worker.Dockerfile), [frontend.Dockerfile](file:///e:/Real%20Estate%20AI/Real-Estate-AI/infrastructure/docker/frontend.Dockerfile), [docker-compose.yml](file:///e:/Real%20Estate%20AI/Real-Estate-AI/docker-compose.yml)) | All images use explicit pinned tags (`python:3.12-slim`, `node:22-alpine`, `nginx:1.27-alpine`, `postgis/postgis:16-3.4`, `ghcr.io/mlflow/mlflow:v2.19.0`), non-root `appuser`, and `.dockerignore` excluding `.env`, `*.db`, `backups/`, `data/raw/*`, and `.joblib` binaries. | Enable container vulnerability scanning (`trivy` / GitHub Container Registry scan) once Docker builds run in CI. |
