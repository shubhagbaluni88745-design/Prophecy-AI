import React, { useEffect, useMemo, useRef, useState } from "react";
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
  Calculator,
  Info,
  Landmark,
  Percent,
  Plus,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";
import { apiFetch, formatINR, formatPSF } from "../api/client";
import { AvailabilityBadge, Badge, OriginBadge } from "../components/Badge";
import { GeoHierarchy } from "../types/api";

interface LocalityInvestmentContext {
  geography: {
    city_id: number;
    city_name: string;
    state_name: string;
    region: string;
    locality_id: number | null;
    locality_name: string | null;
    data_availability_status: string;
    data_coverage_score: number;
  };
  market_snapshot: {
    property_category: string;
    property_segment: string;
    latest_asking_psf_inr: number | null;
    latest_asking_period: string | null;
    latest_registered_psf_inr: number | null;
    latest_registered_period: string | null;
    validated_listings_count: number;
    validated_transactions_count: number;
    infrastructure_projects_count: number;
    is_synthetic: boolean;
    data_origin: string;
    latest_collection_timestamp: string | null;
    infra_causation_disclaimer: string;
  };
  historical_appreciation: {
    available: boolean;
    observation_months: number;
    start_period: string | null;
    end_period: string | null;
    start_asking_psf_inr: number | null;
    end_asking_psf_inr: number | null;
    latest_12m_yoy_pct: number | null;
    cumulative_change_pct: number | null;
    annualized_cagr_pct: number | null;
    is_synthetic: boolean;
    data_origin: string;
    is_historical_observation_only: boolean;
    is_guarantee_of_future_return: boolean;
    note: string;
  };
  rental_intelligence: {
    rental_data_available: boolean;
    asking_rent: {
      available: boolean;
      observation_count: number;
      median_rent_psf_inr: number | null;
      yoy_change_pct: number | null;
      latest_period: string | null;
      data_origin: string;
    };
    verified_rental_transactions: {
      available: boolean;
      observation_count: number;
      median_rent_psf_inr: number | null;
      yoy_change_pct: number | null;
      latest_period: string | null;
      data_origin: string;
    };
    gross_rental_yield_observed_pct: number | null;
    net_rental_yield_observed_pct: number | null;
    rental_demand_indicator: string;
    historical_rental_movement: string;
    note: string;
  };
  segment_comparison: Array<{
    property_segment: string;
    property_category: string;
    observation_count: number;
    avg_asking_psf_inr: number | null;
    rental_data_available: boolean;
  }>;
  locality_peers: Array<{
    locality_id: number;
    locality_name: string;
    asking_psf_inr: number | null;
    yoy_change_pct: number | null;
    data_availability_status: string;
    rental_yield_available: boolean;
    data_origin: string;
  }>;
  overall_ranking_applied: boolean;
  macro_reference: {
    indicator_name: string | null;
    value: number | null;
    unit: string | null;
    period_date: string | null;
    is_synthetic: boolean;
    data_origin: string;
    note: string;
  };
  valuation_model_status: {
    model_available_for_city: boolean;
    model_name: string | null;
    version: string | null;
    operational_status: string;
    city_holdout_mae_psf: number | null;
    city_holdout_mape_pct: number | null;
  };
  provenance: {
    sources: Array<{
      name: string;
      slug: string;
      connection_status: string;
      verification_status: string;
      source_attribution: string;
      last_success_at: string | null;
    }>;
    latest_observation_period: string | null;
    latest_collection_timestamp: string | null;
  };
}

interface InvestmentAnalysisResponse {
  analysis_status: "calculated" | "partial_missing_inputs" | "unavailable";
  unavailable_reason?: string;
  generated_at?: string;
  input_provenance?: {
    purchase_price_source: string;
    monthly_rent_source: string;
    operating_expenses_source: string;
    financing_source: string;
  };
  valuation_estimate?: {
    estimated_value_inr: number | null;
    estimated_price_per_sqft_inr: number | null;
    prediction_interval_inr: { lower: number; upper: number; confidence_level: number } | null;
    model_info?: { model_name: string; version: string; algorithm: string } | null;
    is_simulated_estimate?: boolean;
    unavailable_reason?: string | null;
  } | null;
  metrics?: {
    yield_status: "calculated" | "insufficient_inputs";
    missing_required_inputs: string[];
    acquisition_breakdown: {
      purchase_price_inr: number;
      registration_stamp_duty_inr: number | null;
      brokerage_inr: number | null;
      furnishing_inr: number | null;
      other_acquisition_costs_inr: number | null;
      additional_acquisition_costs_total_inr: number;
      total_acquisition_cost_inr: number;
    };
    annual_gross_rental_income_inr: number | null;
    annual_vacancy_loss_inr: number | null;
    effective_annual_rental_income_inr: number | null;
    effective_monthly_rental_income_inr: number | null;
    annual_operating_expenses_inr: number;
    monthly_operating_expenses_inr: number;
    net_operating_income_annual_inr: number | null;
    gross_rental_yield_pct: number | null;
    net_rental_yield_pct: number | null;
    net_yield_completeness: string;
    monthly_cash_flow_inr: number | null;
    annual_cash_flow_inr: number | null;
    excluded_cost_fields: string[];
  };
  financing?: {
    financing_enabled: boolean;
    financing_status: "not_applied" | "computed" | "incomplete_inputs";
    origin_label: string;
    missing_financing_fields: string[];
    down_payment_inr: number | null;
    down_payment_pct?: number | null;
    ltv_pct: number | null;
    emi_breakdown: {
      principal_inr: number;
      annual_interest_rate_pct: number;
      loan_tenure_years: number;
      total_months: number;
      monthly_emi_inr: number;
      first_month_interest_inr: number;
      first_month_principal_inr: number;
      total_payment_inr: number;
      total_interest_inr: number;
    } | null;
  };
  methodology?: {
    gross_rental_yield_formula: string;
    net_rental_yield_formula: string;
    monthly_cash_flow_formula: string;
    annual_cash_flow_formula: string;
    total_acquisition_cost_formula: string;
  };
  sensitivities?: {
    available: boolean;
    is_hypothetical_scenario: boolean;
    note: string;
    vacancy_sensitivity: Array<{
      vacancy_rate_pct: number;
      is_base: boolean;
      effective_annual_rent_inr: number | null;
      net_rental_yield_pct: number | null;
      monthly_cash_flow_inr: number | null;
    }>;
    rental_income_sensitivity: Array<{
      delta_pct: number;
      monthly_rent_inr: number;
      is_base: boolean;
      gross_rental_yield_pct: number | null;
      net_rental_yield_pct: number | null;
      monthly_cash_flow_inr: number | null;
    }>;
    interest_rate_sensitivity: Array<{
      delta_bps: number;
      annual_interest_rate_pct: number;
      is_base: boolean;
      monthly_emi_inr: number;
      total_interest_inr: number;
      monthly_cash_flow_inr: number | null;
    }>;
    maintenance_cost_sensitivity: Array<{
      multiplier: number;
      monthly_maintenance_inr: number;
      is_base: boolean;
      annual_operating_expenses_inr: number;
      net_rental_yield_pct: number | null;
    }>;
    scenario_comparison: Array<{
      scenario_name: string;
      is_hypothetical_scenario: boolean;
      monthly_rent_inr: number;
      vacancy_rate_pct: number;
      monthly_maintenance_inr: number;
      annual_interest_rate_pct: number | null;
      monthly_emi_inr: number | null;
      gross_rental_yield_pct: number | null;
      net_rental_yield_pct: number | null;
      monthly_cash_flow_inr: number | null;
      annual_cash_flow_inr: number | null;
    }>;
  };
  locality_context: LocalityInvestmentContext;
  assumptions_and_disclosures?: string[];
  disclaimer: string;
}

