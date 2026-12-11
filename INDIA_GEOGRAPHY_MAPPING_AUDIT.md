# INDIA GEOGRAPHY MAPPING AUDIT — 36 STATES/UTS & 89 CITIES

## 1. Executive Summary

A full-stack geographical audit was conducted across all **36 States and Union Territories** (28 States, 8 UTs), **85 Districts**, **89 Registered Cities**, and **23 Localities** in PROPHECY AI (`prophecy_dev.db`, `national_catalog.py`, `india_geo.py`, backend routes, AI Research Assistant tools, and all React frontend modules).

### Root Causes Identified

1. **Primary Bug — State Selection Redirect (`MarketIntelligenceModule.tsx`):**
   - **Before:** On every render where `cityId === ""` (including immediately after a user changed the `State / UT` selector to **Uttarakhand**, which called `setStateId("16")` and cleared `setCityId("")`), the unguarded `useEffect([geo, cityId])` saw `!cityId` and forcibly reset `stateId` back to Uttar Pradesh (`noida.state_id = 2`) and `cityId` to Noida (`2`). Every non-UP State/UT selection was immediately redirected back to Uttar Pradesh / Noida.
   - **After:** Replaced with a `didAutoInitRef` one-time initialization guard and bidirectional `onScopeChange` state sync. Selecting Uttarakhand (or any other State/UT) now stays strictly locked to that State/UT and never snaps back to UP/Noida.
2. **Missing Initial `State / UT` Context & Default-Snap Effects (`PriceForecastingModule`, `PropertyValuationModule`, `InvestmentYieldModule`, `MarketSimulationModule`, `AIAssistantModule`):**
   - **Before:** Five analytical modules lacked `State / UT` selector filters and re-triggered `setCityId(noida.id)` whenever `cityId` became empty or `geo` refreshed asynchronously after preferences loaded.
   - **After:** Added `didAutoInitRef` guards, explicit `State / UT` dropdowns filtering strictly by numeric `state_id`, and `initialStateId` / `onScopeChange` propagation while leaving default State/UT at `"All States & UTs"` so all 89 cities remain accessible on initial mount.
3. **Missing State/UT Filter & State-Scoped Map/Overlay Updates (`CitySelector.tsx`, `LocalityExplorerModule.tsx`, `MarketSurveillanceModule.tsx`):**
   - **Before:** `CitySelector` offered only region pills and text search (no `State / UT` ID selector), and `LocalityExplorerModule` did not pass `state_id` to `/localities`, `/localities/geospatial/analysis`, `/infrastructure` overlays, or map centering. `MarketSurveillanceModule` also lacked `state_id` filtering.
   - **After:** Added `Filter by State or Union Territory` `<select>` in `CitySelector` (plus shared-capital UT disclosure badge on Chandigarh) and `state_id` filtering across Explorer, Leaflet map centering, Geospatial Analysis overlays, and Market Surveillance.
4. **No URL Query-Param Deep Linking or Refresh Preservation (`App.tsx`, `types/api.ts`, `workspace.py`):**
   - **Before:** Selected `module`, `state_id`, `city_id`, and `locality_id` were kept only in React memory; refreshing the browser or opening `?module=market&state_id=16` reset to Overview / Noida, and `effectiveCityId = navScope.cityId ?? preferences?.default_city_id` fell back to Noida even when a State/UT was selected with cleared city.
   - **After:** `App.tsx` initializes and synchronizes `?module=...&state_id=...&city_id=...&locality_id=...` cleanly via `window.history.replaceState` + `popstate`, guards preference loading (`navScope.stateId == null && !("cityId" in navScope)`), and includes `state_id` / `state_name` in `/workspace/searches`.
