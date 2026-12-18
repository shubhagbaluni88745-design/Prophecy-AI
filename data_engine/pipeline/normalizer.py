import hashlib
import json
import re
from datetime import date, datetime
from typing import Any, Dict, Optional

SQM_TO_SQFT = 10.7639
SQYD_TO_SQFT = 9.0
ACRE_TO_SQFT = 43560.0

CITY_SYNONYM_MAP = {
    "all-india": None,
    "all india": None,
    "india": None,
    "gurgaon": "Gurugram",
    "bangalore": "Bengaluru",
    "bombay": "Mumbai",
    "greater mumbai": "Mumbai",
    "calcutta": "Kolkata",
    "madras": "Chennai",
    "vizag": "Visakhapatnam",
    "visakhapatnam (vizag)": "Visakhapatnam",
    "trivandrum": "Thiruvananthapuram",
    "cochin": "Kochi",
    "aurangabad": "Chhatrapati Sambhajinagar",
    "allahabad": "Prayagraj",
    "port blair": "Sri Vijaya Puram",
    "kalyan-dombivali": "Kalyan-Dombivli",
    "poona": "Pune",
    "baroda": "Vadodara",
    "new delhi": "Delhi",
    "delhi nct": "Delhi",
    "chandigarh (tricity)": "Chandigarh",
    "hyderabad (incl. rangareddy)": "Hyderabad",
}

STATE_SYNONYM_MAP = {
    "delhi nct": "Delhi",
    "delhi (nct)": "Delhi",
    "nct of delhi": "Delhi",
    "jammu & kashmir": "Jammu and Kashmir",
    "j&k": "Jammu and Kashmir",
    "andaman & nicobar islands": "Andaman and Nicobar Islands",
    "dadra & nagar haveli and daman & diu": "Dadra and Nagar Haveli and Daman and Diu",
    "orissa": "Odisha",
    "uttaranchal": "Uttarakhand",
    "pondicherry": "Puducherry",
}

FY_QUARTER_MONTH = {"1": (0, 6), "2": (0, 9), "3": (0, 12), "4": (1, 3)}
CAL_QUARTER_MONTH = {"1": 3, "2": 6, "3": 9, "4": 12}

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
    if u in {"acre", "acres"}:
        return round(float(area) * ACRE_TO_SQFT, 2)
    return round(float(area), 2)


def normalize_indian_currency_to_inr(value: Any, unit: str = "INR") -> Optional[float]:
    if value is None or str(value).strip() == "":
        return None
    raw = str(value).strip().lower()
    raw = raw.replace("₹", "").replace("rs.", "").replace("rs", "").replace(",", "").strip()
    multiplier = 1.0
    m = re.match(r"^(-?\d+(?:\.\d+)?)\s*([a-z]+)?$", raw)
    if not m:
        return None
    num = float(m.group(1))
    suffix = (m.group(2) or unit or "INR").strip().lower()
    if suffix in {"cr", "crore", "crores"}:
        multiplier = 10_000_000.0
    elif suffix in {"lac", "lacs", "lakh", "lakhs", "l"}:
        multiplier = 100_000.0
    elif suffix in {"k", "thousand", "thousands"}:
        multiplier = 1_000.0
    inr = num * multiplier
    if inr <= 0:
        return None
    return round(inr, 2)


