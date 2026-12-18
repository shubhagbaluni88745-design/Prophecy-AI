# PROPHECY AI — Phase D3.9 Stage 2.1.1 Authorization Governance Audit

**Repository:** `E:\Real Estate AI\Real-Estate-AI`  
**Branch:** `main`  
**Verified `HEAD`:** `62f1a03a9f053a40faf66e2e82082e4d437f3be2`  
**Alembic Revision:** `f0a1b2c3d4e5 (head)`

---

## 1. Governance Separation: Operator Submission vs. Reviewed Approval

Previously, `register_authorized_dataset()` allowed callers to mark a dataset `approved_for_ingestion=True` on submission, optionally storing a URL or unverified text in `licensing_evidence`.

Stage 2.1.1 enforces a strict **two-stage authorization lifecycle**:

1. **Operator Metadata Registration (`register_authorized_dataset` / `POST /api/v1/system/official-datasets/register-authorized`):**
   - Stores operator-submitted licensing metadata (`license_name`, `permitted_use`, `attribution_text`, `dataset_url`, `submitted_evidence`, requested storage/commercial flags inside `metadata_json["submitted_metadata"]`).
   - **Always sets** `authorization_review_status = "pending_review"`, `approved_for_ingestion = False`, `allow_storage = False`, `allow_commercial_use = False`, `approved_by_user_id = None`, `approved_by_email = None`, `approved_at = None`.
   - Operator-provided URLs or arbitrary strings in `licensing_evidence` are labeled `"Operator-submitted (unreviewed): ..."` and **never** permit ingestion.
2. **Explicit Administrator Review (`review_dataset_authorization` / `POST /api/v1/system/official-datasets/{dataset_key}/review-authorization`):**
   - Admin-only (`require_roles("admin")`) review step supporting `decision` in `{"approve", "reject", "revoke"}`.
   - Requires explicit documented `evidence_reference` (`>= 8` chars, rejects bare URLs `_is_bare_url_evidence()`) and `review_notes` (`>= 10` chars).
   - Independently records `approved_allow_storage` and `approved_allow_commercial_use` (cannot approve ingestion without `allow_storage=True` and `license_status == "verified"` and non-expired `license_expires_at`).
   - Inserts an immutable audit record into **`dataset_authorization_reviews` (`DatasetAuthorizationReview`)** capturing reviewer ID/email, decision, timestamp, granted permissions, licence status, expiry, evidence reference, and notes (`GET /api/v1/system/official-datasets/{dataset_key}/authorization-reviews`).

---

## 2. Runtime Gate Enforcement (`get_dataset_authorization_state`)

`is_ingestion_permitted(dataset)` now requires ALL of the following:
- `dataset.approved_for_ingestion is True`
- `dataset.license_status == "verified"`
- `dataset.authorization_review_status == "approved"`
- Non-null `approved_by_email` and `approved_at`
- `dataset.allow_storage is True`
- Not expired (`license_expires_at > utcnow()`)
- Not revoked (`license_status != "revoked"`, `authorization_review_status != "revoked"`, `metadata_json.get("revoked_at") is None`)

Storage permission (`allow_storage`) and commercial use permission (`allow_commercial_use`) remain separate booleans enforced end-to-end and surfaced in `/api/v1/system/official-datasets`, preview metadata, and [DataReliabilityModule.tsx](file:///e:/Real%20Estate%20AI/Real-Estate-AI/frontend/src/modules/DataReliabilityModule.tsx).

---

## 3. Baseline Historical Dataset Preservation (`prophecy_dev.db`)

Migration `f0a1b2c3d4e5` preserved existing historical D2/D3 authoritative baselines transparently with auditable provenance (`8` baseline `DatasetAuthorizationReview` records with `decision='baseline_seed'`, `reviewer_email='system-d3-baseline@prophecy.ai'`, `approved_allow_storage=1`, `approved_allow_commercial_use=0`), while leaving the `3` unapproved/restricted feeds (`nhb_residex_50_cities`, `state_rera_project_registry`, `licensed_residential_listings_and_rentals`) `unreviewed` and blocked:

| Dataset Key | Classification | Licence Status | Review Status | Storage / Commercial |
|---|---|---|---|---|
| `lgd_states_uts_master`, `lgd_districts_urban_hubs`, `census_2011_state_populations`, `mohua_metro_corridors_ref`, `rbi_hpi_all_india_quarterly`, `rbi_dbie_hpi_18_cities`, `mospi_cpi_housing_urban_combined`, `data_gov_in_pmay_urban_housing` | `official_*` | `verified` | `approved` (`baseline_seed`) | Storage `1` / Commercial `0` |
| `nhb_residex_50_cities`, `state_rera_project_registry`, `licensed_residential_listings_and_rentals` | `official_*` / `third_party` | `restricted` / `unverified` | `unreviewed` | Storage `0` / Commercial `0` (Blocked) |

---

## 4. Items Requiring Human / Legal Action
- Third-party listing/rental portals (`licensed_residential_listings_and_rentals`), NHB RESIDEX, and State RERA registries require real executed legal agreements or written authority permissions before an admin may run `/review-authorization` to enable ingestion.
- **Model-readiness thresholds remain unchanged:** `100` verified unit observations and `24` continuous verified months (`0/89` cities ready).
