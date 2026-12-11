import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertCircle,
  AlertTriangle,
  Bookmark,
  Edit3,
  FileDown,
  FlaskConical,
  Info,
  RotateCcw,
  Sliders,
  Trash2,
} from "lucide-react";
import { apiFetch, formatINR, formatPSF } from "../api/client";
import { Badge, OriginBadge } from "../components/Badge";
import { LeafletMap, ScenarioMapPoint } from "../components/LeafletMap";
import type { AuthUser, GeoHierarchy } from "../types/api";

interface SavedScenarioItem {
  id: number;
  name: string;
  notes: string;
  city_id: number;
  locality_id: number | null;
  assumptions: Record<string, unknown>;
  latest_result_summary: {
    simulation_status?: string;
    projected_psf_inr?: number | null;
    price_adjustment_pct?: number | null;
  };
  updated_at: string;
}

interface SimulationResponse {
  simulation_status: "simulated" | "unavailable";
  is_hypothetical_scenario: boolean;
  scenario_name: string;
  unavailable_reason?: string;
  generated_at?: string;
  geography: {
    city_id: number;
    city_name: string;
    state_name: string;
    locality_id: number | null;
    locality_name: string | null;
    data_availability_status: string;
  };
  baseline_anchor?: {
    anchor_basis: string;
    horizon_months: number;
    observed_baseline_psf_inr: number;
    observed_period: string | null;
    forecast_available: boolean;
    forecast_baseline_psf_inr: number | null;
    forecast_model_info?: { model_name: string; version: string } | null;
    valuation_model_info?: { model_name: string; version: string; estimated_psf_inr: number } | null;
    data_origin: string;
    is_synthetic: boolean;
    infrastructure_projects_count: number;
  };
  scenario_outputs?: {
    anchor_psf_inr: number;
    projected_psf_inr: number;
    psf_delta_inr: number;
    price_adjustment_pct: number;
    base_purchase_price_inr: number;
    scenario_purchase_price_inr: number;
    price_factor_breakdown: {
      net_price_adjustment_pct: number;
      demand_supply_regime: string;
      factors: Array<{
        variable: string;
        label: string;
        input_display: string;
        impact_pct: number;
        calculation_type: string;
        note: string;
      }>;
    };
    financial_outputs: {
      available: boolean;
      calculation_type: string;
      note: string;
      gross_yield_delta_pp: number | null;
      net_yield_delta_pp: number | null;
      monthly_cash_flow_delta_inr: number | null;
      scenario_metrics: {
        gross_rental_yield_pct: number | null;
        net_rental_yield_pct: number | null;
        monthly_cash_flow_inr: number | null;
      } | null;
      scenario_emi: { monthly_emi_inr: number } | null;
    };
  };
  sensitivity_decomposition?: Array<{
    variable: string;
    label: string;
    input_value: number;
    psf_delta_inr: number;
    price_adjustment_pct: number;
  }>;
  scenario_comparison?: Array<{
    scenario_label: string;
    scenario_kind: string;
    projected_psf_inr: number;
    psf_delta_inr: number;
    price_adjustment_pct: number;
    gross_rental_yield_pct: number | null;
    net_rental_yield_pct: number | null;
    monthly_cash_flow_inr: number | null;
  }>;
  locality_scenarios?: ScenarioMapPoint[];
  limitations?: string[];
  disclaimer: string;
}

