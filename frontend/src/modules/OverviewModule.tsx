import React, { useEffect, useMemo, useState } from "react";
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
import {
  Activity,
  ArrowRight,
  Bell,
  Bookmark,
  Compass,
  Cpu,
  Database,
  FileText,
  FlaskConical,
  MapPin,
  Search,
  Star,
  Trash2,
} from "lucide-react";
import { apiFetch, formatPSF } from "../api/client";
import { AvailabilityBadge, Badge, OriginBadge } from "../components/Badge";
import { StatCard } from "../components/StatCard";
import type {
  AuthUser,
  GeoHierarchy,
  NavigateScope,
  NavModule,
  SavedReportSummary,
  SavedSearchItem,
  UserPreferences,
  WatchlistItem,
} from "../types/api";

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
  data_separation?: {
    official_aggregate_indicators: number;
    verified_property_listings: number;
    verified_transactions: number;
    verified_market_observations: number;
    verified_rental_observations: number;
    synthetic_demo_rows: number;
    quarantined_rows: number;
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
    city_id?: number;
    locality_id?: number;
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

interface OverviewContextResponse {
  authenticated: boolean;
  platform_health: {
    total_cities: number;
    forecast_ready_cities: number;
    verified_sources: number;
    configured_sources: number;
    overall_quality_score: number | null;
    production_models: number;
    total_models: number;
    open_drift_alerts_count: number;
    open_drift_alerts: Array<{
      id: number;
      drift_category: string;
      severity: string;
      message: string;
      detected_at: string;
    }>;
  };
  preferences: UserPreferences;
  watchlist: WatchlistItem[];
  saved_searches: SavedSearchItem[];
  recent_reports: SavedReportSummary[];
  saved_scenarios: Array<{
    id: number;
    name: string;
    city_id: number;
    city_name: string | null;
    locality_id: number | null;
    price_adjustment_pct: number | null;
    projected_psf_inr: number | null;
    is_hypothetical: boolean;
    updated_at: string;
  }>;
}

export const OverviewModule: React.FC<{
  user?: AuthUser | null;
  geo?: GeoHierarchy | null;
  preferences?: UserPreferences | null;
  onNavigate?: (target: NavModule, scope?: NavigateScope) => void;
}> = ({ user = null, geo = null, preferences = null, onNavigate }) => {
  const [data, setData] = useState<OverviewResponse | null>(null);
  const [ctx, setCtx] = useState<OverviewContextResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadWorkspaceContext = () => {
    apiFetch<OverviewContextResponse>("/workspace/overview-context")
      .then(setCtx)
      .catch(() => {});
  };

  useEffect(() => {
    apiFetch<OverviewResponse>("/market/overview")
      .then(setData)
      .catch((e) => setError(e.message));
    loadWorkspaceContext();
  }, [user?.id]);

  const activeFocusCity = useMemo(() => {
    const cid = preferences?.default_city_id ?? ctx?.preferences?.default_city_id;
    if (!geo?.cities?.length) return null;
    return (cid ? geo.cities.find((c) => c.id === cid) : null) || geo.cities.find((c) => c.name === "Noida") || geo.cities[0];
  }, [geo, preferences, ctx]);

  const handleRemoveWatchlist = async (itemId: number) => {
    try {
      await apiFetch(`/workspace/watchlist/${itemId}`, { method: "DELETE" });
      loadWorkspaceContext();
    } catch {
      // Ignored gracefully
    }
  };

  if (error) {
    return (
      <div role="alert" className="p-4 rounded-lg bg-rose-950/40 border border-rose-800 text-rose-200 text-sm">
        Failed to load overview: {error}
      </div>
    );
  }
  if (!data) {
    return (
      <div role="status" className="text-sm text-slate-400 animate-pulse p-4">
        Loading PROPHECY AI overview metrics from backend...
      </div>
    );
  }

  const widgets = preferences?.dashboard_widgets ||
    ctx?.preferences?.dashboard_widgets || {
      watchlist: true,
      alerts: true,
      reports: true,
      scenarios: true,
      model_health: true,
    };

  return (
    <div className="space-y-6">
      {/* Header & Active City Focus Strip */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-50">India Market Overview</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Active Focus:{" "}
            <span className="text-teal-300 font-medium">
              {activeFocusCity ? `${activeFocusCity.name}, ${activeFocusCity.state_name}` : "Delhi NCR Pilot"}
            </span>{" "}
            • Latest collection:{" "}
            <span className="font-mono text-slate-300">
              {data.kpis.latest_data_collection_at
                ? new Date(data.kpis.latest_data_collection_at).toLocaleString()
                : "Unavailable"}
            </span>
          </p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          {activeFocusCity && <AvailabilityBadge status={activeFocusCity.data_availability_status} />}
          {data.kpis.demonstration_mode && (
            <Badge label="DEMONSTRATION DATA ACTIVE (SEPARATED FROM LIVE)" tone="amber" />
          )}
        </div>
      </div>

      {/* Primary KPI Cards */}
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
          badge={
            <Badge
              label={data.kpis.verified_live_sources > 0 ? "LIVE" : "ADAPTERS"}
              tone={data.kpis.verified_live_sources > 0 ? "emerald" : "slate"}
            />
          }
          icon={<Database className="w-4 h-4" />}
        />
        <StatCard
          title="Active Alerts"
          value={data.kpis.active_alerts}
          subtitle={`${data.kpis.unread_notifications} unread • ${ctx?.platform_health?.open_drift_alerts_count ?? 0} drift open`}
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
          badge={
            <OriginBadge
              origin={data.national_indicators[0]?.data_origin}
              isSynthetic={data.national_indicators[0]?.is_synthetic}
            />
          }
          icon={<Activity className="w-4 h-4" />}
        />
      </div>

      {/* Phase 8 Operational Health & Quick Focus Bar */}
      {widgets.model_health !== false && ctx?.platform_health && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
          <div className="bg-navy-900 border border-slate-800 rounded-lg p-3.5 flex items-center justify-between gap-2">
            <div>
              <div className="text-slate-400 text-[11px] flex items-center gap-1">
                <Compass className="w-3.5 h-3.5 text-teal-400" /> City &amp; Forecast Coverage
              </div>
              <div className="text-sm font-semibold text-slate-100 mt-0.5 tabular-nums">
                {ctx.platform_health.forecast_ready_cities} / {ctx.platform_health.total_cities} cities forecast-ready
              </div>
              <div className="text-[11px] text-slate-400">
                Quality index: {ctx.platform_health.overall_quality_score != null ? `${ctx.platform_health.overall_quality_score}/100` : "Measured in Data Trust"}
              </div>
            </div>
            {onNavigate && (
              <button
                type="button"
                onClick={() => onNavigate("forecasting", { cityId: activeFocusCity?.id ?? null })}
                className="px-2.5 py-1.5 rounded bg-navy-800 hover:bg-slate-700 text-teal-300 font-medium shrink-0"
              >
                Forecasts
              </button>
            )}
          </div>

          <div className="bg-navy-900 border border-slate-800 rounded-lg p-3.5 flex items-center justify-between gap-2">
            <div>
              <div className="text-slate-400 text-[11px] flex items-center gap-1">
                <Cpu className="w-3.5 h-3.5 text-sky-400" /> Registered ML Models
              </div>
              <div className="text-sm font-semibold text-slate-100 mt-0.5 tabular-nums">
                {ctx.platform_health.production_models} operational / {ctx.platform_health.total_models} registered
              </div>
              <div className="text-[11px] text-slate-400">
                Open drift alerts: {ctx.platform_health.open_drift_alerts_count}
              </div>
            </div>
            {onNavigate && (
              <button
                type="button"
                onClick={() => onNavigate("model_performance")}
                className="px-2.5 py-1.5 rounded bg-navy-800 hover:bg-slate-700 text-sky-300 font-medium shrink-0"
              >
                Scorecard
              </button>
            )}
          </div>

          <div className="bg-navy-900 border border-slate-800 rounded-lg p-3.5 flex items-center justify-between gap-2">
            <div>
              <div className="text-slate-400 text-[11px]">Workspace Actions</div>
              <div className="text-sm font-semibold text-slate-100 mt-0.5">
                {user ? `Signed in: ${user.full_name}` : "Anonymous Mode"}
              </div>
              <div className="text-[11px] text-slate-400">
                {user ? "Watchlists, reports & scenarios synced" : "Sign in to save watchlists & preferences"}
              </div>
            </div>
            {onNavigate && (
              <button
                type="button"
                onClick={() => onNavigate("settings")}
                className="px-2.5 py-1.5 rounded bg-navy-800 hover:bg-slate-700 text-slate-200 font-medium shrink-0"
              >
                Preferences
              </button>
            )}
          </div>
        </div>
      )}

      {/* A-G Data Separation Disclosure Strip */}
      {data.data_separation && (
        <div className="bg-navy-900 border border-slate-800 rounded-lg p-3.5 space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-semibold text-slate-200">
              Data Separation Posture (Official Aggregate vs Verified Unit vs Synthetic vs Quarantined)
            </span>
            <span className="text-[11px] text-slate-400">
              Aggregate HPI/CPI indices never count toward verified unit transactions
            </span>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2 text-[11px]">
            <div className="p-2 rounded bg-navy-950 border border-sky-800/50">
              <div className="text-slate-400">A. Official HPI/CPI</div>
              <div className="font-mono font-semibold text-sky-300 mt-0.5 tabular-nums">{data.data_separation.official_aggregate_indicators.toLocaleString()}</div>
            </div>
            <div className="p-2 rounded bg-navy-950 border border-emerald-800/40">
              <div className="text-slate-400">B. Verified Listings</div>
              <div className="font-mono font-semibold text-emerald-300 mt-0.5 tabular-nums">{data.data_separation.verified_property_listings}</div>
            </div>
            <div className="p-2 rounded bg-navy-950 border border-emerald-800/40">
              <div className="text-slate-400">C. Verified Deeds</div>
              <div className="font-mono font-semibold text-emerald-300 mt-0.5 tabular-nums">{data.data_separation.verified_transactions}</div>
            </div>
            <div className="p-2 rounded bg-navy-950 border border-emerald-800/40">
              <div className="text-slate-400">D. Verified Market Obs</div>
              <div className="font-mono font-semibold text-emerald-300 mt-0.5 tabular-nums">{data.data_separation.verified_market_observations}</div>
            </div>
            <div className="p-2 rounded bg-navy-950 border border-emerald-800/40">
              <div className="text-slate-400">E. Verified Rentals</div>
              <div className="font-mono font-semibold text-emerald-300 mt-0.5 tabular-nums">{data.data_separation.verified_rental_observations}</div>
            </div>
            <div className="p-2 rounded bg-navy-950 border border-amber-800/40">
              <div className="text-slate-400">F. Synthetic Demo</div>
              <div className="font-mono font-semibold text-amber-300 mt-0.5 tabular-nums">{data.data_separation.synthetic_demo_rows.toLocaleString()}</div>
            </div>
            <div className="p-2 rounded bg-navy-950 border border-rose-800/40">
              <div className="text-slate-400">G. Quarantined</div>
              <div className="font-mono font-semibold text-rose-300 mt-0.5 tabular-nums">{data.data_separation.quarantined_rows.toLocaleString()}</div>
            </div>
          </div>
        </div>
      )}

      {/* Charts + City Reference Indices */}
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
            <OriginBadge
              origin={data.city_indices[0]?.data_origin || "synthetic_demo"}
              isSynthetic={data.city_indices.length === 0 ? true : data.city_indices.every((i) => i.is_synthetic)}
            />
          </div>
          <div className="space-y-2.5 flex-1 overflow-auto">
            {data.city_indices.map((idx) => (
              <div key={idx.series} className="p-2.5 rounded bg-navy-950/80 border border-slate-800/80 flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5 flex-wrap">
                    <span className="text-sm font-medium text-slate-100">{idx.city}</span>
                    <OriginBadge origin={idx.data_origin} isSynthetic={idx.is_synthetic} />
                  </div>
                  <div className="text-[11px] text-slate-400">{idx.period_date} • {idx.base_period}</div>
                </div>
                <div className="text-right shrink-0">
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

      {/* Personalized Hub: Watchlists, Saved Searches, Reports, Scenarios */}
      {user && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 text-xs">
          {widgets.watchlist !== false && (
            <div className="bg-navy-900 border border-slate-800/90 rounded-lg p-4 space-y-2.5">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-100 flex items-center gap-1.5">
                  <Star className="w-4 h-4 text-amber-400" /> Saved Locality Watchlist ({ctx?.watchlist?.length || 0})
                </h2>
                {onNavigate && (
                  <button type="button" onClick={() => onNavigate("explorer")} className="text-teal-300 hover:underline flex items-center gap-1">
                    Explore Localities <ArrowRight className="w-3 h-3" />
                  </button>
                )}
              </div>
              {(ctx?.watchlist?.length || 0) === 0 ? (
                <div className="text-slate-400 p-3 rounded border border-dashed border-slate-800">
                  No localities in your watchlist yet. Star any locality inside Locality Explorer.
                </div>
              ) : (
                <div className="space-y-1.5 max-h-52 overflow-y-auto">
                  {ctx?.watchlist.map((wl) => (
                    <div key={wl.id} className="p-2.5 rounded bg-navy-950/70 border border-slate-800 flex items-center justify-between gap-2">
                      <button
                        type="button"
                        onClick={() => onNavigate?.("explorer", { cityId: wl.city_id, localityId: wl.locality_id })}
                        className="text-left hover:text-teal-300"
                      >
                        <div className="font-medium text-slate-100">{wl.locality_name}, {wl.city_name}</div>
                        <div className="text-[11px] text-slate-400">
                          {wl.median_price_sqft_inr ? formatPSF(wl.median_price_sqft_inr) : "Price unavailable"}{" "}
                          {wl.yoy_change_pct != null ? `• ${wl.yoy_change_pct >= 0 ? "+" : ""}${wl.yoy_change_pct}% YoY` : ""}
                        </div>
                      </button>
                      <div className="flex items-center gap-2 shrink-0">
                        <OriginBadge origin={wl.data_origin} isSynthetic={wl.is_synthetic} />
                        <button
                          type="button"
                          aria-label={`Remove ${wl.locality_name} from watchlist`}
                          onClick={() => handleRemoveWatchlist(wl.id)}
                          className="text-slate-400 hover:text-rose-400"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {widgets.scenarios !== false && (
            <div className="bg-navy-900 border border-slate-800/90 rounded-lg p-4 space-y-2.5">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-100 flex items-center gap-1.5">
                  <FlaskConical className="w-4 h-4 text-teal-400" /> Saved Scenarios &amp; Searches
                </h2>
                {onNavigate && (
                  <button type="button" onClick={() => onNavigate("simulation")} className="text-teal-300 hover:underline flex items-center gap-1">
                    Open Simulation <ArrowRight className="w-3 h-3" />
                  </button>
                )}
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <div className="space-y-1.5">
                  <div className="text-[11px] text-slate-400 flex items-center gap-1">
                    <Bookmark className="w-3 h-3" /> Hypothetical Scenarios ({ctx?.saved_scenarios?.length || 0})
                  </div>
                  {(ctx?.saved_scenarios?.length || 0) === 0 ? (
                    <div className="text-[11px] text-slate-500">No saved scenarios yet.</div>
                  ) : (
                    ctx?.saved_scenarios.map((sc) => (
                      <button
                        key={sc.id}
                        type="button"
                        onClick={() => onNavigate?.("simulation", { cityId: sc.city_id, localityId: sc.locality_id, scenarioId: sc.id })}
                        className="w-full text-left p-2 rounded bg-navy-950/70 border border-slate-800 hover:border-teal-500/40"
                      >
                        <div className="flex items-center justify-between gap-1">
                          <span className="font-medium text-slate-200 truncate">{sc.name}</span>
                          <Badge label="HYPOTHETICAL" tone="amber" />
                        </div>
                        <div className="text-[11px] text-slate-400 mt-0.5">
                          {sc.city_name || `City #${sc.city_id}`}{" "}
                          {sc.price_adjustment_pct != null ? `• ${sc.price_adjustment_pct >= 0 ? "+" : ""}${sc.price_adjustment_pct}%` : ""}
                        </div>
                      </button>
                    ))
                  )}
                </div>
                <div className="space-y-1.5">
                  <div className="text-[11px] text-slate-400 flex items-center gap-1">
                    <Search className="w-3 h-3" /> Saved Searches ({ctx?.saved_searches?.length || 0})
                  </div>
                  {(ctx?.saved_searches?.length || 0) === 0 ? (
                    <div className="text-[11px] text-slate-500">Save filter views in Settings or Explorer.</div>
                  ) : (
                    ctx?.saved_searches.map((ss) => (
                      <button
                        key={ss.id}
                        type="button"
                        onClick={() =>
                          onNavigate?.(ss.target_module, {
                            cityId: ss.city_id,
                            localityId: ss.locality_id,
                            propertyCategory: ss.property_category,
                            propertySegment: ss.property_segment,
                          })
                        }
                        className="w-full text-left p-2 rounded bg-navy-950/70 border border-slate-800 hover:border-teal-500/40"
                      >
                        <div className="font-medium text-slate-200 truncate">{ss.name}</div>
                        <div className="text-[11px] text-slate-400">
                          {ss.city_name || "All cities"} • {ss.target_module}
                        </div>
                      </button>
                    ))
                  )}
                </div>
              </div>
            </div>
          )}

          {widgets.reports !== false && (
            <div className="bg-navy-900 border border-slate-800/90 rounded-lg p-4 space-y-2.5 lg:col-span-2">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-100 flex items-center gap-1.5">
                  <FileText className="w-4 h-4 text-sky-400" /> Recent Generated Research Reports ({ctx?.recent_reports?.length || 0})
                </h2>
                {onNavigate && (
                  <button type="button" onClick={() => onNavigate("assistant")} className="text-teal-300 hover:underline flex items-center gap-1">
                    Open Report Library <ArrowRight className="w-3 h-3" />
                  </button>
                )}
              </div>
              {(ctx?.recent_reports?.length || 0) === 0 ? (
                <div className="text-slate-400 p-3 rounded border border-dashed border-slate-800">
                  No saved reports yet. Generate structured reports or PDFs inside AI Research Assistant or Market Simulation.
                </div>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2">
                  {ctx?.recent_reports.slice(0, 6).map((rp) => (
                    <button
                      key={rp.id}
                      type="button"
                      onClick={() => onNavigate?.("assistant", { reportRecordId: rp.id })}
                      className="text-left p-2.5 rounded bg-navy-950/70 border border-slate-800 hover:border-sky-500/40 space-y-1"
                    >
                      <div className="flex items-center justify-between gap-1">
                        <Badge label={rp.report_type} tone={rp.is_hypothetical ? "amber" : "sky"} />
                        <span className="text-[10px] text-slate-500">{new Date(rp.created_at).toLocaleDateString()}</span>
                      </div>
                      <div className="font-medium text-slate-200 truncate">{rp.title}</div>
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Existing Recent Market Observations + Recent AI Research Summaries */}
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
                  <tr key={o.id} className="hover:bg-navy-950/40">
                    <td className="py-2 pr-2 font-medium text-slate-200">
                      {onNavigate && o.city_id && o.locality_id ? (
                        <button
                          type="button"
                          onClick={() => onNavigate("explorer", { cityId: o.city_id, localityId: o.locality_id })}
                          className="text-left hover:text-teal-300"
                        >
                          {o.locality}, {o.city}
                        </button>
                      ) : (
                        `${o.locality}, ${o.city}`
                      )}
                    </td>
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
