# PROPHECY AI — Phase D2 Remaining Blockers & Prerequisites

**Generated:** 2026-12-12  

---

## 1. Environment & Credential Blockers

1. **Outbound HTTP Blocked in Execution Sandbox (`HTTP 403 Forbidden`):**
   - Automated HTTP download/HEAD probes from the sandboxed terminal proxy return `403 Forbidden` for external domains (`data.rbi.org.in`, `api.mospi.gov.in`, `www.rbi.org.in`).
   - Live ingestion from public portals requires executing acquisition in an approved network-permitted host environment or placing manually exported official files under `data/raw/{rbi,mospi,data_gov_in}/`.
2. **Unconfigured `DATA_GOV_IN_API_KEY`:**
   - Verified missing in `.env` (`DATA_GOV_IN_API_KEY` empty). Free OGD registration at `https://data.gov.in/` and dataset Resource UUIDs are required before `DataGovInConnector` can query PMAY-U / Smart Cities resources.
3. **Unconfigured Commercial Listings & Rental API (`LICENSED_LISTINGS_API_KEY`):**
   - Unconfigured; commercial partner contract and API credentials are required before real locality-level asking listings, transactions, or rental yields can replace synthetic NCR demonstration records.

## 2. Licensing & Portal Architecture Blockers

1. **NHB RESIDEX Legal Terms (`license_status = 'restricted'`):**
   - NHB's Terms & Copyright Disclaimer reserve IP and restrict unauthorized reproduction or commercial redistribution. `nhb_residex_50_cities` remains intentionally blocked (`approved_for_ingestion = False`) from automated bulk ingestion until explicit written permission or policy confirmation is obtained.
2. **RBI DBIE Interactive SPA (`https://data.rbi.org.in/DBIE/#/dbie/home`):**
   - 18-city historical HPI tables require interactive portal navigation/XLSX export rather than an unauthenticated REST JSON endpoint.
3. **MoSPI eSankhyiki Short-Lived Auth Token & Rural Scope Limit:**
   - Full `/api/getCPIIndex` retrieval requires signup + 15-minute access token (`/api/users/usersignup`, `/api/login`). Under Base `2012=100`, MoSPI does not compile CPI (Rural) Housing.
4. **State RERA & Property Registration Portals (e.g., UP RERA, IGRS):**
   - Protected by interactive CAPTCHAs, session tokens, and anti-bot controls with no sanctioned bulk API. Must remain adapter-only unless official open APIs or licensed feeds are provisioned.

## 3. Geographic & Historical Gaps Preserved Transparently

- **67 of 89 cities** are currently `geographic_only` (zero verified or synthetic price/rent/infra series).
- **Census 2011 State Indicators** remain NULL for `Andhra Pradesh`, `Telangana`, `Jammu and Kashmir`, and `Ladakh` because official decennial Census 2011 predated the 2014 and 2019 statutory reorganizations.
- **No ML model retraining** was executed during D2; all non-NCR city forecasting/valuation modules must continue gating unavailable outputs until real market observations are lawfully acquired.
