from typing import Any, Dict, List

DATA_AVAILABILITY_STATUSES = (
    "verified_data_available",
    "partial_data_available",
    "demonstration_data_only",
    "data_collection_pending",
    "forecast_unavailable",
)

INDIA_STATES: List[Dict[str, str]] = [
    {"name": "Delhi (NCT)", "code": "DL", "region": "North"},
    {"name": "Uttar Pradesh", "code": "UP", "region": "North"},
    {"name": "Haryana", "code": "HR", "region": "North"},
    {"name": "Maharashtra", "code": "MH", "region": "West"},
    {"name": "Karnataka", "code": "KA", "region": "South"},
    {"name": "Telangana", "code": "TS", "region": "South"},
    {"name": "Tamil Nadu", "code": "TN", "region": "South"},
    {"name": "Rajasthan", "code": "RJ", "region": "North"},
    {"name": "West Bengal", "code": "WB", "region": "East"},
    {"name": "Gujarat", "code": "GJ", "region": "West"},
    {"name": "Chandigarh", "code": "CH", "region": "North"},
    {"name": "Madhya Pradesh", "code": "MP", "region": "Central"},
    {"name": "Kerala", "code": "KL", "region": "South"},
    {"name": "Odisha", "code": "OR", "region": "East"},
    {"name": "Andhra Pradesh", "code": "AP", "region": "South"},
    {"name": "Uttarakhand", "code": "UK", "region": "North"},
]

