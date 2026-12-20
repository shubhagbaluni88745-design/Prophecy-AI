# PROPHECY AI — PHASE H6: SUPABASE CONNECTION REPORT

**Status:** **STOPPED AT STAGE 2 — SUPABASE PROJECT & CONNECTION VARIABLES NOT CONFIGURED**  
**Git Branch / HEAD:** `main` @ `97e840e08b1786004ff30b3672c36d65f73146c8` (+ uncommitted H5/H6 deliverables)  
**Local SQLite (`prophecy_dev.db`):** Untouched (`PRAGMA integrity_check = ok`, Alembic `f1a2b3c4d5e6`)

---

## 1. Stage 1 — Configuration Presence Inspection

Checked active shell environment variables and local `.env` using boolean presence & scheme inspection only (zero credentials logged or printed):

| Variable | Active Shell Env | Local `.env` | Notes |
|---|---|---|---|
| `DATABASE_URL` | Unset (`False`) | Set (`scheme='sqlite'`, `host_is_supabase=False`, `has_sslmode=False`) | Points strictly to local development SQLite (`prophecy_dev.db`). |
| `TEST_POSTGRES_URL` | Unset (`False`) | Unset (`False`) | Required to execute `tests/integration/test_postgres_postgis_h1.py` against Supabase. |
| `SUPABASE_URL` | Unset (`False`) | Unset (`False`) | Not configured. |
| `SUPABASE_DB_URL` | Unset (`False`) | Unset (`False`) | Not configured. |
| `SUPABASE_SERVICE_ROLE_KEY` | Unset (`False`) | Unset (`False`) | Not configured (not required by FastAPI backend). |
| `SUPABASE_ANON_KEY` | Unset (`False`) | Unset (`False`) | Not configured (not required by FastAPI backend). |

---

## 2. Stage 2 — Connectivity Verification Status

Because no Supabase PostgreSQL connection string (`TEST_POSTGRES_URL` / Supabase `DATABASE_URL`) is currently configured and external account creation is prohibited:
- **PostgreSQL Connection Check:** **NOT EXECUTED** (Blocked by missing Supabase configuration).
- **SSL (`sslmode=require`), Pooler, SQLAlchemy & Alembic Remote Connectivity:** **NOT VERIFIED LIVE YET** (Static pool configuration `DB_POOL_SIZE=3`, `DB_MAX_OVERFLOW=5`, `pool_recycle=1800`, `pool_pre_ping=True` verified locally in `backend/app/db/session.py`).
- **PostgreSQL Version & PostGIS Availability on Supabase:** **UNKNOWN UNTIL PROVISIONED**.

---

## 3. Manual Setup Instructions Required Before Resuming H6

1. **Create Free Supabase Project (₹0):**
   - Sign into Supabase -> **New Project** -> choose **Free Plan** and region matching Render (`Singapore / ap-southeast-1` recommended).
   - Store the generated database password in your password manager (never commit it).
2. **Enable PostGIS Extension:**
   - In Supabase Dashboard -> **Database -> Extensions** -> enable `postgis`.
3. **Select IPv4-Compatible Session Pooler URI (Required for Render Free):**
   - Open **Connect -> Session Pooler** (`port 5432`, host format `aws-0-<region>.pooler.supabase.com`), **not** the direct IPv6-only `db.<project_ref>.supabase.co` URI.
   - Format the connection string using SQLAlchemy `psycopg` driver and mandatory TLS:
     ```text
     postgresql+psycopg://postgres.<PROJECT_REF>:<URL_ENCODED_PASSWORD>@aws-0-<REGION>.pooler.supabase.com:5432/postgres?sslmode=require
     ```
4. **Configure Shell Environment Temporarily (Without Overwriting Local `.env` `prophecy_dev.db`):**
   - Set `$env:TEST_POSTGRES_URL` in your local PowerShell session before running Stage 3–5 commands, keeping local `.env` `DATABASE_URL` pointed at `sqlite:///./prophecy_dev.db` unless intentionally switching targets.
5. **Confirm Required Supabase Database Privileges:**
   - Ensure the `postgres.<PROJECT_REF>` pooler role can create tables, indexes, constraints, and `alembic_version` entries inside `public` schema.
