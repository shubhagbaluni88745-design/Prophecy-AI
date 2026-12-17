# PROPHECY AI — Phase D3 Source Access & Licensing Report

**Evaluated:** 2026-12-17  
**Baseline Registry:** 8 Registered `DataSource` providers, 11 Registered `OfficialDataset` entries

---

## 1. Credential Requirements Status (Secret Values Never Logged)

| Environment Variable | Source Slug | Purpose | Configured |
|---|---|---|---:|
| `DATA_GOV_IN_API_KEY` | `data_gov_in` | Authenticate REST queries to `api.data.gov.in` under GODL-India | `False` |
| `MOSPI_API_TOKEN` | `mospi` | Short-lived bearer token for paginated MoSPI eSankhyiki API queries | `False` |
| `LICENSED_LISTINGS_API_URL` | `licensed_listings_api` | Contracted commercial endpoint URL for verified asking listings & rentals | `False` |
| `LICENSED_LISTINGS_API_KEY` | `licensed_listings_api` | Bearer credential for commercial listings/rentals provider | `False` |
| `LLM_API_KEY` | `ai_assistant` | Optional LLM synthesis key (not required for D3 ingestion) | `False` |

---

## 2. Dataset Access & Licensing Matrix

| Dataset Key | Publisher | Geo Scope | Access Method | Licence Name | Licence Status | Commercial Reuse | Automated Ingestion | D3 Status |
|---|---|---|---|---|---|---|---|---|
| `lgd_states_uts_master` | MoPR (LGD) | `state` | `local_curated_official` | GODL-India | `verified` | Yes | Yes | `approved_for_ingestion` |
| `lgd_districts_urban_hubs` | MoPR (LGD) | `district` | `local_curated_official` | GODL-India | `verified` | Yes | Yes | `approved_for_ingestion` |
| `census_2011_state_populations` | ORGI / Census of India | `state` | `local_curated_official` | Census Open / NDSAP | `verified` | Yes | Yes | `approved_for_ingestion` |
| `mohua_metro_corridors_ref` | MoHUA | `city` | `local_curated_official` | GODL-India | `verified` | Yes | Yes | `approved_for_ingestion` |
| `rbi_hpi_all_india_quarterly` | Reserve Bank of India | `national` | `local_curated_official` | RBI Copyright Policy | `verified` | Research/Analytical w/ Attribution | Yes | `approved_for_ingestion` |
| `rbi_dbie_hpi_18_cities` | Reserve Bank of India | `city` | `portal_interactive_export` | RBI Copyright Policy | `verified` | Research/Analytical w/ Attribution | Local bulk file permitted; HTTP blocked | `access_restricted` |
| `nhb_residex_50_cities` | National Housing Bank | `city` | `portal_interactive_export` | NHB Portal Terms & IP | `restricted` | **No** (explicit permission required) | **Blocked** | `licence_review_required` |
| `mospi_cpi_housing_urban_combined` | MoSPI | `state` | `rest_api` | MoSPI GSDD & NDSAP | `verified` | Yes w/ Attribution | Pending token / HTTP 403 | `auth_required` |
| `data_gov_in_pmay_urban_housing` | NIC / OGD India | `state` | `rest_api` | GODL-India | `verified` | Yes w/ Attribution | Pending `DATA_GOV_IN_API_KEY` | `auth_required` |
| `state_rera_project_registry` | State RERA Authorities | `locality` | `browser_portal_manual` | Portal Anti-Bot / Terms | `restricted` | No | **Blocked** | `access_restricted` |
| `licensed_residential_listings_and_rentals` | Unconfigured Partner | `locality` | `rest_api` | Commercial Licence Required | `unverified` | Pending contract | **Blocked** | `licence_review_required` |
