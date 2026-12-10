import React, { useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Activity, Bell, Database, MapPin } from "lucide-react";
import { apiFetch, formatPSF } from "../api/client";
import { Badge, OriginBadge } from "../components/Badge";
import { StatCard } from "../components/StatCard";

interface OverviewResponse {
  kpis: {
    tracked_localities: number;
    pilot_ncr_localities: number;
    verified_live_sources: number;
    configured_sources_total: number;
    registered_external_connectors: number;
    active_alerts: number;
    unread_notifications: number;
    latest_data_collection_at: string | null;
    demonstration_mode: boolean;
  };
  national_indicators: Array<{
    name: string;
    code: string;
    value: number;
    unit: string;
    period_date: string;
    is_synthetic: boolean;
    data_origin: string;
  }>;
  city_indices: Array<{
    city: string;
    index_name: string;
    series: string;
    period_date: string;
    index_value: number;
    yoy_change_pct: number | null;
    base_period: string;
    is_synthetic: boolean;
    data_origin: string;
  }>;
  historical_trend: Array<{
    period_date: string;
    asking_price_psf: number | null;
    registered_txn_psf: number | null;
    is_synthetic: boolean;
  }>;
  recent_observations: Array<{
    id: number;
    city: string;
    locality: string;
    observation_type: string;
    period_date: string;
    median_price_sqft_inr: number;
    yoy_change_pct: number | null;
    qoq_change_pct: number | null;
    is_synthetic: boolean;
    data_origin: string;
  }>;
  recent_ai_summaries: Array<{
    id: number;
    query: string;
    intent: string;
    data_freshness: string;
    created_at: string;
  }>;
}

