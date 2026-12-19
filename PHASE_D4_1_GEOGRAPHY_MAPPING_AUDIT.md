# PROPHECY AI — PHASE D4.1: GEOGRAPHY MAPPING AUDIT (MUMBAI & THANE / MMR)

**Baseline Branch:** `main`
**Baseline HEAD:** `a2d06265571c5a6c5412e37bba0cc3049404bb3d`
**Pre-D4.1 Database Backup:** `backups/prophecy_dev_pre_d4_1.db` (`PRAGMA integrity_check`: `ok`)
**Alembic Migration Applied:** `f1a2b3c4d5e6_phase_d4_1_mumbai_thane_locality_fix.py` (`f0a1b2c3d4e5 -> f1a2b3c4d5e6`)

---

## 1. Root Cause Identified

During D4.0 Mumbai pilot evaluation, a cross-city locality misassociation existed in Maharashtra MMR geography:

- **City 6 (`Mumbai`):** Correctly belongs to District `7` (`Mumbai City / Mumbai Suburban`, lat `19.0760`, lon `72.8777`).
- **City 28 (`Thane`):** Separately registered MMR city under District `15` (`Thane`, lat `19.2183`, lon `72.9781`), previously showing `0` localities.
- **City 29 (`Navi Mumbai`):** Separately registered MMR city under District `16` (`Thane / Raigad`).
- **Misassociated Locality (`localities.id = 21`):** `Thane West` (PIN `400601`, zone `MMR Thane`, coordinates `19.2183, 72.9781` matching Thane `city_id=28`) was registered under `city_id = 6` (`Mumbai`) in both `data_engine/geography/india_geo.py` and the live `prophecy_dev.db` `localities` table, carrying `32` synthetic historical `market_observations` under `city_id = 6`.
- **Secondary Cross-City Leak (`NewsRSSConnector`):** `data_engine/connectors/indian_sources.py` (`NewsRSSConnector.CITY_KEYWORDS`) previously included `"navi mumbai"` and `"thane"` inside the `"Mumbai"` keyword bucket, misclassifying Thane and Navi Mumbai RSS news items as `"Mumbai"`.

---

## 2. District, City & Locality Audit (Before vs After D4.1)

| Entity | ID | District | Parent City (Before) | Parent City (After) | Coordinates / PIN | Historical Observations Preserved |
|---|---|---|---|---|---|---|
| `Bandra West` | `localities.id=20` | `7` (`Mumbai City / Mumbai Suburban`) | `6` (`Mumbai`) | `6` (`Mumbai`) — unchanged | `19.0596, 72.8295` / `400050` | `32` `market_observations` (`is_synthetic=1`, `synthetic_baseline`) |
| `Thane West` | `localities.id=21` | `15` (`Thane`) | `6` (`Mumbai`) *(misplaced)* | **`28` (`Thane`)** *(reassigned)* | `19.2183, 72.9781` / `400601` | **`32` `market_observations` moved non-destructively `city_id: 6 -> 28` (`0` deleted)** |

### Dependent Table Scan Across `prophecy_dev.db` (`locality_id=21`)
All tables containing `locality_id` were inspected prior to migration:
- `market_observations`: **`32` rows** -> updated `city_id` from `6` to `28` (`0` rows deleted)
- `alerts`, `anomalies`, `infrastructure_projects`, `predictions`, `properties`, `property_listings`, `transactions`, `market_scenarios`, `watchlist_localities`, `saved_searches`, `generated_reports`, `rental_observations`, `notifications`, `quarantined_records`: `0` rows referencing `locality_id=21`

Immutable audit log recorded in `audit_logs`:
- **`audit_logs.id = 19`**, `action = 'd4_1_mumbai_thane_locality_fix'`, `resource = 'localities:21'`, `created_at = '2026-12-19 10:55:42.184977+00:00'`, payload confirming `updated_child_rows: {"market_observations": 32}`, `records_deleted: 0`.

---

## 3. Code & Migration Changes Made

1. **`data_engine/geography/india_geo.py`** (`line 73`): Updated `Thane West` (`400601`) city reference from `"Mumbai"` to `"Thane"`.
2. **`data_engine/pipeline/demo_generator.py`** (`seed_geography_and_sources`): Added safe PIN+name fallback rehoming so idempotently re-running the geography seeder on any unmigrated test DB re-links misplaced `Thane West (400601)` cleanly instead of creating duplicate localities.
3. **`data_engine/connectors/indian_sources.py`** (`NewsRSSConnector.CITY_KEYWORDS`): Extracted explicit `"Navi Mumbai"` and `"Thane"` keyword matchers **before** `"Mumbai"`, and removed `"navi mumbai"` / `"thane"` from `"Mumbai"`.
4. **`backend/alembic/versions/f1a2b3c4d5e6_phase_d4_1_mumbai_thane_locality_fix.py`**: Created reversible schema/data migration (`f0a1b2c3d4e5 -> f1a2b3c4d5e6`) updating `localities.city_id` and all child `(city_id, locality_id)` tables non-destructively while writing an `audit_logs` entry.

---

## 4. Cross-City Locality Contamination Prevention Verification

1. **Controlled Ingestion Geographic Guard (`data_engine/pipeline/d3_readiness.py` — `_resolve_property_geography`):**
   - Rejects and quarantines records where `locality` is not registered under the resolved target `city_id` (`invalid_locality_mapping`, e.g., `Mumbai` + `Thane West` or `Thane` + `Bandra West`).
   - Rejects and quarantines records where incoming `district_name` conflicts with `City.district_name` (`invalid_district_mapping`, e.g., `Mumbai` + `district_name='Thane'` + `Bandra West`).
2. **Regression Coverage (`tests/integration/test_phase_d4_1_geography_and_readiness.py`):**
   - Verifies post-migration `Mumbai` (`Bandra West` only) vs `Thane` (`Thane West` only) and idempotent `seed_geography_and_sources`.
   - Verifies Alembic `f0a1b2c3d4e5 -> f1a2b3c4d5e6 -> f0a1b2c3d4e5` upgrade/downgrade roundtrip preserves all historical `market_observations`.
   - Verifies controlled ingestion quarantines cross-city `Mumbai`/`Thane` combinations (`3` bad rows quarantined, `1` valid `Thane`/`Thane West` row accepted).
   - Verifies `NewsRSSConnector._classify_location` routes Thane & Navi Mumbai headlines correctly rather than folding them into Mumbai.
