"""
Phase D3.7 — Controlled Manual Official Dataset Import Workflow & CLI.

Strictly enforces:
- Explicit `source_slug` and `dataset_key` selection paired against registered DB rows.
- Never auto-scans arbitrary files in `data/raw/` and never trusts filenames (`RBI`, `MoSPI`, `Govt`)
  as proof of authenticity or licence approval.
- Enforces licence verification gating, SHA-256 checksum & duplicate-file detection, path traversal protection,
  schema/geography/date/unit validation, quarantine logging, and machine-readable D3.7 outcome reports.
"""

from __future__ import annotations

import argparse
import base64
from datetime import date, datetime, timezone
import hashlib
import hmac
import json
from pathlib import Path
import re
import secrets
import threading
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from backend.app.core.config import BASE_DIR, get_settings
from backend.app.core.logging import redact_secrets
from backend.app.db.models import AcquisitionAttempt, DataSource, OfficialDataset
from backend.app.db.session import SessionLocal
from data_engine.connectors.bulk_parsers import file_sha256, read_tabular_file, validate_safe_tabular_bytes
from data_engine.pipeline.d3_readiness import BackfillRequest, run_controlled_backfill
from data_engine.pipeline.official_registry import (
    ensure_official_source_and_dataset_registry,
    get_dataset_authorization_state,
    is_ingestion_permitted,
)


EXPECTED_RAW_SUBDIR_BY_SOURCE = {
    "rbi_dbie": "rbi",
    "nhb_residex": "nhb",
    "mospi": "mospi",
    "data_gov_in": "data_gov_in",
    "up_rera": "rera",
    "licensed_listings_api": "licensed_provider",
}

SUPPORTED_PROPERTY_DATASET_TYPES = (
    "property_listing",
    "transaction",
    "market_observation",
    "rental_observation",
    "market_index",
    "cpi_indicator",
)