# Real-world city centroid coordinates across India (27 cities across Groups A, B, C).
# Statuses honestly distinguish demonstration/partial coverage from pending data collection.
INDIA_CITIES: List[Dict[str, Any]] = [
    # Group A — Delhi NCR (7 cities)
    {"state_code": "DL", "name": "Delhi", "region": "North", "city_group": "group_a_ncr", "tier": "Tier-1", "lat": 28.6139, "lon": 77.2090, "is_pilot": True, "status": "demonstration_data_only", "forecast_available": True, "coverage": 0.85},
    {"state_code": "UP", "name": "Noida", "region": "North", "city_group": "group_a_ncr", "tier": "Tier-1", "lat": 28.5355, "lon": 77.3910, "is_pilot": True, "status": "demonstration_data_only", "forecast_available": True, "coverage": 0.84},
    {"state_code": "UP", "name": "Greater Noida", "region": "North", "city_group": "group_a_ncr", "tier": "Tier-2", "lat": 28.4744, "lon": 77.5040, "is_pilot": True, "status": "demonstration_data_only", "forecast_available": True, "coverage": 0.78},
    {"state_code": "UP", "name": "Ghaziabad", "region": "North", "city_group": "group_a_ncr", "tier": "Tier-2", "lat": 28.6692, "lon": 77.4538, "is_pilot": True, "status": "demonstration_data_only", "forecast_available": True, "coverage": 0.76},
    {"state_code": "HR", "name": "Gurugram", "region": "North", "city_group": "group_a_ncr", "tier": "Tier-1", "lat": 28.4595, "lon": 77.0266, "is_pilot": True, "status": "demonstration_data_only", "forecast_available": True, "coverage": 0.86},
    {"state_code": "HR", "name": "Faridabad", "region": "North", "city_group": "group_a_ncr", "tier": "Tier-2", "lat": 28.4089, "lon": 77.3178, "is_pilot": False, "status": "data_collection_pending", "forecast_available": False, "coverage": 0.0},
    {"state_code": "UP", "name": "Meerut", "region": "North", "city_group": "group_a_ncr", "tier": "Tier-2", "lat": 28.9845, "lon": 77.7064, "is_pilot": False, "status": "data_collection_pending", "forecast_available": False, "coverage": 0.0},

    # Group B — Major Metropolitan Cities (8 cities)
    {"state_code": "MH", "name": "Mumbai", "region": "West", "city_group": "group_b_metro", "tier": "Tier-1", "lat": 19.0760, "lon": 72.8777, "is_pilot": False, "status": "partial_data_available", "forecast_available": False, "coverage": 0.30},
    {"state_code": "MH", "name": "Pune", "region": "West", "city_group": "group_b_metro", "tier": "Tier-1", "lat": 18.5204, "lon": 73.8567, "is_pilot": False, "status": "partial_data_available", "forecast_available": False, "coverage": 0.25},
    {"state_code": "KA", "name": "Bengaluru", "region": "South", "city_group": "group_b_metro", "tier": "Tier-1", "lat": 12.9716, "lon": 77.5946, "is_pilot": False, "status": "partial_data_available", "forecast_available": False, "coverage": 0.25},
    {"state_code": "TS", "name": "Hyderabad", "region": "South", "city_group": "group_b_metro", "tier": "Tier-1", "lat": 17.3850, "lon": 78.4867, "is_pilot": False, "status": "data_collection_pending", "forecast_available": False, "coverage": 0.0},
    {"state_code": "TN", "name": "Chennai", "region": "South", "city_group": "group_b_metro", "tier": "Tier-1", "lat": 13.0827, "lon": 80.2707, "is_pilot": False, "status": "data_collection_pending", "forecast_available": False, "coverage": 0.0},
    {"state_code": "WB", "name": "Kolkata", "region": "East", "city_group": "group_b_metro", "tier": "Tier-1", "lat": 22.5726, "lon": 88.3639, "is_pilot": False, "status": "data_collection_pending", "forecast_available": False, "coverage": 0.0},
    {"state_code": "GJ", "name": "Ahmedabad", "region": "West", "city_group": "group_b_metro", "tier": "Tier-1", "lat": 23.0225, "lon": 72.5714, "is_pilot": False, "status": "data_collection_pending", "forecast_available": False, "coverage": 0.0},
    {"state_code": "GJ", "name": "Surat", "region": "West", "city_group": "group_b_metro", "tier": "Tier-2", "lat": 21.1702, "lon": 72.8311, "is_pilot": False, "status": "data_collection_pending", "forecast_available": False, "coverage": 0.0},

    # Group C — Emerging Tier-2 Markets (12 cities)
    {"state_code": "RJ", "name": "Jaipur", "region": "North", "city_group": "group_c_tier2", "tier": "Tier-2", "lat": 26.9124, "lon": 75.7873, "is_pilot": False, "status": "data_collection_pending", "forecast_available": False, "coverage": 0.0},
    {"state_code": "UP", "name": "Lucknow", "region": "North", "city_group": "group_c_tier2", "tier": "Tier-2", "lat": 26.8467, "lon": 80.9462, "is_pilot": False, "status": "data_collection_pending", "forecast_available": False, "coverage": 0.0},
    {"state_code": "CH", "name": "Chandigarh", "region": "North", "city_group": "group_c_tier2", "tier": "Tier-2", "lat": 30.7333, "lon": 76.7794, "is_pilot": False, "status": "data_collection_pending", "forecast_available": False, "coverage": 0.0},
    {"state_code": "MP", "name": "Indore", "region": "Central", "city_group": "group_c_tier2", "tier": "Tier-2", "lat": 22.7196, "lon": 75.8577, "is_pilot": False, "status": "data_collection_pending", "forecast_available": False, "coverage": 0.0},
    {"state_code": "MP", "name": "Bhopal", "region": "Central", "city_group": "group_c_tier2", "tier": "Tier-2", "lat": 23.2599, "lon": 77.4126, "is_pilot": False, "status": "data_collection_pending", "forecast_available": False, "coverage": 0.0},
    {"state_code": "MH", "name": "Nagpur", "region": "West", "city_group": "group_c_tier2", "tier": "Tier-2", "lat": 21.1458, "lon": 79.0882, "is_pilot": False, "status": "data_collection_pending", "forecast_available": False, "coverage": 0.0},
    {"state_code": "TN", "name": "Coimbatore", "region": "South", "city_group": "group_c_tier2", "tier": "Tier-2", "lat": 11.0168, "lon": 76.9558, "is_pilot": False, "status": "data_collection_pending", "forecast_available": False, "coverage": 0.0},
    {"state_code": "KL", "name": "Kochi", "region": "South", "city_group": "group_c_tier2", "tier": "Tier-2", "lat": 9.9312, "lon": 76.2673, "is_pilot": False, "status": "data_collection_pending", "forecast_available": False, "coverage": 0.0},
    {"state_code": "OR", "name": "Bhubaneswar", "region": "East", "city_group": "group_c_tier2", "tier": "Tier-2", "lat": 20.2961, "lon": 85.8245, "is_pilot": False, "status": "data_collection_pending", "forecast_available": False, "coverage": 0.0},
    {"state_code": "AP", "name": "Visakhapatnam", "region": "South", "city_group": "group_c_tier2", "tier": "Tier-2", "lat": 17.6868, "lon": 83.2185, "is_pilot": False, "status": "data_collection_pending", "forecast_available": False, "coverage": 0.0},
    {"state_code": "UK", "name": "Dehradun", "region": "North", "city_group": "group_c_tier2", "tier": "Tier-2", "lat": 30.3165, "lon": 78.0322, "is_pilot": False, "status": "data_collection_pending", "forecast_available": False, "coverage": 0.0},
    {"state_code": "MH", "name": "Nashik", "region": "West", "city_group": "group_c_tier2", "tier": "Tier-2", "lat": 19.9975, "lon": 73.7898, "is_pilot": False, "status": "data_collection_pending", "forecast_available": False, "coverage": 0.0},
]

# Pilot + select expansion localities with baseline synthetic price levels (INR/sqft) for demo mode.
# Pending cities deliberately have 0 localities until verified data or curated coordinates are onboarded.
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
