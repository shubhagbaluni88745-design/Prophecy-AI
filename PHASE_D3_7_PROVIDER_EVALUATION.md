# PROPHECY AI — Phase D3.7 Licensed Indian Property Data Provider Evaluation

**Evaluated:** 2026-12-17  
**Scope:** Lawful commercial B2B candidates capable of supplying real Indian listings, asking prices, registered deeds, or rentals without portal scraping.

---

| Candidate Provider | Website | Primary Data Types | Geographic Coverage | Historical Depth | Update Frequency | Commercial & Redistribution Rights | API / Delivery Mode | Integration Credentials / Terms | Feasibility for PROPHECY AI |
|---|---|---|---|---|---|---|---|---|---|
| **CRE Matrix** | `https://www.crematrix.com/` | Registered sale transactions, lease deeds, commercial & residential analytics, mortgage/RERA intelligence | Major Tier-1 & institutional Indian hubs (MMR, NCR, Bengaluru, Pune, Hyderabad, Chennai, etc.) | Multi-year historical deed archives | Monthly / continuous registry refresh | Commercial B2B enterprise licensing; external redistribution strictly contract-bound | Enterprise B2B data feeds & analytics extracts | Formal B2B contract, NDA & enterprise quotation | **High** (Primary candidate for verified `Transaction` & institutional `RentalObservation` series) |
| **PropEquity (P.E. Analytics)** | `https://www.propequity.in/` | Project-level residential supply, absorption, inventory, historical pricing, catchment metrics | 40+ major Indian Tier-1/2 cities | Deep multi-year (10+ yrs in flagship metros) | Monthly / quarterly | Enterprise analytics subscription; redistribution prohibited unless syndication addendum | B2B SaaS / enterprise data feed & valuation API | Commercial quotation & enterprise agreement | **High** (Best match for structured project/locality historical `MarketObservation` series) |
| **Square Yards (Data Intelligence / ULI)** | `https://www.squareyards.com/` | Digitized state IGR government-registered transactions, circle rates, lease deeds, e-valuation | Pan-India major corridors & RERA/IGR hubs | Multi-year digitized IGR records | Frequent / continuous sync | Enterprise B2B API partnerships; compliance-gated | Developer APIs / partner endpoints (`openmarketplace` / ULI ecosystem) | Commercial partner onboarding, API key & SLA | **High** (Direct REST fit for `LicensedListingsConnector`) |
| **Housing.com / PropTiger (Elara)** | `https://housing.com/` | Active primary/resale listings, asking prices, developer inventory | Pan-India major cities | Multi-year portal snapshots | Daily / near real-time | Syndicated asking listings under commercial partner terms (never treated as closed deed prices) | Partner syndication feeds (by agreement) | B2B commercial agreement | **Medium** (Asking listings only; must remain separated from registered transactions) |
| **Magicbricks & 99acres (Info Edge)** | `https://www.magicbricks.com/`, `https://www.99acres.com/` | Active dealer/owner asking listings, asking rents, market reports | Pan-India broad city coverage | Periodic index reports; live listings | Real-time portal | Consumer portal terms prohibit unauthenticated scraping; B2B insights require commercial relationship | Enterprise B2B consulting / custom feeds | Custom commercial agreement | **Medium** (Viable only via formal B2B feed; strict separation of asking vs transaction prices) |

---

## Mandatory Architectural Boundaries

1. **Zero Portal Scraping:** Automated scraping of consumer classifieds portals without written partner contracts violates terms of use and is permanently disabled in `PROPHECY AI`.
2. **Asking vs. Transaction Isolation:** Even after contracting a listings partner (`Housing.com` / `Magicbricks`), asking prices enter `property_listings` / `market_observations (observation_type='asking_price')`, whereas only verified IGR/CRE Matrix/Square Yards deed records may populate `transactions` / `registered_transaction`.
3. **Configuration Path Ready:** `LicensedListingsConnector` (`backend/app/core/config.py`) activates cleanly once `LICENSED_LISTINGS_API_URL` and `LICENSED_LISTINGS_API_KEY` are provisioned alongside a verified `license_status='verified'` contract review.
