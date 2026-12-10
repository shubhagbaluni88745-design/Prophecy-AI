import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { PriceForecastingModule } from "./PriceForecastingModule";
import type { GeoHierarchy } from "../types/api";

const mockGeo: GeoHierarchy = {
  states: [
    { id: 1, name: "Uttar Pradesh", code: "UP", region: "North" },
    { id: 2, name: "Maharashtra", code: "MH", region: "West" },
  ],
  cities: [
    {
      id: 1,
      state_id: 1,
      name: "Noida",
      tier: "Tier-1",
      region: "Delhi NCR",
      city_group: "Group A",
      latitude: 28.5355,
      longitude: 77.391,
      is_pilot: true,
      data_availability_status: "demonstration_data_only",
      data_coverage_score: 0.9,
      forecast_available: true,
    },
    {
      id: 2,
      state_id: 2,
      name: "Mumbai",
      tier: "Tier-1",
      region: "West",
      city_group: "Group B",
      latitude: 19.076,
      longitude: 72.8777,
      is_pilot: false,
      data_availability_status: "partial_data_available",
      data_coverage_score: 0.4,
      forecast_available: false,
    },
  ],
  localities: [
    {
      id: 10,
      city_id: 1,
      name: "Sector 62",
      zone: "Central Noida",
      pin_code: "201309",
      latitude: 28.6279,
      longitude: 77.3649,
      data_availability_status: "demonstration_data_only",
      data_coverage_score: 0.9,
      median_price_sqft_inr: 7160,
    },
  ],
};

const mockCoverage = {
  total_cities: 27,
  forecast_ready_cities: 5,
  cities: [
    {
      city_id: 1,
      city_name: "Noida",
      state_name: "Uttar Pradesh",
      region: "Delhi NCR",
      data_availability_status: "demonstration_data_only",
      available_months: 42,
      supported_horizons: [3, 6, 12, 24, 36],
      forecast_available: true,
      latest_period: "2026-06-01",
      last_collected_at: "2026-07-01T10:00:00+00:00",
      is_synthetic: true,
    },
    {
      city_id: 2,
      city_name: "Mumbai",
      state_name: "Maharashtra",
      region: "West",
      data_availability_status: "partial_data_available",
      available_months: 8,
      supported_horizons: [],
      forecast_available: false,
      latest_period: "2026-06-01",
      last_collected_at: "2026-07-01T10:00:00+00:00",
      is_synthetic: true,
    },
  ],
};

const mockAvailableForecast = {
  forecast_status: "available",
  forecast_generated_at: "2026-07-01T12:00:00+00:00",
  geography: "Noida (City Aggregate)",
  property_category: "apartment",
  property_segment: "residential",
  observation_type: "asking_price",
  horizon_months: 12,
  data_sufficiency_status: "sufficient",
  reliability_tier: "moderate",
  is_simulated_forecast: true,
  historical: [
    { period_date: "2026-05-01", value_psf: 7100, is_synthetic: true },
    { period_date: "2026-06-01", value_psf: 7160, is_synthetic: true },
  ],
  forecast: [
    {
      period_date: "2026-07-01",
      horizon_step: 1,
      predicted_median_psf: 7210,
      lower_bound_psf: 7050,
      upper_bound_psf: 7370,
    },
    {
      period_date: "2026-08-01",
      horizon_step: 2,
      predicted_median_psf: 7265,
      lower_bound_psf: 7010,
      upper_bound_psf: 7520,
    },
  ],
  model_info: {
    model_name: "Prophecy-TS-HoltWintersETS",
    algorithm: "Exponential Smoothing (Additive Trend + Seasonal)",
    version: "1.1.0",
    beats_baseline: true,
    baseline_rmse: 215.4,
    skill_vs_baseline_pct: 22.8,
    candidates_compared: [
      {
        model: "NaiveDriftBaseline",
        algorithm: "Simple Linear Drift Baseline",
        mae: 170.2,
        rmse: 215.4,
        mape: 2.4,
        wape: 2.38,
        directional_accuracy: 0.67,
      },
      {
        model: "HoltWintersETS",
        algorithm: "Exponential Smoothing (Additive Trend + Seasonal)",
        mae: 132.5,
        rmse: 166.3,
        mape: 1.85,
        wape: 1.82,
        directional_accuracy: 0.83,
      },
    ],
  },
  validation: {
    mae: 132.5,
    rmse: 166.3,
    mape: 1.85,
    wape: 1.82,
    directional_accuracy: 0.83,
    residual_std: 124.0,
    origins_evaluated: 3,
  },
  data_freshness: {
    available_months: 42,
    required_months: 18,
    latest_period: "2026-06-01",
    last_collected_at: "2026-07-01T10:00:00+00:00",
    days_since_latest_observation: 15,
    is_stale: false,
    missing_months_count: 0,
    data_origin: "synthetic_demo",
  },
  limitations: [
    "Series is generated from synthetic_demo records calibrated to NCR patterns.",
  ],
};

