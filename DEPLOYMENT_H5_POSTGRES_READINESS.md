# PROPHECY AI — PHASE H5: POSTGRESQL & POSTGIS READINESS REVIEW

**Status:** **NOT YET TESTED AGAINST LIVE POSTGRESQL/POSTGIS** (Local `TEST_POSTGRES_URL` is unset; all 4 live Postgres tests skipped locally. Compatibility claims apply strictly after running the manual verification steps below against Supabase!)

---

## 1. Inspection of Existing Skipped PostgreSQL/PostGIS Tests

Inspected [tests/integration/test_postgres_postgis_h1.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/tests/integration/test_postgres_postgis_h1.py) (`4` test cases, all skipping cleanly when `TEST_POSTGRES_URL` is absent):
1. `test_postgres_schema_constraints_rollback_and_timezones`: Runs `alembic upgrade head` on PostgreSQL, checks all `Base.metadata.tables` exist, tests ORM `State -> City -> Locality` FK creation, `IntegrityError` rollback on duplicate `idempotency_key`, and `DateTime(timezone=True)` roundtrips.
2. `test_postgres_postgis_extension_and_spatial_distance`: Runs `CREATE EXTENSION IF NOT EXISTS postgis`, verifies `SELECT PostGIS_Version()`, and compares `ST_Distance(ST_MakePoint(...)::geography, ...)` against Python `_haversine_km()` within `0.15 km`.
3. `test_postgres_advisory_lock_multi_container_exclusion`: Tests `SchedulerOwnershipLock` (`pg_try_advisory_lock`) across simulated multi-container workers.
4. `test_postgres_default_automation_rules_and_workflows_idempotent`: Verifies idempotent seeding of `AutomationEventRule` and `AutomationWorkflow` rows on PostgreSQL.

---

## 2. Static SQL, Schema, Pool & Transaction Compatibility Audit

| Area | Audit Result | Action / Caveat |
|---|---|---|
| **SQLite-specific SQL (`sqlite_*`, `strftime`, `PRAGMA`)** | **Clean in queries:** Grepped `backend/`, `data_engine/`, `ml_engine/`, `ai_agent/`, `monitoring/`. `PRAGMA foreign_keys=ON` is gated strictly inside `if settings.DATABASE_URL.startswith("sqlite"):` (`session.py:30`). Application code uses Python `.strftime()` / SQLAlchemy ORM rather than SQLite `strftime()` SQL functions. | Verify `alembic upgrade head` end-to-end against real Supabase Postgres before deploy. |
| **Boolean `server_default` across Alembic & Models** | Uses `server_default="0"` / `"1"` inside `sa.Boolean()` (`models.py` + migrations). PostgreSQL accepts `'0'`/`'1'` string literals for `BOOLEAN` DDL, and CI `postgres-postgis-tests` validates `ae292b550e0e -> f1a2b3c4d5e6` against `postgis/postgis:16-3.4`. | Verify on Supabase (PostgreSQL 15/16) during manual pre-deploy run. |
| **PostGIS Extension & Spatial Queries** | `GeoAlchemy2` is **not** used in `models.py` (`geom_wkt` is `Text`, coordinates are `Float`, distance math is Python Haversine). However, on Supabase Free, PostGIS is commonly installed into the `extensions` schema rather than `public`. | If `PostGIS_Version()` or `ST_Distance` is run in Supabase SQL Editor, enable `postgis` extension in **Database -> Extensions** first; core app endpoints do not require `extensions` in `search_path`. |
| **Connection Pooling & IPv4 Network Compatibility** | Supabase Free direct DB host (`db.<ref>.supabase.co:5432`) is often IPv6-only, while Render Free uses IPv4 egress. `session.py` bounds pool size (`DB_POOL_SIZE=3`, `DB_MAX_OVERFLOW=5`, `pool_pre_ping=True`, `pool_recycle=1800`). | Use Supabase **IPv4 Session Pooler** (`port 5432`, `aws-0-<region>.pooler.supabase.com`) with `?sslmode=require` (avoid Transaction Pooler port `6543` unless disabling server-side prepared statements in psycopg). |
| **Transaction & Rollback Safety** | `scripts/prepare_public_demo_db.py` now blocks `prophecy_dev.db` and `backups/`, and rolls back the session cleanly on exception. Manual ingestion (`d3_readiness.py`) uses per-row `begin_nested()` savepoints. | Always take a `pg_dump` snapshot before running schema migrations on Supabase. |

---

## 3. Precise Manual Verification Plan for Supabase PostgreSQL + PostGIS

Execute only **after** creating the Supabase Free project and obtaining explicit user approval (replace placeholders safely; never commit URLs):

1. **Pre-Flight Local Backup:**
   `Copy-Item prophecy_dev.db backups\prophecy_dev_pre_supabase_check.db`
2. **Enable PostGIS in Supabase:** In Supabase Dashboard -> **Database -> Extensions**, enable `postgis`.
3. **Run Alembic Migration & Integrity Checks Against Supabase:**
   ```powershell
   $env:DATABASE_URL="postgresql+psycopg://postgres.<REF>:<PASSWORD>@aws-0-<REGION>.pooler.supabase.com:5432/postgres?sslmode=require"
   .\.venv\Scripts\python.exe -m alembic upgrade head
   .\.venv\Scripts\python.exe -m alembic current
   ```
   Expected: `f1a2b3c4d5e6 (head)` cleanly without DDL errors.
4. **Run Real PostgreSQL/PostGIS Integration Suite (`TEST_POSTGRES_URL`):**
   ```powershell
   $env:TEST_POSTGRES_URL=$env:DATABASE_URL
   .\.venv\Scripts\python.exe -m pytest tests/integration/test_postgres_postgis_h1.py -v
   ```
   Expected: **`4 passed, 0 skipped`** (`0` skips!).
5. **Run Safe Public Demo Bootstrap (`APP_ENV=production`):**
   ```powershell
   $env:APP_ENV="production"
   $env:SECRET_KEY="<generated-64-char-hex>"
   $env:CORS_ORIGINS="https://prophecy-ai.pages.dev"
   .\.venv\Scripts\python.exe -c "from scripts.prepare_public_demo_db import prepare_demo_database; print(prepare_demo_database(train_models=False))"
   ```
   Verify output counts: `states=36`, `districts=85`, `cities=89`, `localities=23`, `users_count=0`, `verified_property_listings=0`, `verified_transactions=0`, `cities_ready_for_real_data_training=0`.
6. **Verify Rollback:** Run `.\.venv\Scripts\python.exe -m alembic downgrade f0a1b2c3d4e5` then re-run `alembic upgrade head` against a test database (or pre-production Supabase branch/project) to confirm clean reversibility.
