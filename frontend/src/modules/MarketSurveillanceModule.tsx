import React, { useEffect, useState } from "react";
import { ShieldAlert, RefreshCw } from "lucide-react";
import { apiFetch } from "../api/client";
import { Badge } from "../components/Badge";
import { AuthUser } from "../types/api";

interface AnomalyItem {
  id: number;
  locality_name: string | null;
  city_name: string | null;
  anomaly_type: string;
  anomaly_category: string;
  severity: string;
  detector_name: string;
  anomaly_score: number;
  explanation: string;
  evidence: Record<string, unknown>;
  status: string;
  detected_at: string;
}

export const MarketSurveillanceModule: React.FC<{ user: AuthUser | null }> = ({ user }) => {
  const [category, setCategory] = useState("");
  const [items, setItems] = useState<AnomalyItem[]>([]);
  const [summary, setSummary] = useState<{ market_shift: number; data_quality: number }>({ market_shift: 0, data_quality: 0 });
  const [selected, setSelected] = useState<AnomalyItem | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const load = () => {
    const q = category ? `?category=${category}` : "";
    apiFetch<{ items: AnomalyItem[]; summary: typeof summary }>(`/surveillance/anomalies${q}`).then((res) => {
      setItems(res.items);
      setSummary(res.summary);
      if (!selected && res.items.length > 0) setSelected(res.items[0]);
    });
  };

  useEffect(load, [category]);

  const runScan = async () => {
    setStatusMsg(null);
    try {
      const res = await apiFetch<{ total_detected: number }>("/system/anomaly-scan", { method: "POST" });
      setStatusMsg(`Scan complete: ${res.total_detected} anomalies flagged.`);
      load();
    } catch (e) {
      setStatusMsg(`Action requires Analyst/Admin sign-in: ${(e as Error).message}`);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-50">Market Surveillance (Engine C)</h1>
          <p className="text-xs text-slate-400">
            Isolation Forest, change-point thresholds & duplicate detectors separating genuine market shifts from data-quality issues
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="bg-navy-900 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-slate-100"
          >
            <option value="">All Categories ({summary.market_shift + summary.data_quality})</option>
            <option value="market_shift">Market Shifts ({summary.market_shift})</option>
            <option value="data_quality">Data Quality ({summary.data_quality})</option>
          </select>
          <button
            onClick={runScan}
            disabled={!user || user.role === "viewer"}
            className="px-3 py-1.5 rounded bg-teal-600 hover:bg-teal-500 disabled:opacity-40 text-xs font-medium text-white flex items-center gap-1.5"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Run Scan
          </button>
        </div>
      </div>

      {statusMsg && <div className="text-xs text-teal-300 bg-navy-900 border border-slate-800 rounded p-2.5">{statusMsg}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-7 bg-navy-900 border border-slate-800 rounded-lg divide-y divide-slate-800/70 max-h-[480px] overflow-y-auto">
          {items.map((a) => (
            <button
              key={a.id}
              onClick={() => setSelected(a)}
              className={`w-full text-left p-3.5 hover:bg-navy-850 transition ${selected?.id === a.id ? "bg-navy-850 border-l-2 border-teal-400" : ""}`}
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <ShieldAlert className="w-4 h-4 text-amber-400" />
                  <span className="text-xs font-semibold text-slate-100">{a.anomaly_type.replace(/_/g, " ")}</span>
                </div>
                <div className="flex items-center gap-1.5">
                  <Badge label={a.anomaly_category} tone={a.anomaly_category === "market_shift" ? "teal" : "amber"} />
                  <Badge label={a.severity.toUpperCase()} tone={a.severity === "high" ? "rose" : "slate"} />
                </div>
              </div>
              <p className="text-xs text-slate-300 mt-1.5">{a.explanation}</p>
              <div className="text-[11px] text-slate-500 mt-1">
                {a.locality_name || "Region"}, {a.city_name || "NCR"} • Detector: {a.detector_name}
              </div>
            </button>
          ))}
        </div>

        <div className="lg:col-span-5 bg-navy-900 border border-slate-800 rounded-lg p-4 text-xs space-y-3">
          <h2 className="text-sm font-semibold text-slate-100">Anomaly Inspection & Evidence</h2>
          {selected ? (
            <>
              <div className="text-slate-300">{selected.explanation}</div>
              <div className="grid grid-cols-2 gap-2 pt-2 border-t border-slate-800">
                <div>Detector: <span className="font-mono text-teal-300">{selected.detector_name}</span></div>
                <div>Score: <span className="font-mono">{selected.anomaly_score}</span></div>
                <div>Category: <span className="font-mono">{selected.anomaly_category}</span></div>
                <div>Status: <span className="font-mono">{selected.status}</span></div>
              </div>
              <div>
                <div className="text-[11px] text-slate-400 mb-1">Raw Evidence Payload</div>
                <pre className="p-2.5 rounded bg-navy-950 border border-slate-800 font-mono text-[11px] text-slate-300 overflow-x-auto">
                  {JSON.stringify(selected.evidence, null, 2)}
                </pre>
              </div>
            </>
          ) : (
            <p className="text-slate-400">Select a flagged anomaly to inspect detector reasoning.</p>
          )}
        </div>
      </div>
    </div>
  );
};
