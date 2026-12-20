# PROPHECY AI — PHASE H6: POSTGRESQL TEST REPORT

**Status:** **NOT RUN AGAINST LIVE POSTGRESQL (`0` Passed, `0` Failed, `4` Skipped)**  
**Command Executed:** `.\.venv\Scripts\python.exe -m pytest tests/integration/test_postgres_postgis_h1.py -v -rs` (`4.34s`)  
**Reason Skipped:** `TEST_POSTGRES_URL` is not configured (Supabase project not yet provisioned).

---

## 1. Test Case Breakdown (`tests/integration/test_postgres_postgis_h1.py`)

| Test Function | Current Outcome | Skip Reason / Coverage Requirement |
|---|---|---|
| `test_postgres_schema_constraints_rollback_and_timezones` | **SKIPPED** | `TEST_POSTGRES_URL not configured; skipping live PostgreSQL/PostGIS verification.` |
| `test_postgres_postgis_extension_and_spatial_distance` | **SKIPPED** | `TEST_POSTGRES_URL not configured; skipping live PostgreSQL/PostGIS verification.` |
| `test_postgres_advisory_lock_multi_container_exclusion` | **SKIPPED** | `TEST_POSTGRES_URL not configured; skipping live PostgreSQL/PostGIS verification.` |
| `test_postgres_default_automation_rules_and_workflows_idempotent` | **SKIPPED** | `TEST_POSTGRES_URL not configured; skipping live PostgreSQL/PostGIS verification.` |

- **Tests Passed (`test_postgres_postgis_h1.py`):** `0`
- **Tests Failed (`test_postgres_postgis_h1.py`):** `0`
- **Tests Skipped (`test_postgres_postgis_h1.py`):** `4` (due strictly to missing `TEST_POSTGRES_URL`)
- **Latest Non-Postgres Local Suite (Unchanged Code from H5):** Backend SQLite suite `135 passed, 4 skipped`; Frontend `22` files / `46` tests passed, `tsc --noEmit` & `vite build` passed.

---

## 2. Target Gate Before Claiming Live PostgreSQL Compatibility

Once Supabase Free PostgreSQL is provisioned, PostGIS is enabled, and `TEST_POSTGRES_URL` is exported cleanly in the local environment:

```powershell
$env:TEST_POSTGRES_URL="postgresql+psycopg://postgres.<PROJECT_REF>:<PASSWORD>@aws-0-<REGION>.pooler.supabase.com:5432/postgres?sslmode=require"
.\.venv\Scripts\python.exe -m pytest tests/integration/test_postgres_postgis_h1.py -v -rs
```

**Passing Criterion:** **`4 passed, 0 failed, 0 skipped`** with `CREATE EXTENSION IF NOT EXISTS postgis` / `PostGIS_Version()`, Alembic `f1a2b3c4d5e6`, advisory lock exclusion, and FK/timezone constraints all succeeding on Supabase.
