import React, { useEffect, useState } from "react";
import { ExternalLink, Newspaper, Train } from "lucide-react";
import { apiFetch } from "../api/client";
import { Badge, OriginBadge } from "../components/Badge";

interface NewsItem {
  id: number;
  headline: string;
  summary: string;
  original_source: string;
  published_at: string | null;
  retrieved_at: string;
  location: string;
  category: string;
  source_url: string;
  verification_status: string;
  is_synthetic: boolean;
  data_origin: string;
}

interface InfraItem {
  id: number;
  name: string;
  city: string;
  locality: string | null;
  category: string;
  status: string;
  corridor_or_line: string | null;
  expected_completion_year: number | null;
  estimated_budget_cr: number | null;
  source_url: string;
  verification_status: string;
  data_origin: string;
  retrieved_at: string;
}

export const NewsInfraModule: React.FC = () => {
  const [news, setNews] = useState<NewsItem[]>([]);
  const [infra, setInfra] = useState<InfraItem[]>([]);
  const [catFilter, setCatFilter] = useState("");

  useEffect(() => {
    const q = catFilter ? `?category=${catFilter}` : "";
    apiFetch<{ items: NewsItem[] }>(`/news${q}`).then((r) => setNews(r.items)).catch(() => {});
    apiFetch<{ items: InfraItem[] }>("/infrastructure").then((r) => setInfra(r.items)).catch(() => {});
  }, [catFilter]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-50">News & Infrastructure Intelligence</h1>
          <p className="text-xs text-slate-400">
            Permitted RSS feeds & public infrastructure project tracking with explicit verification status
          </p>
        </div>
        <select
          value={catFilter}
          onChange={(e) => setCatFilter(e.target.value)}
          className="bg-navy-900 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-slate-100"
        >
          <option value="">All News Categories</option>
          <option value="infrastructure">Infrastructure</option>
          <option value="policy_regulatory">Policy & RERA</option>
          <option value="housing_market">Housing Market</option>
          <option value="system_notice">System Notices</option>
        </select>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
            <Newspaper className="w-4 h-4 text-teal-400" /> Verified News & Policy Updates
          </div>
          <div className="space-y-3">
            {news.map((n) => (
              <div key={n.id} className="p-3 rounded bg-navy-950/70 border border-slate-800 text-xs space-y-1.5">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div className="flex items-center gap-1.5">
                    <Badge label={n.category} tone="teal" />
                    <Badge label={n.location} tone="slate" />
                  </div>
                  <OriginBadge origin={n.verification_status} isSynthetic={n.is_synthetic} />
                </div>
                <div className="font-medium text-slate-100">{n.headline}</div>
                {n.summary && <p className="text-slate-400 line-clamp-2">{n.summary}</p>}
                <div className="flex items-center justify-between text-[11px] text-slate-500 pt-1">
                  <span>Source: {n.original_source} • Retrieved {new Date(n.retrieved_at).toLocaleString()}</span>
                  <a href={n.source_url} target="_blank" rel="noreferrer" className="text-teal-400 hover:underline inline-flex items-center gap-1">
                    Source <ExternalLink className="w-3 h-3" />
                  </a>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
            <Train className="w-4 h-4 text-sky-400" /> Tracked Infrastructure Corridors (Delhi NCR)
          </div>
          <div className="space-y-3">
            {infra.map((p) => (
              <div key={p.id} className="p-3 rounded bg-navy-950/70 border border-slate-800 text-xs space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-slate-100">{p.name}</span>
                  <Badge label={p.status.replace(/_/g, " ").toUpperCase()} tone={p.status.includes("operational") ? "emerald" : "sky"} />
                </div>
                <div className="text-slate-400">
                  {p.city}{p.locality ? ` • ${p.locality}` : ""} • Corridor: {p.corridor_or_line || "—"}
                </div>
                <div className="flex items-center justify-between text-[11px] text-slate-400">
                  <span>Est. Budget: {p.estimated_budget_cr ? `₹${p.estimated_budget_cr.toLocaleString("en-IN")} Cr` : "—"} • Target: {p.expected_completion_year || "TBD"}</span>
                  <Badge label={p.verification_status} tone="slate" />
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
