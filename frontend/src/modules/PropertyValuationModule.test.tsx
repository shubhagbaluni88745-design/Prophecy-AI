import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { PropertyValuationModule } from "./PropertyValuationModule";
import { GeoHierarchy } from "../types/api";

const MOCK_GEO: GeoHierarchy = {
  states: [
    { id: 1, name: "Uttar Pradesh", code: "UP", region: "North" },
    { id: 2, name: "Maharashtra", code: "MH", region: "West" },
  ],
  cities: [
    { id: 2, state_id: 1, state_name: "Uttar Pradesh", name: "Noida", region: "North", tier: "Tier-1", latitude: 28.53, longitude: 77.39, is_pilot: true, data_availability_status: "demonstration_data_only", data_coverage_score: 0.84 },
    { id: 8, state_id: 2, state_name: "Maharashtra", name: "Mumbai", region: "West", tier: "Tier-1", latitude: 19.07, longitude: 72.87, is_pilot: false, data_availability_status: "partial_data_available", data_coverage_score: 0.3 },
  ],
  localities: [
    { id: 6, city_id: 2, name: "Sector 62", zone: "Central Noida", pin_code: "201309", latitude: 28.62, longitude: 77.36, data_availability_status: "demonstration_data_only", data_coverage_score: 0.87, median_price_sqft_inr: 9600 },
    { id: 20, city_id: 8, name: "Bandra West", zone: "Western Suburbs", pin_code: "400050", latitude: 19.05, longitude: 72.82, data_availability_status: "partial_data_available", data_coverage_score: 0.32, median_price_sqft_inr: 54000 },
  ],
};

describe("PropertyValuationModule Milestone 4", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, opts?: RequestInit) => {
        if (url.includes("/property/coverage")) {
          return {
            ok: true,
            json: async () => ({
              active_model: { model_name: "LightGBMValuation", algorithm: "LGBMRegressor", version: "v1", training_data_origin: "synthetic_demo", supported_property_types: ["apartment"], supported_property_segments: ["residential"], observation_date_range: null },
              modeled_city_count: 5,
              total_cities: 27,
              cities: [
                { city_id: 2, city_name: "Noida", state_name: "Uttar Pradesh", region: "North", data_availability_status: "demonstration_data_only", data_coverage_score: 0.84, validated_listings_count: 200, validated_transactions_count: 90, valuation_model_available: true, model_name: "LightGBMValuation", model_version: "v1", training_data_origin: "synthetic_demo", city_holdout_metrics: { mae: 850, rmse: 1100, mape: 8.1, wape: 8.0, r2_score: 0.91, sample_count: 40 }, unavailable_reason: null },
                { city_id: 8, city_name: "Mumbai", state_name: "Maharashtra", region: "West", data_availability_status: "partial_data_available", data_coverage_score: 0.3, validated_listings_count: 0, validated_transactions_count: 0, valuation_model_available: false, model_name: null, model_version: null, training_data_origin: null, city_holdout_metrics: null, unavailable_reason: "No validated property listings ingested for Mumbai; valuation withheld." },
              ],
            }),
          };
        }
        if (url.includes("/property/valuation")) {
          const body = JSON.parse(String(opts?.body || "{}"));
          if (body.city_id === 8) {
            return {
              ok: true,
              json: async () => ({
                valuation_status: "unavailable",
                unavailable_reason: "Valuation unavailable for Mumbai: no city-validated valuation model exists.",
                city_model_available: false,
                city: "Mumbai",
                state: "Maharashtra",
                locality: "Bandra West",
                property_type: "apartment",
                property_segment: "residential",
                estimated_value_inr: null,
                estimated_price_per_sqft_inr: null,
                prediction_interval_inr: null,
                data_sufficiency_status: "insufficient_data",
                data_coverage_score: 0.32,
                data_availability_status: "partial_data_available",
                model_info: { model_name: "LightGBMValuation", algorithm: "LGBMRegressor", version: "v1", trained_at: "2026-12-10", training_data_origin: "synthetic_demo", holdout_mape_pct: 8.5, holdout_r2: 0.93 },
                contributing_factors: [],
                explanation_summary: ["Valuation unavailable for Mumbai."],
                comparable_observations: [],
                data_sources: [],
                data_quality_warnings: [],
                is_simulated_estimate: false,
              }),
            };
          }
          return {
            ok: true,
            json: async () => ({
              valuation_status: "available",
              unavailable_reason: null,
              city_model_available: true,
              city: "Noida",
              state: "Uttar Pradesh",
              locality: "Sector 62",
              property_type: "apartment",
              property_segment: "residential",
              estimated_value_inr: 15840000,
              estimated_price_per_sqft_inr: 9600,
              prediction_interval_inr: { lower: 14100000, upper: 17500000, confidence_level: 0.8 },
              data_sufficiency_status: "sufficient",
              data_coverage_score: 0.87,
              data_availability_status: "demonstration_data_only",
              model_info: { model_name: "LightGBMValuation", algorithm: "LGBMRegressor", version: "v1", trained_at: "2026-12-10", training_data_origin: "synthetic_demo", holdout_mape_pct: 8.5, holdout_r2: 0.93 },
              city_validation_metrics: { mae: 850, rmse: 1100, mape: 8.1, wape: 8.0, r2_score: 0.91, sample_count: 40 },
              contributing_factors: [{ feature: "locality_baseline_psf", label: "Locality historical price baseline", value: 9600, impact_inr_per_sqft: 500, direction: "positive" }],
              explanation_summary: ["Primary statistical driver: Locality historical price baseline.", "SHAP values represent statistical associations, not causal effects."],
              comparable_observations: [],
              data_sources: [{ name: "PROPHECY Synthetic Demonstration Generator", slug: "synthetic_demo_engine", connection_status: "demonstration_mode" }],
              observation_date_range: { min_date: "2025-06-01", max_date: "2026-12-01" },
              data_quality_warnings: ["Model trained on synthetic_demo Delhi NCR records."],
              is_simulated_estimate: true,
            }),
          };
        }
        return { ok: true, json: async () => ({}) };
      })
    );
  });

  it("displays modeled valuation with SHAP disclaimer and refuses unmodeled cities cleanly", async () => {
    render(<PropertyValuationModule geo={MOCK_GEO} />);
    expect(await screen.findByText(/5 \/ 27 CITIES MODELED/i)).toBeInTheDocument();
    expect(screen.getByText(/DEMO_ONLY \(SYNTHETIC NCR\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Noida \(DEMO_ONLY — Synthetic\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Mumbai \(No Model\)/i)).toBeInTheDocument();
    expect(screen.getByText(/DEMO_ONLY Coverage \(Noida\):/i)).toBeInTheDocument();

    // Submit Noida valuation -> clearly distinguishes demo/synthetic predictions from real transactions
    fireEvent.click(screen.getByRole("button", { name: /Estimate Property Valuation/i }));
    expect(await screen.findByText(/DEMO_ONLY Prediction \(Noida\):/i)).toBeInTheDocument();
    expect(screen.getByText(/ASSOCIATION ≠ CAUSATION/i)).toBeInTheDocument();
    expect(screen.getByText(/Noida Holdout MAE/i)).toBeInTheDocument();

    // Switch to Mumbai -> shows warning & unavailable response on submit
    fireEvent.change(screen.getByLabelText(/Valuation City/i), { target: { value: "8" } });
    fireEvent.click(screen.getByRole("button", { name: /Estimate Property Valuation/i }));

    await waitFor(() => {
      expect(screen.getByText(/Property Valuation Unavailable for Mumbai/i)).toBeInTheDocument();
    });
  });
});
