from typing import Any, Dict, List

from data_engine.geography.national_catalog import INDIA_NATIONAL_CITIES, INDIA_STATES_AND_UTS

DATA_AVAILABILITY_STATUSES = (
    "verified_data_available",
    "partial_data_available",
    "demonstration_data_only",
    "data_collection_pending",
    "forecast_unavailable",
)

# Backwards-compatible canonical aliases pointing to the expanded 36-State/UT national dataset
INDIA_STATES: List[Dict[str, Any]] = INDIA_STATES_AND_UTS

# Full national catalogue of Indian statutory urban centres, State/UT capitals, Million+ UAs & Smart Cities
INDIA_CITIES: List[Dict[str, Any]] = [
    {
        "state_code": c["state_code"],
        "name": c["name"],
        "region": next((s["region"] for s in INDIA_STATES_AND_UTS if s["code"] == c["state_code"]), "India"),
        "district_name": c["district"],
        "metropolitan_region": c["metro"],
        "alternative_names": c["alt"],
        "urban_classification": c["uclass"],
        "census_population": c["pop"],
        "census_population_year": 2011 if c["pop"] is not None else None,
        "nhb_residex_covered": c["nhb"],
        "rbi_hpi_covered": c["rbi"],
        "smart_city": c["smart"],
        "city_group": c["group"],
        "tier": c["tier"],
        "lat": c["lat"],
        "lon": c["lon"],
        "is_pilot": c["pilot"],
        "status": c["status"],
        "forecast_available": c["fc"],
        "coverage": c["cov"],
        "real_coverage": 0.0,
    }
    for c in INDIA_NATIONAL_CITIES
]

