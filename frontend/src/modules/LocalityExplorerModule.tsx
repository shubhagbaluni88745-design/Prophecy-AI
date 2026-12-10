import React, { useEffect, useMemo, useRef, useState } from "react";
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
import { ArrowLeftRight, Info, RotateCcw, Search, Train } from "lucide-react";
import { apiFetch, formatINR, formatPSF } from "../api/client";
import { AvailabilityBadge, Badge, OriginBadge } from "../components/Badge";
import { CitySelector } from "../components/CitySelector";
import { LeafletMap } from "../components/LeafletMap";
import { CityItem, GeoHierarchy, LocalityItem } from "../types/api";

interface LocalityDetailResponse {
  locality: LocalityItem & {
    city: string;
    state: string;
    region?: string;
    latest_collection_timestamp: string | null;
  };
  summary_metrics: {
    avg_asking_price_sqft_inr: number | null;
    median_asking_obs_psf_inr: number | null;
    median_registered_psf_inr: number | null;
    asking_yoy_change_pct: number | null;
    asking_qoq_change_pct: number | null;
    available_property_count: number;
    registered_transaction_count: number;
    growth_category: string | null;
    rental_indicator: {
      available: boolean;
      yield_pct: number | null;
      note: string;
    };
  };
  sources: Array<{
    name: string;
    slug: string;
    connection_status: string;
    license_notes: string;
  }>;
  historical_trend: Array<{
    period_date: string;
    asking_psf: number | null;
    registered_psf: number | null;
    data_origin: string;
  }>;
  infrastructure_projects: Array<{
    id: number;
    name: string;
    category: string;
    status: string;
    expected_completion_year: number | null;
    estimated_budget_cr: number | null;
    impact_radius_km: number;
    verification_status: string;
    source_url: string;
  }>;
  recent_listings: Array<{
    id: number;
    title: string;
    property_type: string;
    property_segment?: string;
    asking_price_inr: number;
    price_per_sqft_inr: number;
    built_up_area_sqft: number;
    event_date: string;
    is_synthetic: boolean;
    data_origin: string;
  }>;
  recent_transactions: Array<{
    id: number;
    property_type: string;
    registered_price_inr: number;
    price_per_sqft_inr: number;
    built_up_area_sqft: number;
    registration_date: string;
    is_synthetic: boolean;
    data_origin: string;
  }>;
}

interface InfraItem {
  id: number;
  name: string;
  latitude: number | null;
  longitude: number | null;
  impact_radius_km: number;
  status: string;
}

