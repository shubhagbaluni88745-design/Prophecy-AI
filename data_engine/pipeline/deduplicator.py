from datetime import datetime, timedelta
from typing import Any, Dict, List, Tuple


def detect_duplicate_listings(records: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Identifies exact-hash and near-duplicate listings (same locality, bedrooms,
    built-up area within 3%, asking price within 2%, within 7 days).
    Returns (unique_records, duplicate_records).
    """
    seen_hashes = set()
    accepted: List[Dict[str, Any]] = []
    duplicates: List[Dict[str, Any]] = []

    for rec in records:
        r_hash = rec.get("record_hash")
        if r_hash and r_hash in seen_hashes:
            rec["is_duplicate"] = True
            duplicates.append(rec)
            continue

        is_near_dup = False
        for existing in accepted:
            if existing.get("locality_id") != rec.get("locality_id"):
                continue
            if existing.get("bedrooms") != rec.get("bedrooms"):
                continue
            e_area = float(existing.get("built_up_area_sqft") or 0)
            r_area = float(rec.get("built_up_area_sqft") or 0)
            e_price = float(existing.get("asking_price_inr") or 0)
            r_price = float(rec.get("asking_price_inr") or 0)
            if e_area <= 0 or e_price <= 0:
                continue
            area_diff = abs(e_area - r_area) / e_area
            price_diff = abs(e_price - r_price) / e_price
            if area_diff <= 0.03 and price_diff <= 0.02:
                e_ts = existing.get("event_timestamp")
                r_ts = rec.get("event_timestamp")
                if isinstance(e_ts, datetime) and isinstance(r_ts, datetime):
                    if abs((e_ts.date() - r_ts.date()).days) <= 7:
                        is_near_dup = True
                        break
                else:
                    is_near_dup = True
                    break

        if is_near_dup:
            rec["is_duplicate"] = True
            duplicates.append(rec)
        else:
            if r_hash:
                seen_hashes.add(r_hash)
            rec["is_duplicate"] = False
            accepted.append(rec)

    return accepted, duplicates
