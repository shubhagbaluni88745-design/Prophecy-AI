# PROPHECY AI — PHASE H6: DEMO DATABASE PREPARATION REPORT

**Status:** **NOT EXECUTED AGAINST SUPABASE** (Blocked cleanly in Stage 1–2 because Supabase PostgreSQL is unconfigured; isolated local preparation logic previously verified in H5)  
**Target Script Audited:** [scripts/prepare_public_demo_db.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/scripts/prepare_public_demo_db.py)  
**Local SQLite (`prophecy_dev.db`) Status:** Untouched (`19.35 MB`, `PRAGMA integrity_check = ok`)

---

## 1. Script Safety & Governance Verification

Verified directly in [scripts/prepare_public_demo_db.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/scripts/prepare_public_demo_db.py) and `tests/integration/test_phase_h_public_demo_readiness.py`:
- **Protected Local SQLite Guard (`_assert_safe_target_database`):** Explicitly raises `RuntimeError` if `DATABASE_URL` points to `prophecy_dev.db` or any path under `backups/`.
- **Production Password Guard (`APP_ENV=production`):** Refuses hardcoded dev passwords (`ProphecyAdmin!2026`, `ProphecyAnalyst!2026`, `ProphecyViewer!2026`) and omits all dev `users` unless distinct strong `DEMO_*_PASSWORD` environment variables are explicitly supplied.
- **Data Exclusions:** Never migrates `prophecy_dev.db`'s `3` local users, `12,634` `quarantined_records`, `12,637` `data_quality_results`, `19` `audit_logs`, or `5` `agent_conversations`.
- **Provenance & Readiness Integrity:** Preserves `is_synthetic=True` / `verification_status='synthetic_baseline'` labels, keeps `verified_property_listings=0` and `verified_transactions=0`, preserves `MIN_VERIFIED_UNIT_OBSERVATIONS = 100` and `MIN_CONTINUOUS_VERIFIED_MONTHS = 24`, and rolls back cleanly on exception (`db.rollback()`).

---

## 2. Demo Data Counts & Provenance Status

- **Live Supabase Demo Database Counts:** **N/A (Not yet provisioned/seeded).**
- **Reference Local Isolated Verification Counts (from H5 `test_h_prepare_public_demo_db_script_isolated_clean_counts` with `train_models=False`):**
  - `states`: `36` | `districts`: `85` | `cities`: `89` | `localities`: `23`
  - `verified_property_listings`: `0` | `verified_transactions`: `0` | `cities_ready_for_real_data_training`: `0`
  - `users_count`: `0` | `quarantined_records`: `0` | `audit_logs`: `0` | `agent_conversations`: `0`

---

## 3. Exact Execution Command After Supabase & Alembic Setup (Requires User Approval)

Only after Stages 2–4 pass against Supabase:

```powershell
$env:DATABASE_URL="postgresql+psycopg://postgres.<PROJECT_REF>:<PASSWORD>@aws-0-<REGION>.pooler.supabase.com:5432/postgres?sslmode=require"
$env:APP_ENV="production"
$env:SECRET_KEY="<generated-64-char-hex>"
$env:CORS_ORIGINS="https://prophecy-ai.pages.dev"
.\.venv\Scripts\python.exe -c "from scripts.prepare_public_demo_db import prepare_demo_database; print(prepare_demo_database(train_models=False))"
```
