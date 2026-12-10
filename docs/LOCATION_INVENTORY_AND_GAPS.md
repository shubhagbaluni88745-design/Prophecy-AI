# PROPHECY AI — Pre-Expansion Location Inventory & Missing-Data Gap Report

**Audit Date:** 2026-12-10  
**Scope:** Full audit of `prophecy_dev.db`, SQLAlchemy models (`State`, `City`, `Locality`), seed datasets (`data_engine/geography/india_geo.py`), ML engines, APIs, and frontend selectors prior to India-wide expansion.

---

## 1. Executive Database & Integrity Summary (Pre-Expansion Baseline)

| Metric | Actual Pre-Expansion Count |
|---|---:|
| States / Union Territories seeded | 16 (out of 36 in India; 20 missing) |
| Districts modelled separately | 0 (no `districts` table existed) |
| Cities / Urban Centres seeded | 27 |
| Tracked Localities seeded | 23 (confined to 8 cities; 19 cities have 0 localities) |
| Cities with **verified** live property observations | **0** |
| Cities with **synthetic-only** demonstration observations | 8 (5 full 42-month NCR pilot + 3 partial 8-month) |
| Cities **geographic only** (0 observations, 0 localities) | 19 |
| Cities with **verified** rental market observations | **0** |
| Cities with validated time-series forecasts | 5 (all `synthetic_demo` NCR pilots) |
| Cities with valuation model coverage (`Engine A`) | 5 (all `synthetic_demo` NCR pilots) |
| Orphaned cities / orphaned localities | 0 / 0 |
| Duplicate city / locality records | 0 / 0 |

### Pre-Expansion Gap Classification Counts
- **`COMPLETE` (Verified):** **0**
- **`SYNTHETIC ONLY`:** **5** (`Delhi`, `Noida`, `Greater Noida`, `Ghaziabad`, `Gurugram`)
- **`PARTIAL`:** **3** (`Mumbai`, `Pune`, `Bengaluru` — sparse 8-month `synthetic_demo` only; `FORECAST UNAVAILABLE`)
- **`GEOGRAPHIC ONLY` + `FORECAST UNAVAILABLE`:** **19** (`Faridabad`, `Meerut`, `Hyderabad`, `Chennai`, `Kolkata`, `Ahmedabad`, `Surat`, `Jaipur`, `Lucknow`, `Chandigarh`, `Indore`, `Bhopal`, `Nagpur`, `Coimbatore`, `Kochi`, `Bhubaneswar`, `Visakhapatnam`, `Dehradun`, `Nashik`)

---

## 2. Locations Introduced Across Development Phases
- **Original Prototype:** 5 Delhi NCR pilot cities (`Delhi`, `Noida`, `Greater Noida`, `Ghaziabad`, `Gurugram` — 19 localities) + sparse `Mumbai`, `Pune`, `Bengaluru` (4 localities), `Hyderabad`, `Chennai`, `Jaipur`, `Lucknow` (12 cities total).
- **Milestone 1 Multi-City Expansion (+15 Cities):** `Faridabad`, `Meerut`, `Kolkata`, `Ahmedabad`, `Surat`, `Chandigarh`, `Indore`, `Bhopal`, `Nagpur`, `Coimbatore`, `Kochi`, `Bhubaneswar`, `Visakhapatnam`, `Dehradun`, `Nashik` (bringing total from 12 to 27 cities).
- **Phases 1–9:** No unrecorded ad-hoc cities added outside the 27-city hierarchy; all infrastructure projects (6 rows) remain confined to Delhi NCR (`Delhi`, `Noida`, `Greater Noida`, `Ghaziabad`, `Gurugram`).

---

## 3. Complete Pre-Expansion Location Inventory & Missing-Data Classification

| ID | City | State / UT | Tier | Localities | Verified Obs | Synthetic Obs | Infra | Forecast | Valuation | Primary Classification |
|---:|---|---|---|---:|---:|---:|---:|---|---|---|
| 1 | Delhi | Delhi (NCT) | Tier-1 | 5 | 0 | 840 | 1 | Yes (Demo) | Yes (Demo) | `SYNTHETIC ONLY` |
| 2 | Noida | Uttar Pradesh | Tier-1 | 4 | 0 | 672 | 1 | Yes (Demo) | Yes (Demo) | `SYNTHETIC ONLY` |
| 3 | Greater Noida | Uttar Pradesh | Tier-2 | 3 | 0 | 504 | 1 | Yes (Demo) | Yes (Demo) | `SYNTHETIC ONLY` |
| 4 | Ghaziabad | Uttar Pradesh | Tier-2 | 3 | 0 | 504 | 1 | Yes (Demo) | Yes (Demo) | `SYNTHETIC ONLY` |
| 5 | Gurugram | Haryana | Tier-1 | 4 | 0 | 672 | 2 | Yes (Demo) | Yes (Demo) | `SYNTHETIC ONLY` |
| 6 | Mumbai | Maharashtra | Tier-1 | 2 | 0 | 64 | 0 | No | No | `PARTIAL`, `FORECAST UNAVAILABLE` |
| 7 | Pune | Maharashtra | Tier-1 | 1 | 0 | 32 | 0 | No | No | `PARTIAL`, `FORECAST UNAVAILABLE` |
| 8 | Bengaluru | Karnataka | Tier-1 | 1 | 0 | 32 | 0 | No | No | `PARTIAL`, `FORECAST UNAVAILABLE` |
| 9–27 | Hyderabad, Chennai, Kolkata, Ahmedabad, Surat, Faridabad, Meerut, Jaipur, Lucknow, Chandigarh, Indore, Bhopal, Nagpur, Coimbatore, Kochi, Bhubaneswar, Visakhapatnam, Dehradun, Nashik | 13 States/UTs | Tier-1 / Tier-2 | 0 | 0 | 0 | 0 | No | No | `GEOGRAPHIC ONLY`, `FORECAST UNAVAILABLE` |

---

## 4. Machine-Readable Exports & Prioritized Remediation Plan
- Exported JSON inventory: `data/processed/location_inventory_pre_expansion.json`
- Exported CSV missing-data report: `data/processed/missing_data_report_pre_expansion.csv`
- Dynamic API endpoint (added in this programme): `GET /api/v1/system/location-inventory` and `?format=csv`

### Prioritized Collection Plan
1. **National Administrative & Geographic Foundation (Immediate — No Paywall):** Expand `states` to all 36 States & Union Territories (official LGD + Census 2011 metadata), introduce `districts` and `metropolitan_region` hierarchy, expand urban centres beyond 27 cities, and add verified MoHUA/authority metro & transit reference infrastructure + RBI quarterly All-India HPI series.
2. **P1 — Replace NCR Synthetic Pilot & Backfill 8 Tier-1 Metros:** Ingest official NHB RESIDEX 50-city workbooks, RBI DBIE 18-city HPI CSVs, state stamp-duty/registration extracts (IGRS UP, IGR Maharashtra, Kaveri Karnataka, TNREGINET), and authorized UP RERA / MahaRERA / KRERA extracts.
3. **P2 — Onboard Tier-2 Hubs & Rental Feeds:** Configure `DATA_GOV_IN_API_KEY` and contracted `LICENSED_LISTINGS_API_URL` partners for asking-price and verified rental yield series across NHB RESIDEX / Smart Cities Mission hubs.
