import React, { useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertTriangle, ArrowLeftRight, Info, Plus, X } from "lucide-react";
import { apiFetch, formatINR, formatPSF } from "../api/client";
import { AvailabilityBadge, Badge, OriginBadge } from "../components/Badge";
import { GeoHierarchy } from "../types/api";

interface ComparedLocality {
  locality_id: number;
  locality: string;
  city_id: number | null;
  city: string;
  state: string;
  region: string;
  zone: string | null;
  pin_code: string | null;
  asking_psf_inr: number | null;
  avg_listing_psf_inr: number | null;
  avg_listing_price_inr: number | null;
  registered_psf_inr: number | null;
  yoy_change_pct: number | null;
  qoq_change_pct: number | null;
  available_property_count: number;
  registered_transaction_count: number;
  data_coverage_score: number;
  data_availability_status: string;
  observation_months_count: number;
  latest_observation_period: string | null;
  last_data_update_at: string | null;
  is_synthetic: boolean;
  data_origin: string;
  infrastructure: {
    projects_count: number;
    nearest_km: number | null;
    nearest_name: string | null;
    project_names: string[];
  };
  rental_yield: {
    available: boolean;
    yield_pct: number | null;
    note: string;
  };
  sources: Array<{ name: string; slug: string; connection_status: string }>;
  limitations: string[];
}

interface CompareApiResponse {
  property_category: string;
  comparisons: ComparedLocality[];
  aligned_historical_chart: Array<Record<string, string | number | null>>;
  comparability_warnings: string[];
  metric_differences: string[];
  overall_ranking_applied: boolean;
}

const LINE_COLORS = ["#14b8a6", "#38bdf8", "#f59e0b"];

