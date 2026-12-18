import React, { useEffect, useRef, useState } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiFetch, formatPSF } from "../api/client";
import { Badge, OriginBadge } from "../components/Badge";
import { GeoHierarchy } from "../types/api";

interface TrendsResponse {
  freshness?: {
    latest_observation_period: string | null;
    latest_collection_timestamp: string | null;
    months_available: number;
  };
  series: Array<{
    period_date: string;
    asking_median_psf_inr: number | null;
    registered_median_psf_inr: number | null;
    listing_count: number;
    transaction_count: number;
    data_origin: string;
    is_synthetic: boolean;
  }>;
  market_indices?: Array<{
    index_name: string;
    series: string;
    period_date: string;
    index_value: number;
    yoy_change_pct: number | null;
    is_synthetic: boolean;
    data_origin: string;
  }>;
  sources: Array<{
    name: string;
    slug: string;
    status: string;
    verification_status?: string;
    source_attribution?: string;
    last_success_at?: string | null;
    license_notes: string;
  }>;
}

interface CompareResponse {
  comparisons: Array<{
    locality_id: number;
    locality: string;
    city: string;
    asking_psf_inr: number;
    registered_psf_inr: number | null;
    yoy_change_pct: number | null;
    qoq_change_pct: number | null;
    data_coverage_score: number;
    infrastructure_projects_count: number;
    data_origin: string;
  }>;
}

