# PROPHECY AI — DEPLOYMENT ROLLBACK & RECOVERY GUIDE

**Applies To:** Cloudflare Pages (`prophecy-ai.pages.dev`), Render Free (`prophecy-ai-api.onrender.com`), Supabase Free PostgreSQL + PostGIS, and Local `prophecy_dev.db`.

---

## 1. Pre-Operation Backup Policy (Non-Negotiable)
- **Local SQLite (`prophecy_dev.db`):** Always keep timestamped backups under `backups/` before running migrations or schema checks (`Copy-Item prophecy_dev.db backups\prophecy_dev_pre_deploy.db`). Never overwrite or delete `prophecy_dev.db` during cloud deployment.
- **Supabase PostgreSQL:** Before any future schema migration (`alembic upgrade head`) against Supabase, take a clean `pg_dump` snapshot:
  ```bash
  pg_dump "$SUPABASE_DATABASE_URL" --format=custom --no-owner --no-acl -f backups/supabase_pre_migration_$(date +%Y%m%d_%H%M%S).dump
  ```

---

## 2. Frontend Rollback (Cloudflare Pages — Zero Downtime)
1. Open **Cloudflare Dashboard -> Workers & Pages -> `prophecy-ai` -> Deployments**.
2. Locate the last known healthy production deployment.
3. Click **`...` -> Rollback to this deployment**.
4. Cloudflare restores the previous static `dist/` bundle globally within seconds; verify page load and browser console cleanliness.

---

## 3. Backend Rollback (Render Free Web Service)
1. Open **Render Dashboard -> `prophecy-ai-api` -> Events / Deploys**.
2. Select the last known healthy commit/deploy and click **Rollback to this deploy** (or redeploy prior working Git commit).
3. If an accidental env-var edit caused startup failure (`validate_runtime_security` RuntimeError), revert the env variable in **Environment -> Save Changes**; Render automatically restarts with `uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1`.
4. Verify `GET https://prophecy-ai-api.onrender.com/health` returns HTTP `200` with `"status": "healthy"`.

---

## 4. Database Rollback (Supabase PostgreSQL / Alembic)
> **Rule:** Never run destructive resets (`DROP SCHEMA`, `alembic downgrade base`) in production/demo without a verified backup.

- **Schema-only single-revision step-back (non-destructive migrations such as `f1a2b3c4d5e6 -> f0a1b2c3d4e5`):**
  ```bash
  alembic downgrade -1
  alembic current
  ```
- **Full state restore from pre-migration `pg_dump`:**
  ```bash
  pg_restore --clean --if-exists --no-owner --no-acl --dbname="$SUPABASE_DATABASE_URL" backups/<snapshot>.dump
  ```
- **Re-seeding a clean empty demo database (if needed after restore):** Re-run `alembic upgrade head` followed by `python scripts/prepare_public_demo_db.py` (with `APP_ENV=production`).

---

## 5. Emergency Public Traffic Cut-Off
If abuse, quota exhaustion, or a newly discovered vulnerability occurs:
1. In **Render Dashboard -> Settings -> Suspend Web Service** (immediately stops backend API traffic cleanly at ₹0 cost).
2. Or in Render **Environment**, set `CORS_ORIGINS=https://invalid.local` / `RATE_LIMIT_DEFAULT=5/minute` to block cross-origin browser requests immediately.
3. Rotate `SECRET_KEY`, `PREVIEW_TOKEN_SIGNING_KEY`, and Supabase DB password immediately if any credential compromise is suspected.
