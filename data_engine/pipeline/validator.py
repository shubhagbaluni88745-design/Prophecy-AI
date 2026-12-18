import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set


@dataclass
class ValidationIssue:
    check_name: str
    severity: str  # low | medium | high
    details: str


@dataclass
class ValidationOutcome:
    is_valid: bool
    status: str  # validated | quarantined
    quality_score: float
    is_stale: bool = False
    issues: List[ValidationIssue] = field(default_factory=list)


def _validate_area_and_price_bounds(
    issues: List[ValidationIssue],
    score: float,
    price: float,
    area: float,
    carpet: Optional[Any],
    supplied_ppsf: Optional[Any],
    price_label: str = "asking",
) -> float:
    """Shared residential unit area, carpet-ratio, INR/sqft, and unit-price consistency bounds."""
    if not math.isfinite(price) or price <= 0:
        issues.append(
            ValidationIssue(
                check_name="invalid_price",
                severity="high",
                details=f"Non-positive or non-finite {price_label} price: {price}.",
            )
        )
        score -= 0.5

    if not math.isfinite(area) or area < 150 or area > 50000:
        issues.append(
            ValidationIssue(
                check_name="invalid_area",
                severity="high",
                details=f"Built-up area out of plausible residential bounds: {area} sqft.",
            )
        )
        score -= 0.5

    if carpet is not None and area > 0 and (not math.isfinite(float(carpet)) or float(carpet) <= 0 or float(carpet) > area * 1.02):
        issues.append(
            ValidationIssue(
                check_name="inconsistent_area_ratio",
                severity="high",
                details=f"Carpet area ({carpet}) exceeds built-up area ({area}) or is non-positive.",
            )
        )
        score -= 0.35

    if math.isfinite(area) and math.isfinite(price) and area > 0 and price > 0:
        ppsf = price / area
        if ppsf < 1000 or ppsf > 250000:
            issues.append(
                ValidationIssue(
                    check_name="extreme_price_outlier",
                    severity="high",
                    details=f"Price per sqft ({ppsf:.2f} INR) falls outside Indian urban bounds [1000, 250000].",
                )
            )
            score -= 0.45

        if supplied_ppsf is not None and math.isfinite(float(supplied_ppsf)) and float(supplied_ppsf) > 0:
            diff_ratio = abs(float(supplied_ppsf) - ppsf) / ppsf
            if diff_ratio > 0.03:
                issues.append(
                    ValidationIssue(
                        check_name="inconsistent_unit_price",
                        severity="medium",
                        details=(
                            f"Supplied price/sqft ({float(supplied_ppsf):.2f}) diverges "
                            f"{diff_ratio * 100:.1f}% from {price_label}_price / built_up_area ({ppsf:.2f})."
                        ),
                    )
                )
                score -= 0.25
    return score


