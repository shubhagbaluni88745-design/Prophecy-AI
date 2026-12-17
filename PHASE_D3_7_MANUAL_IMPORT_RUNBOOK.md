# PROPHECY AI — Phase D3.7 Controlled Manual Official Dataset Import Runbook

**Implementation Module:** [manual_import.py](file:///e:/Real%20Estate%20AI/Real-Estate-AI/data_engine/pipeline/manual_import.py)  
**RBAC API Endpoint:** `POST /api/v1/system/d3/manual-import` (Analyst / Admin roles)

---

## 1. Staging Directories (`data/raw/`)

Place unmodified original files inside the corresponding source subfolder (all subdirectories are `.gitignore`-safe):
- `data/raw/rbi/` — RBI DBIE HPI 18-city CSV/XLSX/JSON exports (`source_slug="rbi_dbie"`, `dataset_key="rbi_dbie_hpi_18_cities"`)
- `data/raw/mospi/` — MoSPI eSankhyiki public CPI Housing CSV/XLSX/JSON exports (`source_slug="mospi"`, `dataset_key="mospi_cpi_housing_urban_combined"`)
- `data/raw/data_gov_in/` — Manually downloaded GODL-India CSV/XLSX/JSON/XML extracts (`source_slug="data_gov_in"`, `dataset_key="data_gov_in_pmay_urban_housing"`)
- `data/raw/licensed_provider/` — Authorised partner extracts (`source_slug="licensed_listings_api"`, only after licence review & contract verification)

*Note on `.xls`: Legacy binary BIFF `.xls` files require conversion to `.xlsx` or `.csv` before import because binary `.xls` reader `xlrd` is not installed offline.*

---

## 2. Safeguards Enforced Automatically

1. **No Auto-Ingestion / No Filename Spoofing:** `data/raw/` is never blindly auto-imported. Both `source_slug` and `dataset_key` must match registered entries in `data_sources` & `official_datasets`.
2. **Licence Verification Gate:** Restricted or unverified datasets (e.g., `nhb_residex_50_cities`) return `blocked_licence_review` even if a local file is placed in `data/raw/`.
3. **Path Traversal Protection:** Non-fixture manual imports outside `data/raw/` are rejected (`schema_validation_failed`).
4. **SHA-256 Checksum & Idempotency:** Computes SHA-256 before ingestion, flags duplicate files (`is_duplicate_file: true`), deduplicates identical observations, and routes invalid geographies/dates/values/conflicts to `QuarantinedRecord`.

---

## 3. CLI & API Execution Examples

### A. Dry-Run CLI Check (Recommended First Step)
```powershell
.\scripts\backup_db.ps1
.\.venv\Scripts\python.exe -m data_engine.pipeline.manual_import `
  --source-slug rbi_dbie `
  --dataset-key rbi_dbie_hpi_18_cities `
  --file data/raw/rbi/rbi_hpi_18cities_2026.xlsx `
  --dry-run
```

### B. Live Import CLI (MoSPI Public CSV/XLSX Download)
```powershell
.\.venv\Scripts\python.exe -m data_engine.pipeline.manual_import `
  --source-slug mospi `
  --dataset-key mospi_cpi_housing_urban_combined `
  --file data/raw/mospi/esankhyiki_cpi_housing_2026.csv
```

### C. Authenticated REST API (`POST /api/v1/system/d3/manual-import`)
```json
{
  "source_slug": "rbi_dbie",
  "dataset_key": "rbi_dbie_hpi_18_cities",
  "file_path": "data/raw/rbi/rbi_hpi_18cities_2026.xlsx",
  "dry_run": false
}
```
