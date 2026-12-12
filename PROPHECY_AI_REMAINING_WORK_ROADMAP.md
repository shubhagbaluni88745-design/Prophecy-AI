# PROPHECY AI — REMAINING WORK ROADMAP

**Baseline Commit:** `d8c40f0` (`main`, clean working tree before audit documents)  
**Guiding Principle:** Do not deploy multi-city ML or production infrastructure before fixing client/Docker blockers and acquiring genuine non-synthetic market data.

---

## Priority 1 — Immediate Blockers & Quick Fixes (Recommended Next Phase: Phase H1 — Production & Data Acquisition Readiness Hardening)
1. **Fix Frontend PDF Token Key Mismatch:** Replace `localStorage.getItem("prophecy_token")` with `getStoredToken()` (`"prophecy_access_token"`) in [frontend/src/modules/AIAssistantModule.tsx](file:///e:/Real%20Estate%20AI/Real-Estate-AI/frontend/src/modules/AIAssistantModule.tsx#L433) (lines 433 & 466) and [frontend/src/modules/MarketSimulationModule.tsx](file:///e:/Real%20Estate%20AI/Real-Estate-AI/frontend/src/modules/MarketSimulationModule.tsx#L431) (line 431).
2. **Remove Hardcoded Demo Credentials in Login Modal:** Gate default `email`/`password` in [frontend/src/App.tsx](file:///e:/Real%20Estate%20AI/Real-Estate-AI/frontend/src/App.tsx#L120-L121) strictly behind `import.meta.env.DEV` (or empty strings in production builds).
3. **Fix Docker Compose / Worker Entrypoint & `data/` Packaging:**
   - Update [infrastructure/docker/worker.Dockerfile](file:///e:/Real%20Estate%20AI/Real-Estate-AI/infrastructure/docker/worker.Dockerfile#L32) from `python -m monitoring.worker` to `python -m backend.app.automation.scheduler` so Phase A1/A2 automation & event outbox run under `AUTOMATION_SCHEDULER_MODE=dedicated`. (Archive or wire `monitoring/worker.py` cleanly so duplicate schedulers do not exist.)
   - Add `COPY data ./data` to [backend.Dockerfile](file:///e:/Real%20Estate%20AI/Real-Estate-AI/infrastructure/docker/backend.Dockerfile) and `worker.Dockerfile`.
   - Seed `prophecy_dev.db` with Phase A2 default `automation_event_rules` and `automation_workflows` via app startup lifespan or seed helper.
4. **PostgreSQL + PostGIS CI & Multi-Worker Validation:** Add a `postgres:16` / `postgis` job to [.github/workflows/ci.yml](file:///e:/Real%20Estate%20AI/Real-Estate-AI/.github/workflows/ci.yml) running `alembic upgrade head`, concurrency/lock validation of `SchedulerOwnershipLock` (`pg_try_advisory_lock`), and core API/automation tests against real PostgreSQL.

## Priority 2 — Official & Public Data Acquisition (Track D2)
1. Download and verify genuine official statistical workbooks into `data/raw/rbi/`, `data/raw/nhb/`, and `data/raw/mospi/` (RBI DBIE 18-city HPI, NHB RESIDEX 50-city assessment/market indices, MoSPI CPI Housing) and execute `run_connector_sync` / ingestion verification with real SHA-256 provenance tracking (`0` synthetic rows).
2. Configure `DATA_GOV_IN_API_KEY` and approved OGD resource IDs to ingest official Census/housing/infrastructure records cleanly.
3. Backfill missing Census 2011 / updated state population indicators for the 4 States/UTs omitted from `data/national/census_2011_state_populations.csv` (`Andhra Pradesh`, `Jammu and Kashmir`, `Ladakh`, `Telangana`).
4. Populate verified locality boundaries and PIN/coordinate metadata beyond the current 23 Delhi NCR localities.

## Priority 3 — Licensed Real-Estate Transaction, Listing & Rental Feeds (Track D3)
1. Acquire lawful, licensed residential/commercial listing feeds, registered transaction sources (state IGR / RERA public extracts where permitted), and residential rental data (`rental_observations` is currently `0` rows).
2. Populate genuine post-prediction outcome tracking (`prediction_evaluations` is currently `0` rows) so Phase 6 Performance Drift becomes operational with real ground truth.

## Priority 4 — Security & Auth Hardening (Phase 9 Follow-up)
1. Replace `localStorage` JWT storage with `HttpOnly; Secure; SameSite=Lax` cookie flow (or strict short-lived memory token + HttpOnly refresh cookie).
2. Implement server-side refresh token rotation + `jti` revocation table / logout invalidation.
3. Add SHA-256 digest verification for `.joblib` model artifacts alongside `ModelRegistry`.
4. Run full CVE scans (`pip-audit` and `npm audit`) in a networked CI security job and pin/patch any reported advisories.

## Priority 5 — Verified Multi-City ML Training & Cloud Staging (Post-Data)
1. Only *after* Priorities 2 & 3 supply >=30 verified listings/transactions and >=12 verified historical months per city: train & evaluate city-specific or hierarchical valuation & forecasting models on non-synthetic records (extending beyond the 5 NCR demo cities cleanly without contamination).
2. Configure managed PostgreSQL, SMTP delivery (if email notifications are enabled), TLS termination, secret manager injection, and automated off-site database backups before Staging/Production Go-Live.