export const LocalityComparisonModule: React.FC<{
  geo?: GeoHierarchy | null;
  selectedIds?: number[];
  onChangeIds?: (ids: number[]) => void;
}> = ({ geo = null, selectedIds, onChangeIds }) => {
  const [internalGeo, setInternalGeo] = useState<GeoHierarchy | null>(geo);
  const activeGeo = geo || internalGeo;

  const [localIds, setLocalIds] = useState<number[]>(selectedIds ?? []);
  const ids = selectedIds !== undefined ? selectedIds : localIds;
  const setIds = (next: number[]) => {
    if (onChangeIds) onChangeIds(next);
    else setLocalIds(next);
  };

  const [cityFilterId, setCityFilterId] = useState<string>("");
  const [pickerLocId, setPickerLocId] = useState<string>("");
  const [category, setCategory] = useState<string>("apartment");
  const [chartBasis, setChartBasis] = useState<"asking" | "registered">("asking");
  const [data, setData] = useState<CompareApiResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!geo && !internalGeo) {
      apiFetch<GeoHierarchy>("/market/states")
        .then(setInternalGeo)
        .catch(() => {});
    }
  }, [geo, internalGeo]);

  // Preselect two distinct localities on first visit if user has none queued
  useEffect(() => {
    if (activeGeo && activeGeo.localities.length >= 2 && ids.length === 0) {
      const sec62 = activeGeo.localities.find((l) => l.name === "Sector 62");
      const dwarka = activeGeo.localities.find((l) => l.name === "Dwarka");
      const defaults = [sec62?.id ?? activeGeo.localities[0].id, dwarka?.id ?? activeGeo.localities[1].id];
      setIds(Array.from(new Set(defaults)).slice(0, 3));
    }
  }, [activeGeo]);

  useEffect(() => {
    if (ids.length === 0) {
      setData(null);
      return;
    }
    setLoading(true);
    setError(null);
    const p = new URLSearchParams({ property_category: category });
    ids.forEach((id) => p.append("locality_ids", String(id)));
    apiFetch<CompareApiResponse>(`/market/compare?${p.toString()}`)
      .then(setData)
      .catch((e) => setError((e as Error).message))
      .finally(() => setLoading(false));
  }, [ids, category]);

  const cityNameById = useMemo(() => {
    const m: Record<number, string> = {};
    (activeGeo?.cities || []).forEach((c) => {
      m[c.id] = c.name;
    });
    return m;
  }, [activeGeo]);

  const citiesWithLocalities = useMemo(() => {
    const counts: Record<number, number> = {};
    (activeGeo?.localities || []).forEach((l) => {
      counts[l.city_id] = (counts[l.city_id] || 0) + 1;
    });
    return (activeGeo?.cities || []).filter((c) => (counts[c.id] || 0) > 0);
  }, [activeGeo]);

  const availablePickerLocalities = useMemo(() => {
    return (activeGeo?.localities || []).filter(
      (l) => !cityFilterId || l.city_id === Number(cityFilterId)
    );
  }, [activeGeo, cityFilterId]);

  const handleAddLocality = () => {
    const idNum = Number(pickerLocId);
    if (!idNum) return;
    if (ids.includes(idNum)) {
      setError("Duplicate locality prevented: this locality is already in your comparison.");
      return;
    }
    if (ids.length >= 3) {
      setError("Maximum 3 localities can be compared at once. Remove or replace one slot.");
      return;
    }
    setError(null);
    setIds([...ids, idNum]);
    setPickerLocId("");
  };

  const handleReplaceSlot = (slotIdx: number, newIdStr: string) => {
    const newId = Number(newIdStr);
    if (!newId) return;
    if (ids.some((existing, idx) => existing === newId && idx !== slotIdx)) {
      setError("Duplicate locality prevented: choose a locality not already active in another slot.");
      return;
    }
    setError(null);
    const next = [...ids];
    next[slotIdx] = newId;
    setIds(next);
  };

  const handleRemoveSlot = (slotIdx: number) => {
    setError(null);
    setIds(ids.filter((_, idx) => idx !== slotIdx));
  };

  const barChartData = useMemo(() => {
    return (data?.comparisons || []).map((c) => ({
      name: `${c.locality} (${c.city})`,
      asking_psf: c.asking_psf_inr ?? 0,
      registered_psf: c.registered_psf_inr ?? 0,
    }));
  }, [data]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-50 flex items-center gap-2">
            <ArrowLeftRight className="w-5 h-5 text-teal-400" /> Cross-City Locality Comparison Engine
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Compare up to 3 localities across Indian cities side-by-side with explicit source, period, and comparability disclosures
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs">
          <Badge label={`${ids.length} / 3 SELECTED`} tone="teal" />
          <select
            aria-label="Comparison property category"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="bg-navy-900 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100"
          >
            <option value="apartment">Apartment</option>
            <option value="builder_floor">Builder Floor</option>
          </select>
        </div>
      </div>

      {/* Add / Replace / Remove Selector Controls */}
      <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3 text-xs">
        <div className="grid grid-cols-1 md:grid-cols-12 gap-2.5 items-end">
          <div className="md:col-span-4">
            <label className="block text-[11px] text-slate-400 mb-1">Filter by City (with localities)</label>
            <select
              aria-label="Filter localities by city"
              value={cityFilterId}
              onChange={(e) => {
                setCityFilterId(e.target.value);
                setPickerLocId("");
              }}
              className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100"
            >
              <option value="">All Cities with Localities</option>
              {citiesWithLocalities.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} ({c.state_name || c.region})
                </option>
              ))}
            </select>
          </div>

          <div className="md:col-span-5">
            <label className="block text-[11px] text-slate-400 mb-1">Add Locality to Comparison</label>
            <select
              aria-label="Select locality to add"
              value={pickerLocId}
              onChange={(e) => setPickerLocId(e.target.value)}
              className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100"
            >
              <option value="">Choose locality...</option>
              {availablePickerLocalities.map((l) => (
                <option key={l.id} value={l.id} disabled={ids.includes(l.id)}>
                  {l.name} — {cityNameById[l.city_id] || ""} {ids.includes(l.id) ? "(Selected)" : ""}
                </option>
              ))}
            </select>
          </div>

          <div className="md:col-span-3">
            <button
              type="button"
              onClick={handleAddLocality}
              disabled={!pickerLocId || ids.length >= 3}
              className="w-full py-1.5 px-3 rounded bg-teal-600 hover:bg-teal-500 disabled:opacity-40 text-white font-medium flex items-center justify-center gap-1.5"
            >
              <Plus className="w-3.5 h-3.5" /> Add Locality ({ids.length}/3)
            </button>
          </div>
        </div>

        {/* Active Slots (Replace or Remove) */}
        {ids.length > 0 && (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5 pt-2 border-t border-slate-800">
            {ids.map((id, idx) => (
              <div
                key={`slot-${idx}-${id}`}
                className="flex items-center gap-2 p-2 rounded bg-navy-950 border border-slate-800"
              >
                <span
                  className="w-2.5 h-2.5 rounded-full shrink-0"
                  style={{ backgroundColor: LINE_COLORS[idx] }}
                />
                <select
                  aria-label={`Replace slot ${idx + 1}`}
                  value={id}
                  onChange={(e) => handleReplaceSlot(idx, e.target.value)}
                  className="flex-1 min-w-0 bg-transparent text-slate-100 text-xs focus:outline-none"
                >
                  {(activeGeo?.localities || []).map((l) => (
                    <option
                      key={l.id}
                      value={l.id}
                      disabled={ids.includes(l.id) && l.id !== id}
                      className="bg-navy-900"
                    >
                      {l.name} ({cityNameById[l.city_id] || ""})
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={() => handleRemoveSlot(idx)}
                  aria-label={`Remove slot ${idx + 1}`}
                  className="p-1 text-slate-400 hover:text-rose-300"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        )}

        {error && (
          <div role="alert" className="p-2 rounded bg-rose-950/40 border border-rose-700/60 text-rose-200">
            {error}
          </div>
        )}
      </div>

      {ids.length === 0 ? (
        <div className="bg-navy-900 border border-dashed border-slate-800 rounded-lg p-10 text-center text-xs text-slate-400">
          Select 1 to 3 localities above (or click "+ Compare" in Locality Explorer) to begin side-by-side comparison.
        </div>
      ) : loading && !data ? (
        <div className="text-xs text-slate-400 p-4">Loading locality comparison...</div>
      ) : (
        data && (
          <>
            {/* Comparability & Transparency Warnings */}
            {data.comparability_warnings.length > 0 && (
              <div className="bg-amber-950/25 border border-amber-700/40 rounded-lg p-3.5 text-xs space-y-1">
                <div className="font-semibold text-amber-200 flex items-center gap-1.5">
                  <AlertTriangle className="w-4 h-4 text-amber-400" /> Data Comparability & Coverage Disclosures
                </div>
                <ul className="list-disc pl-5 text-amber-100/90 space-y-0.5">
                  {data.comparability_warnings.map((w, i) => (
                    <li key={i}>{w}</li>
                  ))}
                </ul>
              </div>
            )}

            {/* Side-by-Side Comparison Cards */}
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
              {data.comparisons.map((c, idx) => (
                <div
                  key={c.locality_id}
                  className="bg-navy-900 border border-slate-800 rounded-lg p-4 text-xs flex flex-col justify-between space-y-3"
                >
                  <div className="space-y-2">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="flex items-center gap-2">
                          <span
                            className="w-2.5 h-2.5 rounded-full shrink-0"
                            style={{ backgroundColor: LINE_COLORS[idx] }}
                          />
                          <h2 className="text-base font-semibold text-slate-50">{c.locality}</h2>
                        </div>
                        <div className="text-[11px] text-slate-400 mt-0.5">
                          {c.city}, {c.state} ({c.region}) {c.pin_code ? `• PIN ${c.pin_code}` : ""}
                        </div>
                      </div>
                      <OriginBadge origin={c.data_origin} isSynthetic={c.is_synthetic} />
                    </div>

                    <div className="flex flex-wrap gap-1.5">
                      <AvailabilityBadge status={c.data_availability_status} />
                      <Badge label={`${Math.round(c.data_coverage_score * 100)}% COVERAGE`} tone="slate" />
                      <Badge label={`${c.observation_months_count}M HISTORY`} tone="slate" />
                    </div>

                    <div className="grid grid-cols-2 gap-2 pt-2 border-t border-slate-800">
                      <div className="p-2 rounded bg-navy-950/70 border border-slate-800/80">
                        <div className="text-[10px] text-slate-400">Asking Median</div>
                        <div className="text-sm font-mono font-semibold text-teal-300 tabular-nums">
                          {formatPSF(c.asking_psf_inr)}
                        </div>
                      </div>
                      <div className="p-2 rounded bg-navy-950/70 border border-slate-800/80">
                        <div className="text-[10px] text-slate-400">Registered Median</div>
                        <div className="text-sm font-mono font-semibold text-sky-300 tabular-nums">
                          {formatPSF(c.registered_psf_inr)}
                        </div>
                      </div>
                      <div className="p-2 rounded bg-navy-950/70 border border-slate-800/80">
                        <div className="text-[10px] text-slate-400">Avg Listing Ticket</div>
                        <div className="text-sm font-mono text-slate-100 tabular-nums">
                          {formatINR(c.avg_listing_price_inr)}
                        </div>
                      </div>
                      <div className="p-2 rounded bg-navy-950/70 border border-slate-800/80">
                        <div className="text-[10px] text-slate-400">YoY / QoQ (Asking)</div>
                        <div className="text-xs font-mono text-slate-200 tabular-nums mt-0.5">
                          {c.yoy_change_pct != null ? `${c.yoy_change_pct > 0 ? "+" : ""}${c.yoy_change_pct}%` : "N/A"} /{" "}
                          {c.qoq_change_pct != null ? `${c.qoq_change_pct > 0 ? "+" : ""}${c.qoq_change_pct}%` : "N/A"}
                        </div>
                      </div>
                    </div>

                    <div className="space-y-1.5 pt-1">
                      <div className="flex justify-between">
                        <span className="text-slate-400">Available Listings / Txns</span>
                        <span className="font-mono text-slate-200">
                          {c.available_property_count} / {c.registered_transaction_count}
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-400">Rental Yield</span>
                        <span className="text-slate-400">
                          {c.rental_yield.available ? `${c.rental_yield.yield_pct}%` : "Unavailable"}
                        </span>
                      </div>
                      <div className="flex justify-between gap-2">
                        <span className="text-slate-400 shrink-0">Infra & Connectivity</span>
                        <span className="text-slate-200 text-right">
                          {c.infrastructure.projects_count} projects
                          {c.infrastructure.nearest_km != null ? ` (${c.infrastructure.nearest_km} km nearest)` : ""}
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-400">Observation Period</span>
                        <span className="font-mono text-slate-300">{c.latest_observation_period || "—"}</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-400">Data Freshness</span>
                        <span className="font-mono text-slate-300">
                          {c.last_data_update_at ? new Date(c.last_data_update_at).toLocaleDateString() : "—"}
                        </span>
                      </div>
                    </div>
                  </div>

                  <div className="pt-2 border-t border-slate-800 text-[11px] text-slate-400 space-y-1">
                    <div>
                      Sources:{" "}
                      {c.sources.length > 0
                        ? c.sources.map((s) => s.name).join(", ")
                        : "Catalogue metadata only"}
                    </div>
                    {c.limitations[0] && <div className="text-slate-500">Note: {c.limitations[0]}</div>}
                  </div>
                </div>
              ))}
            </div>

            {/* Historical & Metric Charts */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
              <div className="lg:col-span-7 bg-navy-900 border border-slate-800 rounded-lg p-4">
                <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                  <h3 className="text-sm font-semibold text-slate-100">
                    Historical Trajectory Comparison (₹/sqft)
                  </h3>
                  <div className="flex gap-1 text-[11px]">
                    <button
                      type="button"
                      onClick={() => setChartBasis("asking")}
                      className={`px-2 py-1 rounded ${chartBasis === "asking" ? "bg-teal-600 text-white" : "bg-navy-950 text-slate-300"}`}
                    >
                      Asking Prices
                    </button>
                    <button
                      type="button"
                      onClick={() => setChartBasis("registered")}
                      className={`px-2 py-1 rounded ${chartBasis === "registered" ? "bg-sky-600 text-white" : "bg-navy-950 text-slate-300"}`}
                    >
                      Registered Txns
                    </button>
                  </div>
                </div>
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={data.aligned_historical_chart}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis dataKey="period_date" tick={{ fill: "#94a3b8", fontSize: 10 }} tickFormatter={(v) => String(v).slice(0, 7)} />
                      <YAxis tick={{ fill: "#94a3b8", fontSize: 10 }} domain={["auto", "auto"]} />
                      <Tooltip
                        contentStyle={{ backgroundColor: "#0f172a", borderColor: "#1e293b", fontSize: 11 }}
                        formatter={(v: number) => [formatPSF(v), ""]}
                      />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      {data.comparisons.map((c, idx) => (
                        <Line
                          key={c.locality_id}
                          type="monotone"
                          dataKey={`loc_${c.locality_id}_${chartBasis}`}
                          name={`${c.locality} (${c.city})`}
                          stroke={LINE_COLORS[idx]}
                          strokeWidth={2}
                          dot={false}
                          connectNulls={false}
                        />
                      ))}
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="lg:col-span-5 bg-navy-900 border border-slate-800 rounded-lg p-4">
                <h3 className="text-sm font-semibold text-slate-100 mb-3">
                  Asking vs Registered Price/sqft Snapshot
                </h3>
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={barChartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis dataKey="name" tick={{ fill: "#94a3b8", fontSize: 10 }} />
                      <YAxis tick={{ fill: "#94a3b8", fontSize: 10 }} />
                      <Tooltip
                        contentStyle={{ backgroundColor: "#0f172a", borderColor: "#1e293b", fontSize: 11 }}
                        formatter={(v: number) => [formatPSF(v), ""]}
                      />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Bar dataKey="asking_psf" name="Asking Median (₹/sqft)" fill="#14b8a6" radius={[3, 3, 0, 0]} />
                      <Bar dataKey="registered_psf" name="Registered Median (₹/sqft)" fill="#38bdf8" radius={[3, 3, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>

            {/* Evidence-Backed Metric Differences (No Synthetic Rankings) */}
            <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 text-xs space-y-2">
              <div className="flex items-center justify-between flex-wrap gap-2">
                <h3 className="text-sm font-semibold text-slate-100 flex items-center gap-1.5">
                  <Info className="w-4 h-4 text-teal-400" /> Evidence-Based Metric Differences
                </h3>
                <Badge label="NO ARTIFICIAL OVERALL RANKING" tone="slate" />
              </div>
              <ul className="list-disc pl-5 space-y-1 text-slate-300">
                {data.metric_differences.map((m, i) => (
                  <li key={i}>{m}</li>
                ))}
              </ul>
            </div>
          </>
        )
      )}
    </div>
  );
};
