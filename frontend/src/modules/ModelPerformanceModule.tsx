import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Play, ShieldCheck, AlertTriangle, Layers, History, MapPin } from "lucide-react";
import { apiFetch, formatPSF } from "../api/client";
import { Badge } from "../components/Badge";
import { DriftMonitoringPanel } from "../components/DriftMonitoringPanel";
import { StatCard } from "../components/StatCard";
import type { AuthUser, GeoHierarchy } from "../types/api";

interface EvaluationRecord {
  evaluation_id: number;
  geography_scope: string | null;
  horizon_months: number | null;
  mae: number | null;
  rmse: number | null;
  mape: number | null;
  wape: number | null;
  r2_score: number | null;
  directional_accuracy: number | null;
  interval_coverage: number | null;
  data_drift_psi: number;
  model_drift_status: string;
  validation_passed: boolean;
  evaluated_at: string | null;
}

interface ModelEntry {
  id: number;
  model_name: string;
  engine_type: string;
  algorithm: string;
  version: string;
  status: string;
  operational_state?: string;
  artifact_verified?: boolean;
  training_data_origin: string;
  training_rows: number;
  training_period?: { min_date?: string; max_date?: string } | null;
  trained_at: string;
  mlflow_run_id: string | null;
  validation_methodology?: string;
  limitations: string;
  evaluation: {
    geography_scope: string | null;
    horizon_months?: number | null;
    train_mae?: number | null;
    baseline_rmse?: number | null;
    skill_vs_baseline_pct?: number | null;
    mae: number | null;
    rmse: number | null;
    mape: number | null;
    wape: number | null;
    r2_score: number | null;
    directional_accuracy: number | null;
    interval_coverage: number | null;
    precision?: number | null;
    recall?: number | null;
    f1_score?: number | null;
    false_positive_rate?: number | null;
    data_drift_psi: number;
    model_drift_status: string;
    validation_passed: boolean;
    evaluated_at?: string | null;
  };
  city_performance?: Record<string, Record<string, number>>;
  segment_performance?: Record<string, Record<string, number>>;
  evaluation_history?: EvaluationRecord[];
}

interface CityCoverageRow {
  city_id: number;
  city_name: string;
  state_name: string;
  data_availability_status: string;
  observation_months: number;
  valuation_status: string;
  valuation_holdout_metrics?: Record<string, number> | null;
  forecasting_status: string;
  supported_forecast_horizons: number[];
  surveillance_status: string;
  open_or_tracked_anomalies: number;
}

interface ModelHealthResponse {
  total_registered_models: number;
  state_counts?: {
    trained: number;
    demonstration_only: number;
    untrained: number;
    unavailable: number;
  };
  mlflow_tracking_uri: string;
  mlflow_experiment_name: string;
  models: ModelEntry[];
  unavailable_catalog?: Array<{
    model_name: string;
    engine_type: string;
    algorithm: string;
    operational_state: string;
    reason: string;
  }>;
  city_model_coverage?: CityCoverageRow[];
  data_trust_link?: {
    overall_data_trust_score: number;
    pipeline_hygiene_score: number;
    trust_tier: string;
    verified_official_sources: number;
    synthetic_listings: number;
    real_listings: number;
    latest_observation_period: string | null;
    disclosure: string;
  };
}

function opStateTone(state?: string): "emerald" | "amber" | "rose" | "slate" {
  if (state === "trained") return "emerald";
  if (state === "demonstration-only") return "amber";
  if (state === "unavailable") return "rose";
  return "slate";
}

