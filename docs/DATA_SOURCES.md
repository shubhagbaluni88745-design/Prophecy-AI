# PROPHECY AI — Indian Real Estate Data Source Integration Guide

PROPHECY AI enforces strict separation between verified external observations, curated public reference catalogs, and synthetic demonstration datasets (`is_synthetic=True`, `data_origin="synthetic_demo"`). Unavailable or unauthenticated external sources are **never** marked as connected.

| Source | URL | Connector Slug | Status Without Credentials | Integration Requirements |
|---|---|---|---|---|
| **RBI DBIE** | https://data.rbi.org.in/DBIE/ | `rbi_dbie` | `adapter_only` | Download official RBI HPI / macro CSV/XLSX releases into `data/raw/rbi/` for scheduled parsing. |
| **NHB RESIDEX** | https://residex.nhbonline.org.in/ | `nhb_residex` | `adapter_only` | Ingest official quarterly NHB HPI@Assessment & HPI@Market workbooks via adapter. |
| **UP RERA** | https://www.up-rera.in/ | `up_rera` | `adapter_only` | Do not scrape without authorization; ingest approved RERA project extracts. |
| **OGD India** | https://www.data.gov.in/ | `data_gov_in` | `auth_required` | Register for an OGD API key and set `DATA_GOV_IN_API_KEY` + target `resource_id`. |
| **MOSPI** | https://www.mospi.gov.in/ | `mospi` | `adapter_only` | Ingest official CPI Housing & Construction GVA dataset exports. |
| **Licensed Listings API** | Configurable | `licensed_listings_api` | `auth_required` | Set `LICENSED_LISTINGS_API_URL` and `LICENSED_LISTINGS_API_KEY` from contracted partner. |
| **Permitted RSS Feeds** | Configurable | `india_real_estate_rss` | `configured_ready` | Respects `robots.txt` and sanitizes untrusted headlines; live sync succeeds when internet access is permitted. |
| **Synthetic Demo Engine** | `internal://synthetic-demo` | `synthetic_demo_engine` | `demonstration_mode` | Controlled by `ALLOW_SYNTHETIC_DEMO_DATA`; strictly separated via `is_synthetic=True`. |
