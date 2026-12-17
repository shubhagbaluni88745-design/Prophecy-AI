# PROPHECY AI — Phase D3.7 Credential Requirements & Safe Configuration Guide

**Important:** Secret values are NEVER stored in code, Git, logs, API responses, or reports.

---

## 1. Environment Variables Surveyed (`backend/app/core/config.py`)

| Variable Name | Target Source | Purpose | Configured? | How to Configure Locally in `.env` |
|---|---|---|---:|---|
| `DATA_GOV_IN_API_KEY` | Open Government Data (`data.gov.in`) | Query OGD REST API (`/resource/{UUID}`) for MoHUA / PMAY-U / Smart Cities resources under GODL-India | **False** | Register/sign in at `https://data.gov.in/` -> My Account -> generate API key -> add `DATA_GOV_IN_API_KEY=...` to `.env` |
| `MOSPI_API_TOKEN` | MoSPI eSankhyiki (`api.mospi.gov.in`) | Full paginated REST queries (`/api/cpi/getCPIIndex`, `/api/wpi/...`) bypassing 10-row guest cap | **False** | Sign up via `/api/users/usersignup` & obtain short-lived token via `/api/login` (see MoSPI API User Manual) -> add `MOSPI_API_TOKEN=...` to `.env` (public browser CSV/XLSX downloads work without a token) |
| `LICENSED_LISTINGS_API_URL` | Commercial Partner Feed | HTTPS endpoint for contracted Indian listings/transactions/rentals partner API | **False** | Obtain from executed commercial partner integration -> add `LICENSED_LISTINGS_API_URL=https://...` to `.env` |
| `LICENSED_LISTINGS_API_KEY` | Commercial Partner Feed | Bearer token / API key paired with `LICENSED_LISTINGS_API_URL` | **False** | Obtain from partner contract -> add `LICENSED_LISTINGS_API_KEY=...` to `.env` |
| `LLM_API_KEY` | External LLM Provider | Natural-language narrative synthesis in AI Research Assistant (not used by D3.7 ingestion) | **False** | Optional Gemini API key |

---

## 2. Verifying Configured Credentials Safely Without Exposing Secrets

1. Restart the backend process after updating `.env`.
2. Call `GET /api/v1/system/d3/readiness` or open **Data Trust & Provenance Centre** in the frontend UI to confirm `<VAR_NAME>: CONFIGURED` (presence boolean only).
3. Test connectivity without printing tokens via Analyst/Admin API (`POST /api/v1/system/d3/backfill` or `POST /api/v1/system/d3/manual-import`).