export const ModelPerformanceModule: React.FC<{ user: AuthUser | null; geo?: GeoHierarchy | null }> = ({
  user,
  geo = null,
}) => {
  const [data, setData] = useState<ModelHealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [training, setTraining] = useState(false);

  const [tab, setTab] = useState<"all" | "valuation" | "forecasting" | "anomaly" | "cities" | "drift">("all");
  const [selectedModelId, setSelectedModelId] = useState<number | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<ModelHealthResponse>("/system/model-health");
      setData(res);
      setSelectedModelId((prev) => {
        const list = res?.models || [];
        if (prev && list.some((m) => m.id === prev)) return prev;
        const prod = list.find((m) => m.status === "production");
        return prod ? prod.id : list[0]?.id ?? null;
      });
    } catch (e) {
      setError((e as Error).message || "Failed to load Model Reliability Scorecard.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const retrain = async () => {
    setTraining(true);
    setMsg(null);
    try {
      const res = await apiFetch<{ promoted_model: string }>("/system/train", { method: "POST" });
      setMsg(`Explicit retraining completed cleanly. Validated model: ${res.promoted_model}`);
      await load();
    } catch (e) {
      setMsg(`Training requires Admin role: ${(e as Error).message}`);
    } finally {
      setTraining(false);
    }
  };

  const modelsList = useMemo(() => {
    const all = data?.models || [];
    if (tab === "all" || tab === "cities" || tab === "drift") return all;
    return all.filter((m) => m.engine_type === tab);
  }, [data, tab]);

  const selectedModel = useMemo(() => {
    const all = data?.models || [];
    return all.find((m) => m.id === selectedModelId) || modelsList[0] || null;
  }, [data, modelsList, selectedModelId]);

  if (loading && !data) {
    return <div className="text-xs text-slate-400 p-4 animate-pulse">Loading Model Reliability Scorecard...</div>;
  }

  if (error && !data) {
    return (
      <div role="alert" className="p-4 rounded-lg bg-rose-950/40 border border-rose-700 text-xs text-rose-200 flex items-center justify-between">
        <span>{error}</span>
        <button type="button" onClick={load} className="px-3 py-1 rounded bg-rose-800 hover:bg-rose-700 text-white">
          Retry
        </button>
      </div>
    );
  }

  if (!data) return null;

  const counts = data.state_counts || {
    trained: 0,
    demonstration_only: 0,
    untrained: 0,
    unavailable: 0,
  };
  const trustLink = data.data_trust_link;
  const unavail = data.unavailable_catalog || [];
  const cityCov = data.city_model_coverage || [];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-50">Model Reliability Scorecard (Engine D)</h1>
          <p className="text-xs text-slate-400">
            MLflow Experiment: <span className="font-mono text-slate-300">{data.mlflow_experiment_name}</span> • Chronological holdout, backtest &amp; PSI drift verification
          </p>
        </div>
        <button
          type="button"
          onClick={retrain}
          disabled={training || user?.role !== "admin"}
          className="px-3 py-1.5 rounded bg-teal-600 hover:bg-teal-500 disabled:opacity-40 text-xs font-medium text-white flex items-center gap-1.5"
        >
          <Play className="w-3.5 h-3.5" /> {training ? "Training..." : "Retrain Valuation Suite"}
        </button>
      </div>

      {msg && <div className="p-2.5 rounded bg-navy-900 border border-teal-800/60 text-xs text-teal-300">{msg}</div>}

      {/* Top KPI Strip & Phase 1 Trust Integration */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          title="Registered Models"
          value={data.total_registered_models}
          subtitle={`${counts.trained} verified trained • ${counts.demonstration_only} demonstration-only`}
          icon={<Layers className="w-4 h-4" />}
        />
        <StatCard
          title="Untrained / Unavailable"
          value={`${counts.untrained} / ${counts.unavailable}`}
          subtitle="Never claimed operational when unmodeled"
          icon={<AlertTriangle className="w-4 h-4" />}
        />
        <StatCard
          title="Phase 1 Data Trust Link"
          value={trustLink ? `${trustLink.overall_data_trust_score} / 100` : "—"}
          subtitle={
            trustLink
              ? `Pipeline Hygiene: ${trustLink.pipeline_hygiene_score}% • Verified Sources: ${trustLink.verified_official_sources}`
              : "Data provenance linked"
          }
          icon={<ShieldCheck className="w-4 h-4" />}
        />
        <StatCard
          title="Latest Training Obs Period"
          value={trustLink?.latest_observation_period || "—"}
          subtitle={
            trustLink
              ? `${trustLink.real_listings} verified vs ${trustLink.synthetic_listings} demo listings`
              : "Observation window"
          }
          icon={<History className="w-4 h-4" />}
        />
      </div>

      {trustLink && (
        <div className="p-3 rounded-lg bg-amber-950/25 border border-amber-700/40 text-xs text-amber-200 flex items-start gap-2">
          <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
          <span>{trustLink.disclosure}</span>
        </div>
      )}

      {/* Filter Tabs */}
      <div className="flex flex-wrap gap-2 text-xs">
        {[
          { id: "all", label: `All Registered (${data.models.length})` },
          { id: "valuation", label: "Valuation (Engine A)" },
          { id: "forecasting", label: "Forecasting (Engine B)" },
          { id: "anomaly", label: "Anomaly Surveillance (Engine C)" },
          { id: "cities", label: `City Availability (${cityCov.length})` },
          { id: "drift", label: "Drift Monitoring" },
        ].map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id as typeof tab)}
            className={`px-3 py-1.5 rounded border transition ${
              tab === t.id
                ? "bg-teal-600/20 border-teal-500 text-teal-200 font-medium"
                : "bg-navy-900 border-slate-700 text-slate-400 hover:text-slate-200"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "drift" ? (
        <DriftMonitoringPanel user={user} geo={geo} />
      ) : tab === "cities" ? (
        <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
            <MapPin className="w-4 h-4 text-teal-400" /> City-Wise Model Availability Across All {cityCov.length} Tracked Indian Cities
          </div>
          <div className="overflow-x-auto max-h-96 overflow-y-auto">
            <table className="w-full text-xs text-left">
              <thead className="text-slate-400 border-b border-slate-800 sticky top-0 bg-navy-900">
                <tr>
                  <th className="py-2 pr-3">City / State</th>
                  <th className="py-2 pr-3">Obs Months</th>
                  <th className="py-2 pr-3">Valuation (Engine A)</th>
                  <th className="py-2 pr-3">Forecasting (Engine B)</th>
                  <th className="py-2 pr-3">Surveillance (Engine C)</th>
                  <th className="py-2">City Holdout Metrics (RMSE / MAPE)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {cityCov.map((c) => (
                  <tr key={c.city_id}>
                    <td className="py-2 pr-3 font-medium text-slate-200">
                      {c.city_name} <span className="text-slate-500">({c.state_name})</span>
                    </td>
                    <td className="py-2 pr-3 font-mono text-slate-300">{c.observation_months}m</td>
                    <td className="py-2 pr-3">
                      <Badge label={c.valuation_status.toUpperCase()} tone={opStateTone(c.valuation_status)} />
                    </td>
                    <td className="py-2 pr-3">
                      <div className="flex items-center gap-1.5">
                        <Badge label={c.forecasting_status.toUpperCase()} tone={opStateTone(c.forecasting_status)} />
                        {c.supported_forecast_horizons.length > 0 && (
                          <span className="font-mono text-[10px] text-slate-400">
                            [{c.supported_forecast_horizons.join(",")}m]
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="py-2 pr-3">
                      <Badge label={c.surveillance_status.toUpperCase()} tone={opStateTone(c.surveillance_status)} />
                    </td>
                    <td className="py-2 font-mono text-[11px] text-slate-300">
                      {c.valuation_holdout_metrics
                        ? `RMSE ₹${c.valuation_holdout_metrics.rmse} • MAPE ${c.valuation_holdout_metrics.mape}% (n=${c.valuation_holdout_metrics.sample_count})`
                        : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        <>
          {/* Unified Model Scorecard Table */}
          <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-2 pr-3">Model &amp; Version</th>
                  <th className="py-2 pr-3">Engine</th>
                  <th className="py-2 pr-3">Op Status</th>
                  <th className="py-2 pr-3">Lifecycle</th>
                  <th className="py-2 pr-3 text-right">Rows</th>
                  <th className="py-2 pr-3 text-right">Out-of-Sample MAE / RMSE</th>
                  <th className="py-2 pr-3 text-right">% Error</th>
                  <th className="py-2 pr-3 text-right">R² / F1</th>
                  <th className="py-2 pr-3 text-right">Coverage</th>
                  <th className="py-2">PSI Drift</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {modelsList.map((m) => {
                  const ev = m.evaluation || {};
                  const opState = m.operational_state || (m.status === "archived" ? "unavailable" : "demonstration-only");
                  const pctMetric =
                    ev.wape != null
                      ? `WAPE ${ev.wape}%`
                      : ev.mape != null
                      ? `MAPE ${ev.mape}%`
                      : "—";
                  const scoreMetric =
                    ev.f1_score != null
                      ? `F1 ${ev.f1_score}`
                      : ev.r2_score != null
                      ? `R² ${ev.r2_score}`
                      : ev.directional_accuracy != null
                      ? `Dir ${ev.directional_accuracy}%`
                      : "—";
                  return (
                    <tr
                      key={m.id}
                      onClick={() => setSelectedModelId(m.id)}
                      className={`cursor-pointer hover:bg-navy-850/60 ${
                        selectedModel?.id === m.id ? "bg-navy-850/70" : ""
                      }`}
                    >
                      <td className="py-2.5 pr-3">
                        <div className="font-semibold text-slate-100">{m.model_name}</div>
                        <div className="text-[11px] text-slate-500 font-mono">
                          {m.version} • {m.training_period?.min_date ? `${m.training_period.min_date}..${m.training_period.max_date}` : new Date(m.trained_at).toLocaleDateString()}
                        </div>
                      </td>
                      <td className="py-2.5 pr-3 text-slate-300">{m.engine_type}</td>
                      <td className="py-2.5 pr-3">
                        <Badge label={opState.toUpperCase()} tone={opStateTone(opState)} />
                      </td>
                      <td className="py-2.5 pr-3">
                        <Badge
                          label={m.status.toUpperCase()}
                          tone={m.status === "production" ? "emerald" : m.status === "validated" ? "teal" : "slate"}
                        />
                      </td>
                      <td className="py-2.5 pr-3 text-right font-mono text-slate-300">{m.training_rows}</td>
                      <td className="py-2.5 pr-3 text-right font-mono tabular-nums">
                        {m.engine_type === "anomaly" && ev.precision != null
                          ? `P=${ev.precision} / R=${ev.recall}`
                          : `${formatPSF(ev.mae)} / ${formatPSF(ev.rmse)}`}
                      </td>
                      <td className="py-2.5 pr-3 text-right font-mono tabular-nums text-slate-300">{pctMetric}</td>
                      <td className="py-2.5 pr-3 text-right font-mono tabular-nums text-teal-300">{scoreMetric}</td>
                      <td className="py-2.5 pr-3 text-right font-mono tabular-nums">
                        {ev.interval_coverage != null ? `${Math.round(ev.interval_coverage * 100)}%` : "—"}
                      </td>
                      <td className="py-2.5 font-mono tabular-nums text-slate-300">
                        {ev.data_drift_psi} ({ev.model_drift_status})
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Untrained / Unavailable Catalog */}
          {unavail.length > 0 && (
            <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-2 text-xs">
              <div className="font-semibold text-slate-200">Untrained / Unavailable Candidate Models</div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                {unavail.map((u) => (
                  <div key={u.model_name} className="p-2.5 rounded bg-navy-950 border border-slate-800 space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-slate-100">
                        {u.model_name} <span className="text-slate-500">({u.engine_type})</span>
                      </span>
                      <Badge label={u.operational_state.toUpperCase()} tone={opStateTone(u.operational_state)} />
                    </div>
                    <div className="text-[11px] text-slate-400">{u.reason}</div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Selected Model Drill-Down (Methodology, City/Segment Breakdown, History) */}
          {selectedModel && (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 text-xs">
              <div className="lg:col-span-5 bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <h2 className="text-sm font-semibold text-slate-100">
                    {selectedModel.model_name} ({selectedModel.version})
                  </h2>
                  <Badge
                    label={(selectedModel.operational_state || selectedModel.status).toUpperCase()}
                    tone={opStateTone(selectedModel.operational_state)}
                  />
                </div>
                <div className="p-2.5 rounded bg-navy-950 border border-slate-800 space-y-1">
                  <div className="text-[11px] text-slate-400 font-medium">Validation Methodology</div>
                  <div className="text-slate-200">{selectedModel.validation_methodology || "Chronological holdout"}</div>
                </div>
                <div className="grid grid-cols-2 gap-2 text-[11px]">
                  <div>
                    Algorithm: <span className="font-mono text-teal-300">{selectedModel.algorithm}</span>
                  </div>
                  <div>
                    Origin: <span className="font-mono text-amber-300">{selectedModel.training_data_origin}</span>
                  </div>
                  <div>
                    Trained At: <span className="font-mono text-slate-300">{new Date(selectedModel.trained_at).toLocaleString()}</span>
                  </div>
                  <div>
                    Train MAE vs Test MAE:{" "}
                    <span className="font-mono text-slate-200">
                      {selectedModel.evaluation.train_mae != null
                        ? `₹${selectedModel.evaluation.train_mae} vs ₹${selectedModel.evaluation.mae}`
                        : "Out-of-sample only"}
                    </span>
                  </div>
                </div>
                <div className="text-[11px] text-amber-200/90 border-t border-slate-800 pt-2">
                  <span className="font-medium text-amber-300">Limitations: </span>
                  {selectedModel.limitations}
                </div>
              </div>

              <div className="lg:col-span-7 bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3">
                <h2 className="text-sm font-semibold text-slate-100">
                  City-Wise, Segment-Wise &amp; Evaluation History
                </h2>

                {selectedModel.city_performance && Object.keys(selectedModel.city_performance).length > 0 && (
                  <div>
                    <div className="text-[11px] text-slate-400 mb-1.5">City-Wise Out-of-Sample Holdout Metrics</div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      {Object.entries(selectedModel.city_performance).map(([cityName, m]) => (
                        <div key={cityName} className="p-2 rounded bg-navy-950 border border-slate-800 flex justify-between">
                          <span className="font-medium text-slate-200">{cityName}</span>
                          <span className="font-mono text-slate-300">
                            MAE ₹{m.mae} • MAPE {m.mape}% (n={m.sample_count})
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {selectedModel.segment_performance && Object.keys(selectedModel.segment_performance).length > 0 && (
                  <div>
                    <div className="text-[11px] text-slate-400 mb-1.5">Property-Segment / Geography-Horizon Evaluations</div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 max-h-36 overflow-y-auto">
                      {Object.entries(selectedModel.segment_performance).map(([segKey, m]) => (
                        <div key={segKey} className="p-2 rounded bg-navy-950 border border-slate-800 flex justify-between gap-2">
                          <span className="font-medium text-slate-200 truncate">{segKey}</span>
                          <span className="font-mono text-slate-300 shrink-0">
                            RMSE {m.rmse} • {m.wape != null ? `WAPE ${m.wape}%` : `MAPE ${m.mape}%`}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {selectedModel.evaluation_history && selectedModel.evaluation_history.length > 0 && (
                  <div>
                    <div className="text-[11px] text-slate-400 mb-1.5">Recorded Evaluation History ({selectedModel.evaluation_history.length})</div>
                    <div className="overflow-x-auto max-h-40 overflow-y-auto">
                      <table className="w-full text-[11px] text-left">
                        <thead className="text-slate-400 border-b border-slate-800">
                          <tr>
                            <th className="py-1 pr-2">Scope</th>
                            <th className="py-1 pr-2">MAE</th>
                            <th className="py-1 pr-2">RMSE</th>
                            <th className="py-1 pr-2">% Err</th>
                            <th className="py-1">Evaluated</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-800/60">
                          {selectedModel.evaluation_history.map((eh) => (
                            <tr key={eh.evaluation_id}>
                              <td className="py-1 pr-2 text-slate-200">
                                {eh.geography_scope}{eh.horizon_months ? ` (${eh.horizon_months}m)` : ""}
                              </td>
                              <td className="py-1 pr-2 font-mono">{eh.mae ?? "—"}</td>
                              <td className="py-1 pr-2 font-mono">{eh.rmse ?? "—"}</td>
                              <td className="py-1 pr-2 font-mono">{eh.wape ?? eh.mape ?? "—"}%</td>
                              <td className="py-1 font-mono text-slate-400">
                                {eh.evaluated_at ? new Date(eh.evaluated_at).toLocaleDateString() : "—"}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
};