const mockUnavailableForecast = {
  forecast_status: "unavailable",
  forecast_generated_at: "2026-07-01T12:00:00+00:00",
  geography: "Mumbai (City Aggregate)",
  property_category: "apartment",
  property_segment: "residential",
  observation_type: "asking_price",
  horizon_months: 12,
  data_sufficiency_status: "insufficient_data",
  reliability_tier: "unavailable",
  is_simulated_forecast: true,
  reason: "Insufficient historical observations (8 months available; 18 required for 12-month horizon).",
  historical: [{ period_date: "2026-06-01", value_psf: 21500, is_synthetic: true }],
  forecast: [],
  data_freshness: {
    available_months: 8,
    required_months: 18,
    latest_period: "2026-06-01",
    last_collected_at: "2026-07-01T10:00:00+00:00",
    days_since_latest_observation: 15,
    is_stale: false,
    missing_months_count: 0,
    data_origin: "synthetic_demo",
  },
  limitations: ["Insufficient observations to fit time-series forecast cleanly."],
};

describe("PriceForecastingModule", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders city coverage, rolling-origin backtest comparison vs NaiveDriftBaseline, and simulated label", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/market/forecast/coverage")) {
          return Promise.resolve({
            ok: true,
            json: async () => mockCoverage,
          } as Response);
        }
        return Promise.resolve({
          ok: true,
          json: async () => mockAvailableForecast,
        } as Response);
      })
    );

    render(<PriceForecastingModule geo={mockGeo} />);

    await waitFor(() => {
      expect(screen.getByText(/5 \/ 27 CITIES FORECAST-READY/i)).toBeInTheDocument();
    });

    expect(screen.getByText(/SIMULATED FORECAST \(DEMO SERIES\)/i)).toBeInTheDocument();
    expect(screen.getByText("NaiveDriftBaseline")).toBeInTheDocument();
    expect(screen.getByText("HoltWintersETS")).toBeInTheDocument();
    expect(screen.getByText(/BEATS DRIFT BASELINE/i)).toBeInTheDocument();
  });

  it("displays Forecast Unavailable banner when switching to an insufficient-history city like Mumbai", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/market/forecast/coverage")) {
          return Promise.resolve({
            ok: true,
            json: async () => mockCoverage,
          } as Response);
        }
        if (url.includes("city_id=2")) {
          return Promise.resolve({
            ok: true,
            json: async () => mockUnavailableForecast,
          } as Response);
        }
        return Promise.resolve({
          ok: true,
          json: async () => mockAvailableForecast,
        } as Response);
      })
    );

    render(<PriceForecastingModule geo={mockGeo} />);

    await waitFor(() => {
      expect(screen.getByText("HoltWintersETS")).toBeInTheDocument();
    });

    const citySelect = screen.getAllByRole("combobox")[0];
    fireEvent.change(citySelect, { target: { value: "2" } });

    await waitFor(() => {
      expect(screen.getByText(/Forecast Unavailable \(INSUFFICIENT_DATA\)/i)).toBeInTheDocument();
      expect(
        screen.getByText(/Insufficient historical observations \(8 months available; 18 required/i)
      ).toBeInTheDocument();
    });
  });
});
