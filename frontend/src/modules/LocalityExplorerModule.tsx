import React, { useEffect, useState } from "react";
import { Search } from "lucide-react";
import { apiFetch, formatINR, formatPSF } from "../api/client";
import { OriginBadge } from "../components/Badge";
import { LeafletMap } from "../components/LeafletMap";
import { LocalityItem } from "../types/api";

interface LocalityDetailResponse {
  locality: LocalityItem & { city: string; state: string; latest_collection_timestamp: string | null };
  infrastructure_projects: Array<{ id: number; name: string; status: string; expected_completion_year: number | null; verification_status: string }>;
  recent_listings: Array<{ id: number; title: string; asking_price_inr: number; price_per_sqft_inr: number; built_up_area_sqft: number; data_origin: string }>;
  recent_transactions: Array<{ id: number; property_type: string; registered_price_inr: number; price_per_sqft_inr: number; registration_date: string; data_origin: string }>;
}

export const LocalityExplorerModule: React.FC = () => {
  const [search, setSearch] = useState("");
  const [localities, setLocalities] = useState<LocalityItem[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<LocalityDetailResponse | null>(null);
  const [infra, setInfra] = useState<Array<{ id: number; name: string; latitude: number | null; longitude: number | null; impact_radius_km: number; status: string }>>([]);

  useEffect(() => {
    const q = search ? `?q=${encodeURIComponent(search)}` : "";
    apiFetch<{ items: LocalityItem[] }>(`/localities${q}`).then((res) => {
      setLocalities(res.items);
      if (!selectedId && res.items.length > 0) setSelectedId(res.items[0].id);
    });
  }, [search]);

  useEffect(() => {
    apiFetch<{ items: typeof infra }>("/infrastructure").then((res) => setInfra(res.items)).catch(() => {});
  }, []);

  useEffect(() => {
    if (selectedId) {
      apiFetch<LocalityDetailResponse>(`/localities/${selectedId}`).then(setDetail).catch(() => {});
    }
  }, [selectedId]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-50">Locality Explorer</h1>
          <p className="text-xs text-slate-400">Interactive India geospatial map, infrastructure buffers & locality coverage telemetry</p>
        </div>
        <div className="relative w-64">
          <Search className="w-4 h-4 text-slate-400 absolute left-2.5 top-2" />
          <input
            type="text"
            placeholder="Search city or locality..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full bg-navy-900 border border-slate-700 rounded pl-8 pr-3 py-1.5 text-xs text-slate-100"
          />
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-8">
          <LeafletMap
            localities={localities}
            selectedId={selectedId}
            onSelect={(l) => setSelectedId(l.id)}
            infraProjects={infra}
          />
        </div>
        <div className="lg:col-span-4 bg-navy-900 border border-slate-800 rounded-lg p-3 max-h-[380px] overflow-y-auto space-y-2">
          {localities.map((l) => (
            <button
              key={l.id}
              onClick={() => setSelectedId(l.id)}
              className={`w-full text-left p-2.5 rounded border text-xs transition ${
                l.id === selectedId
                  ? "bg-teal-500/10 border-teal-500/50"
                  : "bg-navy-950/60 border-slate-800 hover:border-slate-700"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-100">{l.name}</span>
                <span className="font-mono text-teal-300">{formatPSF(l.median_price_sqft_inr)}</span>
              </div>
              <div className="flex items-center justify-between text-[11px] text-slate-400 mt-1">
                <span>{l.city_name}, {l.state_name}</span>
                <span>Coverage {Math.round(l.data_coverage_score * 100)}%</span>
              </div>
            </button>
          ))}
        </div>
      </div>

      {detail && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 text-xs space-y-2">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-100">{detail.locality.name} Profile</h3>
              <OriginBadge origin={detail.locality.data_availability_status} />
            </div>
            <div className="text-slate-400">City/State: <span className="text-slate-200">{detail.locality.city}, {detail.locality.state}</span></div>
            <div className="text-slate-400">Zone / PIN: <span className="text-slate-200">{detail.locality.zone || "—"} ({detail.locality.pin_code || "—"})</span></div>
            <div className="text-slate-400">Data Coverage: <span className="font-mono text-teal-300">{Math.round(detail.locality.data_coverage_score * 100)}%</span></div>
            <div className="text-slate-400">Last Collected: <span className="font-mono">{detail.locality.latest_collection_timestamp ? new Date(detail.locality.latest_collection_timestamp).toLocaleDateString() : "—"}</span></div>
          </div>

          <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 text-xs space-y-2">
            <h3 className="text-sm font-semibold text-slate-100">Relevant Infrastructure</h3>
            {detail.infrastructure_projects.length === 0 ? (
              <p className="text-slate-400">No infrastructure projects logged for this city.</p>
            ) : (
              detail.infrastructure_projects.map((p) => (
                <div key={p.id} className="p-2 rounded bg-navy-950/60 border border-slate-800">
                  <div className="font-medium text-slate-200">{p.name}</div>
                  <div className="text-[11px] text-slate-400">{p.status} • Target {p.expected_completion_year || "TBD"}</div>
                </div>
              ))
            )}
          </div>

          <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 text-xs space-y-2">
            <h3 className="text-sm font-semibold text-slate-100">Recent Listings & Transactions</h3>
            {detail.recent_listings.slice(0, 3).map((l) => (
              <div key={l.id} className="flex justify-between p-2 rounded bg-navy-950/60 border border-slate-800">
                <span className="text-slate-300 truncate pr-2">{l.title} (Ask)</span>
                <span className="font-mono text-teal-300">{formatINR(l.asking_price_inr)}</span>
              </div>
            ))}
            {detail.recent_transactions.slice(0, 2).map((t) => (
              <div key={t.id} className="flex justify-between p-2 rounded bg-navy-950/60 border border-slate-800">
                <span className="text-slate-300">Registered ({t.registration_date})</span>
                <span className="font-mono text-sky-300">{formatINR(t.registered_price_inr)}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
