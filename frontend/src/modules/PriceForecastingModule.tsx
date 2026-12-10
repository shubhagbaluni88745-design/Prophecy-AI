import React, { useEffect, useState } from "react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertTriangle } from "lucide-react";
import { apiFetch, formatPSF } from "../api/client";
import { Badge } from "../components/Badge";
import { GeoHierarchy } from "../types/api";

interface ForecastResponse {
  geography: string;
  property_category: string;
  observation_type: string;
  horizon_months: number;
  data_sufficiency_status: string;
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
    version: string;
    last_training_date: string;
    last_data_update: string | null;
  } | null;
  validation: {
    mae?: number;
    rmse?: number;
    mape?: number;
    wape?: number;
    directional_accuracy?: number;
    available_months?: number;
    required_months?: number;
  } | null;
  limitations: string[];
}

export const PriceForecastingModule: React.FC<{ geo: GeoHierarchy | null }> = ({ geo }) => {
  const [cityId, setCityId] = useState<string>("");
  const [localityId, setLocalityId] = useState<string>("");
  const [category, setCategory] = useState<string>("apartment");
  const [obsType, setObsType] = useState<string>("asking_price");
  const [horizon, setHorizon] = useState<number>(12);
  const [data, setData] = useState<ForecastResponse | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (geo && !cityId) {
      const noida = geo.cities.find((c) => c.name === "Noida");
      if (noida) setCityId(String(noida.id));
    }
  }, [geo, cityId]);

  const runForecast = () => {
    setLoading(true);
    const params = new URLSearchParams({
      property_category: category,
      observation_type: obsType,
      horizon_months: String(horizon),
    });
    if (localityId) params.set("locality_id", localityId);
    else if (cityId) params.set("city_id", cityId);

    apiFetch<ForecastResponse>(`/market/forecast?${params.toString()}`)
      .then(setData)
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    if (cityId || localityId) runForecast();
  }, [cityId, localityId, category, obsType, horizon]);

  const chartData = [
    ...(data?.historical || []).map((h) => ({
      period: h.period_date.slice(0, 7),
      historical: h.median_price_sqft_inr,
      predicted: null as number | null,
      band: null as [number, number] | null,
    })),
    ...(data?.forecast || []).map((f) => ({
      period: f.period_date.slice(0, 7),
      historical: null as number | null,
      predicted: f.predicted_median_psf,
      band: [f.lower_bound_psf, f.upper_bound_psf] as [number, number],
    })),
  ];

  const localities = (geo?.localities || []).filter((l) => !cityId || l.city_id === Number(cityId));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold text-slate-50">Price Forecasting (Engine B)</h1>
          <p className="text-xs text-slate-400">
            Rolling-origin backtested time-series models (Holt-Winters ETS, ARIMA, XGBoost Lag) with strict data-sufficiency gating
          </p>
        </div>
        {data?.is_simulated_forecast && <Badge label="SIMULATED FORECAST (DEMO SERIES)" tone="amber" />}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 bg-navy-900 border border-slate-800 rounded-lg p-4">
        <div>
          <label className="block text-[11px] text-slate-400 mb-1">City</label>
          <select
            value={cityId}
            onChange={(e) => {
              setCityId(e.target.value);
              setLocalityId("");
            }}
            className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-slate-100"
          >
            {geo?.cities.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} ({c.is_pilot ? "Pilot" : "Sparse"})
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-[11px] text-slate-400 mb-1">Locality</label>
          <select
            value={localityId}
            onChange={(e) => setLocalityId(e.target.value)}
            className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-slate-100"
          >
            <option value="">City Aggregate</option>
            {localities.map((l) => (
              <option key={l.id} value={l.id}>{l.name}</option>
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

        <div>
          <label className="block text-[11px] text-slate-400 mb-1">Price Basis</label>
          <select
            value={obsType}
            onChange={(e) => setObsType(e.target.value)}
            className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-slate-100"
          >
            <option value="asking_price">Asking Prices</option>
            <option value="registered_transaction">Registered Transactions</option>
          </select>
        </div>

        <div>
          <label className="block text-[11px] text-slate-400 mb-1">Horizon</label>
          <select
            value={horizon}
            onChange={(e) => setHorizon(Number(e.target.value))}
            className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-slate-100"
          >
            <option value={3}>3 Months</option>
            <option value={6}>6 Months</option>
            <option value={12}>12 Months</option>
            <option value={24}>24 Months</option>
            <option value={36}>36 Months (Strict Validation)</option>
          </select>
        </div>
      </div>

      {data && data.data_sufficiency_status !== "sufficient" && (
        <div className="p-4 rounded-lg bg-amber-950/30 border border-amber-700/50 flex items-start gap-3">
          <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
          <div className="text-xs space-y-1">
            <div className="font-semibold text-amber-200">
              Forecast Refused ({data.data_sufficiency_status.toUpperCase()})
            </div>
            <p className="text-amber-100/90">{data.reason}</p>
          </div>
        </div>
      )}

      <div className="bg-navy-900 border border-slate-800 rounded-lg p-4">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-sm font-semibold text-slate-100">
            {data?.geography || "Selected Market"} — Historical & Projected Median (80% Prediction Interval)
          </h2>
          {loading && <span className="text-xs text-teal-400">Running backtest...</span>}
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
              <Area type="monotone" dataKey="band" name="80% Prediction Interval" stroke="none" fill="#14b8a6" fillOpacity={0.18} />
              <Line type="monotone" dataKey="historical" name="Historical Median (₹/sqft)" stroke="#38bdf8" strokeWidth={2} dot={false} />
              <Line type="monotone" dataKey="predicted" name="Predicted Median (₹/sqft)" stroke="#14b8a6" strokeWidth={2.5} strokeDasharray="4 4" dot={false} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </div>

      {data && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 text-xs space-y-2">
            <h3 className="text-sm font-semibold text-slate-100">Model & Validation Metadata</h3>
            {data.model_info ? (
              <div className="grid grid-cols-2 gap-2">
                <div>Selected Model: <span className="font-mono text-teal-300">{data.model_info.model_name}</span></div>
                <div>Algorithm: <span className="font-mono">{data.model_info.algorithm}</span></div>
                <div>WAPE: <span className="font-mono">{data.validation?.wape ?? "—"}%</span></div>
                <div>MAPE: <span className="font-mono">{data.validation?.mape ?? "—"}%</span></div>
                <div>RMSE: <span className="font-mono">{formatPSF(data.validation?.rmse)}</span></div>
                <div>Directional Acc: <span className="font-mono">{data.validation?.directional_accuracy ?? "—"}%</span></div>
              </div>
            ) : (
              <p className="text-slate-400">No model executed due to insufficient history.</p>
            )}
          </div>

          <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 text-xs space-y-2">
            <h3 className="text-sm font-semibold text-slate-100">Confidence & Limitations</h3>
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
