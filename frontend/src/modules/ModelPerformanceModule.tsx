import React, { useEffect, useState } from "react";
import { Play } from "lucide-react";
import { apiFetch, formatPSF } from "../api/client";
import { Badge } from "../components/Badge";
import { AuthUser } from "../types/api";

interface ModelHealthResponse {
  total_registered_models: number;
  mlflow_tracking_uri: string;
  mlflow_experiment_name: string;
  models: Array<{
    id: number;
    model_name: string;
    engine_type: string;
    algorithm: string;
    version: string;
    status: string;
    training_data_origin: string;
    training_rows: number;
    trained_at: string;
    mlflow_run_id: string | null;
    limitations: string;
    evaluation: {
      geography_scope: string | null;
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
    };
  }>;
}

export const ModelPerformanceModule: React.FC<{ user: AuthUser | null }> = ({ user }) => {
  const [data, setData] = useState<ModelHealthResponse | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [training, setTraining] = useState(false);

  const load = () => {
    apiFetch<ModelHealthResponse>("/system/model-health").then(setData).catch(() => {});
  };

  useEffect(load, []);

  const retrain = async () => {
    setTraining(true);
    setMsg(null);
    try {
      const res = await apiFetch<{ promoted_model: string }>("/system/train", { method: "POST" });
      setMsg(`Training completed. Promoted validated model: ${res.promoted_model}`);
      load();
    } catch (e) {
      setMsg(`Training requires Admin role: ${(e as Error).message}`);
    } finally {
      setTraining(false);
    }
  };

  if (!data) return <div className="text-xs text-slate-400 p-4">Loading MLflow model evaluations...</div>;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-50">Model Performance & Drift (Engine D)</h1>
          <p className="text-xs text-slate-400">
            MLflow Experiment: <span className="font-mono text-slate-300">{data.mlflow_experiment_name}</span> • Chronological holdout & PSI drift tracking
          </p>
        </div>
        <button
          onClick={retrain}
          disabled={training || user?.role !== "admin"}
          className="px-3 py-1.5 rounded bg-teal-600 hover:bg-teal-500 disabled:opacity-40 text-xs font-medium text-white flex items-center gap-1.5"
        >
          <Play className="w-3.5 h-3.5" /> {training ? "Training..." : "Retrain Valuation Suite"}
        </button>
      </div>

      {msg && <div className="p-2.5 rounded bg-navy-900 border border-slate-800 text-xs text-teal-300">{msg}</div>}

      <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 overflow-x-auto">
        <table className="w-full text-xs text-left">
          <thead className="text-slate-400 border-b border-slate-800">
            <tr>
              <th className="py-2 pr-3">Model</th>
              <th className="py-2 pr-3">Engine</th>
              <th className="py-2 pr-3">Status</th>
              <th className="py-2 pr-3 text-right">MAE</th>
              <th className="py-2 pr-3 text-right">RMSE</th>
              <th className="py-2 pr-3 text-right">MAPE</th>
              <th className="py-2 pr-3 text-right">R²</th>
              <th className="py-2 pr-3 text-right">Coverage</th>
              <th className="py-2 pr-3 text-right">PSI Drift</th>
              <th className="py-2">Origin</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/60">
            {data.models.map((m) => (
              <tr key={m.id}>
                <td className="py-2.5 pr-3">
                  <div className="font-semibold text-slate-100">{m.model_name}</div>
                  <div className="text-[11px] text-slate-500 font-mono">{m.version}</div>
                </td>
                <td className="py-2.5 pr-3 text-slate-300">{m.engine_type}</td>
                <td className="py-2.5 pr-3">
                  <Badge label={m.status.toUpperCase()} tone={m.status === "production" ? "emerald" : m.status === "validated" ? "teal" : "slate"} />
                </td>
                <td className="py-2.5 pr-3 text-right font-mono tabular-nums">{formatPSF(m.evaluation.mae)}</td>
                <td className="py-2.5 pr-3 text-right font-mono tabular-nums">{formatPSF(m.evaluation.rmse)}</td>
                <td className="py-2.5 pr-3 text-right font-mono tabular-nums">{m.evaluation.mape ?? "—"}%</td>
                <td className="py-2.5 pr-3 text-right font-mono tabular-nums">{m.evaluation.r2_score ?? "—"}</td>
                <td className="py-2.5 pr-3 text-right font-mono tabular-nums">
                  {m.evaluation.interval_coverage != null ? `${Math.round(m.evaluation.interval_coverage * 100)}%` : "—"}
                </td>
                <td className="py-2.5 pr-3 text-right font-mono tabular-nums">
                  {m.evaluation.data_drift_psi} ({m.evaluation.model_drift_status})
                </td>
                <td className="py-2.5">
                  <Badge label={m.training_data_origin.toUpperCase()} tone={m.training_data_origin === "synthetic_demo" ? "amber" : "emerald"} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
