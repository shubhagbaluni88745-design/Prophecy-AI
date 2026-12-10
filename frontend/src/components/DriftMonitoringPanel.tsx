import React, { useCallback, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Activity,
  AlertTriangle,
  BellRing,
  CheckCircle2,
  Info,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { apiFetch } from "../api/client";
import { Badge } from "./Badge";
import type { AuthUser, GeoHierarchy } from "../types/api";

interface NumericFeatureDrift {
  feature: string;
  data_sufficiency: string;
  severity: string;
  reference_count: number;
  current_count: number;
  psi: number | null;
  ks_statistic: number | null;
  ks_p_value: number | null;
  reference_mean: number | null;
  current_mean: number | null;
  mean_shift_pct: number | null;
}

interface CategoricalFeatureDrift {
  feature: string;
  data_sufficiency: string;
  severity: string;
  reference_count: number;
  current_count: number;
  tvd: number | null;
  max_share_delta_pct: number | null;
}

interface MissingRateCheck {
  feature: string;
  data_sufficiency: string;
  severity: string;
  reference_rate_pct: number | null;
  current_rate_pct: number | null;
  rate_delta_pp: number | null;
}

interface DriftReportResponse {
  checked_at: string;
  scope: {
    city_id: number | null;
    city_name: string;
    property_segment: string;
    engine_type: string;
  };
  monitored_model: {
    id: number;
    model_name: string;
    version: string;
    engine_type: string;
    status: string;
    training_data_origin: string;
    trained_at: string;
  } | null;
  available_models: Array<{
    id: number;
    model_name: string;
    version: string;
    engine_type: string;
    status: string;
  }>;
  overall_status: string;
  input_data_drift: {
    status: string;
    data_sufficiency: string;
    reference_period: { start: string; end: string } | null;
    current_period: { start: string; end: string } | null;
    reference_sample_size: number;
    current_sample_size: number;
    affected_features: string[];
    numerical_features: NumericFeatureDrift[];
    categorical_features: CategoricalFeatureDrift[];
    missing_and_invalid_rates: {
      missing_value_checks: MissingRateCheck[];
      quarantined_quality_checks: number;
      total_quality_checks: number;
      invalid_record_rate_pct: number;
    };
    is_synthetic_cohort: boolean;
  };
  prediction_drift: {
    status: string;
    data_sufficiency: string;
    reference_sample_size: number;
    current_sample_size: number;
    total_predictions_logged?: number;
    psi: number | null;
    ks_statistic: number | null;
    ks_p_value: number | null;
    reference_mean_predicted: number | null;
    current_mean_predicted: number | null;
    mean_shift_pct: number | null;
    unavailable_rate_pct: number;
    note: string;
  };
  model_performance_drift: {
    status: string;
    data_sufficiency: string;
    evaluation_sample_size: number;
    observation_period: { start: string; end: string } | null;
    current_metrics: {
      mae: number;
      rmse: number;
      mape: number;
      wape: number;
      interval_coverage: number;
      directional_accuracy: number | null;
    } | null;
    baseline_metrics: {
      mae: number | null;
      rmse: number | null;
      mape: number | null;
      interval_coverage: number | null;
      geography_scope: string | null;
    };
    rmse_change_pct: number | null;
    interval_coverage_delta_pp: number | null;
    note: string;
  };
  historical_drift_trends: Array<{
    evaluated_at: string | null;
    geography_scope: string | null;
    data_drift_psi: number;
    model_drift_status: string;
    mae: number;
    rmse: number;
  }>;
  retraining_recommendation: {
    recommended: boolean;
    action_status: string;
    auto_retrain_executed: boolean;
    auto_promotion_allowed: boolean;
    validation_gate_required: string;
    rationale: string[];
    recommended_investigations: string[];
  };
  drift_alerts: Array<{
    id: number;
    anomaly_type: string;
    severity: string;
    status: string;
    anomaly_score: number;
    explanation: string;
    detected_at: string;
  }>;
  provenance_and_freshness: {
    overall_data_trust_score: number | null;
    latest_observation_period: string | null;
    offline_or_adapter_sources: string[];
    methodology_change_warning: string;
    is_synthetic_demo: boolean;
  };
}

function statusBadge(status: string): { label: string; tone: "emerald" | "amber" | "rose" | "slate" | "sky" } {
  if (status === "normal") return { label: "NORMAL", tone: "emerald" };
  if (status === "warning") return { label: "WARNING", tone: "amber" };
  if (status === "critical") return { label: "CRITICAL", tone: "rose" };
  if (status === "unavailable") return { label: "MONITORING UNAVAILABLE", tone: "slate" };
  return { label: "INSUFFICIENT DATA", tone: "sky" };
}

export const DriftMonitoringPanel: React.FC<{
  user: AuthUser | null;
  geo?: GeoHierarchy | null;
}> = ({ user, geo = null }) => {
  const [internalGeo, setInternalGeo] = useState<GeoHierarchy | null>(geo);
  const activeGeo = geo || internalGeo;

  const [modelId, setModelId] = useState<string>("");
  const [cityId, setCityId] = useState<string>("");
  const [segment, setSegment] = useState<string>("");
  const [report, setReport] = useState<DriftReportResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [scanMsg, setScanMsg] = useState<string | null>(null);
  const [scanning, setScanning] = useState<boolean>(false);

  useEffect(() => {
    if (!geo && !internalGeo) {
      apiFetch<GeoHierarchy>("/market/states")
        .then(setInternalGeo)
        .catch(() => {});
    }
  }, [geo, internalGeo]);

  const fetchDrift = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams();
      if (modelId) params.set("model_id", modelId);
      if (cityId) params.set("city_id", cityId);
      if (segment) params.set("property_segment", segment);
      const q = params.toString() ? `?${params.toString()}` : "";
      const res = await apiFetch<DriftReportResponse>(`/system/model-drift${q}`);
      setReport(res);
    } catch (e) {
      setError((e as Error).message || "Failed to load model drift telemetry.");
    } finally {
      setLoading(false);
    }
  }, [modelId, cityId, segment]);

  useEffect(() => {
    void fetchDrift();
  }, [fetchDrift]);

  const runScan = async () => {
    setScanning(true);
    setScanMsg(null);
    try {
      const params = new URLSearchParams();
      if (modelId) params.set("model_id", modelId);
      if (cityId) params.set("city_id", cityId);
      if (segment) params.set("property_segment", segment);
      const q = params.toString() ? `?${params.toString()}` : "";
      const res = await apiFetch<{ alerts_created: number; alerts_deduplicated: number; overall_status: string }>(
        `/system/drift-scan${q}`,
        { method: "POST" }
      );
      setScanMsg(
        `Drift alert scan completed (status=${res.overall_status}): ${res.alerts_created} new alert(s), ${res.alerts_deduplicated} deduplicated.`
      );
      await fetchDrift();
    } catch (e) {
      setScanMsg(`Scan requires Analyst/Admin role: ${(e as Error).message}`);
    } finally {
      setScanning(false);
    }
  };

  const handleAlertStatus = async (alertId: number, status: "reviewed" | "dismissed") => {
    try {
      await apiFetch(`/system/drift-alerts/${alertId}`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      });
      await fetchDrift();
    } catch (e) {
      setScanMsg(`Alert update failed: ${(e as Error).message}`);
    }
  };

  if (loading && !report) {
    return <div className="text-xs text-slate-400 p-4 animate-pulse">Evaluating input, prediction &amp; performance drift...</div>;
  }

  if (error && !report) {
    return (
      <div role="alert" className="p-4 rounded-lg bg-rose-950/40 border border-rose-700 text-xs text-rose-200 flex items-center justify-between">
        <span>{error}</span>
        <button type="button" onClick={fetchDrift} className="px-3 py-1 rounded bg-rose-800 hover:bg-rose-700 text-white">
          Retry
        </button>
      </div>
    );
  }

  if (!report) return null;

  const ov = statusBadge(report.overall_status);
  const inp = report.input_data_drift;
  const pred = report.prediction_drift;
  const perf = report.model_performance_drift;
  const rec = report.retraining_recommendation;

  return (
    <div className="space-y-4 text-xs">
      {/* Scope Filters & Scan Trigger */}
      <div className="bg-navy-900 border border-slate-800 rounded-lg p-3 flex flex-wrap items-center justify-between gap-2.5">
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Drift monitored model"
            value={modelId}
            onChange={(e) => setModelId(e.target.value)}
            className="bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
          >
            <option value="">Active Production Model ({report.monitored_model?.model_name || "Default"})</option>
            {report.available_models.map((m) => (
              <option key={m.id} value={m.id}>
                {m.model_name} ({m.version})
              </option>
            ))}
          </select>

          <select
            aria-label="Drift city filter"
            value={cityId}
            onChange={(e) => setCityId(e.target.value)}
            className="bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
          >
            <option value="">All Tracked Cities</option>
            {activeGeo?.cities.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>

          <select
            aria-label="Drift segment filter"
            value={segment}
            onChange={(e) => setSegment(e.target.value)}
            className="bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
          >
            <option value="">All Property Segments</option>
            <option value="residential">Residential</option>
            <option value="commercial">Commercial</option>
          </select>
        </div>

        <button
          type="button"
          onClick={runScan}
          disabled={scanning || !user || !["analyst", "admin"].includes(user.role)}
          className="px-3 py-1.5 rounded bg-teal-600 hover:bg-teal-500 disabled:opacity-40 text-white font-medium flex items-center gap-1.5"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${scanning ? "animate-spin" : ""}`} />
          {scanning ? "Scanning..." : "Run Drift Alert Scan"}
        </button>
      </div>

      {scanMsg && <div className="p-2.5 rounded bg-navy-900 border border-teal-800/60 text-teal-200">{scanMsg}</div>}

      {/* 4 Independent Drift Pillars */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="bg-navy-900 border border-slate-800 rounded-lg p-3.5 space-y-1">
          <div className="flex items-center justify-between">
            <span className="text-[11px] text-slate-400">Overall Monitoring</span>
            <Badge label={ov.label} tone={ov.tone} />
          </div>
          <div className="font-semibold text-slate-100 text-sm truncate">
            {report.monitored_model?.model_name || "No model"}
          </div>
          <div className="text-[11px] text-slate-400 font-mono">
            {report.monitored_model?.version || "—"} • {report.scope.city_name}
          </div>
        </div>

        <div className="bg-navy-900 border border-slate-800 rounded-lg p-3.5 space-y-1">
          <div className="flex items-center justify-between">
            <span className="text-[11px] text-slate-400">Input Data Drift</span>
            <Badge label={statusBadge(inp.status).label} tone={statusBadge(inp.status).tone} />
          </div>
          <div className="font-mono text-sm font-semibold text-slate-100">
            n={inp.reference_sample_size} ref vs {inp.current_sample_size} cur
          </div>
          <div className="text-[11px] text-slate-400">
            {inp.affected_features.length > 0 ? `Shifted: ${inp.affected_features.join(", ")}` : "Features within PSI/KS limits"}
          </div>
        </div>

        <div className="bg-navy-900 border border-slate-800 rounded-lg p-3.5 space-y-1">
          <div className="flex items-center justify-between">
            <span className="text-[11px] text-slate-400">Prediction Drift</span>
            <Badge label={statusBadge(pred.status).label} tone={statusBadge(pred.status).tone} />
          </div>
          <div className="font-mono text-sm font-semibold text-slate-100">
            {pred.psi != null ? `PSI ${pred.psi} (${pred.mean_shift_pct}% shift)` : `${pred.total_predictions_logged ?? 0} logged`}
          </div>
          <div className="text-[11px] text-slate-400 truncate" title={pred.note}>
            Unavailable rate: {pred.unavailable_rate_pct}%
          </div>
        </div>

        <div className="bg-navy-900 border border-slate-800 rounded-lg p-3.5 space-y-1">
          <div className="flex items-center justify-between">
            <span className="text-[11px] text-slate-400">Performance Drift</span>
            <Badge label={statusBadge(perf.status).label} tone={statusBadge(perf.status).tone} />
          </div>
          <div className="font-mono text-sm font-semibold text-slate-100">
            {perf.current_metrics ? `RMSE ₹${perf.current_metrics.rmse} (${perf.rmse_change_pct ?? 0}%)` : `0/${perf.evaluation_sample_size === 0 ? 5 : 5} outcomes`}
          </div>
          <div className="text-[11px] text-slate-400">
            {perf.current_metrics ? `MAE ₹${perf.current_metrics.mae}` : "Holdout never treated as prod"}
          </div>
        </div>
      </div>

      {/* Input Feature Drift Tables */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-7 bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-100 flex items-center gap-1.5">
              <Activity className="w-4 h-4 text-teal-400" /> Numerical &amp; Missingness Input Feature Drift
            </h3>
            {inp.reference_period && inp.current_period && (
              <span className="text-[10px] font-mono text-slate-400">
                Ref {inp.reference_period.start}..{inp.reference_period.end} vs Cur {inp.current_period.start}..{inp.current_period.end}
              </span>
            )}
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-800 text-[11px] text-slate-400">
                  <th className="py-1.5 pr-2">Feature</th>
                  <th className="py-1.5 pr-2">PSI</th>
                  <th className="py-1.5 pr-2">KS (p)</th>
                  <th className="py-1.5 pr-2">Mean Shift</th>
                  <th className="py-1.5">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {inp.numerical_features.map((f) => {
                  const st = statusBadge(f.severity);
                  return (
                    <tr key={f.feature}>
                      <td className="py-1.5 pr-2 font-mono text-slate-200">{f.feature}</td>
                      <td className="py-1.5 pr-2 font-mono">{f.psi ?? "—"}</td>
                      <td className="py-1.5 pr-2 font-mono">
                        {f.ks_statistic != null ? `${f.ks_statistic} (${f.ks_p_value})` : "—"}
                      </td>
                      <td className="py-1.5 pr-2 font-mono">
                        {f.mean_shift_pct != null ? `${f.mean_shift_pct > 0 ? "+" : ""}${f.mean_shift_pct}%` : "—"}
                      </td>
                      <td className="py-1.5">
                        <Badge label={st.label} tone={st.tone} />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-2 border-t border-slate-800">
            {inp.categorical_features.map((cf) => (
              <div key={cf.feature} className="p-2 rounded bg-navy-950 border border-slate-800 flex items-center justify-between">
                <div>
                  <div className="font-mono text-slate-200">{cf.feature}</div>
                  <div className="text-[10px] text-slate-400">
                    TVD: {cf.tvd ?? "N/A"} • Max Δ: {cf.max_share_delta_pct != null ? `${cf.max_share_delta_pct}pp` : "N/A"}
                  </div>
                </div>
                <Badge label={statusBadge(cf.severity).label} tone={statusBadge(cf.severity).tone} />
              </div>
            ))}
          </div>

          <div className="p-2 rounded bg-navy-950/70 border border-slate-800 text-[11px] text-slate-300 flex flex-wrap justify-between gap-2">
            <span>
              Missingness ({inp.missing_and_invalid_rates.missing_value_checks[0]?.feature}):{" "}
              {inp.missing_and_invalid_rates.missing_value_checks[0]?.current_rate_pct ?? "—"}%
            </span>
            <span>
              Quarantined Data Quality Rate: {inp.missing_and_invalid_rates.invalid_record_rate_pct}% (
              {inp.missing_and_invalid_rates.quarantined_quality_checks}/{inp.missing_and_invalid_rates.total_quality_checks})
            </span>
          </div>
        </div>

        {/* Performance Drift vs Baseline & Historical Drift Chart */}
        <div className="lg:col-span-5 space-y-4">
          <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-2">
            <h3 className="text-sm font-semibold text-slate-100">Production Outcome Performance Drift</h3>
            {perf.status === "unavailable" ? (
              <div className="p-2.5 rounded bg-navy-950 border border-slate-800 text-amber-200/90 flex items-start gap-2">
                <Info className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                <div>
                  <div className="font-semibold">Actual Outcome Monitoring Unavailable</div>
                  <div className="text-[11px] text-slate-400 mt-0.5">{perf.note}</div>
                </div>
              </div>
            ) : (
              <div className="grid grid-cols-2 gap-2">
                <div className="p-2 rounded bg-navy-950 border border-slate-800">
                  <div className="text-[10px] text-slate-400">Current Actual MAE / RMSE</div>
                  <div className="font-mono text-slate-100">
                    ₹{perf.current_metrics?.mae} / ₹{perf.current_metrics?.rmse}
                  </div>
                </div>
                <div className="p-2 rounded bg-navy-950 border border-slate-800">
                  <div className="text-[10px] text-slate-400">Baseline Holdout MAE / RMSE</div>
                  <div className="font-mono text-slate-300">
                    ₹{perf.baseline_metrics.mae ?? "—"} / ₹{perf.baseline_metrics.rmse ?? "—"}
                  </div>
                </div>
                <div className="p-2 rounded bg-navy-950 border border-slate-800">
                  <div className="text-[10px] text-slate-400">Interval Coverage</div>
                  <div className="font-mono text-slate-100">
                    {perf.current_metrics ? `${(perf.current_metrics.interval_coverage * 100).toFixed(1)}%` : "—"} (Δ{" "}
                    {perf.interval_coverage_delta_pp ?? "—"}pp)
                  </div>
                </div>
                <div className="p-2 rounded bg-navy-950 border border-slate-800">
                  <div className="text-[10px] text-slate-400">Outcomes Matched</div>
                  <div className="font-mono text-teal-300">{perf.evaluation_sample_size}</div>
                </div>
              </div>
            )}
          </div>

          <div className="bg-navy-900 border border-slate-800 rounded-lg p-4">
            <h3 className="text-sm font-semibold text-slate-100 mb-2">Historical PSI Snapshot Trend</h3>
            {report.historical_drift_trends.length === 0 ? (
              <div className="text-slate-400">No historical evaluation snapshots recorded for selected model.</div>
            ) : (
              <div className="h-36">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={report.historical_drift_trends}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="geography_scope" tick={{ fill: "#94a3b8", fontSize: 9 }} hide />
                    <YAxis tick={{ fill: "#94a3b8", fontSize: 10 }} />
                    <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#1e293b", fontSize: 10 }} />
                    <Bar dataKey="data_drift_psi" name="PSI" fill="#14b8a6" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Retraining Recommendation Guardrail & Active Alerts */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-6 bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-100 flex items-center gap-1.5">
              <ShieldCheck className="w-4 h-4 text-teal-400" /> Retraining Recommendation Guardrails
            </h3>
            <div className="flex items-center gap-1.5">
              <Badge label={rec.recommended ? "RETRAINING CANDIDATE" : "RETAIN MODEL"} tone={rec.recommended ? "amber" : "emerald"} />
              <Badge label="NO AUTO-PROMOTION" tone="sky" />
            </div>
          </div>

          <div className="space-y-1 text-slate-300">
            {rec.rationale.map((r, i) => (
              <div key={i}>• {r}</div>
            ))}
          </div>
          <div className="p-2.5 rounded bg-navy-950 border border-slate-800 space-y-1">
            <div className="text-[11px] font-semibold text-slate-200">Recommended Investigations</div>
            {rec.recommended_investigations.map((inv, i) => (
              <div key={i} className="text-[11px] text-slate-400">
                {i + 1}. {inv}
              </div>
            ))}
          </div>
          <div className="text-[10px] text-amber-300/90">
            • {report.provenance_and_freshness.methodology_change_warning}
          </div>
        </div>

        <div className="lg:col-span-6 bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-2.5">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-100 flex items-center gap-1.5">
              <BellRing className="w-4 h-4 text-amber-400" /> Deduplicated Drift Alerts ({report.drift_alerts.length})
            </h3>
            <span className="text-[11px] text-slate-400">Trust Score: {report.provenance_and_freshness.overall_data_trust_score ?? "—"}</span>
          </div>

          {report.drift_alerts.length === 0 ? (
            <div className="p-3 rounded bg-navy-950 border border-slate-800 text-slate-400 flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-400" />
              No open drift alerts recorded for current scope.
            </div>
          ) : (
            <div className="space-y-2 max-h-56 overflow-y-auto">
              {report.drift_alerts.map((al) => (
                <div key={al.id} className="p-2.5 rounded bg-navy-950 border border-slate-800 space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-slate-200 flex items-center gap-1">
                      <ShieldAlert className="w-3.5 h-3.5 text-amber-400" /> {al.anomaly_type}
                    </span>
                    <div className="flex items-center gap-1.5">
                      <Badge label={al.severity} tone={statusBadge(al.severity).tone} />
                      <Badge label={al.status} tone={al.status === "open" ? "rose" : "slate"} />
                    </div>
                  </div>
                  <div className="text-[11px] text-slate-300">{al.explanation}</div>
                  {al.status === "open" && user && ["analyst", "admin"].includes(user.role) && (
                    <div className="flex gap-2 pt-1">
                      <button
                        type="button"
                        onClick={() => handleAlertStatus(al.id, "reviewed")}
                        className="px-2 py-0.5 rounded bg-teal-600/20 border border-teal-500/50 text-teal-200 text-[10px]"
                      >
                        Acknowledge
                      </button>
                      <button
                        type="button"
                        onClick={() => handleAlertStatus(al.id, "dismissed")}
                        className="px-2 py-0.5 rounded bg-navy-900 border border-slate-700 text-slate-400 text-[10px]"
                      >
                        Dismiss
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