D3_7_OUTCOME_STATUSES = (
    "success",
    "partial_success",
    "blocked_missing_credentials",
    "blocked_access_restricted",
    "blocked_licence_review",
    "source_unavailable",
    "schema_validation_failed",
    "no_relevant_records",
    "not_attempted",
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _resolve_safe_manual_path(
    file_path: Path,
    source_slug: str,
    allow_outside_raw_dir: bool = False,
) -> Path:
    resolved = file_path.resolve()
    if not resolved.exists() or not resolved.is_file():
        raise FileNotFoundError(f"Manual import file not found: {file_path}")
    if resolved.suffix.lower() not in {".csv", ".xlsx", ".xls", ".json", ".xml"}:
        raise ValueError(f"Unsupported file format '{resolved.suffix}' for manual official import.")
    if not allow_outside_raw_dir:
        raw_root = (BASE_DIR / "data" / "raw").resolve()
        if raw_root not in resolved.parents:
            raise ValueError(
                f"Security guardrail: manual import files must reside inside {raw_root.as_posix()}."
            )
    return resolved


_EPHEMERAL_PREVIEW_SECRET = secrets.token_bytes(32)
_CONSUMED_PREVIEW_LOCK = threading.Lock()
_CONSUMED_PREVIEW_JTIS: Dict[str, int] = {}
DEFAULT_PREVIEW_TTL_SECONDS = 1800


def _preview_signing_key() -> bytes:
    configured = (get_settings().SECRET_KEY or "").strip()
    if configured:
        return configured.encode("utf-8")
    return _EPHEMERAL_PREVIEW_SECRET


def _compute_preview_token(
    source_slug: str,
    dataset_key: str,
    dataset_type: Optional[str],
    sha256_checksum: str,
    *,
    user_id: Optional[int] = None,
    ttl_seconds: int = DEFAULT_PREVIEW_TTL_SECONDS,
) -> str:
    now_ts = int(_utcnow().timestamp())
    exp_ts = now_ts + max(30, int(ttl_seconds))
    payload = {
        "v": 2,
        "src": source_slug,
        "ds": dataset_key,
        "dtype": dataset_type or "",
        "sha": sha256_checksum,
        "uid": user_id,
        "iat": now_ts,
        "exp": exp_ts,
        "jti": secrets.token_hex(12),
    }
    raw_b64 = base64.urlsafe_b64encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    ).decode("ascii").rstrip("=")
    sig = hmac.new(_preview_signing_key(), raw_b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{raw_b64}.{sig}"


def verify_and_consume_preview_token(
    token: Optional[str],
    *,
    source_slug: str,
    dataset_key: str,
    dataset_type: Optional[str],
    sha256_checksum: str,
    user_id: Optional[int] = None,
    consume: bool = True,
) -> tuple[bool, Optional[str], Optional[str]]:
    """
    Verifies HMAC signature, expiry, user/session binding, parameter binding, and single-use jti replay.
    Returns (is_valid, error_message, jti).
    """
    if not token or "." not in str(token):
        return False, "Missing or malformed preview confirmation token.", None
    raw_b64, _, sig = str(token).strip().partition(".")
    if not raw_b64 or not sig:
        return False, "Malformed preview confirmation token.", None
    expected_sig = hmac.new(_preview_signing_key(), raw_b64.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        return False, "Invalid preview confirmation token signature.", None
    try:
        padded = raw_b64 + "=" * (-len(raw_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
    except Exception:
        return False, "Corrupted preview confirmation token payload.", None

    now_ts = int(_utcnow().timestamp())
    if int(payload.get("exp", 0)) < now_ts:
        return False, "Preview confirmation token has expired; run preview again.", None
    if (
        payload.get("src") != source_slug
        or payload.get("ds") != dataset_key
        or payload.get("dtype", "") != (dataset_type or "")
        or payload.get("sha") != sha256_checksum
    ):
        return False, "Preview confirmation token does not match source, dataset, or file checksum.", None

    tok_uid = payload.get("uid")
    if tok_uid is not None or user_id is not None:
        if tok_uid != user_id:
            return False, "Preview confirmation token is bound to a different user session.", None

    jti = str(payload.get("jti") or "")
    if not jti:
        return False, "Preview token missing replay identifier.", None

    if consume:
        with _CONSUMED_PREVIEW_LOCK:
            expired_keys = [k for k, exp_t in _CONSUMED_PREVIEW_JTIS.items() if exp_t < now_ts]
            for ek in expired_keys:
                _CONSUMED_PREVIEW_JTIS.pop(ek, None)
            if jti in _CONSUMED_PREVIEW_JTIS:
                return False, "Preview confirmation token has already been used (replay rejected); run a fresh preview.", None
            _CONSUMED_PREVIEW_JTIS[jti] = int(payload.get("exp", now_ts + 3600))
    return True, None, jti


def save_uploaded_manual_file(
    filename: str,
    content_bytes: bytes,
    source_slug: str,
    mime_type: Optional[str] = None,
) -> Path:
    """Safely stores an uploaded CSV/JSON/XLSX staging file strictly inside data/raw/manual_uploads/<source_slug>/."""
    safe_name, suffix = validate_safe_tabular_bytes(filename, content_bytes, mime_type=mime_type)
    safe_src = re.sub(r"[^a-zA-Z0-9_-]+", "_", source_slug).strip("_") or "general"
    upload_dir = (BASE_DIR / "data" / "raw" / "manual_uploads" / safe_src).resolve()
    upload_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(content_bytes).hexdigest()[:10]
    target = (upload_dir / f"{Path(safe_name).stem}_{digest}{suffix}").resolve()
    if upload_dir not in target.parents:
        raise ValueError("Unsafe upload destination path.")
    target.write_bytes(content_bytes)
    return target


def preview_manual_dataset_import(
    db: Session,
    *,
    source_slug: str,
    dataset_key: str,
    file_path: Path | str,
    dataset_type: Optional[str] = None,
    state_name: Optional[str] = None,
    city_name: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    is_fixture: bool = False,
    allow_outside_raw_dir: bool = False,
    sample_limit: int = 8,
    user_id: Optional[int] = None,
    preview_ttl_seconds: int = DEFAULT_PREVIEW_TTL_SECONDS,
) -> Dict[str, Any]:
    """
    Non-destructive pre-ingestion preview: validates schema, provenance, geo mapping, duplicates,
    and licence eligibility without modifying permanent market or quarantine tables.
    """
    if dataset_type and dataset_type not in SUPPORTED_PROPERTY_DATASET_TYPES:
        return {
            "outcome_status": "schema_validation_failed",
            "source_slug": source_slug,
            "dataset_key": dataset_key,
            "error": f"Unsupported dataset_type '{dataset_type}'.",
        }
    if db.query(DataSource).count() > 0:
        ensure_official_source_and_dataset_registry(db)

    src = db.query(DataSource).filter(DataSource.slug == source_slug).first()
    ds_row = db.query(OfficialDataset).filter(OfficialDataset.dataset_key == dataset_key).first()
    if not src or not ds_row or ds_row.source_id != src.id:
        return {
            "outcome_status": "source_unavailable",
            "source_slug": source_slug,
            "dataset_key": dataset_key,
            "error": f"Registered source/dataset pair ({source_slug}, {dataset_key}) not found.",
        }

    try:
        safe_path = _resolve_safe_manual_path(
            Path(file_path),
            source_slug=source_slug,
            allow_outside_raw_dir=allow_outside_raw_dir or is_fixture,
        )
    except (FileNotFoundError, ValueError) as exc:
        return {
            "outcome_status": "source_unavailable" if isinstance(exc, FileNotFoundError) else "schema_validation_failed",
            "source_slug": source_slug,
            "dataset_key": dataset_key,
            "error": str(exc),
        }

    sha = file_sha256(safe_path)
    auth_state = get_dataset_authorization_state(ds_row)
    if not is_fixture and not auth_state["permitted"]:
        return {
            "outcome_status": "blocked_licence_review" if ds_row.license_status in {"restricted", "unverified"} else "blocked_access_restricted",
            "source_slug": source_slug,
            "dataset_key": dataset_key,
            "dataset_type": dataset_type,
            "file_name": safe_path.name,
            "sha256_checksum": sha,
            "license_status": ds_row.license_status,
            "approved_for_ingestion": bool(ds_row.approved_for_ingestion),
            "is_expired": auth_state["is_expired"],
            "is_revoked": auth_state["is_revoked"],
            "allow_storage": auth_state["allow_storage"],
            "allow_commercial_use": auth_state["allow_commercial_use"],
            "requires_confirmation": False,
            "error": (
                f"Import blocked by licence gate (license_status={ds_row.license_status}, "
                f"approved_for_ingestion={ds_row.approved_for_ingestion}, "
                f"expired={auth_state['is_expired']}, revoked={auth_state['is_revoked']})."
            ),
        }

    try:
        raw_rows = read_tabular_file(safe_path)
    except Exception as exc:
        return {
            "outcome_status": "schema_validation_failed",
            "source_slug": source_slug,
            "dataset_key": dataset_key,
            "file_name": safe_path.name,
            "sha256_checksum": sha,
            "error": f"Failed to parse {safe_path.name}: {exc}",
        }

    headers = list(raw_rows[0].keys()) if raw_rows else []
    from backend.app.db.models import QuarantinedRecord

    savepoint = db.begin_nested()
    try:
        max_run_id = db.query(QuarantinedRecord.id).order_by(QuarantinedRecord.id.desc()).first()
        last_q_id = int(max_run_id[0]) if max_run_id else 0
        bf = run_controlled_backfill(
            db,
            BackfillRequest(
                dataset_key=dataset_key,
                dataset_type=dataset_type,
                geographic_scope="city" if city_name else ("state" if state_name else "national"),
                state_name=state_name,
                city_name=city_name,
                start_date=start_date,
                end_date=end_date,
                batch_size=500,
                max_batches=4,
                local_file_path=safe_path,
                dry_run=True,
                is_fixture=is_fixture,
                commit=False,
            ),
        )
        new_qr = (
            db.query(QuarantinedRecord)
            .filter(QuarantinedRecord.id > last_q_id)
            .order_by(QuarantinedRecord.id.asc())
            .limit(8)
            .all()
        )
        sample_issues = [
            {
                "entity_type": q.entity_type,
                "source_record_id": q.source_record_id,
                "reason": q.rejection_reason,
            }
            for q in new_qr
        ]
    finally:
        savepoint.rollback()

    effective_type = bf.get("dataset_type") or dataset_type
    is_failed = bf.get("status") == "quarantined"
    preview_token = (
        None
        if is_failed
        else _compute_preview_token(
            source_slug,
            dataset_key,
            effective_type,
            sha,
            user_id=user_id,
            ttl_seconds=preview_ttl_seconds,
        )
    )
    return {
        "outcome_status": "schema_validation_failed" if is_failed else "preview_ready",
        "source_slug": source_slug,
        "dataset_key": dataset_key,
        "dataset_type": effective_type,
        "publisher": ds_row.publisher,
        "license_name": ds_row.license_name,
        "license_status": ds_row.license_status,
        "allow_storage": auth_state["allow_storage"],
        "allow_commercial_use": auth_state["allow_commercial_use"],
        "file_path": safe_path.as_posix(),
        "file_name": safe_path.name,
        "sha256_checksum": sha,
        "headers": headers,
        "preview_rows": raw_rows[:sample_limit],
        "records_fetched": bf.get("fetched", len(raw_rows)),
        "estimated_accepted": bf.get("accepted", 0),
        "estimated_deduplicated": bf.get("deduplicated", 0),
        "estimated_quarantined": bf.get("quarantined", 0),
        "estimated_conflicting": bf.get("conflicting", 0),
        "sample_issues": sample_issues,
        "requires_confirmation": not is_failed,
        "preview_token": preview_token,
        "error": bf.get("error"),
    }


def execute_manual_official_import(
    db: Session,
    source_slug: str,
    dataset_key: str,
    file_path: Path | str,
    state_name: Optional[str] = None,
    city_name: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    dry_run: bool = False,
    is_fixture: bool = False,
    allow_outside_raw_dir: bool = False,
    dataset_type: Optional[str] = None,
    confirmed: bool = False,
    preview_token: Optional[str] = None,
    require_confirmation: bool = False,
    user_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Executes an auditable manual official dataset import for a registered source & dataset pair.
    """
    if db.query(DataSource).count() > 0:
        ensure_official_source_and_dataset_registry(db)

    src = db.query(DataSource).filter(DataSource.slug == source_slug).first()
    if not src:
        return {
            "outcome_status": "source_unavailable",
            "source_slug": source_slug,
            "dataset_key": dataset_key,
            "error": f"Unregistered source_slug '{source_slug}'. Filename labels never bypass source registration.",
        }

    ds_row = db.query(OfficialDataset).filter(OfficialDataset.dataset_key == dataset_key).first()
    if not ds_row or ds_row.source_id != src.id:
        return {
            "outcome_status": "source_unavailable",
            "source_slug": source_slug,
            "dataset_key": dataset_key,
            "error": f"Dataset '{dataset_key}' is not registered under source '{source_slug}'.",
        }

    started_at = _utcnow()
    try:
        safe_path = _resolve_safe_manual_path(
            Path(file_path),
            source_slug=source_slug,
            allow_outside_raw_dir=allow_outside_raw_dir or is_fixture,
        )
    except (FileNotFoundError, ValueError) as exc:
        err_msg = str(exc)
        status = "source_unavailable" if isinstance(exc, FileNotFoundError) else "schema_validation_failed"
        db.add(
            AcquisitionAttempt(
                dataset_id=ds_row.id,
                source_id=src.id,
                attempted_at=started_at,
                completed_at=_utcnow(),
                attempt_mode="manual_official_import",
                status="unavailable" if status == "source_unavailable" else "quarantined",
                target_url=str(file_path),
                error_summary=err_msg[:500],
                diagnostics_json={"outcome_status": status},
            )
        )
        db.commit()
        return {
            "outcome_status": status,
            "source_slug": source_slug,
            "dataset_key": dataset_key,
            "file_name": Path(file_path).name,
            "error": err_msg,
        }

    sha = file_sha256(safe_path)

    # Licence verification gate BEFORE consuming preview token
    auth_state = get_dataset_authorization_state(ds_row)
    if not is_fixture and not auth_state["permitted"]:
        outcome = "blocked_licence_review" if ds_row.license_status in {"restricted", "unverified"} else "blocked_access_restricted"
        err = (
            f"Manual import blocked by licence gate for '{dataset_key}' "
            f"(license_status={ds_row.license_status}, approved_for_ingestion={ds_row.approved_for_ingestion}, "
            f"expired={auth_state['is_expired']}, revoked={auth_state['is_revoked']})."
        )
        db.add(
            AcquisitionAttempt(
                dataset_id=ds_row.id,
                source_id=src.id,
                attempted_at=started_at,
                completed_at=_utcnow(),
                attempt_mode="manual_official_import",
                status="access_restricted",
                local_file_path=safe_path.name,
                sha256_checksum=sha,
                error_summary=redact_secrets(err)[:500],
                diagnostics_json={"outcome_status": outcome},
            )
        )
        db.commit()
        return {
            "outcome_status": outcome,
            "source_slug": source_slug,
            "dataset_key": dataset_key,
            "file_name": safe_path.name,
            "sha256_checksum": sha,
            "license_status": ds_row.license_status,
            "error": err,
        }

    consumed_jti: Optional[str] = None
    if require_confirmation and not dry_run:
        if not confirmed:
            return {
                "outcome_status": "confirmation_required",
                "source_slug": source_slug,
                "dataset_key": dataset_key,
                "dataset_type": dataset_type,
                "file_name": safe_path.name,
                "sha256_checksum": sha,
                "error": "Explicit preview confirmation (confirmed=true) is required before ingesting records.",
            }
        tok_ok, tok_err, consumed_jti = verify_and_consume_preview_token(
            preview_token,
            source_slug=source_slug,
            dataset_key=dataset_key,
            dataset_type=dataset_type,
            sha256_checksum=sha,
            user_id=user_id,
            consume=True,
        )
        if not tok_ok:
            return {
                "outcome_status": "confirmation_required",
                "source_slug": source_slug,
                "dataset_key": dataset_key,
                "dataset_type": dataset_type,
                "file_name": safe_path.name,
                "sha256_checksum": sha,
                "error": tok_err or "Invalid preview confirmation token.",
            }

    # Check exact duplicate file previously accepted for non-fixture runs
    already_ingested = (
        db.query(AcquisitionAttempt)
        .filter(
            AcquisitionAttempt.dataset_id == ds_row.id,
            AcquisitionAttempt.sha256_checksum == sha,
            AcquisitionAttempt.status == "approved_for_ingestion",
        )
        .first()
    )

    try:
        bf = run_controlled_backfill(
            db,
            BackfillRequest(
                dataset_key=dataset_key,
                dataset_type=dataset_type,
                geographic_scope="city" if city_name else ("state" if state_name else ds_row.geographic_resolution if ds_row.geographic_resolution in {"national", "state", "city"} else "national"),
                state_name=state_name,
                city_name=city_name,
                start_date=start_date,
                end_date=end_date,
                batch_size=500,
                max_batches=20,
                local_file_path=safe_path,
                dry_run=dry_run,
                is_fixture=is_fixture,
            ),
        )
        total_fetched = int(bf.get("fetched", 0))
        total_accepted = int(bf.get("accepted", 0))
        total_deduplicated = int(bf.get("deduplicated", 0))
        total_quarantined = int(bf.get("quarantined", 0))
        total_conflicting = int(bf.get("conflicting", 0))
        total_source = int(bf.get("total_source_rows", total_fetched) or total_fetched)
        cursor = int(bf.get("cursor_offset", 0) or 0)
        while bf.get("status") not in {"quarantined", "no_relevant_records", "auth_required", "access_restricted", "unavailable"} and cursor < total_source and int(bf.get("fetched", 0)) > 0:
            bf = run_controlled_backfill(
                db,
                BackfillRequest(
                    dataset_key=dataset_key,
                    dataset_type=dataset_type,
                    geographic_scope="city" if city_name else ("state" if state_name else ds_row.geographic_resolution if ds_row.geographic_resolution in {"national", "state", "city"} else "national"),
                    state_name=state_name,
                    city_name=city_name,
                    start_date=start_date,
                    end_date=end_date,
                    batch_size=500,
                    max_batches=20,
                    resume_from_run_id=bf.get("run_id"),
                    local_file_path=safe_path,
                    dry_run=dry_run,
                    is_fixture=is_fixture,
                ),
            )
            total_fetched += int(bf.get("fetched", 0))
            total_accepted += int(bf.get("accepted", 0))
            total_deduplicated += int(bf.get("deduplicated", 0))
            total_quarantined += int(bf.get("quarantined", 0))
            total_conflicting += int(bf.get("conflicting", 0))
            new_cursor = int(bf.get("cursor_offset", cursor) or cursor)
            if new_cursor <= cursor:
                break
            cursor = new_cursor
        bf["fetched"] = total_fetched
        bf["accepted"] = total_accepted
        bf["deduplicated"] = total_deduplicated
        bf["quarantined"] = total_quarantined
        bf["conflicting"] = total_conflicting
    except Exception as exc:
        db.rollback()
        err_msg = redact_secrets(str(exc))
        db.add(
            AcquisitionAttempt(
                dataset_id=ds_row.id,
                source_id=src.id,
                attempted_at=started_at,
                completed_at=_utcnow(),
                attempt_mode="manual_official_import",
                status="quarantined",
                local_file_path=safe_path.name,
                sha256_checksum=sha,
                error_summary=err_msg[:500],
                diagnostics_json={"outcome_status": "schema_validation_failed", "preview_jti": consumed_jti},
            )
        )
        db.commit()
        return {
            "outcome_status": "schema_validation_failed",
            "source_slug": source_slug,
            "dataset_key": dataset_key,
            "file_name": safe_path.name,
            "sha256_checksum": sha,
            "error": err_msg,
        }

    if bf["status"] == "quarantined":
        out_status = "schema_validation_failed"
    elif bf["fetched"] == 0:
        out_status = "no_relevant_records"
    elif bf["accepted"] > 0 and bf["quarantined"] > 0:
        out_status = "partial_success"
    elif bf["accepted"] == 0 and bf["deduplicated"] == 0 and bf["quarantined"] > 0:
        out_status = "schema_validation_failed"
    elif bf["accepted"] == 0 and bf["deduplicated"] > 0:
        out_status = "success"
    else:
        out_status = "success"

    return {
        "outcome_status": out_status,
        "run_id": bf.get("run_id"),
        "source_slug": source_slug,
        "dataset_key": dataset_key,
        "dataset_type": bf.get("dataset_type") or dataset_type,
        "publisher": ds_row.publisher,
        "license_name": ds_row.license_name,
        "license_status": ds_row.license_status,
        "file_name": safe_path.name,
        "sha256_checksum": sha,
        "is_duplicate_file": bool(already_ingested),
        "dry_run": dry_run,
        "is_fixture": is_fixture,
        "confirmed": bool(confirmed),
        "records_fetched": bf.get("fetched", 0),
        "records_accepted": bf.get("accepted", 0),
        "records_deduplicated": bf.get("deduplicated", 0),
        "records_quarantined": bf.get("quarantined", 0),
        "records_conflicting": bf.get("conflicting", 0),
        "error": bf.get("error"),
        "evaluated_at": _utcnow().isoformat(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="PROPHECY AI D3.7 Controlled Manual Official Dataset Import")
    parser.add_argument("--source-slug", required=True, help="Registered DataSource slug (e.g., rbi_dbie, mospi, data_gov_in)")
    parser.add_argument("--dataset-key", required=True, help="Registered OfficialDataset key")
    parser.add_argument("--file", required=True, help="Path to local official file inside data/raw/")
    parser.add_argument("--state-name", default=None, help="Optional State/UT filter")
    parser.add_argument("--city-name", default=None, help="Optional City filter")
    parser.add_argument("--dry-run", action="store_true", help="Validate without inserting into serving tables")
    args = parser.parse_args()

    with SessionLocal() as db:
        result = execute_manual_official_import(
            db,
            source_slug=args.source_slug,
            dataset_key=args.dataset_key,
            file_path=args.file,
            state_name=args.state_name,
            city_name=args.city_name,
            dry_run=args.dry_run,
        )
    print(json.dumps(result, indent=2, default=str))
    return 0 if result["outcome_status"] in {"success", "partial_success"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
