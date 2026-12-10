import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { ModelPerformanceModule } from "./ModelPerformanceModule";
import type { AuthUser } from "../types/api";

const mockAdmin: AuthUser = {
  id: 1,
  email: "admin@prophecy.ai",
  full_name: "Admin",
  role: "admin",
};

const mockModelHealth = {
  total_registered_models: 3,
  state_counts: {
    trained: 0,
    demonstration_only: 3,
    untrained: 0,
    unavailable: 1,
  },
  mlflow_tracking_uri: "sqlite:///./mlflow.db",
  mlflow_experiment_name: "prophecy-ai-india-realestate",
  models: [
    {
      id: 1,
      model_name: "LightGBMValuation",
      engine_type: "valuation",
      algorithm: "LGBMRegressor",
      version: "v20261210.101638",
      status: "production",
      operational_state: "demonstration-only",
      artifact_verified: true,
      training_data_origin: "synthetic_demo",
      training_rows: 605,
      training_period: { min_date: "2024-01-01", max_date: "2026-12-01" },
      trained_at: "2026-12-10T10:16:38Z",
      mlflow_run_id: "run-123",
      validation_methodology: "Chronological 80/20 Train/Holdout Split",
      limitations: "Trained on synthetic_demo NCR baseline records.",
      evaluation: {
        geography_scope: "Delhi NCR (Chronological 80/20 Holdout)",
        train_mae: 820.5,
        mae: 1138.79,
        rmse: 1502.06,
        mape: 8.57,
        wape: 8.98,
        r2_score: 0.9392,
        directional_accuracy: null,
        interval_coverage: 0.8,
        data_drift_psi: 0.04,
        model_drift_status: "stable",
        validation_passed: true,
        evaluated_at: "2026-12-10T10:16:38Z",
      },
      city_performance: {
        Noida: { mae: 920.1, rmse: 1150.4, mape: 8.1, sample_count: 35 },
      },
      segment_performance: {
        "residential:apartment": { mae: 1090.0, rmse: 1410.0, mape: 8.3, sample_count: 110 },
      },
      evaluation_history: [
        {
          evaluation_id: 1,
          geography_scope: "Delhi NCR (Chronological 80/20 Holdout)",
          horizon_months: null,
          mae: 1138.79,
          rmse: 1502.06,
          mape: 8.57,
          wape: 8.98,
          r2_score: 0.9392,
          directional_accuracy: null,
          interval_coverage: 0.8,
          data_drift_psi: 0.04,
          model_drift_status: "stable",
          validation_passed: true,
          evaluated_at: "2026-12-10T10:16:38Z",
        },
      ],
    },
    {
      id: 2,
      model_name: "HoltWintersETS",
      engine_type: "forecasting",
      algorithm: "ExponentialSmoothing",
      version: "v1.1.0",
      status: "validated",
      operational_state: "demonstration-only",
      artifact_verified: true,
      training_data_origin: "synthetic_demo",
      training_rows: 42,
      trained_at: "2026-12-10T10:20:00Z",
      mlflow_run_id: null,
      validation_methodology: "Rolling-origin backtest vs NaiveDriftBaseline",
      limitations: "Time-series extrapolation only.",
      evaluation: {
        geography_scope: "Noida [residential/apartment/asking_price]",
        horizon_months: 12,
        mae: 132.49,
        rmse: 164.23,
        mape: 1.46,
        wape: 1.46,
        r2_score: null,
        directional_accuracy: 73.91,
        interval_coverage: 0.8,
        data_drift_psi: 0.0,
        model_drift_status: "stable",
        validation_passed: true,
      },
      city_performance: {},
      segment_performance: {},
      evaluation_history: [],
    },
  ],
  unavailable_catalog: [
    {
      model_name: "CatBoostValuation",
      engine_type: "valuation",
      algorithm: "CatBoostRegressor",
      operational_state: "unavailable",
      reason: "CatBoost wheel is not installed in the current runtime environment.",
    },
  ],
  city_model_coverage: [
    {
      city_id: 2,
      city_name: "Noida",
      state_name: "Uttar Pradesh",
      data_availability_status: "demonstration_data_only",
      observation_months: 42,
      valuation_status: "demonstration-only",
      valuation_holdout_metrics: { rmse: 1150.4, mape: 8.1, sample_count: 35 },
      forecasting_status: "demonstration-only",
      supported_forecast_horizons: [3, 6, 12, 24, 36],
      surveillance_status: "demonstration-only",
      open_or_tracked_anomalies: 4,
    },
    {
      city_id: 22,
      city_name: "Kochi",
      state_name: "Kerala",
      data_availability_status: "data_collection_pending",
      observation_months: 0,
      valuation_status: "unavailable",
      valuation_holdout_metrics: null,
      forecasting_status: "untrained",
      supported_forecast_horizons: [],
      surveillance_status: "unavailable",
      open_or_tracked_anomalies: 0,
    },
  ],
  data_trust_link: {
    overall_data_trust_score: 57.3,
    pipeline_hygiene_score: 96.1,
    trust_tier: "demonstration_and_partial",
    verified_official_sources: 0,
    synthetic_listings: 955,
    real_listings: 0,
    latest_observation_period: "2026-12-01",
    disclosure: "Model accuracy reflects current synthetic_demo NCR cohort and links to Phase 1 Trust Scorecard.",
  },
};

describe("ModelPerformanceModule Phase 2", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders operational statuses, Trust link, drill-down city/segment metrics, and 27-city matrix", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve({ ok: true, json: async () => mockModelHealth } as Response))
    );

    render(<ModelPerformanceModule user={mockAdmin} />);

    await waitFor(() => {
      expect(screen.getByText(/Model Reliability Scorecard \(Engine D\)/i)).toBeInTheDocument();
    });

    expect(screen.getByText(/57.3 \/ 100/)).toBeInTheDocument();
    expect(screen.getAllByText("DEMONSTRATION-ONLY").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("CatBoostValuation")).toBeInTheDocument();
    expect(screen.getByText(/₹820.5 vs ₹1138.79/i)).toBeInTheDocument();
    expect(screen.getByText(/Noida/)).toBeInTheDocument();
    expect(screen.getByText("residential:apartment")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /City Availability \(2\)/i }));
    expect(screen.getByText(/City-Wise Model Availability Across All 2 Tracked Indian Cities/i)).toBeInTheDocument();
    expect(screen.getByText(/Kochi/)).toBeInTheDocument();
    expect(screen.getByText("UNTRAINED")).toBeInTheDocument();
  });

  it("renders error alert with retry when model-health endpoint fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve({ ok: false, status: 500, json: async () => ({ detail: "Scorecard unavailable" }) } as Response))
    );

    render(<ModelPerformanceModule user={mockAdmin} />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/Scorecard unavailable/i);
      expect(screen.getByRole("button", { name: /Retry/i })).toBeInTheDocument();
    });
  });
});
