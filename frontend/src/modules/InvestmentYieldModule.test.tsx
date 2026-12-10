import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { InvestmentYieldModule } from "./InvestmentYieldModule";
import * as apiClient from "../api/client";
import { GeoHierarchy } from "../types/api";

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

const localityCtxMock = {
  geography: {
    city_id: 2,
    city_name: "Noida",
    state_name: "Uttar Pradesh",
    region: "Delhi NCR",
    locality_id: 10,
    locality_name: "Sector 150",
    data_availability_status: "demonstration_data_only",
    data_coverage_score: 0.78,
  },
  market_snapshot: {
    property_category: "apartment",
    property_segment: "residential",
    latest_asking_psf_inr: 9200,
    latest_asking_period: "2026-03-01",
    latest_registered_psf_inr: 8100,
    latest_registered_period: "2026-03-01",
    validated_listings_count: 10,
    validated_transactions_count: 8,
    infrastructure_projects_count: 2,
    is_synthetic: true,
    data_origin: "synthetic_demo",
    latest_collection_timestamp: "2026-04-10T10:00:00Z",
    infra_causation_disclaimer: "Proximity to infrastructure does not guarantee appreciation.",
  },
  historical_appreciation: {
    available: true,
    observation_months: 36,
    start_period: "2023-04-01",
    end_period: "2026-03-01",
    start_asking_psf_inr: 7400,
    end_asking_psf_inr: 9200,
    latest_12m_yoy_pct: 9.8,
    cumulative_change_pct: 24.3,
    annualized_cagr_pct: 7.5,
    is_synthetic: true,
    data_origin: "synthetic_demo",
    is_historical_observation_only: true,
    is_guarantee_of_future_return: false,
    note: "Past movement does not guarantee future appreciation.",
  },
  rental_intelligence: {
    rental_data_available: false,
    asking_rent: { available: false, observation_count: 0, median_rent_psf_inr: null, yoy_change_pct: null, latest_period: null, data_origin: "unavailable" },
    verified_rental_transactions: { available: false, observation_count: 0, median_rent_psf_inr: null, yoy_change_pct: null, latest_period: null, data_origin: "unavailable" },
    gross_rental_yield_observed_pct: null,
    net_rental_yield_observed_pct: null,
    rental_demand_indicator: "unavailable_no_verified_rental_feed",
    historical_rental_movement: "Unavailable",
    note: "Rental yield and rent PSF are not fabricated.",
  },
  segment_comparison: [],
  locality_peers: [{ locality_id: 10, locality_name: "Sector 150", asking_psf_inr: 9200, yoy_change_pct: 9.8, data_availability_status: "demonstration_data_only", rental_yield_available: false, data_origin: "synthetic_demo" }],
  overall_ranking_applied: false,
  macro_reference: { indicator_name: "RBI Repo Rate", value: 6.25, unit: "%", period_date: "2026-03-01", is_synthetic: true, data_origin: "synthetic_demo", note: "Ref only" },
  valuation_model_status: { model_available_for_city: true, model_name: "RandomForest", version: "1.0", operational_status: "demonstration-only", city_holdout_mae_psf: 410, city_holdout_mape_pct: 4.5 },
  provenance: {
    sources: [{ name: "Synthetic Demo Dataset", slug: "synthetic-demo", connection_status: "connected", verification_status: "synthetic_demo", source_attribution: "Demo", last_success_at: "2026-04-10T10:00:00Z" }],
    latest_observation_period: "2026-03-01",
    latest_collection_timestamp: "2026-04-10T10:00:00Z",
  },
};

