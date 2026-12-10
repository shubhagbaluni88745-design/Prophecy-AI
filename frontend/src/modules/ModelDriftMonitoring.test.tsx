import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ModelPerformanceModule } from "./ModelPerformanceModule";
import * as apiClient from "../api/client";
import type { AuthUser } from "../types/api";

const mockAnalyst: AuthUser = {
  id: 2,
  email: "analyst@prophecy.ai",
  full_name: "Analyst",
  role: "analyst",
};

const modelHealthMock = {
  total_registered_models: 1,
  state_counts: { trained: 0, demonstration_only: 1, untrained: 0, unavailable: 0 },
  mlflow_tracking_uri: "sqlite:///./mlflow.db",
  mlflow_experiment_name: "prophecy-ai",
  models: [
    {
      id: 1,
      model_name: "LightGBMValuation",
      engine_type: "valuation",
      algorithm: "LGBMRegressor",
      version: "v20261210",
      status: "production",
      operational_state: "demonstration-only",
      artifact_verified: true,
      training_data_origin: "synthetic_demo",
      training_rows: 600,
      trained_at: "2026-12-10T10:00:00Z",
      mlflow_run_id: "run-1",
      limitations: "Synthetic demo only.",
      evaluation: {
        geography_scope: "Delhi NCR",
        mae: 1100,
        rmse: 1450,
        mape: 8.5,
        wape: 8.8,
        r2_score: 0.93,
        directional_accuracy: null,
        interval_coverage: 0.8,
        data_drift_psi: 0.03,
        model_drift_status: "stable",
        validation_passed: true,
      },
    },
  ],
  city_model_coverage: [],
};

const driftMock = {
  checked_at: "2026-12-10T17:00:00Z",
  scope: { city_id: null, city_name: "All Modeled Cities", property_segment: "all", engine_type: "valuation" },
  monitored_model: { id: 1, model_name: "LightGBMValuation", version: "v20261210", engine_type: "valuation", status: "production", training_data_origin: "synthetic_demo", trained_at: "2026-12-10T10:00:00Z" },
  available_models: [{ id: 1, model_name: "LightGBMValuation", version: "v20261210", engine_type: "valuation", status: "production" }],
  overall_status: "warning",
  input_data_drift: {
    status: "warning",
    data_sufficiency: "sufficient",
    reference_period: { start: "2024-01-01", end: "2025-12-01" },
    current_period: { start: "2026-01-01", end: "2026-12-01" },
    reference_sample_size: 400,
    current_sample_size: 180,
    affected_features: ["price_per_sqft_inr"],
    numerical_features: [
      {
        feature: "price_per_sqft_inr",
        data_sufficiency: "sufficient",
        severity: "warning",
        reference_count: 400,
        current_count: 180,
        psi: 0.145,
        ks_statistic: 0.21,
        ks_p_value: 0.012,
        reference_mean: 9200,
        current_mean: 10800,
        mean_shift_pct: 17.39,
      },
    ],
    categorical_features: [
      { feature: "property_type", data_sufficiency: "sufficient", severity: "normal", reference_count: 400, current_count: 180, tvd: 0.03, max_share_delta_pct: 2.1 },
    ],
    missing_and_invalid_rates: {
      missing_value_checks: [{ feature: "carpet_area_sqft_missing_rate", data_sufficiency: "sufficient", severity: "normal", reference_rate_pct: 5.0, current_rate_pct: 6.0, rate_delta_pp: 1.0 }],
      quarantined_quality_checks: 3,
      total_quality_checks: 20,
      invalid_record_rate_pct: 15.0,
    },
    is_synthetic_cohort: true,
  },
  prediction_drift: {
    status: "insufficient_data",
    data_sufficiency: "insufficient_data",
    reference_sample_size: 1,
    current_sample_size: 1,
    total_predictions_logged: 2,
    psi: null,
    ks_statistic: null,
    ks_p_value: null,
    reference_mean_predicted: null,
    current_mean_predicted: null,
    mean_shift_pct: null,
    unavailable_rate_pct: 0.0,
    note: "Requires >= 20 logged predictions.",
  },
  model_performance_drift: {
    status: "unavailable",
    data_sufficiency: "insufficient_data",
    evaluation_sample_size: 0,
    observation_period: null,
    current_metrics: null,
    baseline_metrics: { mae: 1100, rmse: 1450, mape: 8.5, interval_coverage: 0.8, geography_scope: "Delhi NCR" },
    rmse_change_pct: null,
    interval_coverage_delta_pp: null,
    note: "Production performance drift unavailable: 0/5 verified outcomes recorded.",
  },
  historical_drift_trends: [{ evaluated_at: "2026-12-10T10:00:00Z", geography_scope: "Delhi NCR", data_drift_psi: 0.145, model_drift_status: "warning", mae: 1100, rmse: 1450 }],
  retraining_recommendation: {
    recommended: false,
    action_status: "monitor_and_audit_sources_first",
    auto_retrain_executed: false,
    auto_promotion_allowed: false,
    validation_gate_required: "Chronological 80/20 split",
    rationale: ["Moderate drift warning observed; audit data source freshness before retraining."],
    recommended_investigations: ["Check Data Reliability Centre for stale feeds"],
  },
  drift_alerts: [
    {
      id: 99,
      anomaly_type: "input_feature_drift",
      severity: "warning",
      status: "open",
      anomaly_score: 0.145,
      explanation: "Input feature drift (warning) on LightGBMValuation.",
      detected_at: "2026-12-10T17:00:00Z",
    },
  ],
  provenance_and_freshness: {
    overall_data_trust_score: 64.5,
    latest_observation_period: "2026-12-01",
    offline_or_adapter_sources: ["NHB RESIDEX"],
    methodology_change_warning: "Changes in source schema can induce feature drift.",
    is_synthetic_demo: true,
  },
};

describe("ModelPerformanceModule Phase 6 Drift Monitoring", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("switches to Drift Monitoring tab, displays separated pillars, guardrails, scan, and acknowledge actions", async () => {
    vi.spyOn(apiClient, "apiFetch").mockImplementation(async (path: string) => {
      if (path.startsWith("/system/model-health")) return modelHealthMock;
      if (path.startsWith("/system/model-drift")) return driftMock;
      if (path.startsWith("/system/drift-scan")) {
        return { overall_status: "warning", alerts_created: 1, alerts_deduplicated: 0 };
      }
      if (path.startsWith("/system/drift-alerts/99")) {
        return { id: 99, status: "reviewed" };
      }
      return { cities: [] };
    });

    render(<ModelPerformanceModule user={mockAnalyst} />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Drift Monitoring" })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Drift Monitoring" }));

    await waitFor(() => {
      expect(screen.getByText(/Numerical & Missingness Input Feature Drift/i)).toBeInTheDocument();
    });

    expect(screen.getByText("price_per_sqft_inr")).toBeInTheDocument();
    expect(screen.getByText("0.145")).toBeInTheDocument();
    expect(screen.getByText(/Actual Outcome Monitoring Unavailable/i)).toBeInTheDocument();
    expect(screen.getByText("NO AUTO-PROMOTION")).toBeInTheDocument();
    expect(screen.getByText(/input_feature_drift/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Run Drift Alert Scan" }));
    await waitFor(() => {
      expect(screen.getByText(/1 new alert\(s\)/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Acknowledge" }));
    await waitFor(() => {
      expect(apiClient.apiFetch).toHaveBeenCalledWith(
        "/system/drift-alerts/99",
        expect.objectContaining({ method: "PATCH" })
      );
    });
  });
});