export const MarketIntelligenceModule: React.FC<{
  geo: GeoHierarchy | null;
  initialStateId?: number | null;
  initialCityId?: number | null;
  initialLocalityId?: number | null;
  onScopeChange?: (scope: { stateId?: number | null; cityId?: number | null; localityId?: number | null }) => void;
}> = ({
  geo,
  initialStateId = null,
  initialCityId = null,
  initialLocalityId = null,
  onScopeChange,
}) => {
  const [stateId, setStateId] = useState<string>(initialStateId ? String(initialStateId) : "");
  const [cityId, setCityId] = useState<string>(initialCityId ? String(initialCityId) : "");
  const [localityId, setLocalityId] = useState<string>(initialLocalityId ? String(initialLocalityId) : "");
  const [compareLocId, setCompareLocId] = useState<string>("");
  const [category, setCategory] = useState<string>("apartment");
  const [trends, setTrends] = useState<TrendsResponse | null>(null);
  const [comparison, setComparison] = useState<CompareResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const didAutoInitRef = useRef<boolean>(initialStateId != null || initialCityId != null);

  const cities = (geo?.cities || []).filter((c) => !stateId || c.state_id === Number(stateId));
  const localities = (geo?.localities || []).filter((l) => !cityId || l.city_id === Number(cityId));
  const cityNameById = Object.fromEntries((geo?.cities || []).map((c) => [c.id, c.name]));

  useEffect(() => {
    if (initialStateId != null) {
      setStateId(String(initialStateId));
      didAutoInitRef.current = true;
    }
    if (initialCityId != null) {
      setCityId(String(initialCityId));
      didAutoInitRef.current = true;
    }
    if (initialLocalityId != null) {
      setLocalityId(String(initialLocalityId));
    }
  }, [initialStateId, initialCityId, initialLocalityId]);

  useEffect(() => {
    if (!geo || didAutoInitRef.current || stateId || cityId) return;
    didAutoInitRef.current = true;
    const noida = geo.cities.find((c) => c.name === "Noida");
    if (noida) {
      setCityId(String(noida.id));
    }
  }, [geo, stateId, cityId]);

  useEffect(() => {
    setError(null);
    const params = new URLSearchParams({ property_category: category });
    if (stateId) params.set("state_id", stateId);
    if (cityId) params.set("city_id", cityId);
    if (localityId) params.set("locality_id", localityId);
    apiFetch<TrendsResponse>(`/market/trends?${params.toString()}`)
      .then(setTrends)
      .catch((e) => setError((e as Error).message || "Failed to load market trends."));
  }, [stateId, cityId, localityId, category]);

  useEffect(() => {
    const ids = [localityId, compareLocId].filter(Boolean);
    if (ids.length > 0) {
      const p = new URLSearchParams({ property_category: category });
      ids.forEach((id) => p.append("locality_ids", id));
      apiFetch<CompareResponse>(`/market/compare?${p.toString()}`)
        .then(setComparison)
        .catch((e) => setError((e as Error).message || "Failed to load comparison metrics."));
    } else {
      setComparison(null);
    }
  }, [localityId, compareLocId, category]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold text-slate-50">Market Intelligence</h1>
          <p className="text-xs text-slate-400">
            Separate tracking of asking listing prices, registered transaction prices, and source provenance
            {trends?.freshness?.latest_observation_period
              ? ` • Observation period: ${trends.freshness.latest_observation_period} (${trends.freshness.months_available}m)`
              : ""}
            {trends?.freshness?.latest_collection_timestamp
              ? ` • Collected: ${new Date(trends.freshness.latest_collection_timestamp).toLocaleDateString()}`
              : ""}
          </p>
        </div>
        <OriginBadge origin={trends?.series[0]?.data_origin || "synthetic_demo"} isSynthetic={trends?.series[0]?.is_synthetic ?? true} />
      </div>

      {error && (
        <div role="alert" className="p-3 rounded-lg bg-rose-950/40 border border-rose-700 text-xs text-rose-200">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 bg-navy-900 border border-slate-800 rounded-lg p-4">
        <div>
          <label htmlFor="mi-state-select" className="block text-[11px] text-slate-400 mb-1">State / UT</label>
          <select
            id="mi-state-select"
            aria-label="State or Union Territory"
            value={stateId}
            onChange={(e) => {
              const nextState = e.target.value;
              didAutoInitRef.current = true;
              setStateId(nextState);
              setCityId("");
              setLocalityId("");
              onScopeChange?.({
                stateId: nextState ? Number(nextState) : null,
                cityId: null,
                localityId: null,
              });
            }}
            className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-slate-100"
          >
            <option value="">All States &amp; UTs</option>
            {geo?.states.map((s) => (
              <option key={s.id} value={String(s.id)}>
                {s.name}{s.is_union_territory ? " (UT)" : ""}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="mi-city-select" className="block text-[11px] text-slate-400 mb-1">City</label>
          <select
            id="mi-city-select"
            aria-label="Market Intelligence City"
            value={cityId}
            onChange={(e) => {
              const nextCity = e.target.value;
              didAutoInitRef.current = true;
              setCityId(nextCity);
              setLocalityId("");
              const matched = nextCity ? geo?.cities.find((c) => c.id === Number(nextCity)) : null;
              const nextStateId = matched ? String(matched.state_id) : stateId;
              if (matched && !stateId) {
                setStateId(nextStateId);
              }
              onScopeChange?.({
                stateId: nextStateId ? Number(nextStateId) : null,
                cityId: nextCity ? Number(nextCity) : null,
                localityId: null,
              });
            }}
            className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-slate-100"
          >
            <option value="">All Cities{stateId ? ` (${cities.length})` : ""}</option>
            {cities.map((c) => (
              <option key={c.id} value={String(c.id)}>
                {c.name} {c.is_pilot ? "(Pilot)" : "(Expansion)"}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="mi-locality-select" className="block text-[11px] text-slate-400 mb-1">Locality</label>
          <select
            id="mi-locality-select"
            aria-label="Market Intelligence Locality"
            value={localityId}
            onChange={(e) => {
              const nextLoc = e.target.value;
              setLocalityId(nextLoc);
              onScopeChange?.({
                stateId: stateId ? Number(stateId) : null,
                cityId: cityId ? Number(cityId) : null,
                localityId: nextLoc ? Number(nextLoc) : null,
              });
            }}
            className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-slate-100"
          >
            <option value="">City Aggregate</option>
            {localities.map((l) => (
              <option key={l.id} value={String(l.id)}>{l.name}</option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="mi-compare-select" className="block text-[11px] text-slate-400 mb-1">Compare Locality</label>
          <select
            id="mi-compare-select"
            aria-label="Compare Locality"
            value={compareLocId}
            onChange={(e) => setCompareLocId(e.target.value)}
            className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-slate-100"
          >
            <option value="">None</option>
            {geo?.localities.map((l) => (
              <option key={l.id} value={String(l.id)}>
                {l.name} ({cityNameById[l.city_id] || ""})
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-[11px] text-slate-400 mb-1">Property Category</label>
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-slate-100"
          >
            <option value="apartment">Apartment</option>
            <option value="builder_floor">Builder Floor</option>
          </select>
        </div>
      </div>

      <div className="bg-navy-900 border border-slate-800 rounded-lg p-4">
        <h2 className="text-sm font-semibold text-slate-100 mb-3">
          Asking Price vs Registered Transaction Trajectory (₹/sqft)
        </h2>
        <div className="h-80">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={trends?.series || []}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="period_date" tick={{ fill: "#94a3b8", fontSize: 11 }} tickFormatter={(v) => v.slice(0, 7)} />
              <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} domain={["auto", "auto"]} />
              <Tooltip
                contentStyle={{ backgroundColor: "#0f172a", borderColor: "#1e293b", fontSize: 12 }}
                formatter={(v: number) => [formatPSF(v), ""]}
              />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <Line type="monotone" dataKey="asking_median_psf_inr" name="Asking Median (₹/sqft)" stroke="#14b8a6" strokeWidth={2} dot={false} />
              <Line type="monotone" dataKey="registered_median_psf_inr" name="Registered Txn Median (₹/sqft)" stroke="#38bdf8" strokeWidth={2} strokeDasharray="5 4" dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      {trends?.market_indices && trends.market_indices.length > 0 && (
        <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-100">
                City Reference Market Indices (RBI DBIE HPI / Reference Index Points)
              </h2>
              <p className="text-[11px] text-slate-400">
                Aggregate city index points only — kept separate from unit ₹/sqft asking prices and registered deed transactions ({trends.market_indices.length} observations)
              </p>
            </div>
            <OriginBadge
              origin={trends.market_indices.find((m) => !m.is_synthetic)?.data_origin || trends.market_indices[0].data_origin}
              isSynthetic={trends.market_indices.every((m) => m.is_synthetic)}
            />
          </div>
          <div className="overflow-x-auto max-h-56 overflow-y-auto">
            <table className="w-full text-xs text-left">
              <thead className="text-slate-400 border-b border-slate-800 sticky top-0 bg-navy-900">
                <tr>
                  <th className="py-1.5 pr-3">Index Series</th>
                  <th className="py-1.5 pr-3">Period</th>
                  <th className="py-1.5 pr-3 text-right">Index Value</th>
                  <th className="py-1.5 pr-3 text-right">YoY %</th>
                  <th className="py-1.5">Origin</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {[...trends.market_indices].slice(-12).reverse().map((m, idx) => (
                  <tr key={`${m.series}-${m.period_date}-${idx}`}>
                    <td className="py-1.5 pr-3 text-slate-200">{m.index_name} <span className="text-[11px] font-mono text-slate-500">({m.series})</span></td>
                    <td className="py-1.5 pr-3 font-mono text-slate-300">{m.period_date}</td>
                    <td className="py-1.5 pr-3 text-right font-mono text-teal-300">{m.index_value.toFixed(2)}</td>
                    <td className="py-1.5 pr-3 text-right font-mono text-slate-300">{m.yoy_change_pct != null ? `${m.yoy_change_pct.toFixed(2)}%` : "—"}</td>
                    <td className="py-1.5"><OriginBadge origin={m.data_origin} isSynthetic={m.is_synthetic} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {comparison && comparison.comparisons.length > 0 && (
        <div className="bg-navy-900 border border-slate-800 rounded-lg p-4">
          <h2 className="text-sm font-semibold text-slate-100 mb-3">Locality Side-by-Side Comparison</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {comparison.comparisons.map((c) => (
              <div key={c.locality_id} className="p-3.5 rounded bg-navy-950 border border-slate-800 space-y-2">
                <div className="flex items-center justify-between">
                  <div className="font-semibold text-slate-100">{c.locality}, {c.city}</div>
                  <OriginBadge origin={c.data_origin} isSynthetic={c.data_origin === "synthetic_demo"} />
                </div>
                <div className="grid grid-cols-2 gap-2 text-xs">
                  <div>Asking Median: <span className="font-mono text-teal-300">{formatPSF(c.asking_psf_inr)}</span></div>
                  <div>Registered Median: <span className="font-mono text-sky-300">{formatPSF(c.registered_psf_inr)}</span></div>
                  <div>YoY Change: <span className="font-mono">{c.yoy_change_pct ?? "—"}%</span></div>
                  <div>Coverage: <span className="font-mono">{Math.round(c.data_coverage_score * 100)}%</span></div>
                  <div>Infra Projects: <span className="font-mono">{c.infrastructure_projects_count}</span></div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="bg-navy-900 border border-slate-800 rounded-lg p-4">
        <h2 className="text-sm font-semibold text-slate-100 mb-3">Registered Official & Market Data Sources</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {(trends?.sources || []).map((s) => (
            <div key={s.slug} className="p-3 rounded bg-navy-950/70 border border-slate-800 text-xs">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <span className="font-medium text-slate-200">{s.name}</span>
                <div className="flex items-center gap-1.5">
                  {s.verification_status && (
                    <Badge
                      label={s.verification_status.toUpperCase()}
                      tone={s.verification_status === "verified_official" ? "emerald" : s.verification_status === "synthetic_baseline" ? "amber" : "slate"}
                    />
                  )}
                  <Badge
                    label={s.status.toUpperCase()}
                    tone={s.status === "connected" ? "emerald" : s.status === "demonstration_mode" ? "amber" : "slate"}
                  />
                </div>
              </div>
              {s.source_attribution && <p className="text-slate-300 mt-1">{s.source_attribution}</p>}
              <p className="text-slate-400 mt-1">{s.license_notes}</p>
              {s.last_success_at && (
                <div className="text-[11px] font-mono text-slate-500 mt-1">
                  Last update: {new Date(s.last_success_at).toLocaleString()}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