def validate_provenance_and_licensing(
    record: Dict[str, Any],
    *,
    is_fixture: bool = False,
    observation_date_keys: tuple[str, ...] = ("event_timestamp", "registration_date", "period_date"),
) -> ValidationOutcome:
    """
    Enforces strict D3.9 provenance & non-synthetic rules on property-level records:
      - Blocks missing source attribution/reference or missing observation date.
      - Never allows synthetic, hypothetical, or unapproved rows to promote as verified.
    """
    issues: List[ValidationIssue] = []
    score = 1.0

    src_ref = str(record.get("source_reference") or "").strip()
    if not src_ref:
        issues.append(
            ValidationIssue(
                check_name="missing_provenance",
                severity="high",
                details="Missing original source_reference attribution.",
            )
        )
        score -= 0.5

    has_date = any(record.get(k) is not None for k in observation_date_keys)
    if not has_date:
        issues.append(
            ValidationIssue(
                check_name="missing_observation_date",
                severity="high",
                details=f"Missing original observation date ({'/'.join(observation_date_keys)}).",
            )
        )
        score -= 0.5
    else:
        max_allowed = datetime.now(timezone.utc).date() + timedelta(days=1)
        for k in observation_date_keys:
            dt_val = record.get(k)
            if dt_val is None:
                continue
            d_only = dt_val.date() if isinstance(dt_val, datetime) else dt_val
            if hasattr(d_only, "year") and d_only > max_allowed:
                issues.append(
                    ValidationIssue(
                        check_name="future_observation_date",
                        severity="high",
                        details=f"Observation date '{k}={d_only.isoformat()}' lies in the future.",
                    )
                )
                score -= 0.5
            elif hasattr(d_only, "year") and d_only.year < 1990:
                issues.append(
                    ValidationIssue(
                        check_name="implausible_historical_date",
                        severity="high",
                        details=f"Observation date '{k}={d_only.isoformat()}' precedes supported 1990 floor.",
                    )
                )
                score -= 0.5

    origin = str(record.get("data_origin") or "").strip().lower()
    ver_stat = str(record.get("verification_status") or "").strip().lower()
    lic_class = str(record.get("license_classification") or "").strip().lower()
    is_synth_flag = bool(record.get("is_synthetic")) and not is_fixture
    if (
        is_synth_flag
        or "synthetic" in origin
        or "hypothetical" in origin
        or "simulat" in origin
        or ver_stat in {"synthetic_baseline", "synthetic", "hypothetical", "simulated", "unverified"}
        or lic_class in {"synthetic_demo", "unverified", "restricted"}
    ):
        issues.append(
            ValidationIssue(
                check_name="synthetic_or_unlicensed_promotion_blocked",
                severity="high",
                details=(
                    f"Blocked non-verified/synthetic/unlicensed row "
                    f"(is_synthetic={record.get('is_synthetic')}, origin={origin!r}, "
                    f"verification={ver_stat!r}, license={lic_class!r})."
                ),
            )
        )
        score -= 0.6

    has_high = any(i.severity == "high" for i in issues)
    clamped = max(0.0, round(score, 3))
    is_valid = not has_high and clamped >= 0.6
    return ValidationOutcome(
        is_valid=is_valid,
        status="validated" if is_valid else "quarantined",
        quality_score=clamped,
        issues=issues,
    )


def validate_listing_record(
    record: Dict[str, Any],
    known_locality_ids: Optional[Set[int]] = None,
    stale_days_threshold: int = 180,
) -> ValidationOutcome:
    issues: List[ValidationIssue] = []
    score = 1.0
    is_stale = False

    required = ["locality_id", "property_type", "asking_price_inr", "built_up_area_sqft", "bedrooms"]
    for req in required:
        if record.get(req) is None:
            issues.append(
                ValidationIssue(
                    check_name="missing_required_field",
                    severity="high",
                    details=f"Missing required field '{req}'.",
                )
            )
            score -= 0.4

    loc_id = record.get("locality_id")
    if known_locality_ids is not None and loc_id not in known_locality_ids:
        issues.append(
            ValidationIssue(
                check_name="invalid_geographic_mapping",
                severity="high",
                details=f"locality_id={loc_id} does not exist in geographical registry.",
            )
        )
        score -= 0.5

    price = float(record.get("asking_price_inr") or 0)
    area = float(record.get("built_up_area_sqft") or 0)
    score = _validate_area_and_price_bounds(
        issues,
        score,
        price=price,
        area=area,
        carpet=record.get("carpet_area_sqft"),
        supplied_ppsf=record.get("price_per_sqft_inr"),
        price_label="asking",
    )

    event_ts = record.get("event_timestamp")
    if isinstance(event_ts, datetime):
        ts_utc = event_ts if event_ts.tzinfo else event_ts.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) - ts_utc > timedelta(days=stale_days_threshold):
            is_stale = True
            issues.append(
                ValidationIssue(
                    check_name="stale_listing_data",
                    severity="low",
                    details=f"Listing timestamp {ts_utc.date()} is older than {stale_days_threshold} days.",
                )
            )
            score -= 0.15

    has_high = any(i.severity == "high" for i in issues)
    clamped_score = max(0.0, round(score, 3))
    is_valid = not has_high and clamped_score >= 0.6
    return ValidationOutcome(
        is_valid=is_valid,
        status="validated" if is_valid else "quarantined",
        quality_score=clamped_score,
        is_stale=is_stale,
        issues=issues,
    )