const calculatedMock = {
  analysis_status: "calculated",
  input_provenance: { purchase_price_source: "user_assumption", monthly_rent_source: "user_assumption", operating_expenses_source: "user_assumption", financing_source: "user_assumption" },
  valuation_estimate: null,
  metrics: {
    yield_status: "calculated",
    missing_required_inputs: [],
    acquisition_breakdown: { purchase_price_inr: 12000000, registration_stamp_duty_inr: 720000, brokerage_inr: 120000, furnishing_inr: 250000, other_acquisition_costs_inr: null, additional_acquisition_costs_total_inr: 1090000, total_acquisition_cost_inr: 13090000 },
    annual_gross_rental_income_inr: 456000,
    annual_vacancy_loss_inr: 22800,
    effective_annual_rental_income_inr: 433200,
    effective_monthly_rental_income_inr: 36100,
    annual_operating_expenses_inr: 74000,
    monthly_operating_expenses_inr: 6166.67,
    net_operating_income_annual_inr: 359200,
    gross_rental_yield_pct: 3.8,
    net_rental_yield_pct: 2.74,
    net_yield_completeness: "complete",
    monthly_cash_flow_inr: -48962.0,
    annual_cash_flow_inr: -587544.0,
    excluded_cost_fields: ["other_acquisition_costs_inr"],
  },
  financing: {
    financing_enabled: true,
    financing_status: "computed",
    origin_label: "user_assumption",
    missing_financing_fields: [],
    down_payment_inr: 3000000,
    ltv_pct: 75.0,
    emi_breakdown: { principal_inr: 9000000, annual_interest_rate_pct: 8.65, loan_tenure_years: 20, total_months: 240, monthly_emi_inr: 78895.0, first_month_interest_inr: 64875.0, first_month_principal_inr: 14020.0, total_payment_inr: 18934800.0, total_interest_inr: 9934800.0 },
  },
  methodology: {
    gross_rental_yield_formula: "(Rent * 12) / Purchase * 100",
    net_rental_yield_formula: "(Effective Rent - OpEx) / Total Acquisition Cost * 100",
    monthly_cash_flow_formula: "Effective Rent - OpEx - EMI",
    annual_cash_flow_formula: "Monthly Cash Flow * 12",
    total_acquisition_cost_formula: "Purchase + Acquisition Costs",
  },
  sensitivities: {
    available: true,
    is_hypothetical_scenario: true,
    note: "Hypothetical sensitivity simulations — not forecasts.",
    vacancy_sensitivity: [{ vacancy_rate_pct: 5, is_base: true, effective_annual_rent_inr: 433200, net_rental_yield_pct: 2.74, monthly_cash_flow_inr: -48962 }],
    rental_income_sensitivity: [{ delta_pct: 0, monthly_rent_inr: 38000, is_base: true, gross_rental_yield_pct: 3.8, net_rental_yield_pct: 2.74, monthly_cash_flow_inr: -48962 }],
    interest_rate_sensitivity: [{ delta_bps: 0, annual_interest_rate_pct: 8.65, is_base: true, monthly_emi_inr: 78895, total_interest_inr: 9934800, monthly_cash_flow_inr: -48962 }],
    maintenance_cost_sensitivity: [{ multiplier: 1.0, monthly_maintenance_inr: 4500, is_base: true, annual_operating_expenses_inr: 74000, net_rental_yield_pct: 2.74 }],
    scenario_comparison: [{ scenario_name: "User Base Case", is_hypothetical_scenario: true, monthly_rent_inr: 38000, vacancy_rate_pct: 5, monthly_maintenance_inr: 4500, annual_interest_rate_pct: 8.65, monthly_emi_inr: 78895, gross_rental_yield_pct: 3.8, net_rental_yield_pct: 2.74, monthly_cash_flow_inr: -48962, annual_cash_flow_inr: -587544 }],
  },
  locality_context: localityCtxMock,
  disclaimer: "Hypothetical calculations exclude un-supplied costs and do not guarantee returns.",
};

describe("InvestmentYieldModule Phase 4", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("displays Gross/Net yields, EMI breakdown, sensitivity tabs, and unavailable rental feed honesty", async () => {
    vi.spyOn(apiClient, "apiFetch").mockImplementation(async (path: string) => {
      if (path.startsWith("/investment/locality-intelligence")) return localityCtxMock;
      if (path === "/investment/analyze") return calculatedMock;
      return { items: [] };
    });

    render(<InvestmentYieldModule geo={geoMock} />);

    await waitFor(() => {
      expect(screen.getByText("3.8%")).toBeInTheDocument();
      expect(screen.getAllByText("2.74%").length).toBeGreaterThanOrEqual(1);
    });

    // Honest missing rental feed disclosures (appearing in asking & verified cards)
    expect(screen.getAllByText(/Unavailable \(0 feeds\)/i).length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText(/User Base Case/i)).toBeInTheDocument();

    // Switch sensitivity tab cleanly
    fireEvent.click(screen.getByRole("button", { name: "Vacancy %" }));
    expect(screen.getByText("Effective Annual Rent")).toBeInTheDocument();
  });

  it("shows Rental Yield Unavailable banner when monthly rent is omitted", async () => {
    vi.spyOn(apiClient, "apiFetch").mockImplementation(async (path: string) => {
      if (path.startsWith("/investment/locality-intelligence")) return localityCtxMock;
      if (path === "/investment/analyze") {
        return {
          ...calculatedMock,
          analysis_status: "partial_missing_inputs",
          metrics: {
            ...calculatedMock.metrics,
            yield_status: "insufficient_inputs",
            missing_required_inputs: ["expected_monthly_rent_inr"],
            gross_rental_yield_pct: null,
            net_rental_yield_pct: null,
            monthly_cash_flow_inr: null,
            annual_cash_flow_inr: null,
            net_operating_income_annual_inr: null,
          },
          sensitivities: { available: false, is_hypothetical_scenario: true, note: "Need rent", vacancy_sensitivity: [], rental_income_sensitivity: [], interest_rate_sensitivity: [], maintenance_cost_sensitivity: [], scenario_comparison: [] },
        };
      }
      return { items: [] };
    });

    render(<InvestmentYieldModule geo={geoMock} />);
    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent(/Rental Yield Unavailable/i);
    });
  });
});
