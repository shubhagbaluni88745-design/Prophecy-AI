import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  ShieldAlert,
  RefreshCw,
  CheckCircle2,
  XCircle,
  BellPlus,
  Train,
  TrendingUp,
  Info,
  ExternalLink,
  AlertTriangle,
} from "lucide-react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";
import { apiFetch } from "../api/client";
import { Badge, OriginBadge } from "../components/Badge";
import type { AuthUser, GeoHierarchy } from "../types/api";

interface AnomalyItem {
  id: number;
  locality_id: number | null;
  locality_name: string | null;
  city_id: number | null;
  city_name: string | null;
  entity_type: string;
  anomaly_type: string;
  anomaly_category: string;
  severity: string;
  detector_name: string;
  anomaly_score: number;
  explanation: string;
  evidence: Record<string, unknown>;
  is_synthetic?: boolean;
  data_origin?: string;
  status: string;
  detected_at: string;
}

interface TimelineBucket {
  period: string;
  market_shift: number;
  data_quality: number;
  total: number;
}

interface SurveillanceSummary {
  market_shift: number;
  data_quality: number;
  open?: number;
  reviewed?: number;
  dismissed?: number;
  synthetic_count?: number;
  verified_count?: number;
}

interface IntelligencePayload {
  available: boolean;
  scope: string;
  city_availability_status?: string | null;
  has_sufficient_trend_history?: boolean;
  reason?: string;
  locality_trends?: Array<{
    locality_id: number;
    locality_name: string;
    city_name: string | null;
    classification: string;
    months_observed: number;
    latest_period?: string;
    latest_asking_psf: number | null;
    latest_registered_psf: number | null;
    latest_yoy_pct: number | null;
    qoq_change_pct: number | null;
    volume_change_vs_6m_pct?: number | null;
    data_availability_status: string;
    is_synthetic?: boolean;
    reason?: string;
  }>;
  neighbour_divergences?: Array<{
    locality_a: string;
    city_a: string | null;
    locality_b: string;
    city_b: string | null;
    distance_km: number;
    psf_a: number;
    psf_b: number;
    price_gap_inr: number;
    price_gap_pct: number;
    unusual_divergence: boolean;
    data_origin: string;
  }>;
  infrastructure_intelligence?: Array<{
    id: number;
    name: string;
    city: string | null;
    category: string;
    status: string;
    corridor_or_line: string | null;
    expected_completion_year: number | null;
    distance_km: number | null;
    within_radius: boolean;
    proximity_basis: string;
    verification_status: string;
    data_origin: string;
    retrieved_at: string;
    source_url: string;
  }>;
  economic_indicators?: Array<{
    indicator_name: string;
    indicator_code: string;
    geography: string;
    period_date: string;
    value: number;
    unit: string;
    is_synthetic: boolean;
    data_origin: string;
  }>;
  detector_validation?: {
    validation_available?: boolean;
    model_name?: string;
    version?: string;
    data_origin?: string;
    precision?: number;
    recall?: number;
    f1_score?: number;
    false_positive_rate?: number;
    data_drift_psi?: number;
    validation_passed?: boolean;
    evaluated_at?: string;
  };
  non_causation_disclosure?: string;
}

function trendBadgeTone(cls: string): "emerald" | "teal" | "amber" | "rose" | "slate" {
  if (cls === "accelerating") return "emerald";
  if (cls === "moderating" || cls === "stable") return "teal";
  if (cls === "cooling") return "rose";
  return "slate";
}

