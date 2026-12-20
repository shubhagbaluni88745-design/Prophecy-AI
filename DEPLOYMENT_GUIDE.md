# PROPHECY AI — ₹0 PUBLIC DEMO DEPLOYMENT GUIDE

**Architecture Overview (Strict ₹0 / $0 Monthly Hosting Budget):**
- **Frontend:** Cloudflare Pages Free (`https://prophecy-ai.pages.dev` — verify availability in Cloudflare dashboard)
- **Backend:** Render Free Python Web Service (`https://prophecy-ai-api.onrender.com` — verify availability in Render dashboard)
- **Database:** Supabase Free PostgreSQL + PostGIS (`500 MB` limit; pauses after `7` days of inactivity)
- **Source Control:** Existing private GitHub repository (`main` branch)

> **Scope Disclaimer:** This is a **DEMO / BETA** hosting setup, not high-availability production. Render Free sleeps after ~15 minutes of inactivity (`30–60s` cold-start latency) and resets local disk on restart/deploy. `prophecy_dev.db` (`19.35 MB`) is **never** migrated blindly to the public database.

---

## Step 1 — Supabase Free Database Setup (Manual)

1. Create a free organization & project in **Supabase** (region closest to users, e.g., **Singapore `ap-southeast-1`** matching Render `region: singapore`).
2. Save the database password securely in your password manager (never commit it).
3. Enable PostGIS in Supabase Dashboard: **Database -> Extensions -> search `postgis` -> Enable** (or execute `CREATE EXTENSION IF NOT EXISTS postgis;` in Supabase SQL Editor).
4. Copy the **IPv4-compatible Session Pooler** connection string from **Connect -> Session Pooler** (`port 5432`, host `aws-0-<region>.pooler.supabase.com`), **not** the direct IPv6-only `db.<ref>.supabase.co` URI (Render Free uses IPv4 egress).
5. Format `DATABASE_URL` with `postgresql+psycopg://` driver and mandatory TLS:
   ```text
   postgresql+psycopg://postgres.<PROJECT_REF>:<URL_ENCODED_PASSWORD>@aws-0-<REGION>.pooler.supabase.com:5432/postgres?sslmode=require
   ```

---

## Step 2 — Safe Database Schema & Scrubbed Demo Data Migration (H2)

Do **not** copy local `prophecy_dev.db` (which contains dev users, `12,634` quarantine rows, dev `audit_logs`, and local `agent_conversations`). Instead, bootstrap the clean remote Supabase database safely after explicit approval:

1. Back up local SQLite first before touching any environment:
   ```powershell
   Copy-Item prophecy_dev.db backups\prophecy_dev_pre_supabase_demo.db
   ```
2. Run Alembic migrations directly against Supabase from a trusted local shell:
   ```powershell
   $env:DATABASE_URL="postgresql+psycopg://postgres.<PROJECT_REF>:<PASSWORD>@aws-0-<REGION>.pooler.supabase.com:5432/postgres?sslmode=require"
   .\.venv\Scripts\python.exe -m alembic upgrade head
   .\.venv\Scripts\python.exe -m alembic current
   ```
   Verify output reads `f1a2b3c4d5e6 (head)`.
3. Populate safe reference & labeled synthetic baseline data **only** (`APP_ENV=production` ensures dev `admin`/`analyst` passwords are never seeded):
   ```powershell
   $env:APP_ENV="production"
   $env:SECRET_KEY="<64-char-hex-secret>"
   $env:CORS_ORIGINS="https://prophecy-ai.pages.dev"
   .\.venv\Scripts\python.exe scripts/prepare_public_demo_db.py
   ```
   *(If you want an optional public read-only demo viewer user, set `$env:DEMO_VIEWER_PASSWORD="<strong-16+char-password>"` first; never create `admin` with `"ProphecyAdmin!2026"`.)*

---

## Step 3 — Render Free Backend Deployment (Manual)

Uses the repository's [render.yaml](file:///e:/Real%20Estate%20AI/Real-Estate-AI/render.yaml) blueprint (`runtime: python`, `plan: free`, Python `3.12.8`).