export const MarketSimulationModule: React.FC<{
  user: AuthUser | null;
  geo?: GeoHierarchy | null;
  initialStateId?: number | null;
  initialCityId?: number | null;
  initialLocalityId?: number | null;
  initialScenarioId?: number | null;
  onScopeChange?: (scope: { stateId?: number | null; cityId?: number | null; localityId?: number | null }) => void;
}> = ({
  user,
  geo = null,
  initialStateId = null,
  initialCityId = null,
  initialLocalityId = null,
  initialScenarioId = null,
  onScopeChange,
}) => {
  const [internalGeo, setInternalGeo] = useState<GeoHierarchy | null>(geo);
  const activeGeo = geo || internalGeo;

  const [scenarioName, setScenarioName] = useState("Rate Hike & Supply Test");
  const [stateId, setStateId] = useState<string>(initialStateId ? String(initialStateId) : "");
  const [cityId, setCityId] = useState<string>(initialCityId ? String(initialCityId) : "");
  const [localityId, setLocalityId] = useState<string>(initialLocalityId ? String(initialLocalityId) : "");
  const didAutoInitRef = useRef<boolean>(initialStateId != null || initialCityId != null);
  const [horizonMonths, setHorizonMonths] = useState<number>(12);

  // 9 Explicit Scenario Assumptions
  const [rateBps, setRateBps] = useState<number>(100);
  const [demandPct, setDemandPct] = useState<number>(-5);
  const [supplyPct, setSupplyPct] = useState<number>(5);
  const [rentDemandPct, setRentDemandPct] = useState<number>(4);
  const [infraDelay, setInfraDelay] = useState<number>(6);
  const [opexPct, setOpexPct] = useState<number>(10);
  const [inflationPct, setInflationPct] = useState<number>(1.0);
  const [vacancyDeltaPp, setVacancyDeltaPp] = useState<number>(2.0);
  const [localityCustomPct, setLocalityCustomPct] = useState<number>(0);

  // Optional asset params for mathematical yield/cashflow calculation
  const [monthlyRent, setMonthlyRent] = useState<string>("36000");
  const [baseRatePct, setBaseRatePct] = useState<string>("8.65");
  const [useFinancing, setUseFinancing] = useState<boolean>(true);

  const [result, setResult] = useState<SimulationResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  // Saved user scenarios
  const [savedList, setSavedList] = useState<SavedScenarioItem[]>([]);
  const [saveMsg, setSaveMsg] = useState<string | null>(null);
  const [renameId, setRenameId] = useState<number | null>(null);
  const [renameText, setRenameText] = useState<string>("");
  const [pdfExporting, setPdfExporting] = useState<boolean>(false);

  useEffect(() => {
    if (!geo && !internalGeo) {
      apiFetch<GeoHierarchy>("/market/states")
        .then(setInternalGeo)
        .catch(() => {});
    }
  }, [geo, internalGeo]);

  useEffect(() => {
    if (initialStateId != null) {
      setStateId(String(initialStateId));
      didAutoInitRef.current = true;
    }
    if (initialCityId != null) {
      setCityId(String(initialCityId));
      didAutoInitRef.current = true;
    }
    if (initialLocalityId != null) setLocalityId(String(initialLocalityId));
  }, [initialStateId, initialCityId, initialLocalityId]);

  useEffect(() => {
    if (!activeGeo?.cities.length || didAutoInitRef.current || stateId || cityId) return;
    didAutoInitRef.current = true;
    const noida = activeGeo.cities.find((c) => c.name === "Noida") || activeGeo.cities[0];
    setCityId(String(noida.id));
  }, [activeGeo, stateId, cityId]);

  const filteredCities = useMemo(() => {
    const all = activeGeo?.cities || [];
    if (!stateId) return all;
    return all.filter((c) => c.state_id === Number(stateId));
  }, [activeGeo, stateId]);

  const cityLocalities = useMemo(() => {
    if (!activeGeo || !cityId) return [];
    return activeGeo.localities.filter((l) => String(l.city_id) === cityId);
  }, [activeGeo, cityId]);

  const selectedCity = useMemo(
    () => activeGeo?.cities.find((c) => String(c.id) === cityId) || null,
    [activeGeo, cityId]
  );

  const loadSavedScenarios = useCallback(async () => {
    if (!user) {
      setSavedList([]);
      return;
    }
    try {
      const res = await apiFetch<{ items: SavedScenarioItem[] }>("/simulation/scenarios");
      setSavedList(res.items || []);
    } catch {
      setSavedList([]);
    }
  }, [user]);

  useEffect(() => {
    void loadSavedScenarios();
  }, [loadSavedScenarios]);

  const buildAssumptionsPayload = useCallback(
    () => ({
      city_id: Number(cityId),
      locality_id: localityId ? Number(localityId) : null,
      property_segment: "residential",
      property_type: "apartment",
      horizon_months: horizonMonths,
      interest_rate_delta_bps: rateBps,
      property_demand_change_pct: demandPct,
      housing_supply_change_pct: supplyPct,
      rental_demand_change_pct: rentDemandPct,
      infra_delay_months: infraDelay,
      operating_cost_change_pct: opexPct,
      inflation_delta_pct: inflationPct,
      vacancy_rate_delta_pp: vacancyDeltaPp,
      locality_custom_adjustment_pct: localityCustomPct,
      built_up_area_sqft: 1500,
      expected_monthly_rent_inr: monthlyRent.trim() ? Number(monthlyRent) : null,
      base_vacancy_rate_pct: 5,
      monthly_maintenance_inr: 4000,
      annual_property_tax_inr: 12000,
      use_financing: useFinancing,
      base_interest_rate_pct: useFinancing && baseRatePct.trim() ? Number(baseRatePct) : null,
      loan_tenure_years: useFinancing ? 20 : null,
    }),
    [
      cityId,
      localityId,
      horizonMonths,
      rateBps,
      demandPct,
      supplyPct,
      rentDemandPct,
      infraDelay,
      opexPct,
      inflationPct,
      vacancyDeltaPp,
      localityCustomPct,
      monthlyRent,
      useFinancing,
      baseRatePct,
    ]
  );

  const runSimulation = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!cityId) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<SimulationResponse>("/simulation/run", {
        method: "POST",
        body: JSON.stringify({
          scenario_name: scenarioName,
          assumptions: buildAssumptionsPayload(),
          include_comparison: true,
        }),
      });
      setResult(res);
    } catch (err) {
      setError((err as Error).message || "Scenario simulation failed.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (cityId && !result && !loading) {
      void runSimulation();
    }
  }, [cityId]);

  const applyPreset = (kind: "conservative" | "optimistic" | "reset") => {
    if (kind === "conservative") {
      setScenarioName("Hypothetical Conservative Stress");
      setRateBps(125);
      setDemandPct(-10);
      setSupplyPct(8);
      setRentDemandPct(-8);
      setInfraDelay(12);
      setOpexPct(15);
      setInflationPct(1.5);
      setVacancyDeltaPp(4);
      setLocalityCustomPct(0);
    } else if (kind === "optimistic") {
      setScenarioName("Hypothetical Optimistic Case");
      setRateBps(-75);
      setDemandPct(10);
      setSupplyPct(-5);
      setRentDemandPct(8);
      setInfraDelay(-3);
      setOpexPct(-5);
      setInflationPct(-0.5);
      setVacancyDeltaPp(-2);
      setLocalityCustomPct(0);
    } else {
      setScenarioName("Baseline (Zero Shock)");
      setRateBps(0);
      setDemandPct(0);
      setSupplyPct(0);
      setRentDemandPct(0);
      setInfraDelay(0);
      setOpexPct(0);
      setInflationPct(0);
      setVacancyDeltaPp(0);
      setLocalityCustomPct(0);
    }
  };

  const handleSaveScenario = async () => {
    setSaveMsg(null);
    try {
      const saved = await apiFetch<{ id: number; name: string }>("/simulation/scenarios", {
        method: "POST",
        body: JSON.stringify({
          name: scenarioName,
          notes: "Saved from Market Simulation workspace",
          assumptions: buildAssumptionsPayload(),
        }),
      });
      setSaveMsg(`Saved scenario "${saved.name}".`);
      await loadSavedScenarios();
    } catch (err) {
      setSaveMsg(`Save requires authentication: ${(err as Error).message}`);
    }
  };

  const restoreSaved = async (sid: number) => {
    try {
      const full = await apiFetch<{
        id: number;
        name: string;
        assumptions: Record<string, unknown>;
        result: SimulationResponse;
      }>(`/simulation/scenarios/${sid}`);
      const a = full.assumptions;
      setScenarioName(full.name);
      if (a.city_id) setCityId(String(a.city_id));
      setLocalityId(a.locality_id ? String(a.locality_id) : "");
      setRateBps(Number(a.interest_rate_delta_bps ?? 0));
      setDemandPct(Number(a.property_demand_change_pct ?? 0));
      setSupplyPct(Number(a.housing_supply_change_pct ?? 0));
      setRentDemandPct(Number(a.rental_demand_change_pct ?? 0));
      setInfraDelay(Number(a.infra_delay_months ?? 0));
      setOpexPct(Number(a.operating_cost_change_pct ?? 0));
      setInflationPct(Number(a.inflation_delta_pct ?? 0));
      setVacancyDeltaPp(Number(a.vacancy_rate_delta_pp ?? 0));
      setLocalityCustomPct(Number(a.locality_custom_adjustment_pct ?? 0));
      setResult(full.result);
      setSaveMsg(`Restored "${full.name}".`);
    } catch (err) {
      setSaveMsg(`Could not restore scenario: ${(err as Error).message}`);
    }
  };

  const handleRename = async (sid: number) => {
    if (!renameText.trim()) return;
    try {
      await apiFetch(`/simulation/scenarios/${sid}`, {
        method: "PATCH",
        body: JSON.stringify({ name: renameText.trim() }),
      });
      setRenameId(null);
      setRenameText("");
      await loadSavedScenarios();
    } catch (err) {
      setSaveMsg(`Rename failed: ${(err as Error).message}`);
    }
  };

  const handleDelete = async (sid: number) => {
    try {
      await apiFetch(`/simulation/scenarios/${sid}`, { method: "DELETE" });
      await loadSavedScenarios();
    } catch (err) {
      setSaveMsg(`Delete failed: ${(err as Error).message}`);
    }
  };

  useEffect(() => {
    if (initialScenarioId && user) {
      void restoreSaved(initialScenarioId);
    }
  }, [initialScenarioId, user?.id]);

  const handleExportPdf = async () => {
    if (!cityId) return;
    setPdfExporting(true);
    setSaveMsg(null);
    try {
      const token = localStorage.getItem("prophecy_token");
      const headers: Record<string, string> = { "Content-Type": "application/json" };
      if (token) headers["Authorization"] = `Bearer ${token}`;
      const resp = await fetch("/api/v1/agent/reports/export-pdf", {
        method: "POST",
        headers,
        body: JSON.stringify({
          report_type: "market_scenario",
          city_id: Number(cityId),
          locality_id: localityId ? Number(localityId) : null,
          horizon_months: horizonMonths,
          scenario_assumptions: buildAssumptionsPayload(),
        }),
      });
      if (!resp.ok) {
        const errBody = await resp.json().catch(() => ({}));
        throw new Error(errBody.detail || `PDF export failed (HTTP ${resp.status}). Sign in required.`);
      }
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `prophecy_scenario_${cityId}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setSaveMsg("Hypothetical scenario PDF exported.");
    } catch (err) {
      setSaveMsg((err as Error).message);
    } finally {
      setPdfExporting(false);
    }
  };

  const so = result?.scenario_outputs;
  const fin = so?.financial_outputs;
  const anchor = result?.baseline_anchor;
  const focusCenter = selectedCity
    ? { lat: selectedCity.latitude, lon: selectedCity.longitude, zoom: 11, key: `sim-${selectedCity.id}` }
    : null;

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-50 flex items-center gap-2">
            <FlaskConical className="w-5 h-5 text-teal-400" /> Scenario-Based Market Simulation
          </h1>
          <p className="text-xs text-slate-400">
            Explore hypothetical macroeconomic, demand/supply, infrastructure timing, and cash-flow stress scenarios — explicitly distinguished from verified market facts
          </p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <Badge label="HYPOTHETICAL SIMULATION ONLY" tone="amber" />
          <Badge label="NOT A FORECAST OR APPRAISAL" tone="sky" />
        </div>
      </div>

      {/* Main Layout */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* LEFT: Editable Assumptions */}
        <form onSubmit={runSimulation} className="lg:col-span-4 bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3.5 text-xs">
          <div className="flex items-center justify-between border-b border-slate-800 pb-2">
            <span className="font-semibold text-slate-100 text-sm flex items-center gap-1.5">
              <Sliders className="w-4 h-4 text-teal-400" /> Scenario Assumptions
            </span>
            <Badge label="Editable" tone="amber" />
          </div>

          <div className="flex flex-wrap gap-1.5">
            <button type="button" onClick={() => applyPreset("conservative")} className="px-2 py-1 rounded bg-rose-950/50 border border-rose-700/50 text-rose-200 text-[11px]">
              Conservative Stress
            </button>
            <button type="button" onClick={() => applyPreset("optimistic")} className="px-2 py-1 rounded bg-emerald-950/50 border border-emerald-700/50 text-emerald-200 text-[11px]">
              Optimistic Case
            </button>
            <button type="button" onClick={() => applyPreset("reset")} className="px-2 py-1 rounded bg-navy-950 border border-slate-700 text-slate-300 text-[11px] flex items-center gap-1">
              <RotateCcw className="w-3 h-3" /> Reset
            </button>
          </div>

          <div>
            <label className="text-slate-400 block mb-1" htmlFor="sim-name">Scenario Name</label>
            <input id="sim-name" type="text" value={scenarioName} onChange={(e) => setScenarioName(e.target.value)} className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100" />
          </div>

          <div>
            <label className="text-slate-400 block mb-1" htmlFor="sim-state">State / UT</label>
            <select
              id="sim-state"
              aria-label="Simulation State or UT"
              value={stateId}
              onChange={(e) => {
                const nextState = e.target.value;
                didAutoInitRef.current = true;
                setStateId(nextState);
                const matching = (activeGeo?.cities || []).filter(
                  (c) => !nextState || c.state_id === Number(nextState)
                );
                const nextCity = matching[0] ? String(matching[0].id) : "";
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
              {activeGeo?.states.map((s) => (
                <option key={s.id} value={String(s.id)}>
                  {s.name}{s.is_union_territory ? " (UT)" : ""}
                </option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="text-slate-400 block mb-1" htmlFor="sim-city">City</label>
              <select
                id="sim-city"
                value={cityId}
                onChange={(e) => {
                  const nextCity = e.target.value;
                  didAutoInitRef.current = true;
                  setCityId(nextCity);
                  setLocalityId("");
                  const matched = nextCity ? activeGeo?.cities.find((c) => c.id === Number(nextCity)) : null;
                  if (matched && !stateId) setStateId(String(matched.state_id));
                  onScopeChange?.({
                    stateId: matched ? matched.state_id : stateId ? Number(stateId) : null,
                    cityId: nextCity ? Number(nextCity) : null,
                    localityId: null,
                  });
                }}
                className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
              >
                {filteredCities.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-slate-400 block mb-1" htmlFor="sim-loc">Locality (Optional)</label>
              <select
                id="sim-loc"
                value={localityId}
                onChange={(e) => setLocalityId(e.target.value)}
                className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
              >
                <option value="">City-wide Scope</option>
                {cityLocalities.map((l) => (
                  <option key={l.id} value={l.id}>{l.name}</option>
                ))}
              </select>
            </div>
          </div>

          {/* Scenario Sliders */}
          <div className="space-y-2 pt-1 border-t border-slate-800">
            <div>
              <div className="flex justify-between text-[11px]">
                <label htmlFor="sim-rate" className="text-slate-300">Interest Rate Shock (bps)</label>
                <span className="font-mono text-teal-300">{rateBps >= 0 ? `+${rateBps}` : rateBps} bps</span>
              </div>
              <input id="sim-rate" type="range" min={-300} max={400} step={25} value={rateBps} onChange={(e) => setRateBps(Number(e.target.value))} className="w-full accent-teal-500" />
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label htmlFor="sim-demand" className="text-[11px] text-slate-400 block">Demand Shift (%)</label>
                <input id="sim-demand" type="number" min={-40} max={40} value={demandPct} onChange={(e) => setDemandPct(Number(e.target.value))} className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1 font-mono text-slate-100" />
              </div>
              <div>
                <label htmlFor="sim-supply" className="text-[11px] text-slate-400 block">Supply Shift (%)</label>
                <input id="sim-supply" type="number" min={-40} max={40} value={supplyPct} onChange={(e) => setSupplyPct(Number(e.target.value))} className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1 font-mono text-slate-100" />
              </div>
              <div>
                <label htmlFor="sim-rent-dem" className="text-[11px] text-slate-400 block">Rental Demand (%)</label>
                <input id="sim-rent-dem" type="number" min={-40} max={40} value={rentDemandPct} onChange={(e) => setRentDemandPct(Number(e.target.value))} className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1 font-mono text-slate-100" />
              </div>
              <div>
                <label htmlFor="sim-infra" className="text-[11px] text-slate-400 block">Infra Delay (months)</label>
                <input id="sim-infra" type="number" min={-24} max={60} value={infraDelay} onChange={(e) => setInfraDelay(Number(e.target.value))} className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1 font-mono text-slate-100" />
              </div>
              <div>
                <label htmlFor="sim-opex" className="text-[11px] text-slate-400 block">Operating Cost (%)</label>
                <input id="sim-opex" type="number" min={-30} max={60} value={opexPct} onChange={(e) => setOpexPct(Number(e.target.value))} className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1 font-mono text-slate-100" />
              </div>
              <div>
                <label htmlFor="sim-vac" className="text-[11px] text-slate-400 block">Vacancy Shift (pp)</label>
                <input id="sim-vac" type="number" min={-15} max={30} value={vacancyDeltaPp} onChange={(e) => setVacancyDeltaPp(Number(e.target.value))} className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1 font-mono text-slate-100" />
              </div>
              <div>
                <label htmlFor="sim-infl" className="text-[11px] text-slate-400 block">Inflation Delta (pp)</label>
                <input id="sim-infl" type="number" step="0.5" min={-5} max={10} value={inflationPct} onChange={(e) => setInflationPct(Number(e.target.value))} className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1 font-mono text-slate-100" />
              </div>
              <div>
                <label htmlFor="sim-loc-adj" className="text-[11px] text-slate-400 block">Locality Override (%)</label>
                <input id="sim-loc-adj" type="number" min={-30} max={30} value={localityCustomPct} onChange={(e) => setLocalityCustomPct(Number(e.target.value))} className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1 font-mono text-slate-100" />
              </div>
            </div>
          </div>

          <div className="pt-2 border-t border-slate-800 space-y-2">
            <div className="text-[11px] font-medium text-slate-300">Optional Asset Rental &amp; Loan Inputs</div>
            <div className="grid grid-cols-3 gap-2">
              <div>
                <label htmlFor="sim-rent-base" className="text-[10px] text-slate-400 block">Base Rent (₹)</label>
                <input id="sim-rent-base" type="number" placeholder="Optional" value={monthlyRent} onChange={(e) => setMonthlyRent(e.target.value)} className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1 font-mono text-slate-100" />
              </div>
              <div>
                <label htmlFor="sim-rate-base" className="text-[10px] text-slate-400 block">Base Rate (%)</label>
                <input id="sim-rate-base" type="number" step="0.05" value={baseRatePct} onChange={(e) => setBaseRatePct(e.target.value)} className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1 font-mono text-slate-100" />
              </div>
              <div>
                <label htmlFor="sim-horizon" className="text-[10px] text-slate-400 block">Horizon</label>
                <select id="sim-horizon" value={horizonMonths} onChange={(e) => setHorizonMonths(Number(e.target.value))} className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1 text-slate-100">
                  {[3, 6, 12, 24, 36].map((h) => (
                    <option key={h} value={h}>{h}m</option>
                  ))}
                </select>
              </div>
            </div>
            <label className="flex items-center justify-between text-[11px] text-slate-300 cursor-pointer">
              <span>Include 20-Year Financing Stress</span>
              <input type="checkbox" checked={useFinancing} onChange={(e) => setUseFinancing(e.target.checked)} className="accent-teal-500" />
            </label>
          </div>

          <div className="grid grid-cols-2 gap-2">
            <button type="submit" disabled={loading || !cityId} className="py-2 rounded bg-teal-600 hover:bg-teal-500 text-white font-medium disabled:opacity-50">
              {loading ? "Simulating..." : "Run Simulation"}
            </button>
            <button type="button" onClick={handleSaveScenario} disabled={!user || !cityId} className="py-2 rounded bg-navy-950 border border-teal-500/50 hover:border-teal-400 text-teal-200 font-medium flex items-center justify-center gap-1 disabled:opacity-40">
              <Bookmark className="w-3.5 h-3.5" /> Save Scenario
            </button>
          </div>
          <button
            type="button"
            onClick={handleExportPdf}
            disabled={!user || !cityId || pdfExporting}
            className="w-full py-1.5 rounded bg-navy-950 border border-sky-500/40 hover:border-sky-400 text-sky-200 font-medium flex items-center justify-center gap-1.5 disabled:opacity-40"
          >
            <FileDown className="w-3.5 h-3.5" /> {pdfExporting ? "Generating PDF..." : "Export Hypothetical Scenario PDF"}
          </button>

          {saveMsg && <div className="p-2 rounded bg-navy-950 border border-slate-700 text-[11px] text-teal-200">{saveMsg}</div>}
          {error && (
            <div role="alert" className="p-2.5 rounded bg-rose-950/50 border border-rose-500/40 text-rose-200 flex items-center gap-1.5">
              <AlertCircle className="w-4 h-4 shrink-0" /> <span>{error}</span>
            </div>
          )}

          {/* User Saved Scenarios */}
          {user && (
            <div className="pt-2 border-t border-slate-800 space-y-2">
              <div className="text-[11px] font-semibold text-slate-300">Saved Scenarios ({savedList.length})</div>
              {savedList.length === 0 ? (
                <div className="text-[11px] text-slate-500">No saved scenarios yet for {user.email}.</div>
              ) : (
                <div className="space-y-1.5 max-h-44 overflow-y-auto">
                  {savedList.map((s) => (
                    <div key={s.id} className="p-2 rounded bg-navy-950 border border-slate-800 space-y-1">
                      <div className="flex items-center justify-between gap-1">
                        <button type="button" onClick={() => restoreSaved(s.id)} className="font-medium text-teal-300 hover:underline text-left truncate">
                          {s.name}
                        </button>
                        <div className="flex items-center gap-1.5 shrink-0">
                          <button type="button" aria-label={`Rename ${s.name}`} onClick={() => { setRenameId(s.id); setRenameText(s.name); }} className="text-slate-400 hover:text-slate-200">
                            <Edit3 className="w-3 h-3" />
                          </button>
                          <button type="button" aria-label={`Delete ${s.name}`} onClick={() => handleDelete(s.id)} className="text-slate-400 hover:text-rose-400">
                            <Trash2 className="w-3 h-3" />
                          </button>
                        </div>
                      </div>
                      {renameId === s.id && (
                        <div className="flex gap-1">
                          <input type="text" value={renameText} onChange={(e) => setRenameText(e.target.value)} className="flex-1 bg-navy-900 border border-slate-700 rounded px-1.5 py-0.5 text-[11px]" />
                          <button type="button" onClick={() => handleRename(s.id)} className="px-2 py-0.5 rounded bg-teal-600 text-white text-[10px]">Save</button>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </form>

        {/* RIGHT: Outputs, Comparison, Sensitivity & Leaflet Map */}
        <div className="lg:col-span-8 space-y-4">
          {result?.simulation_status === "unavailable" && (
            <div role="status" className="p-4 rounded-lg bg-amber-950/40 border border-amber-500/40 text-xs text-amber-200 flex items-start gap-2.5">
              <Info className="w-4 h-4 shrink-0 mt-0.5 text-amber-400" />
              <div>
                <div className="font-semibold">Scenario Simulation Unavailable for {result.geography.city_name}</div>
                <div className="mt-0.5">{result.unavailable_reason}</div>
              </div>
            </div>
          )}

          {result?.simulation_status === "simulated" && so && anchor && (
            <>
              {/* Hypothetical Banner */}
              <div className="p-3 rounded-lg bg-amber-950/30 border border-amber-700/50 text-xs text-amber-200 flex items-start gap-2">
                <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                <span>{result.disclaimer}</span>
              </div>

              {/* 4 KPI Cards */}
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
                <div className="bg-navy-900 border border-slate-800 rounded-lg p-3.5 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] text-slate-400">Baseline Anchor</span>
                    <OriginBadge origin={anchor.data_origin} isSynthetic={anchor.is_synthetic} />
                  </div>
                  <div className="text-xl font-bold font-mono text-slate-100">{formatPSF(so.anchor_psf_inr)}</div>
                  <div className="text-[11px] text-slate-400">
                    {anchor.forecast_available ? `Forecast (${anchor.horizon_months}m)` : "Observed baseline only"}
                  </div>
                </div>

                <div className="bg-navy-900 border border-slate-800 rounded-lg p-3.5 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] text-slate-400">Scenario Projected PSF</span>
                    <Badge label="HYPOTHETICAL" tone="amber" />
                  </div>
                  <div className={`text-xl font-bold font-mono ${so.price_adjustment_pct >= 0 ? "text-teal-300" : "text-rose-300"}`}>
                    {formatPSF(so.projected_psf_inr)}
                  </div>
                  <div className="text-[11px] font-mono text-slate-300">
                    {so.price_adjustment_pct >= 0 ? "+" : ""}{so.price_adjustment_pct}% ({so.psf_delta_inr >= 0 ? "+" : "-"}₹{Math.abs(so.psf_delta_inr)}/sqft)
                  </div>
                </div>

                <div className="bg-navy-900 border border-slate-800 rounded-lg p-3.5 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] text-slate-400">Net Rental Yield</span>
                    <Badge label="Direct Math" tone="sky" />
                  </div>
                  <div className="text-xl font-bold font-mono text-sky-300">
                    {fin?.available && fin.scenario_metrics?.net_rental_yield_pct != null
                      ? `${fin.scenario_metrics.net_rental_yield_pct}%`
                      : "Unavailable"}
                  </div>
                  <div className="text-[11px] text-slate-400">
                    {fin?.net_yield_delta_pp != null ? `Δ ${fin.net_yield_delta_pp >= 0 ? "+" : ""}${fin.net_yield_delta_pp} pp vs Base` : "Enter rent to model"}
                  </div>
                </div>

                <div className="bg-navy-900 border border-slate-800 rounded-lg p-3.5 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] text-slate-400">Monthly Cash Flow</span>
                    <Badge label="Direct Math" tone="sky" />
                  </div>
                  <div className="text-xl font-bold font-mono text-slate-100">
                    {fin?.available && fin.scenario_metrics?.monthly_cash_flow_inr != null
                      ? formatINR(fin.scenario_metrics.monthly_cash_flow_inr)
                      : "Unavailable"}
                  </div>
                  <div className="text-[11px] text-slate-400">
                    {fin?.monthly_cash_flow_delta_inr != null ? `Δ ${formatINR(fin.monthly_cash_flow_delta_inr)} vs Base` : "Omitted"}
                  </div>
                </div>
              </div>

              {/* Scenario Comparison Table + Chart */}
              {result.scenario_comparison && result.scenario_comparison.length > 0 && (
                <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3 text-xs">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-slate-100">
                      Baseline vs Conservative vs Optimistic vs Custom Scenario Comparison
                    </h3>
                    <span className="text-[11px] text-slate-400">Unranked hypothetical matrix</span>
                  </div>
                  <div className="grid grid-cols-1 lg:grid-cols-12 gap-3">
                    <div className="lg:col-span-7 overflow-x-auto">
                      <table className="w-full text-left border-collapse">
                        <thead>
                          <tr className="border-b border-slate-800 text-[11px] text-slate-400">
                            <th className="py-1.5 pr-2">Scenario</th>
                            <th className="py-1.5 pr-2">Projected PSF</th>
                            <th className="py-1.5 pr-2">Δ %</th>
                            <th className="py-1.5 pr-2">Net Yield</th>
                            <th className="py-1.5">Cash Flow/mo</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-800/60">
                          {result.scenario_comparison.map((c) => (
                            <tr key={c.scenario_label}>
                              <td className="py-1.5 pr-2 font-medium text-slate-200">{c.scenario_label}</td>
                              <td className="py-1.5 pr-2 font-mono">{formatPSF(c.projected_psf_inr)}</td>
                              <td className={`py-1.5 pr-2 font-mono ${c.price_adjustment_pct >= 0 ? "text-teal-300" : "text-rose-300"}`}>
                                {c.price_adjustment_pct >= 0 ? "+" : ""}{c.price_adjustment_pct}%
                              </td>
                              <td className="py-1.5 pr-2 font-mono text-sky-300">
                                {c.net_rental_yield_pct != null ? `${c.net_rental_yield_pct}%` : "—"}
                              </td>
                              <td className="py-1.5 font-mono">
                                {c.monthly_cash_flow_inr != null ? formatINR(c.monthly_cash_flow_inr) : "—"}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>

                    <div className="lg:col-span-5 h-44">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={result.scenario_comparison}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                          <XAxis dataKey="scenario_label" tick={{ fill: "#94a3b8", fontSize: 9 }} hide />
                          <YAxis tick={{ fill: "#94a3b8", fontSize: 10 }} domain={["auto", "auto"]} />
                          <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#1e293b", fontSize: 10 }} />
                          <Legend wrapperStyle={{ fontSize: 10 }} />
                          <Bar dataKey="projected_psf_inr" name="Scenario PSF (₹/sqft)" fill="#14b8a6" />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                </div>
              )}

              {/* Sensitivity Decomposition + Geospatial Scenario Map */}
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 text-xs">
                <div className="lg:col-span-5 bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-2.5">
                  <h3 className="text-sm font-semibold text-slate-100">Single-Variable Sensitivity Drivers</h3>
                  <div className="space-y-1.5 max-h-72 overflow-y-auto">
                    {so.price_factor_breakdown.factors.map((f) => (
                      <div key={f.variable} className="p-2 rounded bg-navy-950 border border-slate-800 space-y-0.5">
                        <div className="flex items-center justify-between">
                          <span className="font-medium text-slate-200">{f.label} ({f.input_display})</span>
                          <span className={`font-mono ${f.impact_pct >= 0 ? "text-teal-300" : "text-rose-300"}`}>
                            {f.impact_pct >= 0 ? "+" : ""}{f.impact_pct}%
                          </span>
                        </div>
                        <div className="text-[10px] text-slate-400">
                          {f.calculation_type} • {f.note}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="lg:col-span-7 bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-2.5">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-slate-100">
                      Geospatial Scenario Spread (Street / Satellite)
                    </h3>
                    <span className="text-[11px] text-slate-400">
                      {(result.locality_scenarios || []).length} tracked localities
                    </span>
                  </div>
                  <LeafletMap
                    localities={cityLocalities}
                    selectedId={localityId ? Number(localityId) : null}
                    onSelect={(l) => setLocalityId(String(l.id))}
                    focusCenter={focusCenter}
                    scenarioPoints={result.locality_scenarios || []}
                  />
                </div>
              </div>

              {/* Explicit Limitations & Model Info */}
              <div className="bg-navy-900 border border-slate-800 rounded-lg p-3.5 text-[11px] text-slate-400 space-y-1">
                <div className="font-semibold text-slate-200">Methodology, Model Metadata &amp; Limitations</div>
                {anchor.forecast_model_info && (
                  <div>
                    • Forecast Anchor: {anchor.forecast_model_info.model_name} ({anchor.forecast_model_info.version}) • Valuation Model:{" "}
                    {anchor.valuation_model_info ? `${anchor.valuation_model_info.model_name} (${anchor.valuation_model_info.version})` : "Unavailable for scope"}
                  </div>
                )}
                {(result.limitations || []).map((lim, i) => (
                  <div key={i}>• {lim}</div>
                ))}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