5. **Backend Route & AI Tool Scope Leaks (`market.py`, `surveillance.py`, `ai_agent/tools.py`):**
   - **Before:** `GET /api/v1/market/trends?state_id=...` omitted `state_id` on the `MarketIndex` query (leaking UP/All-India indices into Uttarakhand responses) and silently accepted conflicting `state_id` + `city_id` pairs. `tool_search_cities_and_localities` used substring `State.name.ilike` before checking exact state names/codes.
   - **After:** Scoped `MarketIndex` strictly by `city_id` or `City.state_id`, returned `422` when `city_id` belongs to a different `state_id`, added `capital_of_states` metadata (preserving Chandigarh's shared capital of Chandigarh UT, Haryana, and Punjab without mixing Haryana/Punjab cities into `state_id=11`), added `state_id` filtering to `/surveillance/anomalies`, and prioritized exact State name/code matching (including ISO aliases `UT`, `OD`, `TG`) in `ai_agent/tools.py`.

---

## 2. Database Integrity Verification Results

Checked read-only against `prophecy_dev.db` and `data_engine/geography/national_catalog.py`:
- **States & Union Territories:** `36` total (`28` States + `8` Union Territories), `36` unique IDs, `36` unique names, `36` unique codes, `36` unique LGD codes, `0` empty states.
- **Districts:** `85` rows, all referencing valid `states.id` (`0` orphans).
- **Cities:** `89` rows matching `INDIA_NATIONAL_CITIES` 1:1, all referencing valid `states.id` and `districts.id` (matching `district.state_id == city.state_id`), `0` duplicate `(state_id, name)` or city names, `0` out-of-India or duplicate coordinates.
- **Localities:** `23` rows, all referencing valid `cities.id` (`0` orphans).

---

## 3. All 36 States & Union Territories Mapping Table

| ID | State / UT Name | Code | Type | LGD | Census 2011 | Region | Capital | Districts | Cities | Registered Cities |
|---:|---|---|---|---|---|---|---|---|---:|---|
| 31 | Andaman and Nicobar Islands | AN | UT | 35 | 35 | Islands | Sri Vijaya Puram (Port Blair) | 1 | 1 | Sri Vijaya Puram |
| 15 | Andhra Pradesh | AP | State | 28 | 28 | South | Amaravati | 4 | 4 | Visakhapatnam, Amaravati, Vijayawada, Tirupati |
| 17 | Arunachal Pradesh | AR | State | 12 | 12 | North-East | Itanagar | 1 | 1 | Itanagar |
| 18 | Assam | AS | State | 18 | 18 | North-East | Dispur | 1 | 1 | Guwahati |
| 19 | Bihar | BR | State | 10 | 10 | East | Patna | 1 | 1 | Patna |
| 11 | Chandigarh | CH | UT | 4 | 04 | North | Chandigarh | 1 | 1 | Chandigarh |
| 20 | Chhattisgarh | CG | State | 22 | 22 | Central | Raipur | 3 | 3 | Raipur, Bilaspur, Bhilai |
| 32 | Dadra and Nagar Haveli and Daman and Diu | DN | UT | 38 | 00 | West | Daman | 1 | 1 | Daman |
| 1 | Delhi (NCT) | DL | UT | 7 | 07 | North | New Delhi | 1 | 1 | Delhi |
| 21 | Goa | GA | State | 30 | 30 | West | Panaji | 1 | 1 | Panaji |
| 10 | Gujarat | GJ | State | 24 | 24 | West | Gandhinagar | 5 | 5 | Ahmedabad, Surat, Vadodara, Rajkot, Gandhinagar |
| 3 | Haryana | HR | State | 6 | 06 | North | Chandigarh | 2 | 2 | Gurugram, Faridabad |
| 22 | Himachal Pradesh | HP | State | 2 | 02 | North | Shimla | 1 | 1 | Shimla |
| 33 | Jammu and Kashmir | JK | UT | 1 | 01 | North | Srinagar / Jammu | 2 | 2 | Srinagar, Jammu |
| 23 | Jharkhand | JH | State | 20 | 20 | East | Ranchi | 1 | 1 | Ranchi |
| 5 | Karnataka | KA | State | 29 | 29 | South | Bengaluru | 4 | 4 | Bengaluru, Mysuru, Mangaluru, Hubballi-Dharwad |
| 13 | Kerala | KL | State | 32 | 32 | South | Thiruvananthapuram | 4 | 4 | Kochi, Thiruvananthapuram, Kozhikode, Thrissur |
| 34 | Ladakh | LA | UT | 37 | 00 | North | Leh | 1 | 1 | Leh |
| 35 | Lakshadweep | LD | UT | 31 | 31 | Islands | Kavaratti | 1 | 1 | Kavaratti |
| 12 | Madhya Pradesh | MP | State | 23 | 23 | Central | Bhopal | 4 | 4 | Indore, Bhopal, Jabalpur, Gwalior |
| 4 | Maharashtra | MH | State | 27 | 27 | West | Mumbai | 9 | 11 | Mumbai, Pune, Nagpur, Nashik, Thane, Navi Mumbai, Pimpri-Chinchwad, Kalyan-Dombivli, Vasai-Virar, Chhatrapati Sambhajinagar, Solapur |
| 24 | Manipur | MN | State | 14 | 14 | North-East | Imphal | 1 | 1 | Imphal |
| 25 | Meghalaya | ML | State | 17 | 17 | North-East | Shillong | 1 | 1 | Shillong |
| 26 | Mizoram | MZ | State | 15 | 15 | North-East | Aizawl | 1 | 1 | Aizawl |
| 27 | Nagaland | NL | State | 13 | 13 | North-East | Kohima | 1 | 1 | Kohima |
| 14 | Odisha | OR | State | 21 | 21 | East | Bhubaneswar | 2 | 2 | Bhubaneswar, Rourkela |
| 36 | Puducherry | PY | UT | 34 | 34 | South | Puducherry | 1 | 1 | Puducherry |
| 28 | Punjab | PB | State | 3 | 03 | North | Chandigarh | 3 | 3 | Ludhiana, Amritsar, Jalandhar |
| 8 | Rajasthan | RJ | State | 8 | 08 | North | Jaipur | 4 | 4 | Jaipur, Jodhpur, Kota, Udaipur |
| 29 | Sikkim | SK | State | 11 | 11 | North-East | Gangtok | 1 | 1 | Gangtok |
| 7 | Tamil Nadu | TN | State | 33 | 33 | South | Chennai | 6 | 6 | Chennai, Coimbatore, Madurai, Tiruchirappalli, Salem, Tiruppur |
| 6 | Telangana | TS | State | 36 | 00 | South | Hyderabad | 1 | 1 | Hyderabad |
| 30 | Tripura | TR | State | 16 | 16 | North-East | Agartala | 1 | 1 | Agartala |
| 2 | Uttar Pradesh | UP | State | 9 | 09 | North | Lucknow | 8 | 9 | Noida, Greater Noida, Ghaziabad, Lucknow, Meerut, Kanpur, Varanasi, Agra, Prayagraj |
| 16 | Uttarakhand | UK | State | 5 | 05 | North | Dehradun | 1 | 1 | Dehradun |
| 9 | West Bengal | WB | State | 19 | 19 | East | Kolkata | 4 | 5 | Kolkata, Howrah, Siliguri, Asansol, Durgapur |

---

## 4. Full 89-City Audit Matrix & Modified Files

- **Full 89-City CSV Matrix:** [INDIA_CITY_STATE_MAPPING_AUDIT.csv](file:///e:/Real%20Estate%20AI/Real-Estate-AI/INDIA_CITY_STATE_MAPPING_AUDIT.csv)
- **Backend Files Modified:** `backend/app/api/v1/routes/market.py`, `backend/app/api/v1/routes/surveillance.py`, `backend/app/api/v1/routes/workspace.py`, `ai_agent/tools.py`
- **Frontend Files Modified:** `frontend/src/types/api.ts`, `frontend/src/App.tsx`, `frontend/src/components/CitySelector.tsx`, `frontend/src/modules/MarketIntelligenceModule.tsx`, `frontend/src/modules/LocalityExplorerModule.tsx`, `frontend/src/modules/PriceForecastingModule.tsx`, `frontend/src/modules/PropertyValuationModule.tsx`, `frontend/src/modules/InvestmentYieldModule.tsx`, `frontend/src/modules/MarketSimulationModule.tsx`, `frontend/src/modules/MarketSurveillanceModule.tsx`, `frontend/src/modules/AIAssistantModule.tsx`
- **Regression Test Files Added:** `tests/integration/test_geography_mapping_integrity.py`, `frontend/src/modules/GeographyNavigationRegression.test.tsx`