def normalize_period_date(raw_value: Any) -> Optional[date]:
    if raw_value is None:
        return None
    if isinstance(raw_value, datetime):
        return raw_value.date()
    if isinstance(raw_value, date):
        return raw_value
    s = str(raw_value).strip()
    if not s:
        return None
    # Strip trailing provisional / footnote markers like Q2.2026-27(P)**
    s = re.sub(r"\s*(?:\([PpRr]\))?\s*\*+$", "", s).strip()
    s = re.sub(r"\s*\([PpRr]\)$", "", s).strip()
    if not s:
        return None

    # Fiscal quarter patterns: Q2:2025-26, Q4 2025-26, Q1.2022-23, Q1:FY26, Q2 FY2026-27
    m_fy = re.match(r"^Q([1-4])\s*[:.\- ]?\s*(?:FY\s*)?(\d{4})\s*-\s*\d{2,4}$", s, re.IGNORECASE)
    if m_fy:
        q, start_yr = m_fy.group(1), int(m_fy.group(2))
        yr_offset, mo = FY_QUARTER_MONTH[q]
        return date(start_yr + yr_offset, mo, 1)

    m_fy_short = re.match(r"^Q([1-4])\s*[:.\- ]?\s*FY\s*(\d{2,4})$", s, re.IGNORECASE)
    if m_fy_short:
        q = m_fy_short.group(1)
        fy_end = int(m_fy_short.group(2))
        if fy_end < 100:
            fy_end += 2000
        start_yr = fy_end - 1
        yr_offset, mo = FY_QUARTER_MONTH[q]
        return date(start_yr + yr_offset, mo, 1)

    m_cal = re.match(r"^(\d{4})\s*[-\s]?Q([1-4])$", s, re.IGNORECASE)
    if m_cal:
        return date(int(m_cal.group(1)), CAL_QUARTER_MONTH[m_cal.group(2)], 1)

    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d", "%Y-%m", "%b-%Y", "%B-%Y"):
        try:
            dt = datetime.strptime(s, fmt)
            return date(dt.year, dt.month, dt.day if "%d" in fmt else 1)
        except ValueError:
            continue
    return None


def resolve_city_mapping(raw_city: Optional[str], city_name_to_id: Dict[str, int]) -> Dict[str, Any]:
    """
    Maps raw source city strings against stable database city IDs cleanly.
    Returns {is_national: bool, city_id: Optional[int], canonical_name: Optional[str], matched: bool}.
    """
    cleaned = (raw_city or "").strip()
    if not cleaned:
        return {"is_national": False, "city_id": None, "canonical_name": None, "matched": False}
    lower = re.sub(r"\s+", " ", cleaned.lower())
    if lower in CITY_SYNONYM_MAP:
        mapped = CITY_SYNONYM_MAP[lower]
        if mapped is None:
            return {"is_national": True, "city_id": None, "canonical_name": "All-India", "matched": True}
        cid = city_name_to_id.get(mapped)
        return {"is_national": False, "city_id": cid, "canonical_name": mapped, "matched": cid is not None}
    for cname, cid in city_name_to_id.items():
        if cname.lower() == lower:
            return {"is_national": False, "city_id": cid, "canonical_name": cname, "matched": True}
    return {"is_national": False, "city_id": None, "canonical_name": None, "matched": False}


def resolve_state_mapping(raw_state: Optional[str], state_name_to_id: Dict[str, int]) -> Dict[str, Any]:
    """Maps raw official State/UT strings against stable State IDs without guessing or disaggregating."""
    cleaned = (raw_state or "").strip()
    if not cleaned:
        return {"state_id": None, "canonical_name": None, "matched": False}
    lower = re.sub(r"\s+", " ", cleaned.lower())
    for sname, sid in state_name_to_id.items():
        if sname.lower() == lower:
            return {"state_id": sid, "canonical_name": sname, "matched": True}
    canonical = STATE_SYNONYM_MAP.get(lower)
    if canonical:
        sid = state_name_to_id.get(canonical)
        if sid is not None:
            return {"state_id": sid, "canonical_name": canonical, "matched": True}
    if lower in {"delhi", "delhi nct", "delhi (nct)", "nct of delhi"}:
        for alt in ("Delhi (NCT)", "Delhi"):
            if alt in state_name_to_id:
                return {"state_id": state_name_to_id[alt], "canonical_name": alt, "matched": True}
    return {"state_id": None, "canonical_name": None, "matched": False}


def resolve_district_mapping(raw_district: Optional[str], district_name_to_id: Dict[str, int]) -> Dict[str, Any]:
    """Maps official district strings strictly to District IDs without splitting across cities."""
    cleaned = (raw_district or "").strip()
    if not cleaned:
        return {"district_id": None, "canonical_name": None, "matched": False}
    lower = re.sub(r"\s+", " ", cleaned.lower())
    for dname, did in district_name_to_id.items():
        if dname.lower() == lower:
            return {"district_id": did, "canonical_name": dname, "matched": True}
    return {"district_id": None, "canonical_name": None, "matched": False}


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