def validate_market_observation_record(
    record: Dict[str, Any],
    known_locality_ids: Optional[Set[int]] = None,
    stale_days_threshold: int = 90,
) -> ValidationOutcome:
    """Validates aggregated monthly market observations for missingness, range bounds, quartile consistency, and staleness."""
    issues: List[ValidationIssue] = []
    score = 1.0
    is_stale = False

    for req in ["locality_id", "city_id", "property_category", "observation_type", "period_date", "median_price_sqft_inr"]:
        if record.get(req) is None:
            issues.append(
                ValidationIssue(
                    check_name="missing_required_observation_field",
                    severity="high",
                    details=f"Missing required field '{req}'.",
                )
            )
            score -= 0.4

    loc_id = record.get("locality_id")
    if known_locality_ids is not None and loc_id not in known_locality_ids:
        issues.append(
            ValidationIssue(
                check_name="invalid_geographic_mapping",
                severity="high",
                details=f"locality_id={loc_id} not found in geographic registry.",
            )
        )
        score -= 0.5

    obs_type = str(record.get("observation_type") or "")
    if obs_type and obs_type not in {"asking_price", "registered_transaction"}:
        issues.append(
            ValidationIssue(
                check_name="invalid_observation_type",
                severity="high",
                details=f"Unsupported observation_type '{obs_type}'.",
            )
        )
        score -= 0.4

    med = float(record.get("median_price_sqft_inr") or 0)
    if med < 1000 or med > 250000:
        issues.append(
            ValidationIssue(
                check_name="extreme_price_outlier",
                severity="high",
                details=f"Observation median price/sqft ({med:.2f}) falls outside [1000, 250000].",
            )
        )
        score -= 0.45

    p25 = record.get("p25_price_sqft_inr")
    p75 = record.get("p75_price_sqft_inr")
    if (p25 is not None and float(p25) > med) or (p75 is not None and float(p75) < med):
        issues.append(
            ValidationIssue(
                check_name="inconsistent_quartile_bounds",
                severity="high",
                details=f"Quartile ordering violated: p25={p25}, median={med}, p75={p75}.",
            )
        )
        score -= 0.35

    if (record.get("listing_count") is not None and int(record["listing_count"]) < 0) or (
        record.get("transaction_count") is not None and int(record["transaction_count"]) < 0
    ):
        issues.append(
            ValidationIssue(
                check_name="negative_activity_count",
                severity="high",
                details="Listing or transaction count cannot be negative.",
            )
        )
        score -= 0.3

    period_val = record.get("period_date")
    if period_val is not None:
        period_dt = period_val.date() if isinstance(period_val, datetime) else period_val
        if (datetime.now(timezone.utc).date() - period_dt).days > stale_days_threshold:
            is_stale = True
            issues.append(
                ValidationIssue(
                    check_name="stale_market_observation",
                    severity="low",
                    details=f"Observation period {period_dt.isoformat()} is older than {stale_days_threshold} days.",
                )
            )
            score -= 0.15

    has_high = any(i.severity == "high" for i in issues)
    clamped_score = max(0.0, round(score, 3))
    is_valid = not has_high and clamped_score >= 0.6
    return ValidationOutcome(
        is_valid=is_valid,
        status="validated" if is_valid else "quarantined",
        quality_score=clamped_score,
        is_stale=is_stale,
        issues=issues,
    )