export const LocalityExplorerModule: React.FC<{
  geo?: GeoHierarchy | null;
  compareIds?: number[];
  onToggleCompare?: (id: number) => void;
  onOpenCompare?: () => void;
}> = ({ geo = null, compareIds = [], onToggleCompare, onOpenCompare }) => {
  const [cities, setCities] = useState<CityItem[]>(geo?.cities || []);
  const [selectedCityId, setSelectedCityId] = useState<number | null>(null);
  const [focusCenter, setFocusCenter] = useState<{
    lat: number;
    lon: number;
    zoom?: number;
    key: string | number;
  } | null>(null);

  // Synchronized Filters
  const [search, setSearch] = useState("");
  const [segment, setSegment] = useState("");
  const [category, setCategory] = useState("");
  const [priceBand, setPriceBand] = useState("");
  const [infraKm, setInfraKm] = useState("");
  const [growthCat, setGrowthCat] = useState("");

  const [localities, setLocalities] = useState<LocalityItem[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<LocalityDetailResponse | null>(null);
  const [infra, setInfra] = useState<InfraItem[]>([]);
  const [loadingList, setLoadingList] = useState(false);

  const cardRefs = useRef<Record<number, HTMLDivElement | null>>({});

  // Keep cities synchronized with geo prop or fetch directly when rendered standalone
  useEffect(() => {
    if (geo?.cities && geo.cities.length > 0) {
      setCities(geo.cities);
    } else {
      apiFetch<{ items: CityItem[] }>("/market/cities")
        .then((res) => setCities(res.items || []))
        .catch(() => {});
    }
  }, [geo]);

  const selectedCity = useMemo(
    () => cities.find((c) => c.id === selectedCityId) || null,
    [cities, selectedCityId]
  );

  // Fetch filtered localities
  useEffect(() => {
    setLoadingList(true);
    const params = new URLSearchParams({ page_size: "100" });
    if (selectedCityId) params.set("city_id", String(selectedCityId));
    if (search.trim()) params.set("q", search.trim());
    if (segment) params.set("property_segment", segment);
    if (category) params.set("property_category", category);
    if (priceBand === "under_10k") params.set("max_price_psf", "10000");
    else if (priceBand === "10k_18k") {
      params.set("min_price_psf", "10000");
      params.set("max_price_psf", "18000");
    } else if (priceBand === "above_18k") params.set("min_price_psf", "18000");
    if (infraKm) params.set("infra_proximity_km", infraKm);
    if (growthCat) params.set("growth_category", growthCat);

    apiFetch<{ items: LocalityItem[] }>(`/localities?${params.toString()}`)
      .then((res) => {
        setLocalities(res.items);
        if (res.items.length === 0) {
          setSelectedId(null);
          setDetail(null);
        } else if (!selectedId || !res.items.some((l) => l.id === selectedId)) {
          setSelectedId(res.items[0].id);
        }
      })
      .catch(() => setLocalities([]))
      .finally(() => setLoadingList(false));
  }, [selectedCityId, search, segment, category, priceBand, infraKm, growthCat]);

  // Fetch city-scoped or global infrastructure overlays
  useEffect(() => {
    const q = selectedCityId ? `?city_id=${selectedCityId}` : "";
    apiFetch<{ items: InfraItem[] }>(`/infrastructure${q}`)
      .then((res) => setInfra(res.items))
      .catch(() => {});
  }, [selectedCityId]);

  // Fetch rich locality details
  useEffect(() => {
    if (selectedId) {
      apiFetch<LocalityDetailResponse>(`/localities/${selectedId}`)
        .then(setDetail)
        .catch(() => setDetail(null));
    }
  }, [selectedId]);

  const handleSelectCity = (city: CityItem | null) => {
    if (city) {
      setSelectedCityId(city.id);
      setSelectedId(null);
      setDetail(null);
      setFocusCenter({
        lat: city.latitude,
        lon: city.longitude,
        zoom: 11,
        key: `city-${city.id}-${Date.now()}`,
      });
    } else {
      setSelectedCityId(null);
      setFocusCenter({
        lat: 23.5937,
        lon: 78.9629,
        zoom: 5,
        key: `india-${Date.now()}`,
      });
    }
  };

  const handleMapSelect = (loc: LocalityItem) => {
    setSelectedId(loc.id);
    const el = cardRefs.current[loc.id];
    if (el && typeof el.scrollIntoView === "function") {
      el.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  };

  const resetFilters = () => {
    setSearch("");
    setSegment("");
    setCategory("");
    setPriceBand("");
    setInfraKm("");
    setGrowthCat("");
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-50">India Locality Explorer</h1>
          <p className="text-xs text-slate-400">
            Search 27 Indian cities, inspect coverage reliability, filter localities, and toggle Street / Satellite layers
          </p>
        </div>
        {onOpenCompare && (
          <button
            type="button"
            onClick={onOpenCompare}
            className="px-3 py-1.5 rounded bg-navy-900 border border-teal-500/40 hover:border-teal-400 text-xs font-medium text-teal-300 flex items-center gap-1.5"
          >
            <ArrowLeftRight className="w-3.5 h-3.5" />
            Compare Localities ({compareIds.length}/3)
          </button>
        )}
      </div>

      {/* Searchable 27-City Selector */}
      <CitySelector
        cities={cities}
        selectedCityId={selectedCityId}
        onSelectCity={handleSelectCity}
      />

      {/* Synchronized Map & Locality Filter Bar */}
      <div className="bg-navy-900 border border-slate-800 rounded-lg p-3 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-7 gap-2.5 text-xs">
        <div className="relative lg:col-span-2">
          <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2" />
          <input
            type="text"
            placeholder="Search locality, city, or PIN..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full bg-navy-950 border border-slate-700 rounded pl-8 pr-2.5 py-1.5 text-slate-100"
          />
        </div>

        <select
          aria-label="Property segment filter"
          value={segment}
          onChange={(e) => setSegment(e.target.value)}
          className="bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
        >
          <option value="">All Segments</option>
          <option value="residential">Residential</option>
          <option value="commercial">Commercial</option>
        </select>

        <select
          aria-label="Property category filter"
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className="bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
        >
          <option value="">All Categories</option>
          <option value="apartment">Apartment</option>
          <option value="builder_floor">Builder Floor</option>
          <option value="independent_house">Independent House</option>
          <option value="villa">Villa</option>
        </select>

        <select
          aria-label="Price range filter"
          value={priceBand}
          onChange={(e) => setPriceBand(e.target.value)}
          className="bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
        >
          <option value="">All Price Bands</option>
          <option value="under_10k">&lt; ₹10,000 / sqft</option>
          <option value="10k_18k">₹10k – ₹18k / sqft</option>
          <option value="above_18k">&gt; ₹18,000 / sqft</option>
        </select>

        <select
          aria-label="Infrastructure proximity filter"
          value={infraKm}
          onChange={(e) => setInfraKm(e.target.value)}
          className="bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
        >
          <option value="">Any Infra Distance</option>
          <option value="5">Infra ≤ 5 km</option>
          <option value="10">Infra ≤ 10 km</option>
        </select>

        <div className="flex gap-1.5">
          <select
            aria-label="Growth category filter"
            value={growthCat}
            onChange={(e) => setGrowthCat(e.target.value)}
            className="flex-1 min-w-0 bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
          >
            <option value="">All Growth</option>
            <option value="high_growth">High (≥10% YoY)</option>
            <option value="moderate_growth">Moderate (5–10%)</option>
            <option value="steady">Steady (&lt;5%)</option>
          </select>
          <button
            type="button"
            onClick={resetFilters}
            title="Reset filters"
            className="px-2 py-1.5 rounded bg-navy-950 border border-slate-700 hover:border-slate-500 text-slate-300"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Honest Pending-City Banner */}
      {selectedCity && selectedCity.data_availability_status === "data_collection_pending" && (
        <div
          role="status"
          className="p-3.5 rounded-lg bg-slate-900/90 border border-slate-700 text-xs flex items-start gap-2.5 text-slate-300"
        >
          <Info className="w-4 h-4 text-sky-400 shrink-0 mt-0.5" />
          <div>
            <span className="font-semibold text-slate-100">
              {selectedCity.name} ({selectedCity.state_name}): Data collection pending.
            </span>{" "}
            City coordinates are registered on the map, while locality boundaries, property listings, market observations,
            and forecasts are intentionally withheld until verified data sources are connected.
          </div>
        </div>
      )}

      {/* Map + Synchronized Locality Cards */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-8">
          <LeafletMap
            localities={localities}
            selectedId={selectedId}
            onSelect={handleMapSelect}
            infraProjects={infra}
            boundaryGeoJson={selectedCity?.boundary_geojson || null}
            focusCenter={focusCenter}
          />
        </div>

        <div className="lg:col-span-4 bg-navy-900 border border-slate-800 rounded-lg p-3 max-h-[380px] overflow-y-auto space-y-2">
          <div className="flex items-center justify-between text-[11px] text-slate-400 px-1 pb-1 border-b border-slate-800">
            <span>Matching Localities ({localities.length})</span>
            {loadingList && <span className="text-teal-400">Updating...</span>}
          </div>

          {localities.length === 0 ? (
            <div className="text-xs text-slate-400 text-center py-10 px-2">
              No verified or demonstration localities match the active city and filter criteria.
            </div>
          ) : (
            localities.map((l) => {
              const inCompare = compareIds.includes(l.id);
              return (
                <div
                  key={l.id}
                  ref={(el) => {
                    cardRefs.current[l.id] = el;
                  }}
                  className={`p-2.5 rounded border text-xs transition ${
                    l.id === selectedId
                      ? "bg-teal-500/15 border-teal-500/60"
                      : "bg-navy-950/60 border-slate-800 hover:border-slate-700"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => setSelectedId(l.id)}
                    className="w-full text-left"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-slate-100">{l.name}</span>
                      <span className="font-mono text-teal-300 tabular-nums">
                        {formatPSF(l.median_price_sqft_inr)}
                      </span>
                    </div>
                    <div className="flex items-center justify-between text-[11px] text-slate-400 mt-1">
                      <span>
                        {l.city_name} {l.pin_code ? `• ${l.pin_code}` : ""}
                      </span>
                      <AvailabilityBadge status={l.data_availability_status} />
                    </div>
                    <div className="flex items-center justify-between text-[11px] text-slate-500 mt-1">
                      <span>
                        Listings: {l.available_property_count ?? 0}
                        {l.latest_asking_yoy_pct != null ? ` • YoY ${l.latest_asking_yoy_pct > 0 ? "+" : ""}${l.latest_asking_yoy_pct}%` : ""}
                      </span>
                      {l.nearest_infra_km != null && <span>Infra: {l.nearest_infra_km} km</span>}
                    </div>
                  </button>
                  {onToggleCompare && (
                    <div className="mt-2 pt-1.5 border-t border-slate-800/70 flex justify-end">
                      <button
                        type="button"
                        onClick={() => onToggleCompare(l.id)}
                        disabled={!inCompare && compareIds.length >= 3}
                        className={`px-2 py-0.5 rounded text-[11px] font-medium border transition ${
                          inCompare
                            ? "bg-teal-500/20 border-teal-500/50 text-teal-200"
                            : "bg-navy-900 border-slate-700 text-slate-300 hover:border-teal-500/50 disabled:opacity-40"
                        }`}
                      >
                        {inCompare ? "In Compare ✓" : "+ Compare"}
                      </button>
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>
      </div>

      {/* Rich Locality Information Panel */}
      {detail && (
        <div className="space-y-4">
          <div className="bg-navy-900 border border-slate-800 rounded-lg p-4">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-800">
              <div>
                <div className="flex items-center gap-2 flex-wrap">
                  <h2 className="text-base font-semibold text-slate-50">
                    {detail.locality.name}
                  </h2>
                  <AvailabilityBadge status={detail.locality.data_availability_status} />
                  {detail.summary_metrics.growth_category && (
                    <Badge
                      label={detail.summary_metrics.growth_category.replace("_", " ").toUpperCase()}
                      tone="teal"
                    />
                  )}
                </div>
                <div className="text-xs text-slate-400 mt-0.5">
                  {detail.locality.city}, {detail.locality.state} • Zone: {detail.locality.zone || "—"} • PIN:{" "}
                  {detail.locality.pin_code || "—"} • Coverage:{" "}
                  <span className="font-mono text-slate-200">
                    {Math.round(detail.locality.data_coverage_score * 100)}%
                  </span>
                </div>
              </div>
              <div className="text-[11px] text-slate-400 text-right">
                <div>Data Freshness</div>
                <div className="font-mono text-slate-200">
                  {detail.locality.latest_collection_timestamp
                    ? new Date(detail.locality.latest_collection_timestamp).toLocaleString()
                    : "Unavailable"}
                </div>
              </div>
            </div>

            {/* Separated Metric Tiles */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 mt-3 text-xs">
              <div className="p-3 rounded bg-navy-950 border border-slate-800">
                <div className="text-[11px] text-slate-400">Avg Asking Price (Listings)</div>
                <div className="text-lg font-semibold font-mono text-teal-300 mt-1 tabular-nums">
                  {formatPSF(detail.summary_metrics.avg_asking_price_sqft_inr)}
                </div>
                <div className="text-[11px] text-slate-400 mt-0.5">
                  YoY:{" "}
                  {detail.summary_metrics.asking_yoy_change_pct != null
                    ? `${detail.summary_metrics.asking_yoy_change_pct}%`
                    : "Insufficient history"}{" "}
                  • QoQ:{" "}
                  {detail.summary_metrics.asking_qoq_change_pct != null
                    ? `${detail.summary_metrics.asking_qoq_change_pct}%`
                    : "—"}
                </div>
              </div>

              <div className="p-3 rounded bg-navy-950 border border-slate-800">
                <div className="text-[11px] text-slate-400">Registered Txn Median</div>
                <div className="text-lg font-semibold font-mono text-sky-300 mt-1 tabular-nums">
                  {formatPSF(detail.summary_metrics.median_registered_psf_inr)}
                </div>
                <div className="text-[11px] text-slate-400 mt-0.5">
                  {detail.summary_metrics.registered_transaction_count} recorded transactions (separated from asking)
                </div>
              </div>

              <div className="p-3 rounded bg-navy-950 border border-slate-800">
                <div className="text-[11px] text-slate-400">Available Properties</div>
                <div className="text-lg font-semibold font-mono text-slate-100 mt-1 tabular-nums">
                  {detail.summary_metrics.available_property_count}
                </div>
                <div className="text-[11px] text-slate-400 mt-0.5">Validated non-duplicate listings</div>
              </div>

              <div className="p-3 rounded bg-navy-950 border border-slate-800">
                <div className="text-[11px] text-slate-400">Rental Indicator</div>
                <div className="text-sm font-medium text-slate-300 mt-1.5">
                  {detail.summary_metrics.rental_indicator.available
                    ? `${detail.summary_metrics.rental_indicator.yield_pct}%`
                    : "Unavailable"}
                </div>
                <div className="text-[11px] text-slate-500 mt-0.5">
                  {detail.summary_metrics.rental_indicator.note}
                </div>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            {/* Historical Asking vs Registered Trend */}
            <div className="lg:col-span-7 bg-navy-900 border border-slate-800 rounded-lg p-4">
              <div className="flex items-center justify-between mb-2">
                <h3 className="text-sm font-semibold text-slate-100">
                  Historical Price Trajectory (Asking vs Registered)
                </h3>
                <OriginBadge origin={detail.historical_trend[0]?.data_origin || detail.locality.data_availability_status} />
              </div>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={detail.historical_trend}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="period_date" tick={{ fill: "#94a3b8", fontSize: 10 }} tickFormatter={(v) => v.slice(0, 7)} />
                    <YAxis tick={{ fill: "#94a3b8", fontSize: 10 }} domain={["auto", "auto"]} />
                    <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#1e293b", fontSize: 11 }} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Line type="monotone" dataKey="asking_psf" name="Asking (₹/sqft)" stroke="#14b8a6" strokeWidth={2} dot={false} />
                    <Line type="monotone" dataKey="registered_psf" name="Registered (₹/sqft)" stroke="#38bdf8" strokeWidth={2} strokeDasharray="4 4" dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Infrastructure & Sources */}
            <div className="lg:col-span-5 bg-navy-900 border border-slate-800 rounded-lg p-4 text-xs space-y-3">
              <h3 className="text-sm font-semibold text-slate-100 flex items-center gap-1.5">
                <Train className="w-4 h-4 text-sky-400" /> Infrastructure & Sources
              </h3>
              {detail.infrastructure_projects.length === 0 ? (
                <p className="text-slate-400">No infrastructure projects logged for this city.</p>
              ) : (
                <div className="space-y-2 max-h-36 overflow-y-auto">
                  {detail.infrastructure_projects.map((p) => (
                    <div key={p.id} className="p-2 rounded bg-navy-950/60 border border-slate-800">
                      <div className="font-medium text-slate-200">{p.name}</div>
                      <div className="text-[11px] text-slate-400">
                        {p.status} • Target {p.expected_completion_year || "TBD"} • {p.verification_status}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              <div className="pt-2 border-t border-slate-800 space-y-1">
                <div className="text-[11px] font-semibold text-slate-300">Source References</div>
                {detail.sources.length === 0 ? (
                  <div className="text-[11px] text-slate-500">No source provenance recorded.</div>
                ) : (
                  detail.sources.map((s) => (
                    <div key={s.slug} className="text-[11px] text-slate-400">
                      • <span className="text-slate-200">{s.name}</span> ({s.connection_status})
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 text-xs">
            <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-2">
              <h3 className="text-sm font-semibold text-slate-100">Recent Asking Listings</h3>
              {detail.recent_listings.length === 0 ? (
                <div className="text-slate-400">No validated listings available for this locality.</div>
              ) : (
                detail.recent_listings.slice(0, 4).map((l) => (
                  <div key={l.id} className="flex justify-between items-center p-2 rounded bg-navy-950/60 border border-slate-800">
                    <div>
                      <div className="text-slate-200 font-medium">{l.title}</div>
                      <div className="text-[11px] text-slate-400">{l.built_up_area_sqft} sqft • {l.event_date}</div>
                    </div>
                    <div className="text-right">
                      <div className="font-mono text-teal-300">{formatINR(l.asking_price_inr)}</div>
                      <OriginBadge origin={l.data_origin} isSynthetic={l.is_synthetic} />
                    </div>
                  </div>
                ))
              )}
            </div>

            <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-2">
              <h3 className="text-sm font-semibold text-slate-100">Recent Registered Transactions</h3>
              {detail.recent_transactions.length === 0 ? (
                <div className="text-slate-400">No registered transaction records available for this locality.</div>
              ) : (
                detail.recent_transactions.slice(0, 4).map((t) => (
                  <div key={t.id} className="flex justify-between items-center p-2 rounded bg-navy-950/60 border border-slate-800">
                    <div>
                      <div className="text-slate-200 font-medium">{t.property_type.replace("_", " ")}</div>
                      <div className="text-[11px] text-slate-400">{t.built_up_area_sqft} sqft • {t.registration_date}</div>
                    </div>
                    <div className="text-right">
                      <div className="font-mono text-sky-300">{formatINR(t.registered_price_inr)}</div>
                      <OriginBadge origin={t.data_origin} isSynthetic={t.is_synthetic} />
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
