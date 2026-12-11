import React, { useMemo, useState } from "react";
import { ChevronDown, MapPin, Search } from "lucide-react";
import { CityItem, StateItem } from "../types/api";
import { AvailabilityBadge, Badge } from "./Badge";

interface CitySelectorProps {
  cities: CityItem[];
  states?: StateItem[];
  selectedStateId?: number | null;
  selectedCityId: number | null;
  onSelectState?: (stateId: number | null) => void;
  onSelectCity: (city: CityItem | null) => void;
}

const REGIONS = ["All", "North", "West", "South", "East", "Central", "North-East", "Islands"];

export const CitySelector: React.FC<CitySelectorProps> = ({
  cities,
  states = [],
  selectedStateId = null,
  selectedCityId,
  onSelectState,
  onSelectCity,
}) => {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [regionFilter, setRegionFilter] = useState("All");

  const availableStates = useMemo<StateItem[]>(() => {
    if (states.length > 0) return states;
    const seen = new Map<number, StateItem>();
    cities.forEach((c) => {
      if (c.state_id && !seen.has(c.state_id)) {
        seen.set(c.state_id, {
          id: c.state_id,
          name: c.state_name || `State #${c.state_id}`,
          code: c.state_code || "",
          region: c.region || "India",
          is_union_territory: c.is_union_territory,
        });
      }
    });
    return Array.from(seen.values()).sort((a, b) => a.name.localeCompare(b.name));
  }, [states, cities]);

  const selectedCity = useMemo(
    () => cities.find((c) => c.id === selectedCityId) || null,
    [cities, selectedCityId]
  );

  const selectedState = useMemo(
    () =>
      availableStates.find(
        (s) => s.id === (selectedStateId ?? selectedCity?.state_id ?? null)
      ) || null,
    [availableStates, selectedStateId, selectedCity]
  );

  const filteredCities = useMemo(() => {
    const q = query.trim().toLowerCase();
    return cities.filter((c) => {
      if (selectedStateId != null && c.state_id !== selectedStateId) return false;
      if (regionFilter !== "All" && (c.region || "") !== regionFilter) return false;
      if (!q) return true;
      return (
        c.name.toLowerCase().includes(q) ||
        (c.state_name || "").toLowerCase().includes(q) ||
        (c.state_code || "").toLowerCase() === q ||
        (c.region || "").toLowerCase().includes(q) ||
        (c.district_name || "").toLowerCase().includes(q) ||
        (c.metropolitan_region || "").toLowerCase().includes(q) ||
        (c.alternative_names || []).some((alt) => alt.toLowerCase().includes(q))
      );
    });
  }, [cities, query, regionFilter, selectedStateId]);

  const groupedByState = useMemo(() => {
    const groups: Record<string, { stateName: string; region: string; items: CityItem[] }> = {};
    filteredCities.forEach((c) => {
      const key = `${c.region || "India"}::${c.state_name || "Other"}`;
      if (!groups[key]) {
        groups[key] = {
          stateName: c.state_name || "India",
          region: c.region || "India",
          items: [],
        };
      }
      groups[key].items.push(c);
    });
    return Object.values(groups);
  }, [filteredCities]);

  return (
    <div className="relative">
      <div className="flex flex-wrap items-center justify-between gap-3 bg-navy-900 border border-slate-800 rounded-lg p-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <MapPin className="w-4 h-4 text-teal-400 shrink-0" />
          <div className="text-xs">
            <div className="text-slate-400 text-[11px]">Active Market Scope</div>
            <div className="font-semibold text-slate-100 flex items-center gap-2 flex-wrap">
              {selectedCity ? (
                <>
                  <span>
                    {selectedCity.name}, {selectedCity.state_name} ({selectedCity.region})
                  </span>
                  <AvailabilityBadge status={selectedCity.data_availability_status} />
                  <Badge
                    label={selectedCity.forecast_available ? "FORECAST READY" : "FORECAST UNAVAILABLE"}
                    tone={selectedCity.forecast_available ? "teal" : "rose"}
                  />
                  {selectedCity.capital_of_states && selectedCity.capital_of_states.length > 1 && (
                    <Badge label={`SHARED CAPITAL: ${selectedCity.capital_of_states.join(" / ")}`} tone="sky" />
                  )}
                </>
              ) : selectedState ? (
                <>
                  <span>
                    {selectedState.name}{selectedState.is_union_territory ? " (UT)" : ""} • {filteredCities.length} Tracked City(ies)
                  </span>
                  <Badge label={`${selectedState.code} SCOPE`} tone="teal" />
                </>
              ) : (
                <>
                  <span>All Tracked Indian Cities ({cities.length})</span>
                  <Badge label="INDIA-WIDE CATALOG" tone="teal" />
                </>
              )}
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {onSelectState && (
            <select
              aria-label="Filter by State or Union Territory"
              value={selectedStateId != null ? String(selectedStateId) : ""}
              onChange={(e) => {
                const raw = e.target.value;
                onSelectState(raw ? Number(raw) : null);
              }}
              className="px-2.5 py-1.5 rounded bg-navy-950 border border-slate-700 text-xs text-slate-100 max-w-[220px]"
            >
              <option value="">All States &amp; UTs ({availableStates.length})</option>
              {availableStates.map((st) => (
                <option key={st.id} value={String(st.id)}>
                  {st.name}{st.is_union_territory ? " (UT)" : ""} [{st.code}]
                </option>
              ))}
            </select>
          )}
          {(selectedCity || selectedStateId != null) && (
            <button
              type="button"
              onClick={() => {
                onSelectState?.(null);
                onSelectCity(null);
                setOpen(false);
              }}
              className="px-2.5 py-1.5 rounded bg-navy-950 border border-slate-700 hover:border-slate-500 text-xs text-slate-300"
            >
              All Cities
            </button>
          )}
          <button
            type="button"
            onClick={() => setOpen((prev) => !prev)}
            aria-expanded={open}
            aria-label="Switch Indian city"
            className="px-3 py-1.5 rounded bg-teal-600/20 border border-teal-500/40 hover:bg-teal-600/30 text-xs font-medium text-teal-200 flex items-center gap-1.5"
          >
            <span>Switch City ({cities.length})</span>
            <ChevronDown className={`w-3.5 h-3.5 transition-transform ${open ? "rotate-180" : ""}`} />
          </button>
        </div>
      </div>

      {selectedCity && (
        <div className="mt-2 px-3 py-1.5 rounded bg-navy-900/60 border border-slate-800/80 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
          <span>
            Coverage Score:{" "}
            <strong className="text-slate-200 font-mono">
              {Math.round(selectedCity.data_coverage_score * 100)}%
            </strong>{" "}
            • Tracked Localities:{" "}
            <strong className="text-slate-200 font-mono">{selectedCity.locality_count ?? 0}</strong>
          </span>
          <span>
            Last Data Update:{" "}
            <strong className="text-slate-200 font-mono">
              {selectedCity.last_data_update_at
                ? new Date(selectedCity.last_data_update_at).toLocaleDateString()
                : "No records ingested yet"}
            </strong>
          </span>
        </div>
      )}

      {open && (
        <div
          role="dialog"
          aria-label="Searchable Indian city selector"
          className="mt-2 bg-navy-900 border border-slate-700 rounded-lg p-3 shadow-2xl space-y-3 z-30"
        >
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative flex-1 min-w-[200px]">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={`Search ${cities.length} Indian cities by name, state, district, or metro...`}
                className="w-full bg-navy-950 border border-slate-700 rounded pl-8 pr-3 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-teal-500"
              />
            </div>
            <div className="flex flex-wrap gap-1">
              {REGIONS.map((reg) => (
                <button
                  key={reg}
                  type="button"
                  onClick={() => setRegionFilter(reg)}
                  className={`px-2 py-1 rounded text-[11px] font-medium transition ${
                    regionFilter === reg
                      ? "bg-teal-600 text-white"
                      : "bg-navy-950 text-slate-300 border border-slate-800 hover:border-slate-600"
                  }`}
                >
                  {reg}
                </button>
              ))}
            </div>
          </div>

          <div className="max-h-72 overflow-y-auto space-y-3 pr-1">
            {groupedByState.length === 0 ? (
              <div className="text-xs text-slate-400 text-center py-4">
                No matching Indian cities found for "{query}".
              </div>
            ) : (
              groupedByState.map((grp) => (
                <div key={`${grp.region}-${grp.stateName}`} className="space-y-1.5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 px-1">
                    {grp.stateName} • {grp.region}
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
                    {grp.items.map((c) => {
                      const isSelected = c.id === selectedCityId;
                      return (
                        <button
                          key={c.id}
                          type="button"
                          onClick={() => {
                            onSelectCity(c);
                            setOpen(false);
                          }}
                          className={`text-left p-2.5 rounded border text-xs transition ${
                            isSelected
                              ? "bg-teal-500/15 border-teal-500/60"
                              : "bg-navy-950/70 border-slate-800 hover:border-slate-600"
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-slate-100">{c.name}</span>
                            <AvailabilityBadge status={c.data_availability_status} />
                          </div>
                          <div className="flex items-center justify-between text-[11px] text-slate-400 mt-1">
                            <span>
                              {c.district_name ? `${c.district_name} • ` : ""}
                              {c.locality_count ?? 0} loc
                            </span>
                            <span>{Math.round(c.data_coverage_score * 100)}%</span>
                          </div>
                          {(c.metropolitan_region || c.nhb_residex_covered || c.rbi_hpi_covered || c.census_population) && (
                            <div className="flex flex-wrap gap-1 mt-1 text-[10px] text-slate-500">
                              {c.nhb_residex_covered && <span className="px-1 rounded bg-navy-900 border border-slate-700 text-teal-300">NHB</span>}
                              {c.rbi_hpi_covered && <span className="px-1 rounded bg-navy-900 border border-slate-700 text-sky-300">RBI</span>}
                              {c.census_population ? (
                                <span>Pop 2011: {(c.census_population / 1e6).toFixed(2)}M</span>
                              ) : null}
                            </div>
                          )}
                        </button>
                      );
                    })}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
};
