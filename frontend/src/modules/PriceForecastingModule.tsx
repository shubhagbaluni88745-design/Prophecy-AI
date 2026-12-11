import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertTriangle, ChevronDown, Clock } from "lucide-react";
import { apiFetch, formatPSF } from "../api/client";
import { AvailabilityBadge, Badge } from "../components/Badge";
import { GeoHierarchy } from "../types/api";

interface ForecastCoverageCity {
  city_id: number;
  city_name: string;
  state_name: string;
  region: string;
  data_availability_status: string;
  available_months: number;
  supported_horizons: number[];
  forecast_available: boolean;
  latest_period: string | null;
  last_collected_at: string | null;
  is_synthetic: boolean;
}

interface ForecastCoverageResponse {
  total_cities: number;
  forecast_ready_cities: number;
  cities: ForecastCoverageCity[];
}

interface CandidateEval {
  model: string;
  algorithm: string;
  mae: number;
  rmse: number;
  mape: number;
  wape: number;
  directional_accuracy: number;
}

interface ForecastResponse {
  forecast_status?: "available" | "unavailable";
  forecast_generated_at?: string;
  geography: string;
  property_category: string;
  property_segment?: string;
  observation_type: string;
  horizon_months: number;
  data_sufficiency_status: string;
  reliability_tier?: string;
  is_simulated_forecast?: boolean;
  reason?: string;
  historical: Array<{ period_date: string; median_price_sqft_inr: number; data_origin: string }>;
  forecast: Array<{
    period_date: string;
    predicted_median_psf: number;
    lower_bound_psf: number;
    upper_bound_psf: number;
  }>;
  model_info: {
    model_name: string;
    algorithm: string;
    version?: string;
    last_training_date?: string;
    last_data_update?: string | null;
    beats_baseline?: boolean;
    baseline_rmse?: number;
    skill_vs_baseline_pct?: number;
    candidates_compared?: CandidateEval[];
  } | null;
  validation: {
    mae?: number;
    rmse?: number;
    mape?: number;
    wape?: number;
    directional_accuracy?: number;
    origins_evaluated?: number;
    available_months?: number;
    required_months?: number;
  } | null;
  data_freshness?: {
    available_months: number;
    required_months: number;
    latest_period: string | null;
    last_collected_at: string | null;
    days_since_latest_observation?: number;
    is_stale: boolean;
    missing_months_count: number;
    data_origin?: string;
  };
  limitations: string[];
}

