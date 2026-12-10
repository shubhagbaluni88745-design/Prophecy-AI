import hashlib
import json
from typing import Any, Dict, Optional

SQM_TO_SQFT = 10.7639
SQYD_TO_SQFT = 9.0

PROPERTY_TYPE_MAP = {
    "apt": "apartment",
    "flat": "apartment",
    "apartment": "apartment",
    "multistorey apartment": "apartment",
    "builder floor": "builder_floor",
    "builder_floor": "builder_floor",
    "independent floor": "builder_floor",
    "independent house": "independent_house",
    "independent_house": "independent_house",
    "house": "independent_house",
    "villa": "villa",
    "plot": "plot",
    "residential plot": "plot",
}


def convert_area_to_sqft(area: Optional[float], unit: str = "sqft") -> Optional[float]:
    if area is None:
        return None
    u = (unit or "sqft").strip().lower()
    if u in {"sqft", "sq.ft", "sq_ft", "ft2"}:
        return round(float(area), 2)
    if u in {"sqm", "sq.m", "sq_m", "m2"}:
        return round(float(area) * SQM_TO_SQFT, 2)
    if u in {"sqyd", "sq.yd", "sq_yd", "gaj"}:
        return round(float(area) * SQYD_TO_SQFT, 2)
    return round(float(area), 2)


def normalize_property_type(raw_type: str) -> str:
    cleaned = (raw_type or "apartment").strip().lower()
    return PROPERTY_TYPE_MAP.get(cleaned, "apartment")


def normalize_listing_record(raw: Dict[str, Any]) -> Dict[str, Any]:
    area_unit = str(raw.get("area_unit", "sqft"))
    built_up = convert_area_to_sqft(raw.get("built_up_area"), area_unit)
    if built_up is None and raw.get("built_up_area_sqft") is not None:
        built_up = round(float(raw["built_up_area_sqft"]), 2)

    carpet = convert_area_to_sqft(raw.get("carpet_area"), area_unit)
    if carpet is None and raw.get("carpet_area_sqft") is not None:
        carpet = round(float(raw["carpet_area_sqft"]), 2)

    asking_price = float(raw.get("asking_price_inr", 0.0) or 0.0)
    ppsf = round(asking_price / built_up, 2) if (built_up and built_up > 0) else 0.0

    prop_type = normalize_property_type(str(raw.get("property_type", "apartment")))
    normalized = {
        **raw,
        "property_type": prop_type,
        "built_up_area_sqft": built_up,
        "carpet_area_sqft": carpet,
        "asking_price_inr": round(asking_price, 2),
        "price_per_sqft_inr": ppsf,
    }
    hash_basis = json.dumps(
        {
            "locality_id": normalized.get("locality_id"),
            "property_type": prop_type,
            "asking_price_inr": normalized["asking_price_inr"],
            "built_up_area_sqft": built_up,
            "bedrooms": normalized.get("bedrooms"),
            "floor_number": normalized.get("floor_number"),
            "source_record_id": normalized.get("source_record_id"),
        },
        sort_keys=True,
    )
    normalized["record_hash"] = hashlib.sha256(hash_basis.encode("utf-8")).hexdigest()
    return normalized
