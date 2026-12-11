# INDIA STATE SELECTOR & NAVIGATION REGRESSION REPORT

## 1. Defect Summary & Fix Verification

**Reported Defect:** Selecting `Uttarakhand` redirected to or displayed `Uttar Pradesh`.

**Root Cause:** In `frontend/src/modules/MarketIntelligenceModule.tsx`, clearing `cityId` when switching `State / UT` triggered an unguarded `useEffect` (`if (geo && !cityId)`) that unconditionally overwrote `stateId` back to Noida's `state_id` (`2` = Uttar Pradesh) and `cityId` to `2` (Noida). Related `useEffect` default-initialization loops, missing `State / UT` filters, missing URL query-parameter persistence across browser refreshes, and unfiltered `MarketIndex` / cross-state queries in `/market/trends` were resolved simultaneously across the full stack.

---

## 2. Specific Regression Cases Verified

| City | Expected State / UT | DB `state_id` | Code | Automated Verification Status |
|---|---|---|---|---|
| Dehradun | Uttarakhand | 16 | UK | Verified in DB + `/market/states` + `/market/cities?state_id=16` + `MarketIntelligenceModule` + `PropertyValuationModule` + `ai_agent/tools.py` + URL `?module=market&state_id=16` |
| Meerut | Uttar Pradesh | 2 | UP | Verified in DB + `/market/cities?state_id=2` (`9` UP cities, isolated from Uttarakhand) |
| Mumbai | Maharashtra | 4 | MH | Verified in DB + `/market/cities?state_id=4` (`11` MH cities) + Valuation gating |
| Bengaluru | Karnataka | 5 | KA | Verified in DB + `/market/cities?state_id=5` (`4` KA cities) |
| Hyderabad | Telangana | 6 | TS | Verified in DB + `/market/cities?state_id=6` (`1` TS city) |
| Jaipur | Rajasthan | 8 | RJ | Verified in DB + `/market/cities?state_id=8` (`4` RJ cities) |
| Chandigarh | Chandigarh (UT) | 11 | CH | Verified UT isolation (`state_id=11` returns `[Chandigarh]` only) + `capital_of_states = ["Chandigarh", "Haryana", "Punjab"]` shared-capital disclosure badge |
| Srinagar | Jammu and Kashmir (UT) | 33 | JK | Verified in DB + `/market/cities?state_id=33` (`2` J&K cities) + `MarketIntelligenceModule` switcher |
| Shimla | Himachal Pradesh | 22 | HP | Verified in DB + `/market/cities?state_id=22` (`1` HP city) + `PriceForecastingModule` state filter |
| Visakhapatnam | Andhra Pradesh | 15 | AP | Verified in DB (`city_id=25`) + `/market/cities?state_id=15` (`4` AP cities) |

---

## 3. Full-Suite Execution Results

1. **Complete Backend Test Suite (`.\.venv\Scripts\pytest.exe -v`):**
   - **Result:** `79 passed, 7 warnings in 58.13s` (exit code `0`)
   - Includes `tests/integration/test_geography_mapping_integrity.py` verifying:
     - All `36` States/UTs, `85` Districts, `89` Cities, and `23` Localities in SQLAlchemy models & `national_catalog.py`.
     - Exhaustive HTTP isolation checks across every single one of all `36` `state_id` values on `/api/v1/market/cities`, `/api/v1/localities`, and `/api/v1/localities/geospatial/analysis`.
     - `/api/v1/market/trends?state_id={uk_id}` excludes UP/Noida indices and rejects conflicting `state_id` + `city_id` pairs with HTTP `422`.
     - `/api/v1/surveillance/anomalies?state_id={uk_id}` isolates Uttarakhand cleanly.
     - `tool_search_cities_and_localities` resolves exact State names and ISO aliases (`UK`, `UP`) without cross-state leakage.
2. **Frontend TypeScript Check (`npx tsc --noEmit` in `frontend/`):**
   - **Result:** Passed with exit code `0`.
3. **Frontend Production Build (`npm run build` in `frontend/`):**
   - **Result:** `tsc -b && vite build` succeeded in `4.32s` (`2020 modules transformed`, exit code `0`).
4. **Complete Frontend Vitest Suite (`npm test` in `frontend/`):**
   - **Result:** `Test Files 18 passed (18)`, `Tests 30 passed (30)` in `14.60s` (exit code `0`).
   - Includes `frontend/src/modules/GeographyNavigationRegression.test.tsx` (`4/4` tests passing) verifying:
     - `MarketIntelligenceModule` retains Uttarakhand (`16`) and never reverts to Uttar Pradesh (`2`) across state switches.
     - `CitySelector` + `LocalityExplorerModule` filter strictly by `state_id` and surface Chandigarh's shared-capital context.
     - `PropertyValuationModule` and `PriceForecastingModule` isolate cities cleanly per selected State/UT.
     - Direct URL deep-link `?module=market&state_id=16` and simulated browser refresh preserve Uttarakhand (`16`).

---

## 4. Known Scope Boundaries & Unresolved Notes

- Frontend regression checks ran in Vitest/jsdom against mocked API responses (`fetch` stubs), while backend isolation across all `36` States/UTs and `89` cities ran live against the FastAPI `TestClient` + SQLite test database. No standalone live Chromium browser session was launched for this turn.
- Database table/column schema required no migration (`states`, `districts`, `cities`, and `localities` foreign keys and `89`-city catalog records were already structurally sound; `b2c3d4e5f6a7` remains current head).