export const MarketSurveillanceModule: React.FC<{
  user: AuthUser | null;
  geo?: GeoHierarchy | null;
  initialStateId?: number | null;
  initialCityId?: number | null;
  onScopeChange?: (scope: { stateId?: number | null; cityId?: number | null; localityId?: number | null }) => void;
}> = ({
  user,
  geo,
  initialStateId = null,
  initialCityId = null,
  onScopeChange,
}) => {
  const [stateId, setStateId] = useState<string>(initialStateId ? String(initialStateId) : "");
  const [cityId, setCityId] = useState<string>(initialCityId ? String(initialCityId) : "");
  const [localityId, setLocalityId] = useState<string>("");
  const [category, setCategory] = useState("");
  const [severity, setSeverity] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  const [items, setItems] = useState<AnomalyItem[]>([]);
  const [timeline, setTimeline] = useState<TimelineBucket[]>([]);
  const [summary, setSummary] = useState<SurveillanceSummary>({ market_shift: 0, data_quality: 0 });
  const [intel, setIntel] = useState<IntelligencePayload | null>(null);
  const [selected, setSelected] = useState<AnomalyItem | null>(null);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const cities = useMemo(
    () => (geo?.cities || []).filter((c) => !stateId || c.state_id === Number(stateId)),
    [geo, stateId]
  );
  const filteredLocalities = useMemo(() => {
    const locs = geo?.localities || [];
    if (!cityId) return locs;
    return locs.filter((l) => String(l.city_id) === cityId);
  }, [geo, cityId]);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams();
      if (category) params.set("category", category);
      if (severity) params.set("severity", severity);
      if (statusFilter) params.set("status", statusFilter);
      if (stateId) params.set("state_id", stateId);
      if (cityId) params.set("city_id", cityId);
      if (localityId) params.set("locality_id", localityId);

      const intelParams = new URLSearchParams();
      if (cityId) intelParams.set("city_id", cityId);
      if (localityId) intelParams.set("locality_id", localityId);

      const anomQs = params.toString() ? `?${params.toString()}` : "";
      const intelQs = intelParams.toString() ? `?${intelParams.toString()}` : "";

      const [anomRes, intelRes] = await Promise.all([
        apiFetch<{
          items?: AnomalyItem[];
          timeline?: TimelineBucket[];
          summary?: SurveillanceSummary;
        }>(`/surveillance/anomalies${anomQs}`),
        apiFetch<IntelligencePayload>(`/surveillance/intelligence${intelQs}`),
      ]);

      const loadedItems = anomRes?.items || [];
      setItems(loadedItems);
      setTimeline(anomRes?.timeline || []);
      setSummary(anomRes?.summary || { market_shift: 0, data_quality: 0 });
      setIntel(intelRes || null);
      setSelected((prev) => {
        if (prev && loadedItems.some((x) => x.id === prev.id)) {
          return loadedItems.find((x) => x.id === prev.id) || null;
        }
        return loadedItems.length > 0 ? loadedItems[0] : null;
      });
    } catch (e) {
      setError((e as Error).message || "Failed to load surveillance data.");
    } finally {
      setLoading(false);
    }
  }, [category, severity, statusFilter, stateId, cityId, localityId]);

  useEffect(() => {
    load();
  }, [load]);

  const handleStateChange = (newStateId: string) => {
    setStateId(newStateId);
    setCityId("");
    setLocalityId("");
    onScopeChange?.({
      stateId: newStateId ? Number(newStateId) : null,
      cityId: null,
      localityId: null,
    });
  };

  const handleCityChange = (newCityId: string) => {
    setCityId(newCityId);
    setLocalityId("");
    const matched = newCityId ? (geo?.cities || []).find((c) => c.id === Number(newCityId)) : null;
    if (matched && !stateId) setStateId(String(matched.state_id));
    onScopeChange?.({
      stateId: matched ? matched.state_id : stateId ? Number(stateId) : null,
      cityId: newCityId ? Number(newCityId) : null,
      localityId: null,
    });
  };

  const runScan = async () => {
    setStatusMsg(null);
    try {
      const res = await apiFetch<{ total_detected: number; market_shift_count: number; data_quality_count: number }>(
        "/system/anomaly-scan",
        { method: "POST" }
      );
      setStatusMsg(
        `Surveillance scan completed: ${res.total_detected} signals detected (${res.market_shift_count} market shifts, ${res.data_quality_count} data quality).`
      );
      await load();
    } catch (e) {
      setStatusMsg(`Scan requires Analyst/Admin sign-in: ${(e as Error).message}`);
    }
  };

  const updateAnomalyStatus = async (anomalyId: number, nextStatus: "open" | "reviewed" | "dismissed") => {
    setStatusMsg(null);
    try {
      const res = await apiFetch<{ id: number; status: string }>(`/surveillance/anomalies/${anomalyId}`, {
        method: "PATCH",
        body: JSON.stringify({ status: nextStatus }),
      });
      setStatusMsg(`Anomaly #${res.id} updated to '${res.status}' (audit logged).`);
      await load();
    } catch (e) {
      setStatusMsg(`Status update requires Analyst/Admin sign-in: ${(e as Error).message}`);
    }
  };

  const createAlertFromAnomaly = async (anom: AnomalyItem) => {
    setStatusMsg(null);
    try {
      await apiFetch("/alerts", {
        method: "POST",
        body: JSON.stringify({
          name: `Surveillance Monitor: ${anom.locality_name || anom.city_name || "Market"} (${anom.anomaly_type.replace(/_/g, " ")})`,
          city_id: anom.city_id,
          locality_id: anom.locality_id,
          alert_type: "surveillance_anomaly",
          condition_metric: "qoq_change_pct",
          condition_operator: ">",
          threshold_value: 8.0,
        }),
      });
      setStatusMsg(
        `Created alert rule for ${anom.locality_name || anom.city_name || "market"}${
          anom.is_synthetic ? " [DEMO SIGNAL POLICY APPLIES]" : ""
        }.`
      );
    } catch (e) {
      setStatusMsg(`Alert creation requires Analyst/Admin sign-in: ${(e as Error).message}`);
    }
  };

  const trends = intel?.locality_trends || [];
  const divergences = intel?.neighbour_divergences || [];
  const infraLinks = intel?.infrastructure_intelligence || [];
  const econRows = intel?.economic_indicators || [];
  const valMetrics = intel?.detector_validation;

  return (
    <div className="space-y-5">
      {/* Header & Filters */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-50">Market Surveillance &amp; Anomaly Intelligence (Engine C)</h1>
          <p className="text-xs text-slate-400">
            Isolation Forest, Robust MAD Z-Scores, DBSCAN Spatial Clustering, Change-Point &amp; Spread Checks
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <select
            aria-label="Surveillance State or UT"
            value={stateId}
            onChange={(e) => handleStateChange(e.target.value)}
            className="bg-navy-900 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100"
          >
            <option value="">All States &amp; UTs</option>
            {(geo?.states || []).map((s) => (
              <option key={s.id} value={String(s.id)}>
                {s.name}{s.is_union_territory ? " (UT)" : ""}
              </option>
            ))}
          </select>

          <select
            aria-label="Surveillance City"
            value={cityId}
            onChange={(e) => handleCityChange(e.target.value)}
            className="bg-navy-900 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100"
          >
            <option value="">All Cities ({cities.length})</option>
            {cities.map((c) => (
              <option key={c.id} value={String(c.id)}>
                {c.name} ({c.data_availability_status.replace(/_/g, " ")})
              </option>
            ))}
          </select>

          <select
            aria-label="Surveillance Locality"
            value={localityId}
            onChange={(e) => setLocalityId(e.target.value)}
            className="bg-navy-900 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100"
          >
            <option value="">All Localities</option>
            {filteredLocalities.map((l) => (
              <option key={l.id} value={String(l.id)}>
                {l.name}
              </option>
            ))}
          </select>

          <select
            aria-label="Anomaly Category"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="bg-navy-900 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100"
          >
            <option value="">All Categories ({summary.market_shift + summary.data_quality})</option>
            <option value="market_shift">Market Shifts ({summary.market_shift})</option>
            <option value="data_quality">Data Quality ({summary.data_quality})</option>
          </select>

          <select
            aria-label="Anomaly Severity"
            value={severity}
            onChange={(e) => setSeverity(e.target.value)}
            className="bg-navy-900 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100"
          >
            <option value="">All Severities</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>

          <select
            aria-label="Anomaly Status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="bg-navy-900 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100"
          >
            <option value="">All Statuses</option>
            <option value="open">Open ({summary.open ?? 0})</option>
            <option value="reviewed">Reviewed ({summary.reviewed ?? 0})</option>
            <option value="dismissed">Dismissed ({summary.dismissed ?? 0})</option>
          </select>

          <button
            type="button"
            onClick={runScan}
            disabled={!user || user.role === "viewer" || loading}
            className="px-3 py-1.5 rounded bg-teal-600 hover:bg-teal-500 disabled:opacity-40 text-xs font-medium text-white flex items-center gap-1.5"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Run Scan
          </button>
        </div>
      </div>

      {/* Engine C Validation & Origin Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3 text-xs">
        <div className="bg-navy-900 border border-slate-800 rounded-lg p-3">
          <div className="text-[11px] text-slate-400">Market Shifts</div>
          <div className="text-lg font-semibold text-teal-300">{summary.market_shift}</div>
        </div>
        <div className="bg-navy-900 border border-slate-800 rounded-lg p-3">
          <div className="text-[11px] text-slate-400">Data Quality Issues</div>
          <div className="text-lg font-semibold text-amber-300">{summary.data_quality}</div>
        </div>
        <div className="bg-navy-900 border border-slate-800 rounded-lg p-3">
          <div className="text-[11px] text-slate-400">Open / Reviewed</div>
          <div className="text-lg font-semibold text-slate-100">
            {summary.open ?? 0} / {summary.reviewed ?? 0}
          </div>
        </div>
        <div className="bg-navy-900 border border-slate-800 rounded-lg p-3">
          <div className="text-[11px] text-slate-400">Filtered Signal Origin</div>
          <div className="text-xs font-mono text-amber-300 mt-1">
            {summary.synthetic_count ?? 0} demo • {summary.verified_count ?? 0} verified
          </div>
        </div>
        <div className="bg-navy-900 border border-slate-800 rounded-lg p-3">
          <div className="text-[11px] text-slate-400">Engine C Benchmark (Cohort)</div>
          <div className="text-xs font-mono text-slate-200 mt-1">
            {valMetrics?.validation_available
              ? `P=${valMetrics.precision} R=${valMetrics.recall} FPR=${valMetrics.false_positive_rate}`
              : "Validation pending"}
          </div>
        </div>
      </div>

      {statusMsg && (
        <div className="text-xs text-teal-200 bg-navy-900 border border-teal-800/60 rounded p-2.5">
          {statusMsg}
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="text-xs text-rose-200 bg-rose-950/40 border border-rose-700 rounded p-3 flex items-center justify-between"
        >
          <span>{error}</span>
          <button
            type="button"
            onClick={() => load()}
            className="px-2.5 py-1 rounded bg-rose-800 hover:bg-rose-700 text-white"
          >
            Retry
          </button>
        </div>
      )}

      {/* Historical Anomaly Chart */}
      <div className="bg-navy-900 border border-slate-800 rounded-lg p-4">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div>
            <h2 className="text-sm font-semibold text-slate-100">Historical Anomaly Frequency</h2>
            <p className="text-[11px] text-slate-400">
              Separates genuine market shifts (teal) from data-quality / feed issues (amber) across observed periods
            </p>
          </div>
          {intel?.city_availability_status && (
            <Badge label={intel.city_availability_status.toUpperCase()} tone="slate" />
          )}
        </div>
        {timeline.length > 0 ? (
          <div className="h-52">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={timeline}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="period" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fill: "#94a3b8", fontSize: 11 }} />
                <Tooltip
                  contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: 12 }}
                />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="market_shift" name="Market Shifts" stackId="a" fill="#14b8a6" />
                <Bar dataKey="data_quality" name="Data Quality Issues" stackId="a" fill="#f59e0b" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <div className="py-8 text-center text-xs text-slate-400">
            {loading
              ? "Loading surveillance timeline..."
              : "No flagged anomalies match the active city, locality, or severity filters."}
          </div>
        )}
      </div>

      {/* Anomaly List + Inspector & Status Workflow */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-7 bg-navy-900 border border-slate-800 rounded-lg divide-y divide-slate-800/70 max-h-[480px] overflow-y-auto">
          {items.length === 0 ? (
            <div className="p-8 text-center text-xs text-slate-400 space-y-2">
              <AlertTriangle className="w-6 h-6 text-slate-500 mx-auto" />
              <div>No anomalies recorded for the selected filters.</div>
            </div>
          ) : (
            items.map((a) => (
              <button
                key={a.id}
                type="button"
                onClick={() => setSelected(a)}
                className={`w-full text-left p-3.5 hover:bg-navy-850 transition ${
                  selected?.id === a.id ? "bg-navy-850 border-l-2 border-teal-400" : ""
                }`}
              >
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div className="flex items-center gap-2">
                    <ShieldAlert className="w-4 h-4 text-amber-400" />
                    <span className="text-xs font-semibold text-slate-100">
                      {a.anomaly_type.replace(/_/g, " ")}
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5 flex-wrap">
                    <OriginBadge origin={a.data_origin || "synthetic_demo"} isSynthetic={Boolean(a.is_synthetic)} />
                    <Badge label={a.anomaly_category} tone={a.anomaly_category === "market_shift" ? "teal" : "amber"} />
                    <Badge label={a.severity.toUpperCase()} tone={a.severity === "high" ? "rose" : "slate"} />
                    <Badge label={a.status} tone={a.status === "reviewed" ? "emerald" : "slate"} />
                  </div>
                </div>
                <p className="text-xs text-slate-300 mt-1.5">{a.explanation}</p>
                <div className="text-[11px] text-slate-500 mt-1 font-mono">
                  {a.locality_name || "Region"}, {a.city_name || "India"} • Detector: {a.detector_name} •{" "}
                  {new Date(a.detected_at).toLocaleDateString()}
                </div>
              </button>
            ))
          )}
        </div>

        <div className="lg:col-span-5 bg-navy-900 border border-slate-800 rounded-lg p-4 text-xs space-y-3">
          <h2 className="text-sm font-semibold text-slate-100">Anomaly Inspection &amp; Workflow</h2>
          {selected ? (
            <>
              <div className="p-2.5 rounded bg-navy-950 border border-slate-800 text-slate-200">
                {selected.explanation}
              </div>
              <div className="grid grid-cols-2 gap-2 pt-1 text-[11px]">
                <div>
                  Detector: <span className="font-mono text-teal-300">{selected.detector_name}</span>
                </div>
                <div>
                  Score: <span className="font-mono text-slate-100">{selected.anomaly_score}</span>
                </div>
                <div>
                  Category: <span className="font-mono text-slate-100">{selected.anomaly_category}</span>
                </div>
                <div>
                  Status: <span className="font-mono text-slate-100">{selected.status}</span>
                </div>
                <div className="col-span-2 text-slate-400 font-mono">
                  Detected: {new Date(selected.detected_at).toLocaleString()} • Origin:{" "}
                  {selected.is_synthetic ? "synthetic_demo" : selected.data_origin || "verified"}
                </div>
              </div>

              <div className="flex flex-wrap gap-2 pt-1">
                <button
                  type="button"
                  disabled={!user || user.role === "viewer" || selected.status === "reviewed"}
                  onClick={() => updateAnomalyStatus(selected.id, "reviewed")}
                  className="px-2.5 py-1 rounded bg-emerald-700/80 hover:bg-emerald-600 disabled:opacity-40 text-white flex items-center gap-1"
                >
                  <CheckCircle2 className="w-3.5 h-3.5" /> Acknowledge
                </button>
                <button
                  type="button"
                  disabled={!user || user.role === "viewer" || selected.status === "dismissed"}
                  onClick={() => updateAnomalyStatus(selected.id, "dismissed")}
                  className="px-2.5 py-1 rounded bg-slate-700 hover:bg-slate-600 disabled:opacity-40 text-white flex items-center gap-1"
                >
                  <XCircle className="w-3.5 h-3.5" /> Dismiss
                </button>
                <button
                  type="button"
                  disabled={!user || user.role === "viewer"}
                  onClick={() => createAlertFromAnomaly(selected)}
                  className="px-2.5 py-1 rounded bg-navy-800 border border-slate-600 hover:border-teal-400 disabled:opacity-40 text-teal-200 flex items-center gap-1"
                >
                  <BellPlus className="w-3.5 h-3.5" /> Create Alert Rule
                </button>
              </div>

              <div>
                <div className="text-[11px] text-slate-400 mb-1">Supporting Observations &amp; Evidence</div>
                <pre className="p-2.5 rounded bg-navy-950 border border-slate-800 font-mono text-[11px] text-slate-300 overflow-x-auto max-h-44">
                  {JSON.stringify(selected.evidence, null, 2)}
                </pre>
              </div>
            </>
          ) : (
            <p className="text-slate-400">Select a flagged anomaly to inspect detector reasoning and manage status.</p>
          )}
        </div>
      </div>

      {/* Market & Infrastructure Intelligence Panel */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 text-xs space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-slate-100 flex items-center gap-1.5">
              <TrendingUp className="w-4 h-4 text-teal-400" /> Emerging Trends &amp; Neighbour Divergence
            </h2>
            <span className="text-[11px] text-slate-400">{intel?.scope || "All Markets"}</span>
          </div>

          {trends.length === 0 ? (
            <p className="text-slate-400">
              {intel?.reason || "No localities mapped for the active selection; historical trends unavailable."}
            </p>
          ) : (
            <div className="space-y-2 max-h-56 overflow-y-auto">
              {trends.map((t) => (
                <div key={t.locality_id} className="p-2.5 rounded bg-navy-950 border border-slate-800 flex items-center justify-between gap-2">
                  <div>
                    <div className="font-medium text-slate-100">
                      {t.locality_name} <span className="text-slate-400">({t.city_name})</span>
                    </div>
                    <div className="text-[11px] text-slate-400">
                      {t.classification === "insufficient_data"
                        ? t.reason
                        : `Asking ₹${t.latest_asking_psf?.toLocaleString("en-IN") || "—"}/sqft • Registered ₹${t.latest_registered_psf?.toLocaleString("en-IN") || "—"}/sqft • YoY ${t.latest_yoy_pct ?? "—"}%`}
                    </div>
                  </div>
                  <Badge label={t.classification.toUpperCase()} tone={trendBadgeTone(t.classification)} />
                </div>
              ))}
            </div>
          )}

          {divergences.length > 0 && (
            <div className="pt-2 border-t border-slate-800 space-y-1.5">
              <div className="text-[11px] font-medium text-slate-300">Neighbouring Market Price Divergence</div>
              {divergences.slice(0, 4).map((d, i) => (
                <div key={i} className="text-[11px] text-slate-400 flex items-center justify-between">
                  <span>
                    {d.locality_a} vs {d.locality_b} ({d.distance_km} km)
                  </span>
                  <span className={`font-mono ${d.unusual_divergence ? "text-amber-300" : "text-slate-200"}`}>
                    {d.price_gap_pct > 0 ? `+${d.price_gap_pct}%` : `${d.price_gap_pct}%`}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 text-xs space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-slate-100 flex items-center gap-1.5">
              <Train className="w-4 h-4 text-sky-400" /> Verified Infrastructure &amp; Macro Context
            </h2>
          </div>

          <div className="p-2.5 rounded bg-amber-950/25 border border-amber-800/40 text-[11px] text-amber-200 flex items-start gap-2">
            <Info className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
            <span>
              {intel?.non_causation_disclosure ||
                "Infrastructure proximity does not prove causal property price appreciation."}
            </span>
          </div>

          {infraLinks.length > 0 ? (
            <div className="space-y-2 max-h-44 overflow-y-auto">
              {infraLinks.map((p) => (
                <div key={p.id} className="p-2.5 rounded bg-navy-950 border border-slate-800 space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-slate-100">{p.name}</span>
                    <Badge label={p.verification_status} tone="teal" />
                  </div>
                  <div className="flex items-center justify-between text-[11px] text-slate-400">
                    <span>
                      {p.status.replace(/_/g, " ")} •{" "}
                      {p.distance_km !== null ? `${p.distance_km} km away` : p.proximity_basis.replace(/_/g, " ")} • Target{" "}
                      {p.expected_completion_year || "TBD"}
                    </span>
                    {p.source_url && (
                      <a
                        href={p.source_url}
                        target="_blank"
                        rel="noreferrer"
                        className="text-teal-400 hover:underline inline-flex items-center gap-0.5"
                      >
                        Source <ExternalLink className="w-2.5 h-2.5" />
                      </a>
                    )}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-slate-400">No verified infrastructure corridors recorded for this selection.</p>
          )}

          {econRows.length > 0 && (
            <div className="pt-2 border-t border-slate-800 flex flex-wrap gap-2">
              {econRows.slice(0, 4).map((e) => (
                <div key={`${e.indicator_code}-${e.period_date}`} className="px-2 py-1 rounded bg-navy-950 border border-slate-800 text-[11px]">
                  <span className="text-slate-400">{e.indicator_name}: </span>
                  <span className="font-mono text-slate-100">
                    {e.value} {e.unit}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
