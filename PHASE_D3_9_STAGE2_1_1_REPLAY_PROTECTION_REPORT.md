# PROPHECY AI — Phase D3.9 Stage 2.1.1 Replay Protection Report

**Repository:** `E:\Real Estate AI\Real-Estate-AI`  
**Branch:** `main`  
**Verified `HEAD`:** `62f1a03a9f053a40faf66e2e82082e4d437f3be2`  
**Alembic Revision:** `f0a1b2c3d4e5 (head)`  

---

## 1. Durable Replay Prevention Architecture

Process-local memory (`_CONSUMED_PREVIEW_LOCK`, `_CONSUMED_PREVIEW_JTIS`) was completely removed from `data_engine/pipeline/manual_import.py`. Replay protection is now durably enforced at the database layer via:

- **SQLAlchemy Model:** `PreviewConfirmationToken` (`backend/app/db/models.py`) -> table `preview_confirmation_tokens`
- **Alembic Migration:** `backend/alembic/versions/f0a1b2c3d4e5_phase_d3_9_stage2_1_1_replay_and_auth_governance.py`
  - Enforces `UNIQUE` constraint `uq_preview_confirmation_tokens_jti` and unique index `ix_preview_confirmation_tokens_jti` on `jti`.
  - Persists `source_slug`, `dataset_key`, `dataset_type`, `sha256_checksum`, `issued_by_user_id`, `consumed_by_user_id`, `status` (`issued` | `consumed` | `failed`), `issued_at`, `expires_at`, `consumed_at`, `ingestion_run_id`, and `failure_reason`.

---

## 2. Token State Machine & Concurrency Guarantees

1. **Issuance (`/api/v1/system/d3/manual-import/preview` -> `_compute_preview_token(..., db=db)`):**
   - Runs validation inside a rolled-back savepoint (`commit=False`) so zero market/quarantine rows are written during preview.
   - Commits one `PreviewConfirmationToken(status="issued", jti=<32-hex>, issued_by_user_id=current_user.id, expires_at=now + ttl)` row.
2. **Atomic Confirmation Claim (`verify_and_consume_preview_token(..., consume=True, db=db)`):**
   - Validates HMAC-SHA256 signature (`_resolve_preview_signing_key()`), `exp >= now`, `source_slug`, `dataset_key`, `dataset_type`, `sha256_checksum`, and `user_id` binding.
   - Executes atomic conditional SQL `UPDATE` before ingestion starts:
     ```sql
     UPDATE preview_confirmation_tokens
     SET status = 'consumed', consumed_at = :now, consumed_by_user_id = :uid
     WHERE jti = :jti
       AND status = 'issued'
       AND expires_at >= :now
       AND source_slug = :src
       AND dataset_key = :ds
       AND dataset_type = :dtype
       AND sha256_checksum = :sha
       AND (issued_by_user_id IS NULL OR issued_by_user_id = :uid)
     ```
   - Commits immediately. Only **one** concurrent worker or process can observe `rowcount == 1`. Contenders observe `rowcount == 0` and are rejected (`400`) cleanly.
   - If a cryptographically signed token had no pre-inserted `issued` row, an atomic `INSERT` relies on `UNIQUE(jti)` so concurrent races hit `IntegrityError` and reject the contender safely.
3. **Failed Import & Rollback Retry Semantics (`execute_manual_official_import`):**
   - If `run_controlled_backfill` throws an unexpected exception or returns `schema_validation_failed`, domain writes roll back (`db.rollback()`), while the already-claimed token transitions from `consumed` -> `failed` with redacted `failure_reason`.
   - The failed token **cannot** be replayed (`400`: `"Preview confirmation token cannot be reused after a failed import; run a fresh preview to retry."`).
   - Generating a fresh `/preview` mints a new `jti`, allowing safe idempotent retry without duplicate records.

---

## 3. Verified Test Coverage (`test_phase_d3_9_stage2_1_1_security_closure.py`)

- **Cross-user mismatch:** Admin attempting to consume Analyst's token rejected (`400`).
- **Dataset / checksum mismatch & expiration:** Rejected cleanly (`400` / `False`).
- **Multi-worker / thread concurrency:** 4 concurrent worker threads with independent DB sessions raced on one valid `preview_token`; strictly `1` claimed `True`, `3` failed `False`.
- **Application restart simulation:** After `importlib.reload(manual_import)` cleared all module memory, replaying a consumed token still failed (`400`) from persisted `preview_confirmation_tokens` state.
- **Failed import + retry:** Forced exception inside `run_controlled_backfill` left `0` `PropertyListing` rows, marked old token `status='failed'` (replay refused `400`), and fresh `/preview` -> `/confirm` succeeded cleanly (`1` record accepted, zero duplicates).
