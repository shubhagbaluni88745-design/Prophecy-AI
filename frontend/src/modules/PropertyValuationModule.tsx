import React, { useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, AlertTriangle, Calculator, ChevronDown, Info, ShieldCheck } from "lucide-react";
import { apiFetch, formatINR, formatPSF } from "../api/client";
import { AvailabilityBadge, Badge, OriginBadge } from "../components/Badge";
import { GeoHierarchy } from "../types/api";

interface CityHoldoutMetrics {
  mae: number;
  rmse: number;
  mape: number;
  wape: number;
  r2_score: number;
  sample_count: number;
}

interface CoverageCityItem {
  city_id: number;
  city_name: string;
  state_name: string;
  region: string;
  data_availability_status: string;
  data_coverage_score: number;
  validated_listings_count: number;
  validated_transactions_count: number;
  valuation_model_available: boolean;
  model_name: string | null;
  model_version: string | null;
  training_data_origin: string | null;
  city_holdout_metrics: CityHoldoutMetrics | null;
  unavailable_reason: string | null;
}

interface ValuationCoverageResponse {
  active_model: {
    model_name: string;
    algorithm: string;
    version: string;
    training_data_origin: string;
    supported_property_types: string[];
    supported_property_segments: string[];
    observation_date_range: { min_date: string; max_date: string } | null;
  };
  modeled_city_count: number;
  total_cities: number;
  cities: CoverageCityItem[];
}

interface ValuationResponse {
  valuation_status: "available" | "unavailable";
  unavailable_reason: string | null;
  city_model_available: boolean;
  city: string;
  state: string | null;
  locality: string | null;
  property_type: string;
  property_segment: string;
  estimated_value_inr: number | null;
  estimated_price_per_sqft_inr: number | null;
  prediction_interval_inr: { lower: number; upper: number; confidence_level: number } | null;
  data_sufficiency_status: string;
  data_coverage_score: number;
  data_availability_status: string;
  model_info: {
    model_name: string;
    algorithm: string;
    version: string;
    trained_at: string;
    training_data_origin: string;
    holdout_mae_psf?: number | null;
    holdout_rmse_psf?: number | null;
    holdout_mape_pct: number | null;
    holdout_r2: number | null;
    supported_property_types?: string[];
    supported_property_segments?: string[];
  };
  city_validation_metrics?: CityHoldoutMetrics | null;
  segment_validation_metrics?: CityHoldoutMetrics | null;
  contributing_factors: Array<{
    feature: string;
    label?: string;
    value: number;
    impact_inr_per_sqft: number;
    direction: string;
  }>;
  explanation_summary: string[];
  comparable_observations: Array<{
    record_type: string;
    title: string;
    price_inr: number;
    built_up_area_sqft: number;
    price_per_sqft_inr: number;
    date: string;
    data_origin: string;
  }>;
  data_sources: Array<{ name: string; slug: string; connection_status: string }>;
  observation_date_range?: { min_date: string; max_date: string } | null;
  data_quality_warnings: string[];
  is_simulated_estimate: boolean;
}