def validate_index_observation(
    record: Dict[str, Any],
    known_city_ids: Optional[Set[int]] = None,
) -> ValidationOutcome:
    """Validates official RBI/NHB aggregate housing or commercial index observations."""
    issues: List[ValidationIssue] = []
    score = 1.0

    for req in ("index_series", "period_date", "index_value", "index_category"):
        if record.get(req) is None or str(record.get(req)).strip() == "":
            issues.append(ValidationIssue("missing_required_index_field", "high", f"Missing '{req}'."))
            score -= 0.4

    cat = str(record.get("index_category") or "")
    if cat not in {"official_residential_index", "official_commercial_index"}:
        issues.append(ValidationIssue("invalid_index_category", "high", f"Unsupported index_category '{cat}'."))
        score -= 0.4

    if not record.get("is_national", False):
        cid = record.get("city_id")
        if cid is None or (known_city_ids is not None and cid not in known_city_ids):
            issues.append(ValidationIssue("invalid_city_mapping", "high", f"Unmapped or invalid city_id={cid} for city index."))
            score -= 0.5

    val = record.get("index_value")
    if val is not None:
        fval = float(val)
        unit = str(record.get("measurement_unit") or "index_points").lower()
        is_price_psf = ("inr" in unit) or ("sqft" in unit)
        max_bound = 300_000.0 if is_price_psf else 5_000.0
        min_bound = 100.0 if is_price_psf else 0.0
        if fval <= min_bound or fval > max_bound:
            issues.append(
                ValidationIssue(
                    "index_value_out_of_bounds",
                    "high",
                    f"Index value {fval} ({unit}) outside plausible bounds ({min_bound}, {max_bound}].",
                )
            )
            score -= 0.5

    has_high = any(i.severity == "high" for i in issues)
    clamped = max(0.0, round(score, 3))
    is_valid = not has_high and clamped >= 0.6
    return ValidationOutcome(is_valid=is_valid, status="validated" if is_valid else "quarantined", quality_score=clamped, issues=issues)


def validate_dataset_licence_gate(license_status: str, approved_for_ingestion: bool) -> ValidationOutcome:
    """Enforces D2 licence verification gating before ingesting non-fixture external datasets."""
    issues: List[ValidationIssue] = []
    if license_status != "verified" or not approved_for_ingestion:
        issues.append(
            ValidationIssue(
                check_name="licence_verification_gate",
                severity="high",
                details=f"Dataset blocked by licence gate (license_status={license_status!r}, approved_for_ingestion={approved_for_ingestion}).",
            )
        )
        return ValidationOutcome(is_valid=False, status="quarantined", quality_score=0.0, issues=issues)
    return ValidationOutcome(is_valid=True, status="validated", quality_score=1.0, issues=[])


def validate_schema_drift(headers: List[str], required_column_groups: List[Set[str]]) -> ValidationOutcome:
    """Checks parsed dataset headers against required column synonyms to detect upstream schema drift."""
    normalized = {h.strip().lower() for h in headers if h}
    issues: List[ValidationIssue] = []
    score = 1.0
    for grp in required_column_groups:
        if not (normalized & {c.lower() for c in grp}):
            issues.append(
                ValidationIssue(
                    check_name="schema_drift_missing_column",
                    severity="high",
                    details=f"Missing required column matching any of {sorted(grp)}.",
                )
            )
            score -= 0.45
    has_high = any(i.severity == "high" for i in issues)
    clamped = max(0.0, round(score, 3))
    is_valid = not has_high and clamped >= 0.6
    return ValidationOutcome(is_valid=is_valid, status="validated" if is_valid else "quarantined", quality_score=clamped, issues=issues)


def validate_cpi_indicator(record: Dict[str, Any]) -> ValidationOutcome:
    """Validates MoSPI CPI Housing economic indicator rows (never mixed with unit property prices)."""
    issues: List[ValidationIssue] = []
    score = 1.0

    for req in ("indicator_code", "geography", "period_date", "value", "unit"):
        if record.get(req) is None or str(record.get(req)).strip() == "":
            issues.append(ValidationIssue("missing_required_indicator_field", "high", f"Missing '{req}'."))
            score -= 0.4

    val = record.get("value")
    if val is not None:
        fval = float(val)
        if fval <= 0 or fval > 2000:
            issues.append(ValidationIssue("cpi_value_out_of_bounds", "high", f"CPI housing value {fval} outside (0, 2000]."))
            score -= 0.5

    has_high = any(i.severity == "high" for i in issues)
    clamped = max(0.0, round(score, 3))
    is_valid = not has_high and clamped >= 0.6
    return ValidationOutcome(is_valid=is_valid, status="validated" if is_valid else "quarantined", quality_score=clamped, issues=issues)


