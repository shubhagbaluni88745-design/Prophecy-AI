import React, { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { apiFetch } from "../api/client";
import { Badge } from "../components/Badge";
import { StatCard } from "../components/StatCard";
import { AuthUser } from "../types/api";

interface DataHealthResponse {
  inventory: {
    total_listings: number;
    synthetic_listings: number;
    real_listings: number;
    total_transactions: number;
    total_market_observations: number;
    quarantined_records_logged: number;
  };
  sources: Array<{
    id: number;
    name: string;
    slug: string;
    category: string;
    base_url: string;
    connection_status: string;
    auth_required: boolean;
    is_configured: boolean;
    robots_respected: boolean;
    license_notes: string;
    last_checked_at: string | null;
    last_error: string | null;
  }>;
  recent_ingestion_runs: Array<{
    id: number;
    source_name: string;
    status: string;
    started_at: string;
    records_fetched: number;
    records_accepted: number;
    records_quarantined: number;
    records_deduplicated: number;
    error_message: string | null;
  }>;
  quarantined_records: Array<{
    id: number;
    record_ref: string | null;
    check_name: string;
    severity: string;
    details: string;
    created_at: string;
  }>;
}

export const DataReliabilityModule: React.FC<{ user: AuthUser | null }> = ({ user }) => {
  const [data, setData] = useState<DataHealthResponse | null>(null);
  const [syncMsg, setSyncMsg] = useState<string | null>(null);

  const load = () => {
    apiFetch<DataHealthResponse>("/system/data-health").then(setData).catch(() => {});
  };

  useEffect(load, []);

  const triggerSync = async () => {
    setSyncMsg("Running external connector health & RSS sync...");
    try {
      await apiFetch("/system/sync", { method: "POST" });
      setSyncMsg("Connector sync completed and logged in ingestion runs.");
      load();
    } catch (e) {
      setSyncMsg(`Sync requires Analyst/Admin role: ${(e as Error).message}`);
    }
  };

  if (!data) return <div className="text-xs text-slate-400 p-4">Loading data reliability telemetry...</div>;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-50">Data Reliability & Provenance</h1>
          <p className="text-xs text-slate-400">
            Honest external connector status, synthetic vs real record separation, and quarantined quality violations
          </p>
        </div>
        <button
          onClick={triggerSync}
          disabled={!user || user.role === "viewer"}
          className="px-3 py-1.5 rounded bg-teal-600 hover:bg-teal-500 disabled:opacity-40 text-xs font-medium text-white flex items-center gap-1.5"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Sync Connectors
        </button>
      </div>

      {syncMsg && <div className="p-2.5 rounded bg-navy-900 border border-slate-800 text-xs text-teal-300">{syncMsg}</div>}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard title="Real Observed Listings" value={data.inventory.real_listings} subtitle="Verified live partner/public rows" />
        <StatCard title="Synthetic Demo Listings" value={data.inventory.synthetic_listings} subtitle="Strictly labeled is_synthetic=true" />
        <StatCard title="Registered Transactions" value={data.inventory.total_transactions} subtitle="Separated from asking prices" />
        <StatCard title="Quarantined Records" value={data.inventory.quarantined_records_logged} subtitle="Rejected by pipeline validation" />
      </div>

      <div className="bg-navy-900 border border-slate-800 rounded-lg p-4">
        <h2 className="text-sm font-semibold text-slate-100 mb-3">External Source Connectors</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="text-slate-400 border-b border-slate-800">
              <tr>
                <th className="py-2 pr-3">Source</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2 pr-3">Auth</th>
                <th className="py-2">Notes / Diagnostics</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {data.sources.map((s) => (
                <tr key={s.id}>
                  <td className="py-2.5 pr-3 font-medium text-slate-200">{s.name}</td>
                  <td className="py-2.5 pr-3">
                    <Badge
                      label={s.connection_status.toUpperCase()}
                      tone={s.connection_status === "connected" ? "emerald" : s.connection_status === "demonstration_mode" ? "amber" : "slate"}
                    />
                  </td>
                  <td className="py-2.5 pr-3 text-slate-400">{s.auth_required ? "Key Required" : "Public / Adapter"}</td>
                  <td className="py-2.5 text-slate-400">{s.last_error || s.license_notes}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-navy-900 border border-slate-800 rounded-lg p-4">
          <h2 className="text-sm font-semibold text-slate-100 mb-3">Quarantined Records (Pipeline Quality Checks)</h2>
          <div className="space-y-2 text-xs">
            {data.quarantined_records.map((q) => (
              <div key={q.id} className="p-2.5 rounded bg-navy-950 border border-slate-800">
                <div className="flex justify-between">
                  <span className="font-mono text-rose-300">{q.check_name}</span>
                  <span className="text-slate-500">{q.record_ref}</span>
                </div>
                <div className="text-slate-300 mt-1">{q.details}</div>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-navy-900 border border-slate-800 rounded-lg p-4">
          <h2 className="text-sm font-semibold text-slate-100 mb-3">Recent Ingestion Runs</h2>
          <div className="space-y-2 text-xs">
            {data.recent_ingestion_runs.map((r) => (
              <div key={r.id} className="p-2.5 rounded bg-navy-950 border border-slate-800 flex justify-between gap-2">
                <div>
                  <div className="font-medium text-slate-200">{r.source_name}</div>
                  <div className="text-[11px] text-slate-400">
                    Fetched {r.records_fetched} • Accepted {r.records_accepted} • Quarantined {r.records_quarantined} • Deduped {r.records_deduplicated}
                  </div>
                </div>
                <Badge label={r.status} tone={r.status === "completed" ? "emerald" : "slate"} />
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