1. In **Render Dashboard -> New -> Blueprint** (or **New -> Web Service** connected to your private GitHub repository).
2. Confirm service name **`prophecy-ai-api`** (check subdomain availability for `https://prophecy-ai-api.onrender.com`).
3. Confirm settings match `render.yaml`:
   - **Build Command:** `python -m pip install --upgrade pip && pip install --no-cache-dir -r requirements.txt`
   - **Start Command:** `alembic upgrade head && exec uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1`
   - **Health Check Path:** `/health`
4. Configure secret environment variables in Render Dashboard (`sync: false` in `render.yaml` + auto-generated keys):
   - `DATABASE_URL` = your Supabase Session Pooler URI (`?sslmode=require`)
   - `SECRET_KEY` = generated `64`-char hex string (`python -c "import secrets; print(secrets.token_hex(32))"`)
   - `PREVIEW_TOKEN_SIGNING_KEY` = separate generated `64`-char hex string
   - `CORS_ORIGINS` = `https://prophecy-ai.pages.dev` *(exact origin; if your assigned `.pages.dev` subdomain differs, update to match exact origin!)*
   - Verify non-secret free-tier defaults are preserved: `APP_ENV=production`, `ENABLE_API_DOCS=false`, `ENABLE_SCHEDULER=false`, `AUTOMATION_SCHEDULER_MODE=disabled`, `DB_POOL_SIZE=3`, `DB_MAX_OVERFLOW=5`, `ALLOW_SYNTHETIC_DEMO_DATA=true`.
5. Note on ephemeral ML artifacts (`Render Free` disk): Core APIs (`Overview`, `Market Intelligence`, `Forecasting`, `Explorer`, `Comparison`, `Surveillance`, `Investment`, `Simulation`, `Data Reliability`, `News & Infra`, `AI Assistant`) operate directly from PostgreSQL without `.joblib` files. Only `/api/v1/property/valuation` & `/coverage` require local `.joblib` files under `MODEL_ARTIFACTS_DIR`; if you want demo NCR valuation active on Render Free, trigger `train_valuation_models(db)` during build/warm or add `POST /api/v1/system/train` via authenticated admin after deploy.

---

## Step 4 — Cloudflare Pages Free Frontend Deployment (Manual)

1. In **Cloudflare Dashboard -> Workers & Pages -> Create application -> Pages -> Connect to Git**, select your private GitHub repository.
2. Confirm project name **`prophecy-ai`** (check subdomain availability for `https://prophecy-ai.pages.dev`).
3. Configure Build Settings:
   - **Framework preset:** `Vite`
   - **Root directory:** `frontend`
   - **Build command:** `npm ci && npm run build`
   - **Build output directory:** `dist`
4. Add **Build Environment Variable**:
   - `VITE_API_BASE_URL` = `https://prophecy-ai-api.onrender.com/api/v1` *(adjust if your Render service URL differs; never add `VITE_DEV_DEMO_EMAIL` or secrets in production!)*.
5. Cloudflare Pages automatically applies [frontend/public/_redirects](file:///e:/Real%20Estate%20AI/Real-Estate-AI/frontend/public/_redirects) (`/* /index.html 200` SPA fallback) and [frontend/public/_headers](file:///e:/Real%20Estate%20AI/Real-Estate-AI/frontend/public/_headers) (CSP + security headers) from `dist/`.

---

## Step 5 — Estimated Monthly Cost

| Service | Tier | Usage Cap | Monthly Cost |
|---|---|---|---|
| **Cloudflare Pages** | Free Plan | Unlimited static bandwidth, `500` builds/month | **₹0** |
| **Render** | Free Web Service | `750` free instance hours/month, `512 MB` RAM, sleeps after 15m idle | **₹0** |
| **Supabase** | Free Plan | `500 MB` Postgres+PostGIS DB, `5 GB` egress, pauses after 7d inactivity | **₹0** |
| **OSM & Esri Basemap Tiles** | Free Attribution-Based | Standard demo/moderate map browsing | **₹0** |
| **Total Monthly Hosting Cost** | — | — | **₹0 / $0** |