# Pilot + select expansion localities with baseline synthetic price levels (INR/sqft) for demo mode.
# Pending cities deliberately retain 0 synthetic locality price records until verified feeds are onboarded.
INDIA_LOCALITIES: List[Dict[str, Any]] = [
    # Delhi
    {"city": "Delhi", "name": "Dwarka", "pin": "110075", "zone": "South West Delhi", "lat": 28.5921, "lon": 77.0460, "base_psf": 13800, "growth_ann": 0.092, "coverage": 0.88, "status": "demonstration_data_only"},
    {"city": "Delhi", "name": "Rohini", "pin": "110085", "zone": "North West Delhi", "lat": 28.7495, "lon": 77.0565, "base_psf": 11600, "growth_ann": 0.075, "coverage": 0.82, "status": "demonstration_data_only"},
    {"city": "Delhi", "name": "Saket", "pin": "110017", "zone": "South Delhi", "lat": 28.5245, "lon": 77.2066, "base_psf": 21500, "growth_ann": 0.084, "coverage": 0.86, "status": "demonstration_data_only"},
    {"city": "Delhi", "name": "Vasant Kunj", "pin": "110070", "zone": "South West Delhi", "lat": 28.5293, "lon": 77.1536, "base_psf": 22400, "growth_ann": 0.081, "coverage": 0.84, "status": "demonstration_data_only"},
    {"city": "Delhi", "name": "Mayur Vihar", "pin": "110091", "zone": "East Delhi", "lat": 28.6091, "lon": 77.2945, "base_psf": 12900, "growth_ann": 0.071, "coverage": 0.79, "status": "demonstration_data_only"},
    # Noida
    {"city": "Noida", "name": "Sector 62", "pin": "201309", "zone": "Central Noida", "lat": 28.6279, "lon": 77.3649, "base_psf": 9600, "growth_ann": 0.105, "coverage": 0.87, "status": "demonstration_data_only"},
    {"city": "Noida", "name": "Sector 150", "pin": "201310", "zone": "Noida Expressway", "lat": 28.4368, "lon": 77.4847, "base_psf": 11400, "growth_ann": 0.132, "coverage": 0.85, "status": "demonstration_data_only"},
    {"city": "Noida", "name": "Sector 75", "pin": "201304", "zone": "Central Noida", "lat": 28.5754, "lon": 77.3819, "base_psf": 9200, "growth_ann": 0.110, "coverage": 0.84, "status": "demonstration_data_only"},
    {"city": "Noida", "name": "Sector 137", "pin": "201305", "zone": "Noida Expressway", "lat": 28.5048, "lon": 77.4126, "base_psf": 8800, "growth_ann": 0.118, "coverage": 0.81, "status": "demonstration_data_only"},
    # Greater Noida
    {"city": "Greater Noida", "name": "Techzone IV (Noida Ext)", "pin": "201306", "zone": "Greater Noida West", "lat": 28.5960, "lon": 77.4414, "base_psf": 6850, "growth_ann": 0.125, "coverage": 0.83, "status": "demonstration_data_only"},
    {"city": "Greater Noida", "name": "Pari Chowk", "pin": "201310", "zone": "Central Greater Noida", "lat": 28.4651, "lon": 77.5105, "base_psf": 7400, "growth_ann": 0.115, "coverage": 0.78, "status": "demonstration_data_only"},
    {"city": "Greater Noida", "name": "Alpha I", "pin": "201308", "zone": "Alpha Sector", "lat": 28.4774, "lon": 77.5142, "base_psf": 7900, "growth_ann": 0.095, "coverage": 0.74, "status": "demonstration_data_only"},
    # Ghaziabad
    {"city": "Ghaziabad", "name": "Indirapuram", "pin": "201014", "zone": "Trans-Hindon", "lat": 28.6415, "lon": 77.3714, "base_psf": 8700, "growth_ann": 0.088, "coverage": 0.82, "status": "demonstration_data_only"},
    {"city": "Ghaziabad", "name": "Vaishali", "pin": "201010", "zone": "Trans-Hindon", "lat": 28.6476, "lon": 77.3396, "base_psf": 9100, "growth_ann": 0.084, "coverage": 0.79, "status": "demonstration_data_only"},
    {"city": "Ghaziabad", "name": "Raj Nagar Extension", "pin": "201017", "zone": "NH-58 Corridor", "lat": 28.7024, "lon": 77.4347, "base_psf": 5950, "growth_ann": 0.104, "coverage": 0.75, "status": "demonstration_data_only"},
    # Gurugram
    {"city": "Gurugram", "name": "Golf Course Road", "pin": "122002", "zone": "DLF Phase V", "lat": 28.4426, "lon": 77.0996, "base_psf": 24800, "growth_ann": 0.138, "coverage": 0.89, "status": "demonstration_data_only"},
    {"city": "Gurugram", "name": "Sohna Road", "pin": "122018", "zone": "South Gurugram", "lat": 28.4089, "lon": 77.0422, "base_psf": 11900, "growth_ann": 0.115, "coverage": 0.85, "status": "demonstration_data_only"},
    {"city": "Gurugram", "name": "DLF Phase IV", "pin": "122009", "zone": "Central Gurugram", "lat": 28.4675, "lon": 77.0827, "base_psf": 19600, "growth_ann": 0.122, "coverage": 0.86, "status": "demonstration_data_only"},
    {"city": "Gurugram", "name": "Sector 82 (New Gurugram)", "pin": "122004", "zone": "NH-48 Corridor", "lat": 28.3936, "lon": 76.9609, "base_psf": 10300, "growth_ann": 0.141, "coverage": 0.83, "status": "demonstration_data_only"},
    # Expansion partial-data placeholders (explicitly sparse / forecast unavailable)
    {"city": "Mumbai", "name": "Bandra West", "pin": "400050", "zone": "Western Suburbs", "lat": 19.0596, "lon": 72.8295, "base_psf": 54000, "growth_ann": 0.068, "coverage": 0.32, "status": "partial_data_available"},
    {"city": "Mumbai", "name": "Thane West", "pin": "400601", "zone": "MMR Thane", "lat": 19.2183, "lon": 72.9781, "base_psf": 18200, "growth_ann": 0.082, "coverage": 0.35, "status": "partial_data_available"},
    {"city": "Pune", "name": "Baner", "pin": "411045", "zone": "West Pune", "lat": 18.5590, "lon": 73.7868, "base_psf": 10400, "growth_ann": 0.095, "coverage": 0.28, "status": "partial_data_available"},
    {"city": "Bengaluru", "name": "Whitefield", "pin": "560066", "zone": "East Bengaluru", "lat": 12.9698, "lon": 77.7500, "base_psf": 11800, "growth_ann": 0.108, "coverage": 0.30, "status": "partial_data_available"},
]
