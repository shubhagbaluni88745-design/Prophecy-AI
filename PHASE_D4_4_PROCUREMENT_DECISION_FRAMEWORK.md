# PROPHECY AI — PHASE D4.4: PROCUREMENT DECISION FRAMEWORK

**Purpose:** Structured commercial & licensing comparison template to evaluate **CRE Matrix / IndexTap** (primary candidate) against **Square Yards Data Intelligence** (alternative candidate) once formal written proposals are received.

> **Evidence Rule:** All financial columns below are marked **`QUOTE REQUIRED`** because neither provider publishes public API/data-feed rate cards. Do **not** recommend purchasing or signing a contract until written licence terms affirmatively permit PROPHECY AI's storage, ML training, and intended commercial usage.

---

## 1. Side-by-Side Commercial Proposal Template

| Commercial / Contractual Dimension | CRE Matrix / IndexTap (Bhugol Analytics Pvt. Ltd.) | Square Yards Data Intelligence | Notes / Verification Gate |
|---|---|---|---|
| **One-Time Onboarding / Setup Costs** | `QUOTE REQUIRED` | `QUOTE REQUIRED` | Confirm API provisioning / SFTP setup fees |
| **Recurring Subscription (Monthly / Annual)** | `QUOTE REQUIRED` | `QUOTE REQUIRED` | Specify Mumbai City+Suburban pilot vs full Mumbai/MMR tier |
| **API or Export Charges** | `QUOTE REQUIRED` | `QUOTE REQUIRED` | Confirm included monthly API calls / row caps & overage rates |
| **Historical-Data Charges (`>= 24` Months)** | `QUOTE REQUIRED` | `QUOTE REQUIRED` | Confirm whether `24–60` month historical backfill is bundled or billed separately |
| **Minimum Contract Period** | `QUOTE REQUIRED` | `QUOTE REQUIRED` | Target flexible pilot term before multi-year lock-in |
| **Authorized Sample Access** | `QUOTE REQUIRED` | `QUOTE REQUIRED` | Confirm free/nominal NDA Mumbai sample (`25–150` rows) for Stage 4 parser testing |
| **Permitted Use (Storage / ML Training / Commercial SaaS)** | `UNCONFIRMED — MSA REQUIRED` | `UNCONFIRMED — MSA REQUIRED` | **Mandatory blocker:** must specify `allow_storage`, ML training, derived analytics, and internal vs client-facing SaaS display |
| **Renewal & Termination Terms** | `QUOTE REQUIRED / UNCONFIRMED` | `QUOTE REQUIRED / UNCONFIRMED` | Check auto-renewal notice window, termination cure period, and post-termination data/model-weight deletion clauses |
| **Estimated Total First-Year Cost (INR / USD)** | `QUOTE REQUIRED` | `QUOTE REQUIRED` | Onboarding + `12` months subscription + historical backfill + API overage budget |

---

## 2. Objective Go / No-Go Evaluation Rubric

A provider proposal passes procurement approval **only if all five Mandatory Gates are met in writing**:

| Gate | Pass Condition | Fail Condition (Automatic Hold / Reject) |
|---|---|---|
| **Gate 1 — Lawful Provenance & Continuity** | Documented IGR Index II deeds and/or registered Leave & License leases spanning **`>= 24` continuous months** in Mumbai City / Suburban with `source_record_id` & `source_reference`. | Missing continuous 24-month history, unverified classified-only blends, or Mumbai mixed inseparably with Thane/Navi Mumbai. |
| **Gate 2 — Persistent Storage Right** | Written MSA permits persistent backend DB ingestion and caching (`allow_storage = True`). | Portal-only viewing seats or automated bulk caching prohibited. |
| **Gate 3 — ML Model Training Right** | Written permission to train/validate valuation, forecasting & surveillance models, with workable post-termination weight retention rules. | Explicit prohibition on algorithmic modeling or training predictive models on licensed data. |
| **Gate 4 — Business Model Alignment** | Permitted output tier matches PROPHECY AI's deployment mode (`allow_commercial_use = False` for internal R&D only, or `True` for external commercial SaaS display). | Signing an internal-only licence while intending public/paid SaaS product display without an explicit commercial rider. |
| **Gate 5 — Budget & Lock-In Viability** | First-year total cost, backfill fees, and termination terms fall within approved user budget with Stage 4 validation passing on a legal sample. | Unbudgeted multi-year lock-in or unverified sample quality. |

**Recommendation Discipline:** Until written quotations and MSAs resolve `QUOTE REQUIRED` and `UNCONFIRMED` cells above, PROPHECY AI **does not recommend** committing funds or activating live ingestion with either vendor.
