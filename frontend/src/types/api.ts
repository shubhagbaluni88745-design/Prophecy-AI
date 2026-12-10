export type NavModule =
  | "overview"
  | "market"
  | "forecasting"
  | "valuation"
  | "explorer"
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
  name: string;
  tier: string;
  latitude: number;
  longitude: number;
  is_pilot: boolean;
  data_availability_status: string;
  data_coverage_score: number;
}

export interface LocalityItem {
  id: number;
  city_id: number;
  city_name?: string;
  state_name?: string;
  name: string;
  zone: string | null;
  pin_code: string | null;
  latitude: number;
  longitude: number;
  is_pilot?: boolean;
  data_availability_status: string;
  data_coverage_score: number;
  median_price_sqft_inr: number | null;
}

export interface GeoHierarchy {
  states: StateItem[];
  cities: CityItem[];
  localities: LocalityItem[];
}
