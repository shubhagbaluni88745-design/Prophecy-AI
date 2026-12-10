from typing import Any, Dict, List

INDIA_STATES: List[Dict[str, str]] = [
    {"name": "Delhi (NCT)", "code": "DL", "region": "North"},
    {"name": "Uttar Pradesh", "code": "UP", "region": "North"},
    {"name": "Haryana", "code": "HR", "region": "North"},
    {"name": "Maharashtra", "code": "MH", "region": "West"},
    {"name": "Karnataka", "code": "KA", "region": "South"},
    {"name": "Telangana", "code": "TS", "region": "South"},
    {"name": "Tamil Nadu", "code": "TN", "region": "South"},
    {"name": "Rajasthan", "code": "RJ", "region": "North"},
]

# Coordinates are approximate real-world centroids for Indian cities and localities.
INDIA_CITIES: List[Dict[str, Any]] = [
    # Pilot: Delhi NCR
    {"state_code": "DL", "name": "Delhi", "tier": "Tier-1", "lat": 28.6139, "lon": 77.2090, "is_pilot": True, "status": "pilot_synthetic", "coverage": 0.85},
    {"state_code": "UP", "name": "Noida", "tier": "Tier-1", "lat": 28.5355, "lon": 77.3910, "is_pilot": True, "status": "pilot_synthetic", "coverage": 0.84},
    {"state_code": "UP", "name": "Greater Noida", "tier": "Tier-2", "lat": 28.4744, "lon": 77.5040, "is_pilot": True, "status": "pilot_synthetic", "coverage": 0.78},
    {"state_code": "UP", "name": "Ghaziabad", "tier": "Tier-2", "lat": 28.6692, "lon": 77.4538, "is_pilot": True, "status": "pilot_synthetic", "coverage": 0.76},
    {"state_code": "HR", "name": "Gurugram", "tier": "Tier-1", "lat": 28.4595, "lon": 77.0266, "is_pilot": True, "status": "pilot_synthetic", "coverage": 0.86},
    # Expansion Markets (Architecture Ready — Limited/Pending Data)
    {"state_code": "MH", "name": "Mumbai", "tier": "Tier-1", "lat": 19.0760, "lon": 72.8777, "is_pilot": False, "status": "expansion_limited", "coverage": 0.30},
    {"state_code": "MH", "name": "Pune", "tier": "Tier-1", "lat": 18.5204, "lon": 73.8567, "is_pilot": False, "status": "expansion_limited", "coverage": 0.25},
    {"state_code": "KA", "name": "Bengaluru", "tier": "Tier-1", "lat": 12.9716, "lon": 77.5946, "is_pilot": False, "status": "expansion_limited", "coverage": 0.25},
    {"state_code": "TS", "name": "Hyderabad", "tier": "Tier-1", "lat": 17.3850, "lon": 78.4867, "is_pilot": False, "status": "pending_connector", "coverage": 0.10},
    {"state_code": "TN", "name": "Chennai", "tier": "Tier-1", "lat": 13.0827, "lon": 80.2707, "is_pilot": False, "status": "pending_connector", "coverage": 0.10},
    {"state_code": "RJ", "name": "Jaipur", "tier": "Tier-2", "lat": 26.9124, "lon": 75.7873, "is_pilot": False, "status": "pending_connector", "coverage": 0.08},
    {"state_code": "UP", "name": "Lucknow", "tier": "Tier-2", "lat": 26.8467, "lon": 80.9462, "is_pilot": False, "status": "pending_connector", "coverage": 0.08},
]

