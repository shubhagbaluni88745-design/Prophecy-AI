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

export interface UserPreferences {
  default_city_id: number | null;
  default_locality_id: number | null;
  preferred_property_category: "apartment" | "builder_floor" | "independent_house" | "villa" | "plot";
  preferred_property_segment: "residential" | "commercial";
  preferred_theme: "navy" | "slate";
  compact_density: boolean;
  notify_price_alerts: boolean;
  notify_drift_alerts: boolean;
  dashboard_widgets: Record<string, boolean>;
  updated_at?: string | null;
}

export interface WatchlistItem {
  id: number;
  city_id: number;
  city_name: string;
  locality_id: number;
  locality_name: string;
  notes: string;
  data_availability_status: string;
  median_price_sqft_inr: number | null;
  yoy_change_pct: number | null;
  latest_period: string | null;
  is_synthetic: boolean;
  data_origin: string;
  created_at: string;
}

export interface SavedSearchItem {
  id: number;
  name: string;
  target_module: NavModule;
  city_id: number | null;
  city_name: string | null;
  locality_id: number | null;
  locality_name: string | null;
  property_category: string;
  property_segment: string;
  filters: Record<string, unknown>;
  updated_at: string;
}

export interface SavedReportSummary {
  id: number;
  report_id: string;
  report_type: string;
  title: string;
  city_id: number | null;
  locality_id: number | null;
  executive_summary: string;
  is_hypothetical: boolean;
  created_at: string;
}

export interface NavigateScope {
  cityId?: number | null;
  localityId?: number | null;
  propertyCategory?: string;
  propertySegment?: string;
  scenarioId?: number | null;
  reportRecordId?: number | null;
}
