# PROPHECY AI — Phase D3 National Geographic Coverage Audit

**Evaluated:** 2026-12-17  
**Companion Datasets:** [PHASE_D3_CITY_COVERAGE.csv](file:///e:/Real%20Estate%20AI/Real-Estate-AI/PHASE_D3_CITY_COVERAGE.csv) (89 cities), [PHASE_D3_STATE_COVERAGE.csv](file:///e:/Real%20Estate%20AI/Real-Estate-AI/PHASE_D3_STATE_COVERAGE.csv) (36 States & UTs)

---

## 1. National Hierarchy Integrity

- **States & Union Territories:** `36` (`28` States + `8` UTs); `0` orphan children.
- **Districts:** `85` tracked urban-hub districts; `0` orphan districts.
- **Cities & Urban Centres:** `89` registered cities (`0` orphan cities).
- **Localities:** `23` NCR pilot localities (`0` orphan localities).

---

## 2. Honest City Coverage Classification Breakdown (89 Cities)

| Coverage Classification | City Count | Meaning & Strict Evidence Basis |
|---|---:|---|
| `verified_market_data` | **0** | Cities with verified non-synthetic asking listings, registered transactions, or rentals |
| `licensed_provider_data` | **0** | Cities with contracted commercial real-estate feeds (`LICENSED_LISTINGS_API_*` unset) |
| `official_reference_only` | **14** | Non-NCR metro cities holding verified MoHUA corridor references and `0` synthetic market rows |
| `synthetic_demo_only` | **8** | Cities holding `synthetic_demo` market observations (`Delhi`, `Noida`, `Greater Noida`, `Ghaziabad`, `Gurugram`, `Mumbai`, `Pune`, `Bengaluru`); never inflated by metro infra references |
| `blocked_by_access` | **23** | RBI/NHB target-list cities lacking any local market or infra rows because DBIE (`HTTP 403`) & NHB (`licence restricted`) remain unacquired |
| `geographic_only` | **44** | Tier-2/3 cities carrying verified coordinates/state links only, with zero price, rental, or transit series |
| **Total Tracked Cities** | **89** | Sum = `0 + 0 + 14 + 8 + 23 + 44 = 89` |

---

## 3. State-Level Resolution Boundaries

- **Census 2011 State Population Coverage:** `32 / 36` States & UTs; **4** jurisdictions (`Andhra Pradesh`, `Jammu and Kashmir`, `Ladakh`, `Telangana`) are intentionally **NULL** due to post-2011 statutory boundary reorganizations.
- **Strict Non-Disaggregation:** All-India RBI HPI (`4` quarters) stays strictly at `city_id = NULL`, and Census 2011 state indicators stay strictly at state resolution without down-scaling to cities or localities.
