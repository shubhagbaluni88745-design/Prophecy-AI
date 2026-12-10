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
    carpet = record.get("carpet_area_sqft")

    if price <= 0:
        issues.append(
            ValidationIssue(
                check_name="invalid_price",
                severity="high",
                details=f"Non-positive asking price: {price}.",
            )
        )
        score -= 0.5

    if area < 150 or area > 50000:
        issues.append(
            ValidationIssue(
                check_name="invalid_area",
                severity="high",
                details=f"Built-up area out of plausible residential bounds: {area} sqft.",
            )
        )
        score -= 0.5

    if carpet is not None and area > 0 and float(carpet) > area * 1.02:
        issues.append(
            ValidationIssue(
                check_name="inconsistent_area_ratio",
                severity="high",
                details=f"Carpet area ({carpet}) exceeds built-up area ({area}).",
            )
        )
        score -= 0.35

    if area > 0 and price > 0:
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