const parseOptionalNum = (val: string): number | null => {
  const trimmed = val.trim();
  if (!trimmed) return null;
  const n = Number(trimmed);
  return Number.isFinite(n) ? n : null;
};

export const InvestmentYieldModule: React.FC<{
  geo?: GeoHierarchy | null;
  initialStateId?: number | null;
  initialCityId?: number | null;
  initialLocalityId?: number | null;
  onScopeChange?: (scope: { stateId?: number | null; cityId?: number | null; localityId?: number | null }) => void;
}> = ({
  geo = null,
  initialStateId = null,
  initialCityId = null,
  initialLocalityId = null,
  onScopeChange,
}) => {
  const [internalGeo, setInternalGeo] = useState<GeoHierarchy | null>(geo);
  const activeGeo = geo || internalGeo;

  const [stateId, setStateId] = useState<string>(initialStateId ? String(initialStateId) : "");
  const [cityId, setCityId] = useState<string>(initialCityId ? String(initialCityId) : "");
  const [localityId, setLocalityId] = useState<string>(initialLocalityId ? String(initialLocalityId) : "");
  const didAutoInitRef = useRef<boolean>(initialStateId != null || initialCityId != null);
  const [propertySegment, setPropertySegment] = useState<"residential" | "commercial">("residential");
  const [propertyType, setPropertyType] = useState("apartment");
  const [builtUpArea, setBuiltUpArea] = useState<string>("1500");

  // Pricing inputs
  const [priceSource, setPriceSource] = useState<"user_input" | "valuation_estimate">("user_input");
  const [purchasePrice, setPurchasePrice] = useState<string>("12000000");

  // Optional acquisition costs (blank => excluded & disclosed)
  const [stampDuty, setStampDuty] = useState<string>("720000");
  const [brokerage, setBrokerage] = useState<string>("120000");
  const [furnishing, setFurnishing] = useState<string>("250000");
  const [otherAcq, setOtherAcq] = useState<string>("");

  // Rental & OpEx inputs (user assumptions)
  const [monthlyRent, setMonthlyRent] = useState<string>("38000");
  const [vacancyPct, setVacancyPct] = useState<string>("5");
  const [monthlyMaint, setMonthlyMaint] = useState<string>("4500");
  const [annualTax, setAnnualTax] = useState<string>("12000");
  const [annualInsurance, setAnnualInsurance] = useState<string>("8000");

  // Optional Financing
  const [useFinancing, setUseFinancing] = useState<boolean>(true);
  const [downPayment, setDownPayment] = useState<string>("3000000");
  const [interestRate, setInterestRate] = useState<string>("8.65");
  const [tenureYears, setTenureYears] = useState<string>("20");

  // Optional custom hypothetical scenario
  const [customName, setCustomName] = useState<string>("Higher Vacancy Stress");
  const [customRent, setCustomRent] = useState<string>("35000");
  const [customVacancy, setCustomVacancy] = useState<string>("12");
  const [includeCustom, setIncludeCustom] = useState<boolean>(false);

  // Sensitivity viewer tab
  const [sensTab, setSensTab] = useState<"scenarios" | "vacancy" | "rent" | "rate" | "maintenance">("scenarios");

  const [contextData, setContextData] = useState<LocalityInvestmentContext | null>(null);
  const [analysis, setAnalysis] = useState<InvestmentAnalysisResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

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

  const filteredLocalities = useMemo(() => {
    if (!activeGeo || !cityId) return [];
    return activeGeo.localities.filter((l) => String(l.city_id) === cityId);
  }, [activeGeo, cityId]);

  useEffect(() => {
    if (!localityId && filteredLocalities.length > 0) {
      setLocalityId(String(filteredLocalities[0].id));
    } else if (localityId && filteredLocalities.length > 0 && !filteredLocalities.some((l) => String(l.id) === localityId)) {
      setLocalityId(String(filteredLocalities[0].id));
    } else if (filteredLocalities.length === 0) {
      setLocalityId("");
    }
  }, [filteredLocalities, localityId]);

  // Fetch live Locality Rental Intelligence whenever geography/segment changes
  useEffect(() => {
    if (!cityId) return;
    const params = new URLSearchParams({
      city_id: cityId,
      property_category: propertyType,
      property_segment: propertySegment,
    });
    if (localityId) params.set("locality_id", localityId);

    apiFetch<LocalityInvestmentContext>(`/investment/locality-intelligence?${params.toString()}`)
      .then((res) => {
        if (res && res.geography) setContextData(res);
      })
      .catch(() => {});
  }, [cityId, localityId, propertyType, propertySegment]);

  const runAnalysis = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!cityId) return;
    setLoading(true);
    setError(null);

    try {
      const payload: Record<string, unknown> = {
        city_id: Number(cityId),
        locality_id: localityId ? Number(localityId) : null,
        property_segment: propertySegment,
        property_type: propertyType,
        built_up_area_sqft: parseOptionalNum(builtUpArea),
        purchase_price_source: priceSource,
        purchase_price_inr: priceSource === "user_input" ? parseOptionalNum(purchasePrice) : null,
        registration_stamp_duty_inr: parseOptionalNum(stampDuty),
        brokerage_inr: parseOptionalNum(brokerage),
        furnishing_inr: parseOptionalNum(furnishing),
        other_acquisition_costs_inr: parseOptionalNum(otherAcq),
        expected_monthly_rent_inr: parseOptionalNum(monthlyRent),
        vacancy_rate_pct: parseOptionalNum(vacancyPct),
        monthly_maintenance_inr: parseOptionalNum(monthlyMaint),
        annual_property_tax_inr: parseOptionalNum(annualTax),
        annual_insurance_and_repairs_inr: parseOptionalNum(annualInsurance),
        use_financing: useFinancing,
        down_payment_inr: useFinancing ? parseOptionalNum(downPayment) : null,
        annual_interest_rate_pct: useFinancing ? parseOptionalNum(interestRate) : null,
        loan_tenure_years: useFinancing ? parseOptionalNum(tenureYears) : null,
        custom_scenarios:
          includeCustom && customName.trim()
            ? [
                {
                  name: customName.trim(),
                  monthly_rent_inr: parseOptionalNum(customRent),
                  vacancy_rate_pct: parseOptionalNum(customVacancy),
                },
              ]
            : [],
      };

      const res = await apiFetch<InvestmentAnalysisResponse>("/investment/analyze", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setAnalysis(res);
      if (res.locality_context) setContextData(res.locality_context);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  // Run initial calculation once default city is resolved
  useEffect(() => {
    if (cityId && !analysis && !loading) {
      void runAnalysis();
    }
  }, [cityId]);

  const activeCtx = analysis?.locality_context || contextData;
  const metrics = analysis?.metrics;
  const financing = analysis?.financing;
  const sens = analysis?.sensitivities;

  const acqChartData = useMemo(() => {
    if (!metrics) return [];
    const ab = metrics.acquisition_breakdown;
    return [
      { item: "Purchase", amount_lakhs: Number((ab.purchase_price_inr / 100000).toFixed(2)) },
      { item: "Stamp Duty", amount_lakhs: Number(((ab.registration_stamp_duty_inr || 0) / 100000).toFixed(2)) },
      { item: "Brokerage", amount_lakhs: Number(((ab.brokerage_inr || 0) / 100000).toFixed(2)) },
      { item: "Furnishing", amount_lakhs: Number(((ab.furnishing_inr || 0) / 100000).toFixed(2)) },
      { item: "Other", amount_lakhs: Number(((ab.other_acquisition_costs_inr || 0) / 100000).toFixed(2)) },
    ];
  }, [metrics]);

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-50 flex items-center gap-2">
            <Landmark className="w-5 h-5 text-teal-400" /> Investment & Rental Yield Intelligence
          </h1>
          <p className="text-xs text-slate-400">
            Transparent gross/net yield calculator, EMI financing stress tests, and verified locality provenance — never
            fabricating missing rental feeds
          </p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <Badge label="USER ASSUMPTIONS ≠ MARKET DATA" tone="amber" />
          <Badge label="HYPOTHETICAL SCENARIOS ≠ FORECASTS" tone="sky" />
        </div>
      </div>

      {/* Main Split Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* LEFT: Investment Input Panel */}
        <form
          onSubmit={runAnalysis}
          className="lg:col-span-4 bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-4 text-xs"
        >
          <div className="flex items-center justify-between border-b border-slate-800 pb-2">
            <span className="font-semibold text-slate-100 text-sm flex items-center gap-1.5">
              <Calculator className="w-4 h-4 text-teal-400" /> Investment Assumptions
            </span>
            <Badge label="User Inputs" tone="amber" />
          </div>

          {/* Geography */}
          <div className="space-y-2">
            <div>
              <label className="text-slate-400 block mb-1" htmlFor="inv-state">
                State / UT ({activeGeo?.states?.length || 0})
              </label>
              <select
                id="inv-state"
                aria-label="Investment State or UT"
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
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <div>
                <label className="text-slate-400 block mb-1" htmlFor="inv-city">
                  City ({filteredCities.length} Cities)
                </label>
                <select
                  id="inv-city"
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
                    <option key={c.id} value={c.id}>
                      {c.name} ({c.data_availability_status.replace(/_/g, " ")})
                    </option>
                  ))}
                </select>
              </div>

            <div>
              <label className="text-slate-400 block mb-1" htmlFor="inv-locality">
                Locality
              </label>
              <select
                id="inv-locality"
                value={localityId}
                onChange={(e) => setLocalityId(e.target.value)}
                disabled={filteredLocalities.length === 0}
                className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100 disabled:opacity-50"
              >
                {filteredLocalities.length === 0 ? (
                  <option value="">No localities seeded</option>
                ) : (
                  filteredLocalities.map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.name}
                    </option>
                  ))
                )}
              </select>
            </div>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="text-slate-400 block mb-1" htmlFor="inv-segment">
                Segment
              </label>
              <select
                id="inv-segment"
                value={propertySegment}
                onChange={(e) => setPropertySegment(e.target.value as "residential" | "commercial")}
                className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
              >
                <option value="residential">Residential</option>
                <option value="commercial">Commercial</option>
              </select>
            </div>
            <div>
              <label className="text-slate-400 block mb-1" htmlFor="inv-type">
                Type
              </label>
              <select
                id="inv-type"
                value={propertyType}
                onChange={(e) => setPropertyType(e.target.value)}
                className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
              >
                <option value="apartment">Apartment</option>
                <option value="builder_floor">Builder Floor</option>
                <option value="independent_house">Indep. House</option>
                <option value="villa">Villa</option>
                <option value="plot">Plot</option>
              </select>
            </div>
            <div>
              <label className="text-slate-400 block mb-1" htmlFor="inv-area">
                Area (sqft)
              </label>
              <input
                id="inv-area"
                type="number"
                value={builtUpArea}
                onChange={(e) => setBuiltUpArea(e.target.value)}
                className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
              />
            </div>
          </div>

          {/* Purchase Price Source */}
          <div className="p-2.5 rounded bg-navy-950/70 border border-slate-800 space-y-2">
            <div className="text-[11px] font-medium text-slate-300">Acquisition Price Basis</div>
            <div className="grid grid-cols-2 gap-1.5">
              <button
                type="button"
                onClick={() => setPriceSource("user_input")}
                className={`px-2 py-1.5 rounded border text-[11px] font-medium ${
                  priceSource === "user_input"
                    ? "bg-teal-600/20 border-teal-500/60 text-teal-200"
                    : "bg-navy-900 border-slate-700 text-slate-400"
                }`}
              >
                Manual Price (User)
              </button>
              <button
                type="button"
                onClick={() => setPriceSource("valuation_estimate")}
                className={`px-2 py-1.5 rounded border text-[11px] font-medium ${
                  priceSource === "valuation_estimate"
                    ? "bg-sky-600/20 border-sky-500/60 text-sky-200"
                    : "bg-navy-900 border-slate-700 text-slate-400"
                }`}
              >
                Platform Valuation Model
              </button>
            </div>

            {priceSource === "user_input" ? (
              <div>
                <label className="text-slate-400 block mb-1" htmlFor="inv-price">
                  Purchase Price (₹ INR)
                </label>
                <input
                  id="inv-price"
                  type="number"
                  value={purchasePrice}
                  onChange={(e) => setPurchasePrice(e.target.value)}
                  className="w-full bg-navy-900 border border-slate-700 rounded px-2 py-1.5 text-slate-100 font-mono"
                />
              </div>
            ) : (
              <div className="text-[11px] text-sky-300">
                Uses trained city-aware Engine A valuation for {builtUpArea || "—"} sqft (if city model available).
              </div>
            )}
          </div>

          {/* Transaction Costs */}
          <div className="space-y-2">
            <div className="text-[11px] font-medium text-slate-300">
              Acquisition Transaction Costs (leave blank to exclude & disclose)
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="text-[11px] text-slate-400 block mb-0.5" htmlFor="inv-stamp">
                  Stamp Duty & Reg. (₹)
                </label>
                <input
                  id="inv-stamp"
                  type="number"
                  placeholder="Optional"
                  value={stampDuty}
                  onChange={(e) => setStampDuty(e.target.value)}
                  className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1 text-slate-100 font-mono"
                />
              </div>
              <div>
                <label className="text-[11px] text-slate-400 block mb-0.5" htmlFor="inv-brokerage">
                  Brokerage (₹)
                </label>
                <input
                  id="inv-brokerage"
                  type="number"
                  placeholder="Optional"
                  value={brokerage}
                  onChange={(e) => setBrokerage(e.target.value)}
                  className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1 text-slate-100 font-mono"
                />
              </div>
              <div>
                <label className="text-[11px] text-slate-400 block mb-0.5" htmlFor="inv-furnishing">
                  Furnishing (₹)
                </label>
                <input
                  id="inv-furnishing"
                  type="number"
                  placeholder="Optional"
                  value={furnishing}
                  onChange={(e) => setFurnishing(e.target.value)}
                  className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1 text-slate-100 font-mono"
                />
              </div>
              <div>
                <label className="text-[11px] text-slate-400 block mb-0.5" htmlFor="inv-other-acq">
                  Other Acq. Costs (₹)
                </label>
                <input
                  id="inv-other-acq"
                  type="number"
                  placeholder="Optional"
                  value={otherAcq}
                  onChange={(e) => setOtherAcq(e.target.value)}
                  className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1 text-slate-100 font-mono"
                />
              </div>
            </div>
          </div>

          {/* Rental & Operating Expenses */}
          <div className="space-y-2 pt-2 border-t border-slate-800">
            <div className="text-[11px] font-medium text-slate-300">
              Expected Rent & Recurring Expenses (User Assumptions)
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="text-[11px] text-slate-400 block mb-0.5" htmlFor="inv-rent">
                  Monthly Rent (₹/mo)
                </label>
                <input
                  id="inv-rent"
                  type="number"
                  placeholder="Clear for missing test"
                  value={monthlyRent}
                  onChange={(e) => setMonthlyRent(e.target.value)}
                  className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1 text-slate-100 font-mono"
                />
              </div>
              <div>
                <label className="text-[11px] text-slate-400 block mb-0.5" htmlFor="inv-vacancy">
                  Vacancy Rate (%)
                </label>
                <input
                  id="inv-vacancy"
                  type="number"
                  step="0.5"
                  placeholder="Optional"
                  value={vacancyPct}
                  onChange={(e) => setVacancyPct(e.target.value)}
                  className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1 text-slate-100 font-mono"
                />
              </div>
              <div>
                <label className="text-[11px] text-slate-400 block mb-0.5" htmlFor="inv-maint">
                  Maintenance (₹/mo)
                </label>
                <input
                  id="inv-maint"
                  type="number"
                  placeholder="Optional"
                  value={monthlyMaint}
                  onChange={(e) => setMonthlyMaint(e.target.value)}
                  className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1 text-slate-100 font-mono"
                />
              </div>
              <div>
                <label className="text-[11px] text-slate-400 block mb-0.5" htmlFor="inv-tax">
                  Property Tax (₹/yr)
                </label>
                <input
                  id="inv-tax"
                  type="number"
                  placeholder="Optional"
                  value={annualTax}
                  onChange={(e) => setAnnualTax(e.target.value)}
                  className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1 text-slate-100 font-mono"
                />
              </div>
              <div className="col-span-2">
                <label className="text-[11px] text-slate-400 block mb-0.5" htmlFor="inv-ins">
                  Insurance & Repairs Allowance (₹/yr)
                </label>
                <input
                  id="inv-ins"
                  type="number"
                  placeholder="Optional"
                  value={annualInsurance}
                  onChange={(e) => setAnnualInsurance(e.target.value)}
                  className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1 text-slate-100 font-mono"
                />
              </div>
            </div>
          </div>

          {/* Financing & Loan */}
          <div className="space-y-2 pt-2 border-t border-slate-800">
            <label className="flex items-center justify-between cursor-pointer">
              <span className="text-[11px] font-medium text-slate-200">Include Home Loan / EMI Financing</span>
              <input
                type="checkbox"
                checked={useFinancing}
                onChange={(e) => setUseFinancing(e.target.checked)}
                className="accent-teal-500"
              />
            </label>
            {useFinancing && (
              <div className="grid grid-cols-3 gap-2">
                <div>
                  <label className="text-[11px] text-slate-400 block mb-0.5" htmlFor="inv-dp">
                    Down Pmt (₹)
                  </label>
                  <input
                    id="inv-dp"
                    type="number"
                    value={downPayment}
                    onChange={(e) => setDownPayment(e.target.value)}
                    className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1 text-slate-100 font-mono"
                  />
                </div>
                <div>
                  <label className="text-[11px] text-slate-400 block mb-0.5" htmlFor="inv-rate">
                    Rate (% p.a.)
                  </label>
                  <input
                    id="inv-rate"
                    type="number"
                    step="0.05"
                    value={interestRate}
                    onChange={(e) => setInterestRate(e.target.value)}
                    className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1 text-slate-100 font-mono"
                  />
                </div>
                <div>
                  <label className="text-[11px] text-slate-400 block mb-0.5" htmlFor="inv-tenure">
                    Tenure (yrs)
                  </label>
                  <input
                    id="inv-tenure"
                    type="number"
                    value={tenureYears}
                    onChange={(e) => setTenureYears(e.target.value)}
                    className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1 text-slate-100 font-mono"
                  />
                </div>
              </div>
            )}
            {activeCtx?.macro_reference.value != null && (
              <div className="text-[10px] text-slate-400">
                Macro ref: {activeCtx.macro_reference.indicator_name}: {activeCtx.macro_reference.value}
                {activeCtx.macro_reference.unit} (not auto-applied to your loan rate).
              </div>
            )}
          </div>

          {/* Optional Custom Hypothetical Scenario */}
          <div className="space-y-2 pt-2 border-t border-slate-800">
            <label className="flex items-center justify-between cursor-pointer">
              <span className="text-[11px] font-medium text-slate-300 flex items-center gap-1">
                <Plus className="w-3 h-3 text-teal-400" /> Add Custom Hypothetical Scenario
              </span>
              <input
                type="checkbox"
                checked={includeCustom}
                onChange={(e) => setIncludeCustom(e.target.checked)}
                className="accent-teal-500"
              />
            </label>
            {includeCustom && (
              <div className="grid grid-cols-3 gap-2">
                <input
                  aria-label="Custom scenario name"
                  type="text"
                  value={customName}
                  onChange={(e) => setCustomName(e.target.value)}
                  className="col-span-3 bg-navy-950 border border-slate-700 rounded px-2 py-1 text-slate-100 text-[11px]"
                />
                <input
                  aria-label="Custom monthly rent"
                  type="number"
                  placeholder="Rent ₹"
                  value={customRent}
                  onChange={(e) => setCustomRent(e.target.value)}
                  className="col-span-2 bg-navy-950 border border-slate-700 rounded px-2 py-1 text-slate-100 font-mono text-[11px]"
                />
                <input
                  aria-label="Custom vacancy rate"
                  type="number"
                  placeholder="Vac %"
                  value={customVacancy}
                  onChange={(e) => setCustomVacancy(e.target.value)}
                  className="bg-navy-950 border border-slate-700 rounded px-2 py-1 text-slate-100 font-mono text-[11px]"
                />
              </div>
            )}
          </div>

          <button
            type="submit"
            disabled={loading || !cityId}
            className="w-full py-2 rounded bg-teal-600 hover:bg-teal-500 text-white font-medium transition disabled:opacity-50"
          >
            {loading ? "Calculating Yield & Sensitivity..." : "Analyze Investment & Scenarios"}
          </button>

          {error && (
            <div role="alert" className="p-2.5 rounded bg-rose-950/60 border border-rose-500/40 text-rose-200 flex items-start gap-2">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}
        </form>

        {/* RIGHT: Yields, Financing, Sensitivity & Locality Intelligence */}
        <div className="lg:col-span-8 space-y-4">
          {analysis?.analysis_status === "unavailable" && (
            <div className="p-4 rounded-lg bg-amber-950/50 border border-amber-500/40 text-xs text-amber-200 flex items-start gap-2.5">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-amber-400" />
              <div>
                <div className="font-semibold">Valuation-Linked Analysis Unavailable</div>
                <div className="mt-0.5">{analysis.unavailable_reason}</div>
              </div>
            </div>
          )}

          {metrics && (
            <>
              {/* Missing Rent / Incomplete Cost Banners */}
              {metrics.yield_status === "insufficient_inputs" && (
                <div
                  role="status"
                  className="p-3.5 rounded-lg bg-slate-900 border border-amber-500/40 text-xs text-amber-200 flex items-start gap-2.5"
                >
                  <Info className="w-4 h-4 shrink-0 mt-0.5 text-amber-400" />
                  <div>
                    <span className="font-semibold">Rental Yield Unavailable:</span> No verified locality rental feed is
                    integrated and expected monthly rent is blank. Enter a monthly rent assumption to compute yields
                    and cash flows.
                  </div>
                </div>
              )}

              {/* 4 Yield & Cash Flow KPI Cards */}
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
                <div className="bg-navy-900 border border-slate-800 rounded-lg p-3.5 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] text-slate-400">Gross Rental Yield</span>
                    <Badge label="User Assumption" tone="amber" />
                  </div>
                  <div className="text-xl font-bold font-mono text-teal-300 tabular-nums">
                    {metrics.gross_rental_yield_pct != null ? `${metrics.gross_rental_yield_pct}%` : "Unavailable"}
                  </div>
                  <div className="text-[11px] text-slate-400">
                    Annual Gross Rent: {formatINR(metrics.annual_gross_rental_income_inr)}
                  </div>
                </div>

                <div className="bg-navy-900 border border-slate-800 rounded-lg p-3.5 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] text-slate-400">Net Rental Yield</span>
                    <Badge
                      label={metrics.net_yield_completeness === "complete" ? "Complete Inputs" : "Partial Costs"}
                      tone={metrics.net_yield_completeness === "complete" ? "teal" : "amber"}
                    />
                  </div>
                  <div className="text-xl font-bold font-mono text-sky-300 tabular-nums">
                    {metrics.net_rental_yield_pct != null ? `${metrics.net_rental_yield_pct}%` : "Unavailable"}
                  </div>
                  <div className="text-[11px] text-slate-400">
                    NOI: {formatINR(metrics.net_operating_income_annual_inr)} / yr
                  </div>
                </div>

                <div className="bg-navy-900 border border-slate-800 rounded-lg p-3.5 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] text-slate-400">Monthly Cash Flow</span>
                    <Badge
                      label={financing?.financing_status === "computed" ? "Post-EMI" : "Unfinanced"}
                      tone="slate"
                    />
                  </div>
                  <div
                    className={`text-xl font-bold font-mono tabular-nums ${
                      metrics.monthly_cash_flow_inr == null
                        ? "text-slate-400"
                        : metrics.monthly_cash_flow_inr >= 0
                          ? "text-emerald-300"
                          : "text-rose-300"
                    }`}
                  >
                    {metrics.monthly_cash_flow_inr != null ? formatINR(metrics.monthly_cash_flow_inr) : "Unavailable"}
                  </div>
                  <div className="text-[11px] text-slate-400">
                    Annual: {metrics.annual_cash_flow_inr != null ? formatINR(metrics.annual_cash_flow_inr) : "Unavailable"}
                  </div>
                </div>

                <div className="bg-navy-900 border border-slate-800 rounded-lg p-3.5 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] text-slate-400">Total Acquisition Cost</span>
                    <Badge
                      label={analysis?.input_provenance?.purchase_price_source === "model_estimate" ? "Model Est." : "User Price"}
                      tone={analysis?.input_provenance?.purchase_price_source === "model_estimate" ? "sky" : "amber"}
                    />
                  </div>
                  <div className="text-xl font-bold font-mono text-slate-100 tabular-nums">
                    {formatINR(metrics.acquisition_breakdown.total_acquisition_cost_inr)}
                  </div>
                  <div className="text-[11px] text-slate-400">
                    Add-on costs: {formatINR(metrics.acquisition_breakdown.additional_acquisition_costs_total_inr)}
                  </div>
                </div>
              </div>

              {/* Financing & EMI Summary + Acquisition Cost Chart */}
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 text-xs">
                <div className="lg:col-span-6 bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-2.5">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-slate-100 flex items-center gap-1.5">
                      <Percent className="w-4 h-4 text-teal-400" /> Financing & EMI Breakdown
                    </h3>
                    <Badge label={financing?.financing_status || "not_applied"} tone="sky" />
                  </div>

                  {!financing?.financing_enabled ? (
                    <div className="text-slate-400 p-2.5 rounded bg-navy-950 border border-slate-800">
                      All-equity purchase assumption selected (no debt financing or EMI applied).
                    </div>
                  ) : financing.financing_status === "incomplete_inputs" ? (
                    <div className="text-amber-200 p-2.5 rounded bg-amber-950/40 border border-amber-500/40">
                      Financing enabled but missing: {financing.missing_financing_fields.join(", ")}. EMI & post-EMI cash
                      flow are withheld instead of fabricating a loan rate.
                    </div>
                  ) : financing.emi_breakdown ? (
                    <div className="grid grid-cols-2 gap-2">
                      <div className="p-2 rounded bg-navy-950 border border-slate-800">
                        <div className="text-[11px] text-slate-400">Monthly EMI</div>
                        <div className="font-mono text-base font-semibold text-amber-300">
                          {formatINR(financing.emi_breakdown.monthly_emi_inr)}
                        </div>
                        <div className="text-[10px] text-slate-500">
                          {financing.emi_breakdown.annual_interest_rate_pct}% × {financing.emi_breakdown.loan_tenure_years} yrs
                        </div>
                      </div>
                      <div className="p-2 rounded bg-navy-950 border border-slate-800">
                        <div className="text-[11px] text-slate-400">Loan Principal / LTV</div>
                        <div className="font-mono text-sm font-semibold text-slate-100">
                          {formatINR(financing.emi_breakdown.principal_inr)}
                        </div>
                        <div className="text-[10px] text-slate-500">
                          LTV: {financing.ltv_pct}% • Down: {formatINR(financing.down_payment_inr)}
                        </div>
                      </div>
                      <div className="p-2 rounded bg-navy-950 border border-slate-800">
                        <div className="text-[11px] text-slate-400">Month 1 Interest / Principal</div>
                        <div className="font-mono text-[11px] text-slate-200">
                          {formatINR(financing.emi_breakdown.first_month_interest_inr)} Int /{" "}
                          {formatINR(financing.emi_breakdown.first_month_principal_inr)} Prin
                        </div>
                      </div>
                      <div className="p-2 rounded bg-navy-950 border border-slate-800">
                        <div className="text-[11px] text-slate-400">Cumulative Interest</div>
                        <div className="font-mono text-[11px] text-rose-300">
                          {formatINR(financing.emi_breakdown.total_interest_inr)}
                        </div>
                      </div>
                    </div>
                  ) : null}

                  {metrics.excluded_cost_fields.length > 0 && (
                    <div className="p-2 rounded bg-navy-950/60 border border-slate-800 text-[11px] text-amber-300/90">
                      Excluded un-supplied fields: {metrics.excluded_cost_fields.join(", ")}
                    </div>
                  )}
                </div>

                <div className="lg:col-span-6 bg-navy-900 border border-slate-800 rounded-lg p-4">
                  <div className="flex items-center justify-between mb-2">
                    <h3 className="text-sm font-semibold text-slate-100">Acquisition Cost Structure (₹ Lakhs)</h3>
                    <span className="text-[11px] text-slate-400">
                      OpEx: {formatINR(metrics.annual_operating_expenses_inr)}/yr
                    </span>
                  </div>
                  <div className="h-44">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={acqChartData}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                        <XAxis dataKey="item" tick={{ fill: "#94a3b8", fontSize: 10 }} />
                        <YAxis tick={{ fill: "#94a3b8", fontSize: 10 }} />
                        <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#1e293b", fontSize: 11 }} />
                        <Bar dataKey="amount_lakhs" name="Cost (₹ Lakhs)" fill="#14b8a6" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              </div>

              {/* Hypothetical Sensitivity & Scenario Comparison */}
              {sens && sens.available && (
                <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-800">
                    <div>
                      <h3 className="text-sm font-semibold text-slate-100">
                        Hypothetical Scenario & Sensitivity Analysis
                      </h3>
                      <p className="text-[11px] text-amber-300/90">{sens.note}</p>
                    </div>
                    <div className="flex flex-wrap gap-1">
                      {(
                        [
                          ["scenarios", "Scenarios"],
                          ["vacancy", "Vacancy %"],
                          ["rent", "Rent %"],
                          ["rate", "Interest Rate"],
                          ["maintenance", "Maintenance"],
                        ] as const
                      ).map(([k, lbl]) => (
                        <button
                          key={k}
                          type="button"
                          onClick={() => setSensTab(k)}
                          className={`px-2 py-1 rounded border text-[11px] ${
                            sensTab === k
                              ? "bg-sky-500/20 border-sky-500/60 text-sky-200"
                              : "bg-navy-950 border-slate-700 text-slate-400"
                          }`}
                        >
                          {lbl}
                        </button>
                      ))}
                    </div>
                  </div>

                  {sensTab === "scenarios" && (
                    <div className="grid grid-cols-1 lg:grid-cols-12 gap-3">
                      <div className="lg:col-span-7 overflow-x-auto">
                        <table className="w-full text-left border-collapse">
                          <thead>
                            <tr className="border-b border-slate-800 text-[11px] text-slate-400">
                              <th className="py-1.5 pr-2">Hypothetical Scenario</th>
                              <th className="py-1.5 pr-2">Rent/mo</th>
                              <th className="py-1.5 pr-2">Vac %</th>
                              <th className="py-1.5 pr-2">Net Yield</th>
                              <th className="py-1.5">Cash Flow/mo</th>
                            </tr>
                          </thead>
                          <tbody>
                            {sens.scenario_comparison.map((s) => (
                              <tr key={s.scenario_name} className="border-b border-slate-800/60">
                                <td className="py-1.5 pr-2 font-medium text-slate-200">{s.scenario_name}</td>
                                <td className="py-1.5 pr-2 font-mono">{formatINR(s.monthly_rent_inr)}</td>
                                <td className="py-1.5 pr-2 font-mono">{s.vacancy_rate_pct}%</td>
                                <td className="py-1.5 pr-2 font-mono text-sky-300">
                                  {s.net_rental_yield_pct != null ? `${s.net_rental_yield_pct}%` : "—"}
                                </td>
                                <td className="py-1.5 font-mono">
                                  {s.monthly_cash_flow_inr != null ? formatINR(s.monthly_cash_flow_inr) : "—"}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                      <div className="lg:col-span-5 h-44">
                        <ResponsiveContainer width="100%" height="100%">
                          <BarChart data={sens.scenario_comparison}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                            <XAxis dataKey="scenario_name" tick={{ fill: "#94a3b8", fontSize: 9 }} hide />
                            <YAxis tick={{ fill: "#94a3b8", fontSize: 10 }} />
                            <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#1e293b", fontSize: 11 }} />
                            <Legend wrapperStyle={{ fontSize: 10 }} />
                            <Bar dataKey="gross_rental_yield_pct" name="Gross Yield (%)" fill="#14b8a6" />
                            <Bar dataKey="net_rental_yield_pct" name="Net Yield (%)" fill="#38bdf8" />
                          </BarChart>
                        </ResponsiveContainer>
                      </div>
                    </div>
                  )}

                  {sensTab === "vacancy" && (
                    <div className="overflow-x-auto">
                      <table className="w-full text-left border-collapse">
                        <thead>
                          <tr className="border-b border-slate-800 text-[11px] text-slate-400">
                            <th className="py-1.5">Vacancy Rate</th>
                            <th className="py-1.5">Effective Annual Rent</th>
                            <th className="py-1.5">Net Rental Yield</th>
                            <th className="py-1.5">Monthly Cash Flow</th>
                          </tr>
                        </thead>
                        <tbody>
                          {sens.vacancy_sensitivity.map((r) => (
                            <tr key={r.vacancy_rate_pct} className="border-b border-slate-800/60">
                              <td className="py-1.5 font-mono">
                                {r.vacancy_rate_pct}% {r.is_base && <Badge label="Base" tone="teal" />}
                              </td>
                              <td className="py-1.5 font-mono">{formatINR(r.effective_annual_rent_inr)}</td>
                              <td className="py-1.5 font-mono text-sky-300">{r.net_rental_yield_pct}%</td>
                              <td className="py-1.5 font-mono">
                                {r.monthly_cash_flow_inr != null ? formatINR(r.monthly_cash_flow_inr) : "—"}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}

                  {sensTab === "rent" && (
                    <div className="overflow-x-auto">
                      <table className="w-full text-left border-collapse">
                        <thead>
                          <tr className="border-b border-slate-800 text-[11px] text-slate-400">
                            <th className="py-1.5">Rent Shift</th>
                            <th className="py-1.5">Monthly Rent</th>
                            <th className="py-1.5">Gross Yield</th>
                            <th className="py-1.5">Net Yield</th>
                            <th className="py-1.5">Monthly Cash Flow</th>
                          </tr>
                        </thead>
                        <tbody>
                          {sens.rental_income_sensitivity.map((r) => (
                            <tr key={r.delta_pct} className="border-b border-slate-800/60">
                              <td className="py-1.5 font-mono">
                                {r.delta_pct > 0 ? `+${r.delta_pct}%` : `${r.delta_pct}%`}
                              </td>
                              <td className="py-1.5 font-mono">{formatINR(r.monthly_rent_inr)}</td>
                              <td className="py-1.5 font-mono text-teal-300">{r.gross_rental_yield_pct}%</td>
                              <td className="py-1.5 font-mono text-sky-300">{r.net_rental_yield_pct}%</td>
                              <td className="py-1.5 font-mono">
                                {r.monthly_cash_flow_inr != null ? formatINR(r.monthly_cash_flow_inr) : "—"}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}

                  {sensTab === "rate" && (
                    <div>
                      {sens.interest_rate_sensitivity.length === 0 ? (
                        <div className="text-slate-400 p-2 rounded bg-navy-950 border border-slate-800">
                          Enable complete financing inputs (down payment/loan amount, rate, tenure) to inspect EMI rate shocks.
                        </div>
                      ) : (
                        <table className="w-full text-left border-collapse">
                          <thead>
                            <tr className="border-b border-slate-800 text-[11px] text-slate-400">
                              <th className="py-1.5">Rate Shock</th>
                              <th className="py-1.5">Rate (% p.a.)</th>
                              <th className="py-1.5">Monthly EMI</th>
                              <th className="py-1.5">Monthly Cash Flow</th>
                            </tr>
                          </thead>
                          <tbody>
                            {sens.interest_rate_sensitivity.map((r) => (
                              <tr key={r.delta_bps} className="border-b border-slate-800/60">
                                <td className="py-1.5 font-mono">
                                  {r.delta_bps > 0 ? `+${r.delta_bps} bps` : `${r.delta_bps} bps`}
                                </td>
                                <td className="py-1.5 font-mono">{r.annual_interest_rate_pct}%</td>
                                <td className="py-1.5 font-mono text-amber-300">{formatINR(r.monthly_emi_inr)}</td>
                                <td className="py-1.5 font-mono">
                                  {r.monthly_cash_flow_inr != null ? formatINR(r.monthly_cash_flow_inr) : "—"}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      )}
                    </div>
                  )}

                  {sensTab === "maintenance" && (
                    <table className="w-full text-left border-collapse">
                      <thead>
                        <tr className="border-b border-slate-800 text-[11px] text-slate-400">
                          <th className="py-1.5">OpEx Multiplier</th>
                          <th className="py-1.5">Monthly Maint.</th>
                          <th className="py-1.5">Total Annual OpEx</th>
                          <th className="py-1.5">Net Rental Yield</th>
                        </tr>
                      </thead>
                      <tbody>
                        {sens.maintenance_cost_sensitivity.map((r) => (
                          <tr key={r.multiplier} className="border-b border-slate-800/60">
                            <td className="py-1.5 font-mono">{r.multiplier}×</td>
                            <td className="py-1.5 font-mono">{formatINR(r.monthly_maintenance_inr)}</td>
                            <td className="py-1.5 font-mono">{formatINR(r.annual_operating_expenses_inr)}</td>
                            <td className="py-1.5 font-mono text-sky-300">{r.net_rental_yield_pct}%</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </div>
              )}
            </>
          )}

          {/* Locality-Level Rental Intelligence, Historical Appreciation & Provenance */}
          {activeCtx && (
            <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-800">
                <div className="flex items-center gap-2 flex-wrap">
                  <h3 className="text-sm font-semibold text-slate-100 flex items-center gap-1.5">
                    <TrendingUp className="w-4 h-4 text-sky-400" /> Locality Market & Rental Intelligence:{" "}
                    {activeCtx.geography.locality_name
                      ? `${activeCtx.geography.locality_name}, ${activeCtx.geography.city_name}`
                      : activeCtx.geography.city_name}
                  </h3>
                  <AvailabilityBadge status={activeCtx.geography.data_availability_status} />
                  <OriginBadge
                    origin={activeCtx.market_snapshot.data_origin}
                    isSynthetic={activeCtx.market_snapshot.is_synthetic}
                  />
                </div>
                <span className="text-[11px] text-slate-400">
                  Coverage: {Math.round(activeCtx.geography.data_coverage_score * 100)}%
                </span>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                {/* Locality Rental Feed Status */}
                <div className="p-3 rounded bg-navy-950 border border-slate-800 space-y-1.5">
                  <div className="text-[11px] font-semibold text-slate-200">Verified & Asking Rental Feed</div>
                  <div className="text-[11px] text-slate-400">
                    Asking Rent Feed:{" "}
                    <span className="text-amber-300">
                      {activeCtx.rental_intelligence.asking_rent.available
                        ? formatPSF(activeCtx.rental_intelligence.asking_rent.median_rent_psf_inr)
                        : "Unavailable (0 feeds)"}
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-400">
                    Verified Rental Txns:{" "}
                    <span className="text-amber-300">
                      {activeCtx.rental_intelligence.verified_rental_transactions.available
                        ? formatPSF(activeCtx.rental_intelligence.verified_rental_transactions.median_rent_psf_inr)
                        : "Unavailable (0 feeds)"}
                    </span>
                  </div>
                  <div className="text-[10px] text-slate-500">{activeCtx.rental_intelligence.note}</div>
                </div>

                {/* Historical Capital Appreciation */}
                <div className="p-3 rounded bg-navy-950 border border-slate-800 space-y-1.5">
                  <div className="text-[11px] font-semibold text-slate-200">Observed Historical Price Change</div>
                  {activeCtx.historical_appreciation.available ? (
                    <>
                      <div className="font-mono text-sm text-teal-300">
                        12M YoY:{" "}
                        {activeCtx.historical_appreciation.latest_12m_yoy_pct != null
                          ? `${activeCtx.historical_appreciation.latest_12m_yoy_pct}%`
                          : "—"}
                      </div>
                      <div className="text-[11px] text-slate-300">
                        CAGR ({activeCtx.historical_appreciation.observation_months}m):{" "}
                        {activeCtx.historical_appreciation.annualized_cagr_pct != null
                          ? `${activeCtx.historical_appreciation.annualized_cagr_pct}%`
                          : "—"}
                      </div>
                    </>
                  ) : (
                    <div className="text-[11px] text-amber-300">{activeCtx.historical_appreciation.note}</div>
                  )}
                  <div className="text-[10px] text-slate-500">
                    {activeCtx.market_snapshot.infra_causation_disclaimer}
                  </div>
                </div>

                {/* Phase 1 & Phase 2 Provenance */}
                <div className="p-3 rounded bg-navy-950 border border-slate-800 space-y-1">
                  <div className="text-[11px] font-semibold text-slate-200 flex items-center gap-1">
                    <ShieldCheck className="w-3.5 h-3.5 text-teal-400" /> Provenance & Model Status
                  </div>
                  <div className="text-[11px] text-slate-400">
                    Latest Obs. Period:{" "}
                    <span className="font-mono text-slate-200">
                      {activeCtx.provenance.latest_observation_period || "Unavailable"}
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-400">
                    Valuation Model ({activeCtx.geography.city_name}):{" "}
                    <span className="text-slate-200">
                      {activeCtx.valuation_model_status.model_available_for_city
                        ? `${activeCtx.valuation_model_status.model_name} (${activeCtx.valuation_model_status.operational_status}, MAPE ${activeCtx.valuation_model_status.city_holdout_mape_pct}%)`
                        : "Unavailable / Not trained for city"}
                    </span>
                  </div>
                  {activeCtx.provenance.sources.map((s) => (
                    <div key={s.slug} className="text-[10px] text-slate-500 truncate">
                      • {s.name} ({s.verification_status})
                    </div>
                  ))}
                </div>
              </div>

              {/* Locality Peers Comparison (Unranked) */}
              {activeCtx.locality_peers.length > 0 && (
                <div className="pt-2 border-t border-slate-800">
                  <div className="flex items-center justify-between mb-1.5">
                    <span className="text-[11px] font-semibold text-slate-300">
                      Same-City Locality Benchmark Context (Unranked)
                    </span>
                    <span className="text-[10px] text-slate-500">
                      Overall ranking withheld (no composite investment score)
                    </span>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                    {activeCtx.locality_peers.slice(0, 4).map((peer) => (
                      <div key={peer.locality_id} className="p-2 rounded bg-navy-950/70 border border-slate-800">
                        <div className="font-medium text-slate-200 truncate">{peer.locality_name}</div>
                        <div className="font-mono text-teal-300 text-[11px]">{formatPSF(peer.asking_psf_inr)}</div>
                        <div className="text-[10px] text-slate-500">
                          Rental: Unavailable • YoY: {peer.yoy_change_pct != null ? `${peer.yoy_change_pct}%` : "N/A"}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Mandatory Methodology & Legal Disclaimer */}
              {analysis?.methodology && (
                <div className="p-2.5 rounded bg-navy-950 border border-slate-800/80 text-[11px] text-slate-400 space-y-1">
                  <div className="font-semibold text-slate-300">Formulas & Guardrails</div>
                  <div>• Gross Yield = {analysis.methodology.gross_rental_yield_formula}</div>
                  <div>• Net Yield = {analysis.methodology.net_rental_yield_formula}</div>
                  <div>• {analysis.disclaimer}</div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
