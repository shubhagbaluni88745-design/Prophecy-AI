# PROPHECY AI — Phase D3 Operations Runbook

**Alembic Revision:** `e5f6a7b8c9d0 (head)`  
**Primary API Router:** `/api/v1/system/*`

---

## 1. Configuring Authorized Credentials Safely

Configure optional external source credentials in `.env` (never commit `.env` or log secret values):
- `DATA_GOV_IN_API_KEY=<ogd-api-key>` (for `DataGovInConnector` under GODL-India)
- `MOSPI_API_TOKEN=<esankhyiki-short-lived-token>` (for `MOSPIConnector` REST retrieval)
- `LICENSED_LISTINGS_API_URL=<partner-https-endpoint>`
- `LICENSED_LISTINGS_API_KEY=<partner-api-key>`

Verify credential presence safely without printing keys:
```powershell
.\.venv\Scripts\python.exe -c "from data_engine.pipeline.d3_readiness import get_credential_requirements_status; print(get_credential_requirements_status())"
```

---

## 2. Executing Controlled Manual Bulk Ingestion (When Workbooks Are Placed in `data/raw/`)

1. Place unmodified official CSV/XLSX/JSON/XML exports in the corresponding watch folder (`data/raw/rbi/`, `data/raw/mospi/`, `data/raw/data_gov_in/`).
2. Always run a database backup before bulk ingestion:
   ```powershell
   .\scripts\backup_db.ps1
   ```
3. Run dry-run first via authenticated Analyst/Admin API (`POST /api/v1/system/d3/backfill`):
   ```json
   {
     "dataset_key": "rbi_dbie_hpi_18_cities",
     "geographic_scope": "city",
     "batch_size": 100,
     "max_batches": 10,
     "dry_run": true
   }
   ```
4. Inspect `quarantined` and `conflicting` counts. Conflicting official values never overwrite verified historical records automatically; review `GET /api/v1/system/quarantine` before re-running with `"dry_run": false`.
5. If an ingestion run stops with `"status": "interrupted_resumable"`, re-submit with `"resume_from_run_id": <run_id>` so processing continues from `cursor_offset` without duplicating previously accepted rows.

---

## 3. Monitoring Readiness & Geographic Coverage

- API Read-Only Readiness Matrix: `GET /api/v1/system/d3/readiness`
- API Geographic Coverage: `GET /api/v1/system/geographic-coverage`
- API Missing-Data CSV Export: `GET /api/v1/system/location-inventory?format=csv`
- Operational Intelligence Tool: `tool_get_data_source_health(db)` exposes credential booleans and D3 89-city readiness summary strictly read-only.