def validate_dataset_licence_gate(license_status: str, approved_for_ingestion: bool) -> ValidationOutcome:
    """Enforces D2 licence verification gating before ingesting non-fixture external datasets."""
    issues: List[ValidationIssue] = []
    if license_status != "verified" or not approved_for_ingestion:
        issues.append(
            ValidationIssue(
                check_name="licence_verification_gate",
                severity="high",
                details=f"Dataset blocked by licence gate (license_status={license_status!r}, approved_for_ingestion={approved_for_ingestion}).",
            )
        )
        return ValidationOutcome(is_valid=False, status="quarantined", quality_score=0.0, issues=issues)
    return ValidationOutcome(is_valid=True, status="validated", quality_score=1.0, issues=[])


def validate_schema_drift(headers: List[str], required_column_groups: List[Set[str]]) -> ValidationOutcome:
    """Checks parsed dataset headers against required column synonyms to detect upstream schema drift."""
    normalized = {h.strip().lower() for h in headers if h}
    issues: List[ValidationIssue] = []
    score = 1.0
    for grp in required_column_groups:
        if not (normalized & {c.lower() for c in grp}):
            issues.append(
                ValidationIssue(
                    check_name="schema_drift_missing_column",
                    severity="high",
                    details=f"Missing required column matching any of {sorted(grp)}.",
                )
            )
            score -= 0.45
    has_high = any(i.severity == "high" for i in issues)
    clamped = max(0.0, round(score, 3))
    is_valid = not has_high and clamped >= 0.6
    return ValidationOutcome(is_valid=is_valid, status="validated" if is_valid else "quarantined", quality_score=clamped, issues=issues)


def validate_rental_observation(
    record: Dict[str, Any],
    known_city_ids: Optional[Set[int]] = None,
    known_locality_ids: Optional[Set[int]] = None,
) -> ValidationOutcome:
    """Validates separate rental asking / registered lease observations cleanly."""
    issues: List[ValidationIssue] = []
    score = 1.0

    for req in ("city_id", "observation_type", "period_date"):
        if record.get(req) is None:
            issues.append(ValidationIssue("missing_required_rental_field", "high", f"Missing '{req}'."))
            score -= 0.4

    if record.get("observation_type") not in {"rental_asking", "rental_registered"}:
        issues.append(ValidationIssue("invalid_rental_type", "high", f"Unsupported rental observation_type={record.get('observation_type')!r}."))
        score -= 0.4

    cid = record.get("city_id")
    if known_city_ids is not None and cid not in known_city_ids:
        issues.append(ValidationIssue("invalid_city_mapping", "high", f"Unmapped city_id={cid} for rental observation."))
        score -= 0.5

    lid = record.get("locality_id")
    if lid is not None and known_locality_ids is not None and lid not in known_locality_ids:
        issues.append(ValidationIssue("invalid_geographic_mapping", "high", f"Unmapped locality_id={lid} for rental observation."))
        score -= 0.5

    monthly = record.get("monthly_rent_inr")
    rent_psf = record.get("rent_per_sqft_inr")
    if monthly is None and rent_psf is None:
        issues.append(ValidationIssue("missing_rent_value", "high", "Either monthly_rent_inr or rent_per_sqft_inr is required."))
        score -= 0.5
    if monthly is not None and (not math.isfinite(float(monthly)) or float(monthly) <= 500 or float(monthly) > 25_000_000):
        issues.append(ValidationIssue("rent_out_of_bounds", "high", f"Monthly rent {monthly} INR outside plausible bounds."))
        score -= 0.5
    if rent_psf is not None and (not math.isfinite(float(rent_psf)) or float(rent_psf) < 5.0 or float(rent_psf) > 2500.0):
        issues.append(ValidationIssue("rent_psf_out_of_bounds", "high", f"Rent/sqft {rent_psf} INR outside [5, 2500]."))
        score -= 0.5

    has_high = any(i.severity == "high" for i in issues)
    clamped = max(0.0, round(score, 3))
    is_valid = not has_high and clamped >= 0.6
    return ValidationOutcome(is_valid=is_valid, status="validated" if is_valid else "quarantined", quality_score=clamped, issues=issues)