export const PropertyValuationModule: React.FC<{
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
  const [coverage, setCoverage] = useState<ValuationCoverageResponse | null>(null);
  const [showCoverageTable, setShowCoverageTable] = useState(false);

  const [stateId, setStateId] = useState<string>(initialStateId ? String(initialStateId) : "");
  const [cityId, setCityId] = useState<string>(initialCityId ? String(initialCityId) : "");
  const [localityId, setLocalityId] = useState<string>(initialLocalityId ? String(initialLocalityId) : "");
  const didAutoInitRef = useRef<boolean>(initialStateId != null || initialCityId != null);
  const [propertySegment, setPropertySegment] = useState("residential");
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

  useEffect(() => {
    apiFetch<ValuationCoverageResponse>("/property/coverage")
      .then(setCoverage)
      .catch(() => {});
  }, []);

  const stateIdByCityId = useMemo(() => {
    const m = new Map<number, number>();
    (geo?.cities || []).forEach((c) => m.set(c.id, c.state_id));
    return m;
  }, [geo]);

  const rawCityList = coverage?.cities?.length ? coverage.cities : geo?.cities || [];
  const filteredValCities = useMemo(() => {
    if (!stateId) return rawCityList;
    const targetState = Number(stateId);
    return rawCityList.filter((c: any) => {
      const id = c.city_id ?? c.id;
      const sid = c.state_id ?? stateIdByCityId.get(id);
      return sid === targetState;
    });
  }, [rawCityList, stateId, stateIdByCityId]);

  const localities = (geo?.localities || []).filter((l) => !cityId || l.city_id === Number(cityId));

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
      const sec62 = geo.localities.find((l) => l.city_id === noida.id);
      if (sec62) setLocalityId(String(sec62.id));
    }
  }, [geo, stateId, cityId]);

  const selectedCoverageCity = useMemo(
    () => coverage?.cities?.find((c) => c.city_id === Number(cityId)) || null,
    [coverage, cityId]
  );

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await apiFetch<ValuationResponse>("/property/valuation", {
        method: "POST",
        body: JSON.stringify({
          city_id: cityId ? Number(cityId) : null,
          locality_id: localityId ? Number(localityId) : null,
          property_segment: propertySegment,
          property_type: propertyType,
          built_up_area_sqft: builtUp,
          carpet_area_sqft: carpet || null,
          bedrooms: propertyType === "plot" ? 0 : bedrooms,
          bathrooms: propertyType === "plot" ? 0 : bathrooms,
          property_age_years: propertyType === "plot" ? 0 : age,
          floor_number: propertyType === "apartment" || propertyType === "builder_floor" ? floorNo : 0,
          total_floors: propertyType === "apartment" || propertyType === "builder_floor" ? totalFloors : 1,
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

  const isPlotOrCommercial = propertyType === "plot" || propertySegment === "commercial";

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div>
          <h1 className="text-xl font-semibold text-slate-50">City-Aware Property Valuation (Engine A)</h1>
          <p className="text-xs text-slate-400">
            Chronologically validated ML regression with city-level gating, conformal prediction intervals & SHAP explanations
          </p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          {coverage && (
            <Badge
              label={`${coverage.modeled_city_count} / ${coverage.total_cities} CITIES MODELED`}
              tone="teal"
            />
          )}
          {coverage?.active_model?.training_data_origin?.includes("synthetic") && (
            <Badge label="DEMO_ONLY (SYNTHETIC NCR)" tone="amber" />
          )}
          {result?.is_simulated_estimate && <Badge label="DEMO_ONLY ESTIMATE" tone="amber" />}
        </div>
      </div>

      {/* Collapsible City-Wise Valuation Model Coverage Matrix */}
      {coverage?.cities && (
        <div className="bg-navy-900 border border-slate-800 rounded-lg p-3 text-xs">
          <button
            type="button"
            onClick={() => setShowCoverageTable((p) => !p)}
            className="w-full flex items-center justify-between text-slate-200 font-medium"
          >
            <span>
              City-Wise Model Availability & Holdout Metrics ({coverage.modeled_city_count} NCR Pilot Cities [DEMO_ONLY] •{" "}
              {coverage.total_cities - coverage.modeled_city_count} Expansion Cities Gated)
            </span>
            <ChevronDown className={`w-4 h-4 transition-transform ${showCoverageTable ? "rotate-180" : ""}`} />
          </button>

          {showCoverageTable && (
            <div className="mt-3 overflow-x-auto max-h-64 overflow-y-auto border-t border-slate-800 pt-2">
              <table className="w-full text-left text-[11px]">
                <thead className="text-slate-400 border-b border-slate-800">
                  <tr>
                    <th className="py-1.5 pr-2">City</th>
                    <th className="py-1.5 pr-2">Status</th>
                    <th className="py-1.5 pr-2 text-right">Train/Val Listings</th>
                    <th className="py-1.5 pr-2 text-right">City Holdout MAE</th>
                    <th className="py-1.5 pr-2 text-right">City MAPE</th>
                    <th className="py-1.5">Model Availability</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {coverage.cities.map((c) => (
                    <tr key={c.city_id}>
                      <td className="py-1.5 pr-2 font-medium text-slate-200">{c.city_name}, {c.state_name}</td>
                      <td className="py-1.5 pr-2"><AvailabilityBadge status={c.data_availability_status} /></td>
                      <td className="py-1.5 pr-2 text-right font-mono">{c.validated_listings_count}</td>
                      <td className="py-1.5 pr-2 text-right font-mono">{c.city_holdout_metrics ? formatPSF(c.city_holdout_metrics.mae) : "—"}</td>
                      <td className="py-1.5 pr-2 text-right font-mono">{c.city_holdout_metrics ? `${c.city_holdout_metrics.mape}%` : "—"}</td>
                      <td className="py-1.5">
                        {c.valuation_model_available ? (
                          <Badge
                            label={
                              c.training_data_origin === "synthetic_demo" || c.data_availability_status === "demonstration_data_only"
                                ? `DEMO_ONLY (${c.model_name})`
                                : `READY (${c.model_name})`
                            }
                            tone={
                              c.training_data_origin === "synthetic_demo" || c.data_availability_status === "demonstration_data_only"
                                ? "amber"
                                : "teal"
                            }
                          />
                        ) : (
                          <span className="text-slate-400">{c.unavailable_reason}</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <form onSubmit={handleSubmit} className="lg:col-span-5 bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3 text-xs">
          <div>
            <label className="block text-slate-400 mb-1">
              State / UT ({geo?.states?.length || 0})
            </label>
            <select
              aria-label="Valuation State or UT"
              value={stateId}
              onChange={(e) => {
                const nextState = e.target.value;
                didAutoInitRef.current = true;
                setStateId(nextState);
                const matching = nextState
                  ? rawCityList.filter((c: any) => (c.state_id ?? stateIdByCityId.get(c.city_id ?? c.id)) === Number(nextState))
                  : rawCityList;
                const firstCity: any = matching[0];
                const cid = firstCity ? String(firstCity.city_id ?? firstCity.id) : "";
                setCityId(cid);
                const firstLoc = cid ? (geo?.localities || []).find((l) => l.city_id === Number(cid)) : null;
                setLocalityId(firstLoc ? String(firstLoc.id) : "");
                onScopeChange?.({
                  stateId: nextState ? Number(nextState) : null,
                  cityId: cid ? Number(cid) : null,
                  localityId: firstLoc ? firstLoc.id : null,
                });
              }}
              className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100"
            >
              <option value="">All States &amp; UTs</option>
              {geo?.states.map((s) => (
                <option key={s.id} value={String(s.id)}>
                  {s.name}{s.is_union_territory ? " (UT)" : ""}
                </option>
              ))}
            </select>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-slate-400 mb-1">
                City ({filteredValCities.length} Cities)
              </label>
              <select
                aria-label="Valuation City"
                value={cityId}
                onChange={(e) => {
                  const cid = e.target.value;
                  didAutoInitRef.current = true;
                  setCityId(cid);
                  const first = (geo?.localities || []).find((l) => l.city_id === Number(cid));
                  setLocalityId(first ? String(first.id) : "");
                  const sid = cid ? stateIdByCityId.get(Number(cid)) : null;
                  if (sid != null && !stateId) setStateId(String(sid));
                  onScopeChange?.({
                    stateId: sid ?? (stateId ? Number(stateId) : null),
                    cityId: cid ? Number(cid) : null,
                    localityId: first ? first.id : null,
                  });
                }}
                className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100"
              >
                {filteredValCities.map((c: any) => {
                  const id = c.city_id ?? c.id;
                  const name = c.city_name ?? c.name;
                  const ready = c.valuation_model_available ?? c.is_pilot;
                  const isDemo =
                    ready &&
                    (c.training_data_origin === "synthetic_demo" ||
                      c.data_availability_status === "demonstration_data_only" ||
                      c.is_pilot);
                  return (
                    <option key={id} value={id}>
                      {name} {ready ? (isDemo ? "(DEMO_ONLY — Synthetic)" : "(Model Ready)") : "(No Model)"}
                    </option>
                  );
                })}
              </select>
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Locality</label>
              <select
                aria-label="Valuation Locality"
                value={localityId}
                onChange={(e) => setLocalityId(e.target.value)}
                disabled={localities.length === 0}
                className="w-full bg-navy-950 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100 disabled:opacity-50"
              >
                {localities.length === 0 ? (
                  <option value="">No localities ingested</option>
                ) : (
                  localities.map((l) => (
                    <option key={l.id} value={l.id}>{l.name}</option>
                  ))
                )}
              </select>
            </div>
          </div>

          {selectedCoverageCity && !selectedCoverageCity.valuation_model_available && (
            <div className="p-2.5 rounded bg-amber-950/30 border border-amber-700/40 text-amber-200 flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-amber-400" />
              <span>{selectedCoverageCity.unavailable_reason}</span>
            </div>
          )}

          {selectedCoverageCity &&
            selectedCoverageCity.valuation_model_available &&
            (selectedCoverageCity.training_data_origin === "synthetic_demo" ||
              selectedCoverageCity.data_availability_status === "demonstration_data_only") && (
              <div className="p-2.5 rounded bg-amber-950/30 border border-amber-700/40 text-amber-200 flex items-start gap-2">
                <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-amber-400" />
                <span>
                  DEMO_ONLY Coverage ({selectedCoverageCity.city_name}): Trained solely on synthetic_demo residential
                  listings and not validated against verified real property transactions.
                </span>
              </div>
            )}

          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="block text-slate-400 mb-1">Segment</label>
              <select
                aria-label="Property Segment"
                value={propertySegment}
                onChange={(e) => setPropertySegment(e.target.value)}
                className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
              >
                <option value="residential">Residential</option>
                <option value="commercial">Commercial (Unsupported)</option>
              </select>
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Property Type</label>
              <select
                aria-label="Property Type"
                value={propertyType}
                onChange={(e) => setPropertyType(e.target.value)}
                className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
              >
                <option value="apartment">Apartment</option>
                <option value="builder_floor">Builder Floor</option>
                <option value="independent_house">Independent House</option>
                <option value="villa">Villa</option>
                <option value="plot">Plot (Unsupported)</option>
              </select>
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Condition</label>
              <select
                value={condition}
                onChange={(e) => setCondition(e.target.value)}
                className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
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

          {!isPlotOrCommercial && (
            <>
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
            </>
          )}

          {error && (
            <div className="p-2.5 rounded bg-rose-950/50 border border-rose-700 text-rose-200">{error}</div>
          )}

          <button
            type="submit"
            disabled={loading || !cityId}
            className="w-full py-2 px-4 rounded bg-teal-600 hover:bg-teal-500 text-white font-medium flex items-center justify-center gap-2 transition disabled:opacity-50"
          >
            <Calculator className="w-4 h-4" />
            {loading ? "Validating & Computing..." : "Estimate Property Valuation"}
          </button>
        </form>

        <div className="lg:col-span-7 space-y-4">
          {!result ? (
            <div className="bg-navy-900 border border-dashed border-slate-800 rounded-lg p-8 text-center text-xs text-slate-400">
              Select a city, locality, and property characteristics to run the city-aware valuation pipeline.
            </div>
          ) : result.valuation_status === "unavailable" ? (
            <div className="bg-navy-900 border border-amber-700/50 rounded-lg p-5 space-y-3 text-xs">
              <div className="flex items-start gap-2.5">
                <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
                <div>
                  <div className="text-sm font-semibold text-amber-200">
                    Property Valuation Unavailable for {result.city} ({result.property_segment} / {result.property_type})
                  </div>
                  <p className="text-slate-300 mt-1">{result.unavailable_reason}</p>
                </div>
              </div>
              <div className="flex flex-wrap gap-2 pt-2 border-t border-slate-800">
                <AvailabilityBadge status={result.data_availability_status} />
                <Badge label={`COVERAGE ${Math.round(result.data_coverage_score * 100)}%`} tone="slate" />
              </div>
              {result.comparable_observations.length > 0 && (
                <div className="pt-2">
                  <div className="text-[11px] font-semibold text-slate-300 mb-1.5">Available Sparse Comparables</div>
                  {result.comparable_observations.map((c, idx) => (
                    <div key={idx} className="flex justify-between p-2 rounded bg-navy-950/60 border border-slate-800 mb-1">
                      <span>{c.title}</span>
                      <span className="font-mono text-teal-300">{formatPSF(c.price_per_sqft_inr)}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ) : (
            <>
              <div className="bg-navy-900 border border-slate-800 rounded-lg p-4">
                {result.is_simulated_estimate && (
                  <div className="mb-3 p-2.5 rounded bg-amber-950/40 border border-amber-600/50 text-xs text-amber-200 flex items-center justify-between gap-2 flex-wrap">
                    <div className="flex items-center gap-2">
                      <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />
                      <span>
                        <strong>DEMO_ONLY Prediction ({result.city}):</strong> Generated by a synthetic-data model
                        ({result.model_info.training_data_origin}); not validated against real registered transactions.
                      </span>
                    </div>
                    <OriginBadge origin={result.model_info.training_data_origin} />
                  </div>
                )}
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
                      {formatINR(result.prediction_interval_inr?.lower)} — {formatINR(result.prediction_interval_inr?.upper)}
                    </div>
                  </div>
                </div>

                <div className="mt-4 pt-3 border-t border-slate-800 text-[11px] text-slate-400 flex flex-wrap gap-3 items-center">
                  <span>Model: <b className="text-slate-200">{result.model_info.model_name}</b> ({result.model_info.version})</span>
                  <span>Overall Holdout R²: <b className="text-slate-200">{result.model_info.holdout_r2}</b></span>
                  {result.city_validation_metrics && (
                    <span>
                      {result.city} Holdout MAE: <b className="text-teal-300">{formatPSF(result.city_validation_metrics.mae)}</b> ({result.city_validation_metrics.mape}% MAPE)
                    </span>
                  )}
                  <Badge label={`SUFFICIENCY: ${result.data_sufficiency_status.toUpperCase()}`} tone="teal" />
                </div>

                <div className="mt-2 text-[11px] text-slate-400 flex flex-wrap gap-4">
                  <span>
                    Observation Window:{" "}
                    <b className="font-mono text-slate-300">
                      {result.observation_date_range ? `${result.observation_date_range.min_date} to ${result.observation_date_range.max_date}` : "—"}
                    </b>
                  </span>
                  <span>
                    Sources: <b className="text-slate-300">{result.data_sources.map((s) => s.name).join(", ") || "—"}</b>
                  </span>
                </div>

                {result.data_quality_warnings.length > 0 && (
                  <div className="mt-3 p-2.5 rounded bg-amber-950/30 border border-amber-700/40 text-xs text-amber-200 flex items-start gap-2">
                    <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                    <div>{result.data_quality_warnings.join(" ")}</div>
                  </div>
                )}
              </div>

              <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-slate-100 flex items-center gap-1.5">
                    <ShieldCheck className="w-4 h-4 text-teal-400" /> Explainability & SHAP Contributions (₹/sqft)
                  </h3>
                  <Badge label="ASSOCIATION ≠ CAUSATION" tone="slate" />
                </div>

                <div className="p-2.5 rounded bg-navy-950/80 border border-slate-800 text-xs text-slate-300 space-y-1">
                  {result.explanation_summary.map((line, i) => (
                    <div key={i} className="flex items-start gap-1.5">
                      <Info className="w-3.5 h-3.5 text-teal-400 shrink-0 mt-0.5" />
                      <span>{line}</span>
                    </div>
                  ))}
                </div>

                <div className="space-y-1.5">
                  {result.contributing_factors.map((f) => (
                    <div key={f.feature} className="flex items-center justify-between text-xs bg-navy-950/60 px-3 py-2 rounded border border-slate-800/80">
                      <span className="text-slate-300">
                        {f.label || f.feature} <span className="font-mono text-slate-500">({f.value})</span>
                      </span>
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
                      <div className="text-right flex items-center gap-2">
                        <div>
                          <div className="font-mono text-slate-100">{formatINR(c.price_inr)}</div>
                          <div className="text-[11px] font-mono text-teal-300">{formatPSF(c.price_per_sqft_inr)}</div>
                        </div>
                        <OriginBadge origin={c.data_origin} />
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