# Pilot + select expansion localities with baseline synthetic price levels (INR/sqft) for demo mode
INDIA_LOCALITIES: List[Dict[str, Any]] = [
    # Delhi
    {"city": "Delhi", "name": "Dwarka", "pin": "110075", "zone": "South West Delhi", "lat": 28.5921, "lon": 77.0460, "base_psf": 13800, "growth_ann": 0.092, "coverage": 0.88, "status": "synthetic_demo"},
    {"city": "Delhi", "name": "Rohini", "pin": "110085", "zone": "North West Delhi", "lat": 28.7495, "lon": 77.0565, "base_psf": 11600, "growth_ann": 0.075, "coverage": 0.82, "status": "synthetic_demo"},
    {"city": "Delhi", "name": "Saket", "pin": "110017", "zone": "South Delhi", "lat": 28.5245, "lon": 77.2066, "base_psf": 21500, "growth_ann": 0.084, "coverage": 0.86, "status": "synthetic_demo"},
    {"city": "Delhi", "name": "Vasant Kunj", "pin": "110070", "zone": "South West Delhi", "lat": 28.5293, "lon": 77.1536, "base_psf": 22400, "growth_ann": 0.081, "coverage": 0.84, "status": "synthetic_demo"},
    {"city": "Delhi", "name": "Mayur Vihar", "pin": "110091", "zone": "East Delhi", "lat": 28.6091, "lon": 77.2945, "base_psf": 12900, "growth_ann": 0.071, "coverage": 0.79, "status": "synthetic_demo"},
    # Noida
    {"city": "Noida", "name": "Sector 62", "pin": "201309", "zone": "Central Noida", "lat": 28.6279, "lon": 77.3649, "base_psf": 9600, "growth_ann": 0.105, "coverage": 0.87, "status": "synthetic_demo"},
    {"city": "Noida", "name": "Sector 150", "pin": "201310", "zone": "Noida Expressway", "lat": 28.4368, "lon": 77.4847, "base_psf": 11400, "growth_ann": 0.132, "coverage": 0.85, "status": "synthetic_demo"},
    {"city": "Noida", "name": "Sector 75", "pin": "201304", "zone": "Central Noida", "lat": 28.5754, "lon": 77.3819, "base_psf": 9200, "growth_ann": 0.110, "coverage": 0.84, "status": "synthetic_demo"},
    {"city": "Noida", "name": "Sector 137", "pin": "201305", "zone": "Noida Expressway", "lat": 28.5048, "lon": 77.4126, "base_psf": 8800, "growth_ann": 0.118, "coverage": 0.81, "status": "synthetic_demo"},
    # Greater Noida
    {"city": "Greater Noida", "name": "Techzone IV (Noida Ext)", "pin": "201306", "zone": "Greater Noida West", "lat": 28.5960, "lon": 77.4414, "base_psf": 6850, "growth_ann": 0.125, "coverage": 0.83, "status": "synthetic_demo"},
    {"city": "Greater Noida", "name": "Pari Chowk", "pin": "201310", "zone": "Central Greater Noida", "lat": 28.4651, "lon": 77.5105, "base_psf": 7400, "growth_ann": 0.115, "coverage": 0.78, "status": "synthetic_demo"},
    {"city": "Greater Noida", "name": "Alpha I", "pin": "201308", "zone": "Alpha Sector", "lat": 28.4774, "lon": 77.5142, "base_psf": 7900, "growth_ann": 0.095, "coverage": 0.74, "status": "synthetic_demo"},
    # Ghaziabad
    {"city": "Ghaziabad", "name": "Indirapuram", "pin": "201014", "zone": "Trans-Hindon", "lat": 28.6415, "lon": 77.3714, "base_psf": 8700, "growth_ann": 0.088, "coverage": 0.82, "status": "synthetic_demo"},
    {"city": "Ghaziabad", "name": "Vaishali", "pin": "201010", "zone": "Trans-Hindon", "lat": 28.6476, "lon": 77.3396, "base_psf": 9100, "growth_ann": 0.084, "coverage": 0.79, "status": "synthetic_demo"},
    {"city": "Ghaziabad", "name": "Raj Nagar Extension", "pin": "201017", "zone": "NH-58 Corridor", "lat": 28.7024, "lon": 77.4347, "base_psf": 5950, "growth_ann": 0.104, "coverage": 0.75, "status": "synthetic_demo"},
    # Gurugram
    {"city": "Gurugram", "name": "Golf Course Road", "pin": "122002", "zone": "DLF Phase V", "lat": 28.4426, "lon": 77.0996, "base_psf": 24800, "growth_ann": 0.138, "coverage": 0.89, "status": "synthetic_demo"},
    {"city": "Gurugram", "name": "Sohna Road", "pin": "122018", "zone": "South Gurugram", "lat": 28.4089, "lon": 77.0422, "base_psf": 11900, "growth_ann": 0.115, "coverage": 0.85, "status": "synthetic_demo"},
    {"city": "Gurugram", "name": "DLF Phase IV", "pin": "122009", "zone": "Central Gurugram", "lat": 28.4675, "lon": 77.0827, "base_psf": 19600, "growth_ann": 0.122, "coverage": 0.86, "status": "synthetic_demo"},
    {"city": "Gurugram", "name": "Sector 82 (New Gurugram)", "pin": "122004", "zone": "NH-48 Corridor", "lat": 28.3936, "lon": 76.9609, "base_psf": 10300, "growth_ann": 0.141, "coverage": 0.83, "status": "synthetic_demo"},
    # Expansion placeholder localities (explicitly sparse/insufficient for 36m forecast)
    {"city": "Mumbai", "name": "Bandra West", "pin": "400050", "zone": "Western Suburbs", "lat": 19.0596, "lon": 72.8295, "base_psf": 54000, "growth_ann": 0.068, "coverage": 0.32, "status": "insufficient_data"},
    {"city": "Mumbai", "name": "Thane West", "pin": "400601", "zone": "MMR Thane", "lat": 19.2183, "lon": 72.9781, "base_psf": 18200, "growth_ann": 0.082, "coverage": 0.35, "status": "insufficient_data"},
    {"city": "Pune", "name": "Baner", "pin": "411045", "zone": "West Pune", "lat": 18.5590, "lon": 73.7868, "base_psf": 10400, "growth_ann": 0.095, "coverage": 0.28, "status": "insufficient_data"},
    {"city": "Bengaluru", "name": "Whitefield", "pin": "560066", "zone": "East Bengaluru", "lat": 12.9698, "lon": 77.7500, "base_psf": 11800, "growth_ann": 0.108, "coverage": 0.30, "status": "insufficient_data"},
]