def validate_transaction_record(
    record: Dict[str, Any],
    known_locality_ids: Optional[Set[int]] = None,
    stale_days_threshold: int = 365,
) -> ValidationOutcome:
    """Validates unit-level registered property sale deed transactions."""
    issues: List[ValidationIssue] = []
    score = 1.0
    is_stale = False

    for req in ("locality_id", "property_type", "registered_price_inr", "built_up_area_sqft", "registration_date"):
        if record.get(req) is None:
            issues.append(
                ValidationIssue(
                    check_name="missing_required_transaction_field",
                    severity="high",
                    details=f"Missing required field '{req}'.",
                )
            )
            score -= 0.4

    loc_id = record.get("locality_id")
    if known_locality_ids is not None and loc_id not in known_locality_ids:
        issues.append(
            ValidationIssue(
                check_name="invalid_geographic_mapping",
                severity="high",
                details=f"locality_id={loc_id} does not exist in geographical registry.",
            )
        )
        score -= 0.5

    price = float(record.get("registered_price_inr") or 0)
    area = float(record.get("built_up_area_sqft") or 0)
    score = _validate_area_and_price_bounds(
        issues,
        score,
        price=price,
        area=area,
        carpet=record.get("carpet_area_sqft"),
        supplied_ppsf=record.get("price_per_sqft_inr"),
        price_label="registered",
    )

    reg_dt = record.get("registration_date")
    if reg_dt is not None:
        reg_date = reg_dt.date() if isinstance(reg_dt, datetime) else reg_dt
        if (datetime.now(timezone.utc).date() - reg_date).days > stale_days_threshold:
            is_stale = True
            issues.append(
                ValidationIssue(
                    check_name="stale_transaction_data",
                    severity="low",
                    details=f"Registration date {reg_date.isoformat()} is older than {stale_days_threshold} days.",
                )
            )
            score -= 0.1

    has_high = any(i.severity == "high" for i in issues)
    clamped = max(0.0, round(score, 3))
    is_valid = not has_high and clamped >= 0.6
    return ValidationOutcome(
        is_valid=is_valid,
        status="validated" if is_valid else "quarantined",
        quality_score=clamped,
        is_stale=is_stale,
        issues=issues,
    )


def validate_dataset_licence_gate(license_status: str, approved_for_ingestion: bool) -> ValidationOutcome:
    """Enforces D2 licence verification gating before ingesting non-fixture external datasets."""
    issues: List[ValidationIssue] = []
    if license_status != "verified" or not approved_for_ingestion:
        issues.append(
            ValidationIssue(
                check_name="licence_verification_gate",
                severity="high",
                details=f"Dataset blocked by licence gate (license_status={license_status!r}, approved_for_ingestion={approved_for_ingestion}).",
            )
        )
        return ValidationOutcome(is_valid=False, status="quarantined", quality_score=0.0, issues=issues)
    return ValidationOutcome(is_valid=True, status="validated", quality_score=1.0, issues=[])


def validate_schema_drift(headers: List[str], required_column_groups: List[Set[str]]) -> ValidationOutcome:
    """Checks parsed dataset headers against required column synonyms to detect upstream schema drift."""
    normalized = {h.strip().lower() for h in headers if h}
    issues: List[ValidationIssue] = []
    score = 1.0
    for grp in required_column_groups:
        if not (normalized & {c.lower() for c in grp}):
            issues.append(
                ValidationIssue(
                    check_name="schema_drift_missing_column",
                    severity="high",
                    details=f"Missing required column matching any of {sorted(grp)}.",
                )
            )
            score -= 0.45
    has_high = any(i.severity == "high" for i in issues)
    clamped = max(0.0, round(score, 3))
    is_valid = not has_high and clamped >= 0.6
    return ValidationOutcome(is_valid=is_valid, status="validated" if is_valid else "quarantined", quality_score=clamped, issues=issues)