export const PriceForecastingModule: React.FC<{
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
  const [coverage, setCoverage] = useState<ForecastCoverageResponse | null>(null);
  const [showCoverage, setShowCoverage] = useState(false);

  const [stateId, setStateId] = useState<string>(initialStateId ? String(initialStateId) : "");
  const [cityId, setCityId] = useState<string>(initialCityId ? String(initialCityId) : "");
  const [localityId, setLocalityId] = useState<string>(initialLocalityId ? String(initialLocalityId) : "");
  const didAutoInitRef = useRef<boolean>(initialStateId != null || initialCityId != null);
  const [segment, setSegment] = useState<string>("residential");
  const [category, setCategory] = useState<string>("apartment");
  const [obsType, setObsType] = useState<string>("asking_price");
  const [horizon, setHorizon] = useState<number>(12);
  const [data, setData] = useState<ForecastResponse | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    apiFetch<ForecastCoverageResponse>("/market/forecast/coverage")
      .then(setCoverage)
      .catch(() => {});
  }, []);

  const stateIdByCityId = useMemo(() => {
    const m = new Map<number, number>();
    (geo?.cities || []).forEach((c) => m.set(c.id, c.state_id));
    return m;
  }, [geo]);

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

  const rawCityList = coverage?.cities?.length ? coverage.cities : geo?.cities || [];
  const filteredForecastCities = useMemo(() => {
    if (!stateId) return rawCityList;
    const targetState = Number(stateId);
    return rawCityList.filter((c: any) => {
      const id = c.city_id ?? c.id;
      const sid = c.state_id ?? stateIdByCityId.get(id);
      return sid === targetState;
    });
  }, [rawCityList, stateId, stateIdByCityId]);

  useEffect(() => {
    if (!cityId && !localityId) return;
    setLoading(true);
    const params = new URLSearchParams({
      property_category: category,
      property_segment: segment,
      observation_type: obsType,
      horizon_months: String(horizon),
    });
    if (localityId) params.set("locality_id", localityId);
    else if (cityId) params.set("city_id", cityId);

    apiFetch<ForecastResponse>(`/market/forecast?${params.toString()}`)
      .then(setData)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [cityId, localityId, segment, category, obsType, horizon]);

  const histPoints = data?.historical || [];
  const fcPoints = data?.forecast || [];
  const lastHist = histPoints.length > 0 ? histPoints[histPoints.length - 1] : null;
  const splitPeriod = lastHist ? lastHist.period_date.slice(0, 7) : undefined;

  const chartData = [
    ...histPoints.map((h, idx) => ({
      period: h.period_date.slice(0, 7),
      historical: h.median_price_sqft_inr,
      // Anchor dashed line cleanly at final historical observation when forecast exists
      predicted: idx === histPoints.length - 1 && fcPoints.length > 0 ? h.median_price_sqft_inr : (null as number | null),
      band: null as [number, number] | null,
    })),
    ...fcPoints.map((f) => ({
      period: f.period_date.slice(0, 7),
      historical: null as number | null,
      predicted: f.predicted_median_psf,
      band: [f.lower_bound_psf, f.upper_bound_psf] as [number, number],
    })),
  ];

  const localities = (geo?.localities || []).filter((l) => !cityId || l.city_id === Number(cityId));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold text-slate-50">Price Forecasting (Engine B)</h1>
          <p className="text-xs text-slate-400">
            Rolling-origin backtested time-series models vs linear drift baseline with strict sufficiency gating
          </p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          {coverage?.cities && (
            <Badge
              label={`${coverage.forecast_ready_cities} / ${coverage.total_cities} CITIES FORECAST-READY`}
              tone="teal"
            />
          )}
          {data?.reliability_tier && (
            <Badge
              label={`RELIABILITY: ${data.reliability_tier.toUpperCase()}`}
              tone={data.reliability_tier === "unavailable" ? "rose" : "sky"}
            />
          )}
          {data?.is_simulated_forecast && <Badge label="SIMULATED FORECAST (DEMO SERIES)" tone="amber" />}
        </div>
      </div>

      {/* Collapsible India-Wide Forecast Availability Matrix */}
      {coverage?.cities && (
        <div className="bg-navy-900 border border-slate-800 rounded-lg p-3 text-xs">
          <button
            type="button"
            onClick={() => setShowCoverage((p) => !p)}
            className="w-full flex items-center justify-between text-slate-200 font-medium"
          >
            <span>
              {coverage.total_cities}-City Historical Depth &amp; Forecast Availability ({coverage.forecast_ready_cities} Ready •{" "}
              {coverage.total_cities - coverage.forecast_ready_cities} Insufficient/Pending)
            </span>
            <ChevronDown className={`w-4 h-4 transition-transform ${showCoverage ? "rotate-180" : ""}`} />
          </button>

          {showCoverage && (
            <div className="mt-3 overflow-x-auto max-h-60 overflow-y-auto border-t border-slate-800 pt-2">
              <table className="w-full text-left text-[11px]">
                <thead className="text-slate-400 border-b border-slate-800">
                  <tr>
                    <th className="py-1.5 pr-2">City</th>
                    <th className="py-1.5 pr-2">Status</th>
                    <th className="py-1.5 pr-2 text-right">Months</th>
                    <th className="py-1.5 pr-2">Supported Horizons</th>
                    <th className="py-1.5">Latest Period</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {coverage.cities.map((c) => (
                    <tr key={c.city_id}>
                      <td className="py-1.5 pr-2 font-medium text-slate-200">{c.city_name}, {c.state_name}</td>
                      <td className="py-1.5 pr-2"><AvailabilityBadge status={c.data_availability_status} /></td>
                      <td className="py-1.5 pr-2 text-right font-mono">{c.available_months}m</td>
                      <td className="py-1.5 pr-2 font-mono">
                        {c.supported_horizons.length > 0 ? c.supported_horizons.map((h) => `${h}m`).join(", ") : "Unavailable"}
                      </td>
                      <td className="py-1.5 font-mono text-slate-400">{c.latest_period || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Controls */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-7 gap-2.5 bg-navy-900 border border-slate-800 rounded-lg p-3.5 text-xs">
        <div>
          <label className="block text-[11px] text-slate-400 mb-1">
            State / UT ({geo?.states?.length || 0})
          </label>
          <select
            aria-label="Forecast State or UT"
            value={stateId}
            onChange={(e) => {
              const nextState = e.target.value;
              didAutoInitRef.current = true;
              setStateId(nextState);
              const matching = nextState
                ? rawCityList.filter((c: any) => (c.state_id ?? stateIdByCityId.get(c.city_id ?? c.id)) === Number(nextState))
                : rawCityList;
              const first: any = matching[0];
              const nextCity = first ? String(first.city_id ?? first.id) : "";
              setCityId(nextCity);
              setLocalityId("");
              onScopeChange?.({
                stateId: nextState ? Number(nextState) : null,
                cityId: nextCity ? Number(nextCity) : null,
                localityId: null,
              });
            }}
            className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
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
          <label className="block text-[11px] text-slate-400 mb-1">
            City ({filteredForecastCities.length} Cities)
          </label>
          <select
            aria-label="Forecast City"
            value={cityId}
            onChange={(e) => {
              const nextCity = e.target.value;
              didAutoInitRef.current = true;
              setCityId(nextCity);
              setLocalityId("");
              const sid = nextCity ? stateIdByCityId.get(Number(nextCity)) : null;
              if (sid != null && !stateId) setStateId(String(sid));
              onScopeChange?.({
                stateId: sid ?? (stateId ? Number(stateId) : null),
                cityId: nextCity ? Number(nextCity) : null,
                localityId: null,
              });
            }}
            className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
          >
            {filteredForecastCities.map((c: any) => {
              const id = c.city_id ?? c.id;
              const name = c.city_name ?? c.name;
              const tag =
                c.available_months !== undefined
                  ? c.forecast_available
                    ? `${c.available_months}m Ready`
                    : `${c.available_months}m Unavailable`
                  : c.is_pilot
                  ? "Pilot"
                  : "Sparse";
              return (
                <option key={id} value={id}>
                  {name} ({tag})
                </option>
              );
            })}
          </select>
        </div>

        <div>
          <label className="block text-[11px] text-slate-400 mb-1">Locality</label>
          <select
            aria-label="Forecast Locality"
            value={localityId}
            onChange={(e) => setLocalityId(e.target.value)}
            className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
          >
            <option value="">City Aggregate</option>
            {localities.map((l) => (
              <option key={l.id} value={l.id}>{l.name}</option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-[11px] text-slate-400 mb-1">Segment</label>
          <select
            aria-label="Forecast Segment"
            value={segment}
            onChange={(e) => setSegment(e.target.value)}
            className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
          >
            <option value="residential">Residential</option>
            <option value="commercial">Commercial</option>
          </select>
        </div>

        <div>
          <label className="block text-[11px] text-slate-400 mb-1">Property Category</label>
          <select
            aria-label="Forecast Category"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
          >
            <option value="apartment">Apartment</option>
            <option value="builder_floor">Builder Floor</option>
          </select>
        </div>

        <div>
          <label className="block text-[11px] text-slate-400 mb-1">Price Basis</label>
          <select
            aria-label="Forecast Price Basis"
            value={obsType}
            onChange={(e) => setObsType(e.target.value)}
            className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
          >
            <option value="asking_price">Asking Prices</option>
            <option value="registered_transaction">Registered Transactions</option>
          </select>
        </div>

        <div>
          <label className="block text-[11px] text-slate-400 mb-1">Horizon</label>
          <select
            aria-label="Forecast Horizon"
            value={horizon}
            onChange={(e) => setHorizon(Number(e.target.value))}
            className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
          >
            <option value={3}>3 Months</option>
            <option value={6}>6 Months</option>
            <option value={12}>12 Months</option>
            <option value={24}>24 Months</option>
            <option value={36}>36 Months (Strict Validation)</option>
          </select>
        </div>
      </div>

      {/* Forecast Unavailable Banner */}
      {data && data.data_sufficiency_status !== "sufficient" && (
        <div role="status" className="p-4 rounded-lg bg-amber-950/30 border border-amber-700/50 flex items-start gap-3">
          <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
          <div className="text-xs space-y-1">
            <div className="font-semibold text-amber-200">
              Forecast Unavailable ({data.data_sufficiency_status.toUpperCase()})
            </div>
            <p className="text-amber-100/90">{data.reason}</p>
          </div>
        </div>
      )}

      {/* Historical vs Forecast Chart */}
      <div className="bg-navy-900 border border-slate-800 rounded-lg p-4">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div>
            <h2 className="text-sm font-semibold text-slate-100">
              {data?.geography || "Selected Market"} — Historical Observations vs Projected Trend (80% Interval)
            </h2>
            <p className="text-[11px] text-slate-400">
              Solid blue: historical median • Dashed teal: future estimate (not a guaranteed price)
            </p>
          </div>
          {loading && <span className="text-xs text-teal-400">Running rolling-origin backtest...</span>}
        </div>
        <div className="h-80">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="period" tick={{ fill: "#94a3b8", fontSize: 11 }} />
              <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} domain={["auto", "auto"]} />
              <Tooltip
                contentStyle={{ backgroundColor: "#0f172a", borderColor: "#1e293b", fontSize: 12 }}
              />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              {splitPeriod && <ReferenceLine x={splitPeriod} stroke="#475569" strokeDasharray="3 3" />}
              <Area type="monotone" dataKey="band" name="80% Prediction Interval" stroke="none" fill="#14b8a6" fillOpacity={0.18} />
              <Line type="monotone" dataKey="historical" name="Historical Median (₹/sqft)" stroke="#38bdf8" strokeWidth={2} dot={false} />
              <Line type="monotone" dataKey="predicted" name="Projected Median (₹/sqft)" stroke="#14b8a6" strokeWidth={2.5} strokeDasharray="4 4" dot={false} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Candidate Comparison + Freshness & Limitations */}
      {data && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div className="lg:col-span-7 bg-navy-900 border border-slate-800 rounded-lg p-4 text-xs space-y-3">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <h3 className="text-sm font-semibold text-slate-100">
                Rolling-Origin Backtest Comparison
              </h3>
              {data.model_info?.beats_baseline !== undefined && (
                <Badge
                  label={
                    data.model_info.beats_baseline
                      ? `BEATS DRIFT BASELINE (+${data.model_info.skill_vs_baseline_pct}% RMSE SKILL)`
                      : "BASELINE COMPETITIVE / SELECTED"
                  }
                  tone={data.model_info.beats_baseline ? "emerald" : "slate"}
                />
              )}
            </div>

            {data.model_info?.candidates_compared && data.model_info.candidates_compared.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-[11px]">
                  <thead className="text-slate-400 border-b border-slate-800">
                    <tr>
                      <th className="py-1.5 pr-2">Model</th>
                      <th className="py-1.5 pr-2">Algorithm</th>
                      <th className="py-1.5 pr-2 text-right">MAE</th>
                      <th className="py-1.5 pr-2 text-right">RMSE</th>
                      <th className="py-1.5 pr-2 text-right">WAPE</th>
                      <th className="py-1.5 text-right">Dir. Acc</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {data.model_info.candidates_compared.map((c) => {
                      const isWinner = c.model === data.model_info?.model_name;
                      return (
                        <tr key={c.model} className={isWinner ? "bg-teal-500/5" : ""}>
                          <td className="py-1.5 pr-2 font-medium text-slate-100">
                            {c.model} {isWinner && <Badge label="SELECTED" tone="teal" />}
                          </td>
                          <td className="py-1.5 pr-2 text-slate-400 font-mono">{c.algorithm}</td>
                          <td className="py-1.5 pr-2 text-right font-mono">{formatPSF(c.mae)}</td>
                          <td className="py-1.5 pr-2 text-right font-mono">{formatPSF(c.rmse)}</td>
                          <td className="py-1.5 pr-2 text-right font-mono">{c.wape}%</td>
                          <td className="py-1.5 text-right font-mono">{c.directional_accuracy}%</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-slate-400">No forecasting model executed due to insufficient historical depth.</p>
            )}
          </div>

          <div className="lg:col-span-5 bg-navy-900 border border-slate-800 rounded-lg p-4 text-xs space-y-3">
            <h3 className="text-sm font-semibold text-slate-100 flex items-center gap-1.5">
              <Clock className="w-4 h-4 text-teal-400" /> Data Freshness & Limitations
            </h3>
            {data.data_freshness && (
              <div className="grid grid-cols-2 gap-2 p-2.5 rounded bg-navy-950 border border-slate-800 text-[11px]">
                <div>History Depth: <b className="font-mono text-slate-200">{data.data_freshness.available_months}m / {data.data_freshness.required_months}m req</b></div>
                <div>Latest Period: <b className="font-mono text-slate-200">{data.data_freshness.latest_period || "—"}</b></div>
                <div>Missing Gaps: <b className="font-mono text-slate-200">{data.data_freshness.missing_months_count}</b></div>
                <div>Stale Flag: <b className="font-mono text-slate-200">{data.data_freshness.is_stale ? "Yes" : "Fresh"}</b></div>
                <div className="col-span-2 text-slate-400">
                  Generated: <span className="font-mono">{data.forecast_generated_at ? new Date(data.forecast_generated_at).toLocaleString() : "—"}</span>
                </div>
              </div>
            )}
            <ul className="list-disc pl-4 space-y-1 text-slate-300">
              {data.limitations.map((l, i) => (
                <li key={i}>{l}</li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  );
};