export const OverviewModule: React.FC = () => {
  const [data, setData] = useState<OverviewResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<OverviewResponse>("/market/overview")
      .then(setData)
      .catch((e) => setError(e.message));
  }, []);

  if (error) {
    return <div className="p-4 rounded-lg bg-rose-950/40 border border-rose-800 text-rose-200 text-sm">Failed to load overview: {error}</div>;
  }
  if (!data) {
    return <div className="text-sm text-slate-400 animate-pulse p-4">Loading PROPHECY AI overview metrics from backend...</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-50">India Market Overview</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Pilot geography: Delhi NCR • Latest collection:{" "}
            <span className="font-mono text-slate-300">
              {data.kpis.latest_data_collection_at
                ? new Date(data.kpis.latest_data_collection_at).toLocaleString()
                : "Unavailable"}
            </span>
          </p>
        </div>
        {data.kpis.demonstration_mode && (
          <Badge label="DEMONSTRATION DATA ACTIVE (SEPARATED FROM LIVE)" tone="amber" />
        )}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <StatCard
          title="Tracked Localities"
          value={data.kpis.tracked_localities}
          subtitle={`${data.kpis.pilot_ncr_localities} Delhi NCR pilot • ${data.kpis.tracked_localities - data.kpis.pilot_ncr_localities} expansion`}
          icon={<MapPin className="w-4 h-4" />}
        />
        <StatCard
          title="Verified Live Sources"
          value={`${data.kpis.verified_live_sources} / ${data.kpis.registered_external_connectors}`}
          subtitle={`${data.kpis.configured_sources_total} configured (incl. demo engine)`}
          badge={<Badge label={data.kpis.verified_live_sources > 0 ? "LIVE" : "ADAPTERS"} tone={data.kpis.verified_live_sources > 0 ? "emerald" : "slate"} />}
          icon={<Database className="w-4 h-4" />}
        />
        <StatCard
          title="Active Alerts"
          value={data.kpis.active_alerts}
          subtitle={`${data.kpis.unread_notifications} unread notifications`}
          badge={data.kpis.unread_notifications > 0 ? <Badge label="ACTION" tone="amber" /> : undefined}
          icon={<Bell className="w-4 h-4" />}
        />
        <StatCard
          title="Macro Reference"
          value={
            data.national_indicators[0]
              ? `${data.national_indicators[0].value}${data.national_indicators[0].unit}`
              : "—"
          }
          subtitle={data.national_indicators[0]?.name || "No macro series"}
          badge={<OriginBadge origin={data.national_indicators[0]?.data_origin} isSynthetic={data.national_indicators[0]?.is_synthetic} />}
          icon={<Activity className="w-4 h-4" />}
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 bg-navy-900 border border-slate-800/90 rounded-lg p-4">
          <div className="flex items-center justify-between mb-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-100">
                Delhi NCR Pilot Aggregate: Asking vs Registered Transaction Prices (₹/sqft)
              </h2>
              <p className="text-xs text-slate-400">
                Asking prices and registered transaction benchmarks plotted separately
              </p>
            </div>
            <OriginBadge isSynthetic={data.historical_trend[0]?.is_synthetic} origin="synthetic_demo" />
          </div>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data.historical_trend}>
                <defs>
                  <linearGradient id="askGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#14b8a6" stopOpacity={0.25} />
                    <stop offset="95%" stopColor="#14b8a6" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="period_date" tick={{ fill: "#94a3b8", fontSize: 11 }} tickFormatter={(v) => v.slice(0, 7)} />
                <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} domain={["auto", "auto"]} />
                <Tooltip
                  contentStyle={{ backgroundColor: "#0f172a", borderColor: "#1e293b", fontSize: 12 }}
                  formatter={(v: number) => [formatPSF(v), ""]}
                />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Area
                  type="monotone"
                  dataKey="asking_price_psf"
                  name="Asking Price (₹/sqft)"
                  stroke="#14b8a6"
                  fill="url(#askGrad)"
                  strokeWidth={2}
                />
                <Area
                  type="monotone"
                  dataKey="registered_txn_psf"
                  name="Registered Txn (₹/sqft)"
                  stroke="#38bdf8"
                  fill="transparent"
                  strokeWidth={2}
                  strokeDasharray="4 4"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-navy-900 border border-slate-800/90 rounded-lg p-4 flex flex-col">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-slate-100">City Reference Indices</h2>
            <OriginBadge origin="synthetic_demo" isSynthetic />
          </div>
          <div className="space-y-2.5 flex-1 overflow-auto">
            {data.city_indices.map((idx) => (
              <div key={idx.series} className="p-2.5 rounded bg-navy-950/80 border border-slate-800/80 flex items-center justify-between">
                <div>
                  <div className="text-sm font-medium text-slate-100">{idx.city}</div>
                  <div className="text-[11px] text-slate-400">{idx.period_date} • {idx.base_period}</div>
                </div>
                <div className="text-right">
                  <div className="text-sm font-mono font-semibold text-teal-300 tabular-nums">{idx.index_value.toFixed(1)}</div>
                  {idx.yoy_change_pct !== null && (
                    <div className="text-[11px] text-emerald-400 tabular-nums">+{idx.yoy_change_pct}% YoY</div>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-navy-900 border border-slate-800/90 rounded-lg p-4">
          <h2 className="text-sm font-semibold text-slate-100 mb-3">Recent Market Observations</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-2 pr-2">Locality</th>
                  <th className="py-2 pr-2">Period</th>
                  <th className="py-2 pr-2">Type</th>
                  <th className="py-2 pr-2 text-right">Median</th>
                  <th className="py-2 pr-2 text-right">YoY</th>
                  <th className="py-2 text-right">Origin</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {data.recent_observations.slice(0, 8).map((o) => (
                  <tr key={o.id}>
                    <td className="py-2 pr-2 font-medium text-slate-200">{o.locality}, {o.city}</td>
                    <td className="py-2 pr-2 font-mono text-slate-400">{o.period_date}</td>
                    <td className="py-2 pr-2 text-slate-400">{o.observation_type.replace("_", " ")}</td>
                    <td className="py-2 pr-2 text-right font-mono tabular-nums text-slate-100">{formatPSF(o.median_price_sqft_inr)}</td>
                    <td className="py-2 pr-2 text-right font-mono tabular-nums text-teal-300">
                      {o.yoy_change_pct != null ? `${o.yoy_change_pct > 0 ? "+" : ""}${o.yoy_change_pct}%` : "—"}
                    </td>
                    <td className="py-2 text-right">
                      <OriginBadge origin={o.data_origin} isSynthetic={o.is_synthetic} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="bg-navy-900 border border-slate-800/90 rounded-lg p-4">
          <h2 className="text-sm font-semibold text-slate-100 mb-3">Recent AI Research Summaries</h2>
          {data.recent_ai_summaries.length === 0 ? (
            <div className="text-xs text-slate-400 py-8 text-center border border-dashed border-slate-800 rounded">
              No AI Research queries recorded yet. Ask a question in the AI Research Assistant module.
            </div>
          ) : (
            <div className="space-y-2.5">
              {data.recent_ai_summaries.map((ai) => (
                <div key={ai.id} className="p-3 rounded bg-navy-950/70 border border-slate-800">
                  <div className="flex items-center justify-between gap-2">
                    <Badge label={ai.intent} tone="teal" />
                    <span className="text-[11px] text-slate-500">{new Date(ai.created_at).toLocaleString()}</span>
                  </div>
                  <div className="text-xs font-medium text-slate-200 mt-1.5">{ai.query}</div>
                  <div className="text-[11px] text-slate-400 mt-1">{ai.data_freshness}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
