import React, { useEffect, useState } from "react";
import { Calculator, AlertCircle } from "lucide-react";
import { apiFetch, formatINR, formatPSF } from "../api/client";
import { Badge } from "../components/Badge";
import { GeoHierarchy } from "../types/api";

interface ValuationResponse {
  estimated_value_inr: number;
  estimated_price_per_sqft_inr: number;
  prediction_interval_inr: { lower: number; upper: number; confidence_level: number };
  model_info: {
    model_name: string;
    algorithm: string;
    version: string;
    training_data_origin: string;
    holdout_mape_pct: number | null;
    holdout_r2: number | null;
  };
  contributing_factors: Array<{
    feature: string;
    value: number;
    impact_inr_per_sqft: number;
    direction: string;
  }>;
  comparable_observations: Array<{
    record_type: string;
    title: string;
    price_inr: number;
    built_up_area_sqft: number;
    price_per_sqft_inr: number;
    date: string;
    data_origin: string;
  }>;
  data_quality_warnings: string[];
  is_simulated_estimate: boolean;
}

export const PropertyValuationModule: React.FC<{ geo: GeoHierarchy | null }> = ({ geo }) => {
  const [cityId, setCityId] = useState<string>("");
  const [localityId, setLocalityId] = useState<string>("");
  const [propertyType, setPropertyType] = useState("apartment");
  const [builtUp, setBuiltUp] = useState(1650);
  const [carpet, setCarpet] = useState(1240);
  const [bedrooms, setBedrooms] = useState(3);
  const [bathrooms, setBathrooms] = useState(3);
  const [age, setAge] = useState(2);
  const [floorNo, setFloorNo] = useState(6);
  const [totalFloors, setTotalFloors] = useState(18);
  const [parking, setParking] = useState(true);
  const [condition, setCondition] = useState("good");
  const [metroKm, setMetroKm] = useState(1.2);
  const [result, setResult] = useState<ValuationResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const localities = (geo?.localities || []).filter((l) => !cityId || l.city_id === Number(cityId));

  useEffect(() => {
    if (geo && !cityId) {
      const noida = geo.cities.find((c) => c.name === "Noida");
      if (noida) {
        setCityId(String(noida.id));
        const sec62 = geo.localities.find((l) => l.city_id === noida.id);
        if (sec62) setLocalityId(String(sec62.id));
      }
    }
  }, [geo, cityId]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await apiFetch<ValuationResponse>("/property/valuation", {
        method: "POST",
        body: JSON.stringify({
          city_id: cityId ? Number(cityId) : null,
          locality_id: Number(localityId),
          property_type: propertyType,
          built_up_area_sqft: builtUp,
          carpet_area_sqft: carpet || null,
          bedrooms,
          bathrooms,
          property_age_years: age,
          floor_number: floorNo,
          total_floors: totalFloors,
          parking_available: parking,
          condition,
          amenities: { metro_proximity_km: metroKm, lift: totalFloors > 4 },
        }),
      });
      setResult(res);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div>
          <h1 className="text-xl font-semibold text-slate-50">Property Valuation (Engine A)</h1>
          <p className="text-xs text-slate-400">
            Chronologically validated regression pipeline with conformal prediction intervals & SHAP factor attribution
          </p>
        </div>
        {result?.is_simulated_estimate && <Badge label="DEMO MODEL ESTIMATE" tone="amber" />}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <form onSubmit={handleSubmit} className="lg:col-span-5 bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3 text-xs">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-slate-400 mb-1">City</label>
              <select
                value={cityId}
                onChange={(e) => {
                  const cid = e.target.value;
                  setCityId(cid);
                  const first = geo?.localities.find((l) => l.city_id === Number(cid));
                  if (first) setLocalityId(String(first.id));
                }}
                className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100"
              >
                {geo?.cities.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Locality</label>
              <select
                value={localityId}
                onChange={(e) => setLocalityId(e.target.value)}
                className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100"
                required
              >
                {localities.map((l) => (
                  <option key={l.id} value={l.id}>{l.name}</option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-slate-400 mb-1">Property Type</label>
              <select
                value={propertyType}
                onChange={(e) => setPropertyType(e.target.value)}
                className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100"
              >
                <option value="apartment">Apartment</option>
                <option value="builder_floor">Builder Floor</option>
                <option value="independent_house">Independent House</option>
                <option value="villa">Villa</option>
              </select>
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Condition</label>
              <select
                value={condition}
                onChange={(e) => setCondition(e.target.value)}
                className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100"
              >
                <option value="new">New / Ready</option>
                <option value="good">Good Resale</option>
                <option value="resale_fair">Older Resale</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-slate-400 mb-1">Built-up Area (sqft)</label>
              <input type="number" min={200} max={25000} value={builtUp} onChange={(e) => setBuiltUp(Number(e.target.value))} className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100" />
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Carpet Area (sqft)</label>
              <input type="number" min={150} max={25000} value={carpet} onChange={(e) => setCarpet(Number(e.target.value))} className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100" />
            </div>
          </div>

          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="block text-slate-400 mb-1">Bedrooms</label>
              <input type="number" min={1} max={10} value={bedrooms} onChange={(e) => setBedrooms(Number(e.target.value))} className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100" />
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Bathrooms</label>
              <input type="number" min={1} max={10} value={bathrooms} onChange={(e) => setBathrooms(Number(e.target.value))} className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100" />
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Age (yrs)</label>
              <input type="number" min={0} max={60} value={age} onChange={(e) => setAge(Number(e.target.value))} className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100" />
            </div>
          </div>

          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="block text-slate-400 mb-1">Floor No.</label>
              <input type="number" min={0} max={80} value={floorNo} onChange={(e) => setFloorNo(Number(e.target.value))} className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100" />
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Total Floors</label>
              <input type="number" min={1} max={80} value={totalFloors} onChange={(e) => setTotalFloors(Number(e.target.value))} className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100" />
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Metro Dist (km)</label>
              <input type="number" step="0.1" min={0.1} max={25} value={metroKm} onChange={(e) => setMetroKm(Number(e.target.value))} className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100" />
            </div>
          </div>

          <label className="flex items-center gap-2 text-slate-300 pt-1">
            <input type="checkbox" checked={parking} onChange={(e) => setParking(e.target.checked)} className="accent-teal-500" />
            Dedicated Parking Available
          </label>

          {error && (
            <div className="p-2.5 rounded bg-rose-950/50 border border-rose-700 text-rose-200">{error}</div>
          )}

          <button
            type="submit"
            disabled={loading || !localityId}
            className="w-full py-2 px-4 rounded bg-teal-600 hover:bg-teal-500 text-white font-medium flex items-center justify-center gap-2 transition disabled:opacity-50"
          >
            <Calculator className="w-4 h-4" />
            {loading ? "Running ML Inference..." : "Estimate Property Valuation"}
          </button>
        </form>

        <div className="lg:col-span-7 space-y-4">
          {!result ? (
            <div className="bg-navy-900 border border-dashed border-slate-800 rounded-lg p-8 text-center text-xs text-slate-400">
              Submit property attributes to run the validated Engine A ML valuation pipeline with SHAP explainability.
            </div>
          ) : (
            <>
              <div className="bg-navy-900 border border-slate-800 rounded-lg p-4">
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                  <div>
                    <div className="text-[11px] text-slate-400 uppercase">Estimated Value</div>
                    <div className="text-2xl font-bold text-teal-300 tabular-nums mt-1">
                      {formatINR(result.estimated_value_inr)}
                    </div>
                  </div>
                  <div>
                    <div className="text-[11px] text-slate-400 uppercase">Estimated Rate</div>
                    <div className="text-xl font-semibold text-slate-100 tabular-nums mt-1">
                      {formatPSF(result.estimated_price_per_sqft_inr)}
                    </div>
                  </div>
                  <div>
                    <div className="text-[11px] text-slate-400 uppercase">80% Prediction Interval</div>
                    <div className="text-xs font-mono text-slate-200 mt-2">
                      {formatINR(result.prediction_interval_inr.lower)} — {formatINR(result.prediction_interval_inr.upper)}
                    </div>
                  </div>
                </div>

                <div className="mt-4 pt-3 border-t border-slate-800 text-[11px] text-slate-400 flex flex-wrap gap-4">
                  <span>Model: <b className="text-slate-200">{result.model_info.model_name}</b> ({result.model_info.algorithm})</span>
                  <span>Holdout MAPE: <b className="text-slate-200">{result.model_info.holdout_mape_pct}%</b></span>
                  <span>Holdout R²: <b className="text-slate-200">{result.model_info.holdout_r2}</b></span>
                </div>

                {result.data_quality_warnings.length > 0 && (
                  <div className="mt-3 p-2.5 rounded bg-amber-950/30 border border-amber-700/40 text-xs text-amber-200 flex items-start gap-2">
                    <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                    <div>{result.data_quality_warnings.join(" ")}</div>
                  </div>
                )}
              </div>

              <div className="bg-navy-900 border border-slate-800 rounded-lg p-4">
                <h3 className="text-sm font-semibold text-slate-100 mb-3">SHAP Feature Contributions (₹/sqft impact)</h3>
                <div className="space-y-2">
                  {result.contributing_factors.map((f) => (
                    <div key={f.feature} className="flex items-center justify-between text-xs bg-navy-950/60 px-3 py-2 rounded border border-slate-800/80">
                      <span className="font-mono text-slate-300">{f.feature} <span className="text-slate-500">({f.value})</span></span>
                      <span className={`font-mono font-semibold tabular-nums ${f.impact_inr_per_sqft >= 0 ? "text-emerald-400" : "text-rose-400"}`}>
                        {f.impact_inr_per_sqft >= 0 ? "+" : ""}₹{f.impact_inr_per_sqft.toLocaleString("en-IN")}/sqft
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="bg-navy-900 border border-slate-800 rounded-lg p-4">
                <h3 className="text-sm font-semibold text-slate-100 mb-3">Comparable Observations (Asking vs Registered Separated)</h3>
                <div className="space-y-2 text-xs">
                  {result.comparable_observations.map((c, idx) => (
                    <div key={idx} className="flex items-center justify-between p-2 rounded bg-navy-950/50 border border-slate-800/70">
                      <div>
                        <div className="text-slate-200 font-medium">{c.title}</div>
                        <div className="text-[11px] text-slate-400">
                          {c.record_type.replace("_", " ")} • {c.built_up_area_sqft} sqft • {c.date}
                        </div>
                      </div>
                      <div className="text-right">
                        <div className="font-mono text-slate-100">{formatINR(c.price_inr)}</div>
                        <div className="text-[11px] font-mono text-teal-300">{formatPSF(c.price_per_sqft_inr)}</div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
