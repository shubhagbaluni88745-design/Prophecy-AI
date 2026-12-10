import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MarketSimulationModule } from "./MarketSimulationModule";
import * as apiClient from "../api/client";
import type { AuthUser, GeoHierarchy } from "../types/api";

vi.mock("leaflet", () => {
  const layerMock = () => ({
    addTo: vi.fn().mockReturnThis(),
    remove: vi.fn(),
    setZIndex: vi.fn(),
    bringToFront: vi.fn(),
    bringToBack: vi.fn().mockReturnThis(),
    bindPopup: vi.fn().mockReturnThis(),
    on: vi.fn().mockReturnThis(),
    off: vi.fn().mockReturnThis(),
    clearLayers: vi.fn().mockReturnThis(),
  });
  const mapObj = {
    setView: vi.fn().mockReturnThis(),
    remove: vi.fn(),
    hasLayer: vi.fn(() => false),
    removeLayer: vi.fn(),
    getCenter: vi.fn(() => ({ lat: 28.5355, lng: 77.391 })),
    getZoom: vi.fn(() => 11),
  };
  return {
    default: {
      map: vi.fn(() => mapObj),
      tileLayer: vi.fn(() => layerMock()),
      layerGroup: vi.fn(() => layerMock()),
      circleMarker: vi.fn(() => layerMock()),
      circle: vi.fn(() => layerMock()),
      geoJSON: vi.fn(() => layerMock()),
    },
  };
});

const analystUser: AuthUser = { id: 2, email: "analyst@prophecy.ai", full_name: "Analyst", role: "analyst" };

const geoMock: GeoHierarchy = {
  states: [{ id: 1, name: "Uttar Pradesh", code: "UP", region: "North India" }],
  cities: [
    {
      id: 2,
      name: "Noida",
      state_id: 1,
      state_name: "Uttar Pradesh",
      region: "Delhi NCR",
      tier: "Tier 1",
      latitude: 28.5355,
      longitude: 77.391,
      locality_count: 1,
      data_availability_status: "demonstration_data_only",
      data_coverage_score: 0.78,
      is_pilot: true,
      boundary_geojson: null,
    },
  ],
  localities: [
    {
      id: 10,
      city_id: 2,
      name: "Sector 150",
      zone: "Expressway",
      pin_code: "201310",
      latitude: 28.43,
      longitude: 77.48,
      data_availability_status: "demonstration_data_only",
      data_coverage_score: 0.78,
      median_price_sqft_inr: 9200,
    },
  ],
};

const simResultMock = {
  simulation_status: "simulated",
  is_hypothetical_scenario: true,
  scenario_name: "Rate Hike & Supply Test",
  geography: { city_id: 2, city_name: "Noida", state_name: "Uttar Pradesh", locality_id: null, locality_name: null, data_availability_status: "demonstration_data_only" },
  baseline_anchor: {
    anchor_basis: "simulated_forecast_anchor",
    horizon_months: 12,
    observed_baseline_psf_inr: 9200,
    observed_period: "2026-12-01",
    forecast_available: true,
    forecast_baseline_psf_inr: 9650,
    forecast_model_info: { model_name: "ETSForecast", version: "1.0" },
    valuation_model_info: null,
    data_origin: "synthetic_demo",
    is_synthetic: true,
    infrastructure_projects_count: 2,
  },
  scenario_outputs: {
    anchor_psf_inr: 9650,
    projected_psf_inr: 9250,
    psf_delta_inr: -400,
    price_adjustment_pct: -4.15,
    base_purchase_price_inr: 14475000,
    scenario_purchase_price_inr: 13875000,
    price_factor_breakdown: {
      net_price_adjustment_pct: -4.15,
      demand_supply_regime: "oversupply_pressure_hypothetical",
      factors: [
        { variable: "interest_rate_delta_bps", label: "Interest Rate Affordability Shock", input_display: "+100 bps", impact_pct: -1.2, calculation_type: "model_heuristic_assumption", note: "Non-universal" },
      ],
    },
    financial_outputs: {
      available: true,
      calculation_type: "direct_mathematical_formula",
      note: "Direct mathematical rental yield formulas.",
      gross_yield_delta_pp: 0.15,
      net_yield_delta_pp: 0.08,
      monthly_cash_flow_delta_inr: -2800,
      scenario_metrics: { gross_rental_yield_pct: 3.1, net_rental_yield_pct: 2.35, monthly_cash_flow_inr: -59200 },
      scenario_emi: { monthly_emi_inr: 88000 },
    },
  },
  sensitivity_decomposition: [],
  scenario_comparison: [
    { scenario_label: "Baseline Conditions", scenario_kind: "baseline", projected_psf_inr: 9650, psf_delta_inr: 0, price_adjustment_pct: 0, gross_rental_yield_pct: 2.95, net_rental_yield_pct: 2.27, monthly_cash_flow_inr: -56400 },
    { scenario_label: "Hypothetical Conservative Stress", scenario_kind: "conservative_preset", projected_psf_inr: 9010, psf_delta_inr: -640, price_adjustment_pct: -6.63, gross_rental_yield_pct: 2.8, net_rental_yield_pct: 1.9, monthly_cash_flow_inr: -64000 },
  ],
  locality_scenarios: [
    { locality_id: 10, locality_name: "Sector 150", latitude: 28.43, longitude: 77.48, baseline_psf_inr: 9650, scenario_psf_inr: 9250, price_adjustment_pct: -4.15, is_synthetic: true },
  ],
  limitations: ["All scenario outputs are hypothetical sensitivity explorations."],
  disclaimer: "HYPOTHETICAL SCENARIO SIMULATION — NOT A VERIFIED MARKET FACT OR FORECAST.",
};

describe("MarketSimulationModule Phase 7", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders hypothetical scenario comparison, sensitivity breakdown, Street/Satellite map, and save action", async () => {
    vi.spyOn(apiClient, "apiFetch").mockImplementation(async (path: string) => {
      if (path === "/simulation/run") return simResultMock;
      if (path === "/simulation/scenarios") return { items: [{ id: 1, name: "Saved Noida Case", notes: "", city_id: 2, locality_id: null, assumptions: {}, latest_result_summary: {}, updated_at: "2026-12-10T10:00:00Z" }] };
      return { items: [] };
    });

    render(<MarketSimulationModule user={analystUser} geo={geoMock} />);

    await waitFor(() => {
      expect(screen.getByText("-4.15% (-₹400/sqft)")).toBeInTheDocument();
    });

    expect(screen.getByText(/HYPOTHETICAL SCENARIO SIMULATION/i)).toBeInTheDocument();
    expect(screen.getByText("Baseline Conditions")).toBeInTheDocument();
    expect(screen.getByText("Saved Noida Case")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "STREET" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "SATELLITE" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Save Scenario/i }));
    await waitFor(() => {
      expect(apiClient.apiFetch).toHaveBeenCalledWith(
        "/simulation/scenarios",
        expect.objectContaining({ method: "POST" })
      );
    });
  });
});
