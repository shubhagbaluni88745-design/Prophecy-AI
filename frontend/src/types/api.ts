export type NavModule =
  | "overview"
  | "market"
  | "forecasting"
  | "valuation"
  | "investment"
  | "simulation"
  | "explorer"
  | "compare"
  | "surveillance"
  | "news"
  | "assistant"
  | "alerts"
  | "data_reliability"
  | "model_performance"
  | "settings";

export interface AuthUser {
  id: number;
  email: string;
  full_name: string;
  role: "viewer" | "analyst" | "admin";
}

export interface StateItem {
  id: number;
  name: string;
  code: string;
  region: string;
}

export interface CityItem {
  id: number;
  state_id: number;
  state_name?: string | null;
  state_code?: string | null;
  name: string;
  region?: string;
  city_group?: string;
  tier: string;
  latitude: number;
  longitude: number;
  is_pilot: boolean;
  data_availability_status: string;
  data_coverage_score: number;
  forecast_available?: boolean;
  last_data_update_at?: string | null;
  boundary_geojson?: GeoJSON.GeoJsonObject | null;
  locality_count?: number;
}

export interface LocalityItem {
  id: number;
  city_id: number;
  city_name?: string;
  state_name?: string;
  region?: string;
  name: string;
  zone: string | null;
  pin_code: string | null;
  latitude: number;
  longitude: number;
  is_pilot?: boolean;
  data_availability_status: string;
  data_coverage_score: number;
  median_price_sqft_inr: number | null;
  last_data_update_at?: string | null;
  boundary_geojson?: GeoJSON.GeoJsonObject | null;
  available_property_count?: number;
  registered_txn_count?: number;
  latest_asking_yoy_pct?: number | null;
  growth_category?: string | null;
  nearest_infra_km?: number | null;
  nearest_infra_name?: string | null;
}

export interface GeoHierarchy {
  states: StateItem[];
  cities: CityItem[];
  localities: LocalityItem[];
}
