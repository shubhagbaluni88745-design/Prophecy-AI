from typing import Any, Dict, List

import numpy as np
import pandas as pd

PROPERTY_TYPE_CODES = {
    "apartment": 0,
    "builder_floor": 1,
    "independent_house": 2,
    "villa": 3,
    "plot": 4,
}

CONDITION_CODES = {
    "resale_fair": 0,
    "good": 1,
    "new": 2,
}

VALUATION_FEATURE_COLUMNS: List[str] = [
    "built_up_area_sqft",
    "carpet_to_builtup_ratio",
    "bedrooms",
    "bathrooms",
    "property_age_years",
    "floor_ratio",
    "total_floors",
    "parking_available",
    "condition_code",
    "property_type_code",
    "locality_baseline_psf",
    "metro_proximity_km",
    "has_lift",
]


def build_valuation_dataframe(
    rows: List[Dict[str, Any]],
    locality_baseline_map: Dict[int, float],
    global_median_psf: float = 11000.0,
) -> pd.DataFrame:
    records: List[Dict[str, Any]] = []
    for r in rows:
        built_up = float(r.get("built_up_area_sqft") or 1000.0)
        carpet = r.get("carpet_area_sqft")
        carpet_ratio = float(carpet) / built_up if (carpet and built_up > 0) else 0.74
        total_floors = max(1, int(r.get("total_floors") or 4))
        floor_num = max(0, min(int(r.get("floor_number") or 1), total_floors))
        amenities = r.get("amenities_json") or {}
        loc_id = int(r["locality_id"])
        loc_psf = float(locality_baseline_map.get(loc_id, global_median_psf))

        records.append(
            {
                "built_up_area_sqft": built_up,
                "carpet_to_builtup_ratio": round(min(1.0, max(0.5, carpet_ratio)), 4),
                "bedrooms": int(r.get("bedrooms") or 2),
                "bathrooms": int(r.get("bathrooms") or 2),
                "property_age_years": float(r.get("property_age_years") or 0.0),
                "floor_ratio": round(floor_num / total_floors, 4),
                "total_floors": total_floors,
                "parking_available": 1 if r.get("parking_available", True) else 0,
                "condition_code": CONDITION_CODES.get(str(r.get("condition", "good")).lower(), 1),
                "property_type_code": PROPERTY_TYPE_CODES.get(str(r.get("property_type", "apartment")).lower(), 0),
                "locality_baseline_psf": loc_psf,
                "metro_proximity_km": float(amenities.get("metro_proximity_km", 2.5)),
                "has_lift": 1 if amenities.get("lift", total_floors > 4) else 0,
            }
        )
    df = pd.DataFrame(records, columns=VALUATION_FEATURE_COLUMNS)
    return df.astype(np.float64)
