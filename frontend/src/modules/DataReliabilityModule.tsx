import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  RefreshCw,
  ShieldCheck,
  AlertTriangle,
  Database,
  Clock,
  CheckCircle2,
  Search,
} from "lucide-react";
import { apiFetch } from "../api/client";
import { Badge } from "../components/Badge";
import { StatCard } from "../components/StatCard";
import type { AuthUser } from "../types/api";

interface DataHealthResponse {
  evaluated_at?: string;
  inventory: {
    total_listings?: number;
    synthetic_listings?: number;
    real_listings?: number;
    duplicate_listings_flagged?: number;
    stale_listings_flagged?: number;
    total_transactions?: number;
    synthetic_transactions?: number;
    real_transactions?: number;
    verified_transactions?: number;
    total_market_observations?: number;
    verified_market_observations?: number;
    synthetic_market_observations?: number;
    asking_observations?: number;
    registered_observations?: number;
    quarantined_records_logged?: number;
    quarantined_table_records?: number;
    verified_official_indices?: number;
    rental_observations_count?: number;
    verified_rental_observations?: number;
    synthetic_rental_observations?: number;
    cpi_housing_indicators_count?: number;
    inconsistent_records_detected?: number;
    open_data_quality_anomalies?: number;
    verified_official_sources?: number;
    total_registered_sources?: number;
  };
  freshness_summary?: {
    latest_listing_event_at: string | null;
    latest_listing_collected_at: string | null;
    latest_transaction_date: string | null;
    latest_observation_period: string | null;
    latest_observation_collected_at: string | null;
    cities_with_series: number;
    total_cities: number;
    fresh_series_cities: number;
    stale_series_cities: number;
  };
  quality_scorecard?: {
    overall_data_trust_score: number;
    pipeline_hygiene_score: number;
    trust_tier: string;
    methodology_disclosure: string;
    dimensions: Array<{
      name: string;
      score: number;
      max_score: number;
      formula: string;
      detail: string;
    }>;
  };
  quality_checks?: Array<{
    check_id: string;
    label: string;
    entity: string;
    violations: number;
    total_evaluated: number;
    pass_rate_pct: number;
  }>;
  indicator_attribution?: Array<{
    measurement_type: string;
    category: string;
    record_count: number;
    verified_count: number;
    synthetic_count: number;
    latest_observation_date: string | null;
    latest_collection_timestamp: string | null;
    source_attribution: string;
    usage_boundary: string;
  }>;
  city_coverage?: Array<{
    city_id: number;
    city_name: string;
    state_name: string;
    region: string;
    data_availability_status: string;
    data_coverage_score: number;
    localities_count: number;
    verified_listings_count: number;
    synthetic_listings_count: number;
    transactions_count: number;
    asking_months: number;
    registered_months: number;
    latest_observation_period: string | null;
    freshness_status: string;
    missing_dimensions: string[];
  }>;
  locality_coverage?: Array<{
    locality_id: number;
    locality_name: string;
    city_name: string;
    pin_code: string | null;
    data_availability_status: string;
    data_coverage_score: number;
    listings_count: number;
    transactions_count: number;
    asking_months: number;
    registered_months: number;
    latest_observation_period: string | null;
    freshness_status: string;
    missing_dimensions: string[];
  }>;
  sources: Array<{
    id: number;
    name: string;
    slug: string;
    category: string;
    base_url: string;
    connection_status: string;
    verification_status?: string;
    expected_cadence_hours?: number;
    freshness_status?: string;
    source_attribution?: string;
    publisher_organization?: string;
    source_classification?: string;
    license_status?: string;
    permitted_use_notes?: string;
    auth_required: boolean;
    is_configured: boolean;
    robots_respected: boolean;
    license_notes: string;
    last_checked_at: string | null;
    last_success_at: string | null;
    last_error: string | null;
  }>;
  recent_ingestion_runs: Array<{
    id: number;
    source_name: string;
    verification_status?: string;
    status: string;
    started_at: string;
    completed_at?: string | null;
    records_fetched: number;
    records_accepted: number;
    records_quarantined: number;
    records_deduplicated: number;
    error_message: string | null;
  }>;
  quarantined_records: Array<{
    id: number;
    record_ref: string | null;
    check_name: string;
    severity: string;
    details: string;
    created_at: string;
  }>;
}

interface OfficialDatasetItem {
  id: number;
  dataset_key: string;
  title: string;
  publisher: string;
  source_classification: string;
  data_category: string;
  geographic_resolution: string;
  temporal_coverage: string;
  license_name: string;
  license_status: string;
  approved_for_ingestion: boolean;
  is_ingestion_permitted?: boolean;
  authorization_review_status?: string;
  approved_by_email?: string | null;
  allow_storage?: boolean;
  allow_commercial_use?: boolean;
  license_expires_at?: string | null;
  acquisition_status: string;
  publication_date: string | null;
  last_retrieved_at: string | null;
  sha256_checksum: string | null;
  record_count: number;
  covered_geo_count: number;
  known_limitations: string;
}

interface OfficialDatasetsResponse {
  total_datasets: number;
  approved_for_ingestion_count: number;
  licence_verified_count: number;
  datasets: OfficialDatasetItem[];
}

interface D3ReadinessResponse {
  credentials: Array<{
    env_var: string;
    source_slug: string;
    is_configured: boolean;
    required_for: string;
  }>;
  geographic_summary: {
    cities_total: number;
    cities_ready_for_real_data_training: number;
    coverage_breakdown: Record<string, number>;
    training_eligibility_breakdown: Record<string, number>;
  };
  separated_readiness_scores: {
    mean_city_data_quality_score: number;
    mean_city_data_coverage_score: number;
    mean_city_data_freshness_score: number;
    mean_city_provenance_score: number;
    quarantined_open_records: number;
    note: string;
  };
  cities?: Array<{
    city_id: number;
    city_name: string;
    state_name: string;
    official_hpi_city_rows: number;
    state_economic_indicators: number;
    historical_months_verified: number;
    freshness_status: string;
    coverage_classification: string;
    training_eligibility_status: string;
    real_data_training_ready: boolean;
    primary_blocker: string;
  }>;
}

interface ManualPreviewResponse {
  outcome_status: string;
  source_slug: string;
  dataset_key: string;
  dataset_type?: string | null;
  file_path?: string;
  file_name?: string;
  sha256_checksum?: string;
  headers?: string[];
  preview_rows?: Array<Record<string, unknown>>;
  records_fetched?: number;
  estimated_accepted?: number;
  estimated_deduplicated?: number;
  estimated_quarantined?: number;
  estimated_conflicting?: number;
  sample_issues?: Array<{ entity_type: string; source_record_id: string | null; reason: string }>;
  requires_confirmation?: boolean;
  preview_token?: string;
  allow_storage?: boolean;
  allow_commercial_use?: boolean;
  error?: string | null;
}

function verTone(status?: string): "emerald" | "amber" | "teal" | "slate" {
  if (status === "verified_official") return "emerald";
  if (status === "synthetic_baseline") return "amber";
  if (status === "rss_syndicated") return "teal";
  return "slate";
}

function connTone(status: string): "emerald" | "amber" | "rose" | "slate" {
  if (status === "connected") return "emerald";
  if (status === "demonstration_mode") return "amber";
  if (status === "error" || status === "unreachable") return "rose";
  return "slate";
}

export const DataReliabilityModule: React.FC<{ user: AuthUser | null }> = ({ user }) => {
  const [data, setData] = useState<DataHealthResponse | null>(null);
  const [officialDatasets, setOfficialDatasets] = useState<OfficialDatasetsResponse | null>(null);
  const [d3Readiness, setD3Readiness] = useState<D3ReadinessResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [syncMsg, setSyncMsg] = useState<string | null>(null);

  const [covTab, setCovTab] = useState<"cities" | "localities">("cities");
  const [covSearch, setCovSearch] = useState("");
  const [covStatus, setCovStatus] = useState("");

  const [impSourceSlug, setImpSourceSlug] = useState("licensed_listings_api");
  const [impDatasetKey, setImpDatasetKey] = useState("licensed_residential_listings_and_rentals");
  const [impDatasetType, setImpDatasetType] = useState("property_listing");
  const [impFileName, setImpFileName] = useState("");
  const [impFileContent, setImpFileContent] = useState("");
  const [impMimeType, setImpMimeType] = useState<string | null>(null);
  const [impIsBase64, setImpIsBase64] = useState(false);
  const [impFileError, setImpFileError] = useState<string | null>(null);
  const [impPreview, setImpPreview] = useState<ManualPreviewResponse | null>(null);
  const [impResult, setImpResult] = useState<string | null>(null);
  const [impBusy, setImpBusy] = useState(false);

  const selectedDatasetMeta = useMemo(
    () => (officialDatasets?.datasets || []).find((d) => d.dataset_key === impDatasetKey) || null,
    [officialDatasets, impDatasetKey]
  );

  useEffect(() => {
    setImpPreview(null);
    setImpResult(null);
  }, [impSourceSlug, impDatasetKey, impDatasetType, user?.email, user?.role]);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [res, dsRes, d3Res] = await Promise.all([
        apiFetch<DataHealthResponse>("/system/data-health"),
        apiFetch<OfficialDatasetsResponse>("/system/official-datasets").catch(() => null),
        apiFetch<D3ReadinessResponse>("/system/d3/readiness").catch(() => null),
      ]);
      setData(res);
      if (dsRes && Array.isArray(dsRes.datasets)) {
        setOfficialDatasets(dsRes);
      }
      if (d3Res && d3Res.geographic_summary) {
        setD3Readiness(d3Res);
      }
    } catch (e) {
      setError((e as Error).message || "Failed to load Data Trust & Provenance telemetry.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const triggerSync = async () => {
    setSyncMsg("Running external connector health checks & RSS sync...");
    try {
      await apiFetch("/system/sync", { method: "POST" });
      setSyncMsg("Connector sync completed and logged to Ingestion Runs.");
      await load();
    } catch (e) {
      setSyncMsg(`Sync requires Analyst/Admin role: ${(e as Error).message}`);
    }
  };

  const handleImportFileSelect = (file: File | null) => {
    setImpPreview(null);
    setImpResult(null);
    setImpFileError(null);
    setImpFileContent("");
    setImpMimeType(null);
    setImpIsBase64(false);
    if (!file) {
      setImpFileName("");
      return;
    }
    const lowerName = file.name.toLowerCase();
    if (!lowerName.endsWith(".csv") && !lowerName.endsWith(".json") && !lowerName.endsWith(".xlsx")) {
      setImpFileName(file.name);
      setImpFileError("Unsupported file extension. Only .csv, .json, and macro-free .xlsx files are accepted.");
      return;
    }
    if (file.size === 0) {
      setImpFileName(file.name);
      setImpFileError("Selected file is empty.");
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      setImpFileName(file.name);
      setImpFileError("File exceeds 10 MB upload safety limit.");
      return;
    }
    setImpFileName(file.name);
    setImpMimeType(file.type || null);
    const reader = new FileReader();
    reader.onerror = () => setImpFileError("Failed to read selected file cleanly.");
    if (lowerName.endsWith(".xlsx")) {
      reader.onload = () => {
        const res = String(reader.result || "");
        const b64 = res.includes(",") ? res.split(",", 2)[1] : res;
        setImpIsBase64(true);
        setImpFileContent(b64);
      };
      reader.readAsDataURL(file);
    } else {
      reader.onload = () => {
        const text = String(reader.result || "");
        if (lowerName.endsWith(".json")) {
          try {
            JSON.parse(text);
          } catch {
            setImpFileError("Invalid JSON syntax detected before upload.");
            return;
          }
        }
        setImpIsBase64(false);
        setImpFileContent(text);
      };
      reader.readAsText(file);
    }
  };

  const runImportPreview = async () => {
    setImpBusy(true);
    setImpResult(null);
    setImpFileError(null);
    try {
      const res = await apiFetch<ManualPreviewResponse>("/system/d3/manual-import/preview", {
        method: "POST",
        body: JSON.stringify({
          source_slug: impSourceSlug,
          dataset_key: impDatasetKey,
          dataset_type: impDatasetType,
          file_name: impFileName || "upload.csv",
          file_content: impFileContent,
          mime_type: impMimeType,
          is_base64: impIsBase64,
        }),
      });
      setImpPreview(res);
    } catch (e) {
      setImpPreview(null);
      setImpResult(`Preview error: ${(e as Error).message}`);
    } finally {
      setImpBusy(false);
    }
  };

  const runImportConfirm = async () => {
    if (!impPreview?.preview_token || !impPreview?.file_path) return;
    setImpBusy(true);
    try {
      const res = await apiFetch<Record<string, unknown>>("/system/d3/manual-import/confirm", {
        method: "POST",
        body: JSON.stringify({
          source_slug: impPreview.source_slug,
          dataset_key: impPreview.dataset_key,
          dataset_type: impPreview.dataset_type || impDatasetType,
          file_path: impPreview.file_path,
          confirmed: true,
          preview_token: impPreview.preview_token,
        }),
      });
      setImpResult(
        `Ingestion ${String(res.outcome_status)}: fetched=${String(res.records_fetched ?? 0)}, accepted=${String(
          res.records_accepted ?? 0
        )}, quarantined=${String(res.records_quarantined ?? 0)}, dedup=${String(res.records_deduplicated ?? 0)}`
      );
      setImpPreview(null);
      setImpFileContent("");
      await load();
    } catch (e) {
      setImpPreview(null);
      setImpResult(`Confirmation failed: ${(e as Error).message}`);
    } finally {
      setImpBusy(false);
    }
  };

  const d3ByCity = useMemo(() => {
    const m = new Map<number, NonNullable<D3ReadinessResponse["cities"]>[number]>();
    for (const c of d3Readiness?.cities || []) {
      m.set(c.city_id, c);
    }
    return m;
  }, [d3Readiness]);

  const filteredCities = useMemo(() => {
    const list = data?.city_coverage || [];
    const q = covSearch.trim().toLowerCase();
    return list.filter((c) => {
      if (covStatus && c.data_availability_status !== covStatus) return false;
      if (q && !c.city_name.toLowerCase().includes(q) && !c.state_name.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [data, covSearch, covStatus]);

  const filteredLocalities = useMemo(() => {
    const list = data?.locality_coverage || [];
    const q = covSearch.trim().toLowerCase();
    return list.filter((l) => {
      if (covStatus && l.data_availability_status !== covStatus) return false;
      if (
        q &&
        !l.locality_name.toLowerCase().includes(q) &&
        !l.city_name.toLowerCase().includes(q) &&
        !(l.pin_code || "").includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [data, covSearch, covStatus]);

  if (loading && !data) {
    return <div className="text-xs text-slate-400 p-4 animate-pulse">Loading Data Trust &amp; Provenance Centre...</div>;
  }

  if (error && !data) {
    return (
      <div role="alert" className="p-4 rounded-lg bg-rose-950/40 border border-rose-700 text-xs text-rose-200 flex items-center justify-between">
        <span>{error}</span>
        <button type="button" onClick={load} className="px-3 py-1 rounded bg-rose-800 hover:bg-rose-700 text-white">
          Retry
        </button>
      </div>
    );
  }

  if (!data) return null;

  const inv = data.inventory || {};
  const scorecard = data.quality_scorecard;
  const checks = data.quality_checks || [];
  const attribRows = data.indicator_attribution || [];
  const sources = data.sources || [];
  const quarantined = data.quarantined_records || [];
  const runs = data.recent_ingestion_runs || [];
  const freshness = data.freshness_summary;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-50">Data Trust &amp; Provenance Centre</h1>
          <p className="text-xs text-slate-400">
            Central Data Source Registry, verification separation, observation vs ingestion freshness, and quality methodology
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge
            label={
              (inv.verified_official_sources || 0) > 0
                ? `${inv.verified_official_sources} VERIFIED OFFICIAL SOURCES`
                : "DEMONSTRATION DATA ONLY (0 VERIFIED LIVE FEEDS)"
            }
            tone={(inv.verified_official_sources || 0) > 0 ? "emerald" : "amber"}
          />
          <button
            type="button"
            onClick={triggerSync}
            disabled={!user || user.role === "viewer"}
            className="px-3 py-1.5 rounded bg-teal-600 hover:bg-teal-500 disabled:opacity-40 text-xs font-medium text-white flex items-center gap-1.5"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Sync Connectors
          </button>
        </div>
      </div>

      {syncMsg && (
        <div className="p-2.5 rounded bg-navy-900 border border-teal-800/60 text-xs text-teal-300">{syncMsg}</div>
      )}

      {/* Top Trust & Inventory Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          title="Overall Data Trust Score"
          value={scorecard ? `${scorecard.overall_data_trust_score} / 100` : "—"}
          subtitle={
            scorecard
              ? `Pipeline Hygiene: ${scorecard.pipeline_hygiene_score}% • Tier: ${scorecard.trust_tier.replace(/_/g, " ")}`
              : "Auditable scoring"
          }
          icon={<ShieldCheck className="w-4 h-4" />}
        />
        <StatCard
          title="Verified vs Synthetic Listings"
          value={`${inv.real_listings ?? 0} / ${inv.synthetic_listings ?? 0}`}
          subtitle="Verified live rows vs synthetic_demo baseline"
          icon={<Database className="w-4 h-4" />}
        />
        <StatCard
          title="Duplicates, Stale & Quarantined"
          value={`${inv.duplicate_listings_flagged ?? 0} / ${inv.stale_listings_flagged ?? 0} / ${inv.quarantined_records_logged ?? 0}`}
          subtitle={`Inconsistent rows flagged: ${inv.inconsistent_records_detected ?? 0}`}
          icon={<AlertTriangle className="w-4 h-4" />}
        />
        <StatCard
          title="Observation vs Ingestion Time"
          value={freshness?.latest_observation_period || "—"}
          subtitle={
            freshness?.latest_observation_collected_at
              ? `Ingested: ${new Date(freshness.latest_observation_collected_at).toLocaleDateString()}`
              : "No observation ingestion logged"
          }
          icon={<Clock className="w-4 h-4" />}
        />
      </div>

      {/* D3.9 A-G Separated Data Provenance Ledger */}
      <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-slate-100">
            Separated Data Category Ledger (Official Aggregate vs Verified Unit vs Synthetic vs Quarantined)
          </h2>
          <span className="text-[11px] text-slate-400">
            RBI HPI and MoSPI CPI are aggregate macro indices and never satisfy verified unit thresholds
          </span>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2 text-xs">
          <div className="p-2.5 rounded bg-navy-950 border border-sky-800/50">
            <div className="text-[11px] text-slate-400">A. Official Aggregate</div>
            <div className="font-mono text-sm font-semibold text-sky-300 mt-0.5 tabular-nums">
              {((inv.verified_official_indices ?? 0) + (inv.cpi_housing_indicators_count ?? 0)).toLocaleString()}
            </div>
            <div className="text-[10px] text-slate-500">HPI: {inv.verified_official_indices ?? 0} • CPI: {inv.cpi_housing_indicators_count ?? 0}</div>
          </div>
          <div className="p-2.5 rounded bg-navy-950 border border-emerald-800/40">
            <div className="text-[11px] text-slate-400">B. Verified Listings</div>
            <div className="font-mono text-sm font-semibold text-emerald-300 mt-0.5 tabular-nums">{inv.real_listings ?? 0}</div>
            <div className="text-[10px] text-slate-500">property_listings</div>
          </div>
          <div className="p-2.5 rounded bg-navy-950 border border-emerald-800/40">
            <div className="text-[11px] text-slate-400">C. Verified Transactions</div>
            <div className="font-mono text-sm font-semibold text-emerald-300 mt-0.5 tabular-nums">
              {inv.verified_transactions ?? inv.real_transactions ?? 0}
            </div>
            <div className="text-[10px] text-slate-500">registered deeds</div>
          </div>
          <div className="p-2.5 rounded bg-navy-950 border border-emerald-800/40">
            <div className="text-[11px] text-slate-400">D. Verified Market Obs</div>
            <div className="font-mono text-sm font-semibold text-emerald-300 mt-0.5 tabular-nums">
              {inv.verified_market_observations ?? 0}
            </div>
            <div className="text-[10px] text-slate-500">locality series</div>
          </div>
          <div className="p-2.5 rounded bg-navy-950 border border-emerald-800/40">
            <div className="text-[11px] text-slate-400">E. Verified Rentals</div>
            <div className="font-mono text-sm font-semibold text-emerald-300 mt-0.5 tabular-nums">
              {inv.verified_rental_observations ?? inv.rental_observations_count ?? 0}
            </div>
            <div className="text-[10px] text-slate-500">rental leases</div>
          </div>
          <div className="p-2.5 rounded bg-navy-950 border border-amber-800/40">
            <div className="text-[11px] text-slate-400">F. Synthetic Demo</div>
            <div className="font-mono text-sm font-semibold text-amber-300 mt-0.5 tabular-nums">
              {((inv.synthetic_listings ?? 0) + (inv.synthetic_transactions ?? 0) + (inv.synthetic_market_observations ?? 0)).toLocaleString()}
            </div>
            <div className="text-[10px] text-slate-500">demo-only baseline</div>
          </div>
          <div className="p-2.5 rounded bg-navy-950 border border-rose-800/40">
            <div className="text-[11px] text-slate-400">G. Quarantined</div>
            <div className="font-mono text-sm font-semibold text-rose-300 mt-0.5 tabular-nums">
              {(inv.quarantined_table_records ?? inv.quarantined_records_logged ?? 0).toLocaleString()}
            </div>
            <div className="text-[10px] text-slate-500">rejected / blocked</div>
          </div>
        </div>
      </div>

      {/* Documented Scoring Methodology */}
      {scorecard && (
        <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-100">Transparent Data-Quality Scoring Methodology</h2>
              <p className="text-[11px] text-slate-400">{scorecard.methodology_disclosure}</p>
            </div>
            <Badge label={`TRUST ${scorecard.overall_data_trust_score}/100`} tone="amber" />
          </div>
          <div className="grid grid-cols-1 md:grid-cols-5 gap-3">
            {scorecard.dimensions.map((d) => {
              const pct = Math.min(100, Math.round((d.score / Math.max(1, d.max_score)) * 100));
              return (
                <div key={d.name} className="p-3 rounded bg-navy-950 border border-slate-800 space-y-1.5">
                  <div className="flex items-center justify-between gap-1">
                    <span className="font-medium text-slate-200 text-[11px]">{d.name}</span>
                    <span className="font-mono text-teal-300 shrink-0">
                      {d.score}/{d.max_score}
                    </span>
                  </div>
                  <div className="h-1.5 rounded bg-slate-800 overflow-hidden">
                    <div className="h-full bg-teal-500" style={{ width: `${pct}%` }} />
                  </div>
                  <div className="text-[10px] font-mono text-slate-500">{d.formula}</div>
                  <div className="text-[11px] text-slate-400">{d.detail}</div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Measurement Separation & Source Attribution */}
      {attribRows.length > 0 && (
        <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3">
          <div>
            <h2 className="text-sm font-semibold text-slate-100">
              Measurement Separation &amp; Indicator Source Attribution
            </h2>
            <p className="text-[11px] text-slate-400">
              Asking prices, registered transactions, official indices, ML valuation estimates, and time-series forecasts remain strictly separated
            </p>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-2 pr-3">Measurement Type</th>
                  <th className="py-2 pr-3 text-right">Verified</th>
                  <th className="py-2 pr-3 text-right">Synthetic</th>
                  <th className="py-2 pr-3">Obs / Event Date</th>
                  <th className="py-2 pr-3">Collected Time</th>
                  <th className="py-2">Attribution &amp; Usage Boundary</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {attribRows.map((a) => (
                  <tr key={a.category}>
                    <td className="py-2.5 pr-3 font-medium text-slate-100">{a.measurement_type}</td>
                    <td className="py-2.5 pr-3 text-right font-mono text-emerald-300">{a.verified_count}</td>
                    <td className="py-2.5 pr-3 text-right font-mono text-amber-300">{a.synthetic_count}</td>
                    <td className="py-2.5 pr-3 font-mono text-slate-300">{a.latest_observation_date || "—"}</td>
                    <td className="py-2.5 pr-3 font-mono text-slate-400">
                      {a.latest_collection_timestamp ? new Date(a.latest_collection_timestamp).toLocaleDateString() : "—"}
                    </td>
                    <td className="py-2.5 text-slate-300">
                      <div>{a.source_attribution}</div>
                      <div className="text-[11px] text-slate-500">{a.usage_boundary}</div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Central Data Source Registry */}
      <div className="bg-navy-900 border border-slate-800 rounded-lg p-4">
        <h2 className="text-sm font-semibold text-slate-100 mb-3">Central Data Source Registry</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="text-slate-400 border-b border-slate-800">
              <tr>
                <th className="py-2 pr-3">Source &amp; Attribution</th>
                <th className="py-2 pr-3">Classification</th>
                <th className="py-2 pr-3">Connector Status</th>
                <th className="py-2 pr-3">Licence / Verification</th>
                <th className="py-2 pr-3">Freshness</th>
                <th className="py-2 pr-3">Last Success</th>
                <th className="py-2">Licensing / Diagnostics</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {sources.map((s) => (
                <tr key={s.id}>
                  <td className="py-2.5 pr-3">
                    <div className="font-medium text-slate-200">{s.name}</div>
                    <div className="text-[11px] text-slate-400">
                      {s.publisher_organization || s.source_attribution || s.category}
                    </div>
                  </td>
                  <td className="py-2.5 pr-3 text-[11px] font-mono text-slate-300">
                    {(s.source_classification || "unknown").replace(/_/g, " ")}
                  </td>
                  <td className="py-2.5 pr-3">
                    <Badge label={s.connection_status.toUpperCase()} tone={connTone(s.connection_status)} />
                  </td>
                  <td className="py-2.5 pr-3 space-y-1">
                    <Badge
                      label={(s.verification_status || "unverified").toUpperCase()}
                      tone={verTone(s.verification_status)}
                    />
                    <div className="text-[10px] font-mono text-slate-400">
                      licence: {(s.license_status || "unverified").toUpperCase()}
                    </div>
                  </td>
                  <td className="py-2.5 pr-3 font-mono text-[11px] text-slate-300">
                    {(s.freshness_status || "unknown").replace(/_/g, " ")}
                  </td>
                  <td className="py-2.5 pr-3 font-mono text-[11px] text-slate-400">
                    {s.last_success_at ? new Date(s.last_success_at).toLocaleString() : "Never"}
                  </td>
                  <td className="py-2.5 text-slate-400">
                    <div>{s.last_error || s.license_notes}</div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* D2 Official Dataset Acquisition & Licence Registry */}
      {officialDatasets && officialDatasets.datasets.length > 0 && (
        <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-100">
                Official Indian Dataset Acquisition &amp; Licence Registry
              </h2>
              <p className="text-[11px] text-slate-400">
                Dataset-level publisher provenance, licence verification gate, SHA-256 verification, and honest acquisition status across India
              </p>
            </div>
            <div className="flex items-center gap-2 text-[11px] font-mono text-slate-300">
              <span className="px-2 py-0.5 rounded bg-navy-950 border border-slate-700">
                Total: {officialDatasets.total_datasets}
              </span>
              <span className="px-2 py-0.5 rounded bg-emerald-950/60 border border-emerald-700/60 text-emerald-300">
                Licence Verified: {officialDatasets.licence_verified_count}
              </span>
              <span className="px-2 py-0.5 rounded bg-teal-950/60 border border-teal-700/60 text-teal-300">
                Approved: {officialDatasets.approved_for_ingestion_count}
              </span>
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-2 pr-3">Dataset &amp; Publisher</th>
                  <th className="py-2 pr-3">Resolution</th>
                  <th className="py-2 pr-3">Licence Gate</th>
                  <th className="py-2 pr-3">Acquisition Status</th>
                  <th className="py-2 pr-3 text-right">Records / Geo</th>
                  <th className="py-2">Checksum &amp; Limitations</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {officialDatasets.datasets.map((d) => (
                  <tr key={d.id}>
                    <td className="py-2.5 pr-3">
                      <div className="font-medium text-slate-200">{d.title}</div>
                      <div className="text-[11px] text-slate-400">
                        {d.publisher} • <span className="font-mono">{d.data_category}</span>
                      </div>
                    </td>
                    <td className="py-2.5 pr-3 font-mono text-[11px] text-slate-300">
                      {d.geographic_resolution}
                    </td>
                    <td className="py-2.5 pr-3">
                      <Badge
                        label={d.approved_for_ingestion ? `${d.license_status.toUpperCase()} / OK` : d.license_status.toUpperCase()}
                        tone={d.license_status === "verified" && d.approved_for_ingestion ? "emerald" : "amber"}
                      />
                    </td>
                    <td className="py-2.5 pr-3">
                      <Badge
                        label={d.acquisition_status.replace(/_/g, " ").toUpperCase()}
                        tone={
                          d.acquisition_status === "approved_for_ingestion" || d.acquisition_status === "validation_passed"
                            ? "emerald"
                            : d.acquisition_status === "quarantined"
                            ? "rose"
                            : "amber"
                        }
                      />
                    </td>
                    <td className="py-2.5 pr-3 text-right font-mono text-slate-300">
                      {d.record_count} / {d.covered_geo_count}
                    </td>
                    <td className="py-2.5 text-[11px] text-slate-400">
                      {d.sha256_checksum ? (
                        <div className="font-mono text-teal-300">
                          sha256:{d.sha256_checksum.slice(0, 16)}...
                        </div>
                      ) : (
                        <div className="font-mono text-slate-500">no downloaded artifact</div>
                      )}
                      <div>{d.known_limitations}</div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* D3 National Readiness, Credential Requirements & Separated Quality */}
      {d3Readiness && (
        <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-100">
                Phase D3 National Data Readiness &amp; Credential Posture
              </h2>
              <p className="text-[11px] text-slate-400">
                {d3Readiness.separated_readiness_scores.note}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono">
              <span className="px-2 py-0.5 rounded bg-navy-950 border border-slate-700 text-slate-200">
                Verified Market Cities: {d3Readiness.geographic_summary.coverage_breakdown.verified_market_data || 0}/{d3Readiness.geographic_summary.cities_total}
              </span>
              <span className="px-2 py-0.5 rounded bg-amber-950/60 border border-amber-700/60 text-amber-300">
                Training Ready: {d3Readiness.geographic_summary.cities_ready_for_real_data_training}/{d3Readiness.geographic_summary.cities_total}
              </span>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
            <div className="p-2.5 rounded bg-navy-950 border border-slate-800">
              <div className="text-[11px] text-slate-400">Mean Data Quality</div>
              <div className="font-mono text-slate-100 mt-0.5">{d3Readiness.separated_readiness_scores.mean_city_data_quality_score} / 100</div>
            </div>
            <div className="p-2.5 rounded bg-navy-950 border border-slate-800">
              <div className="text-[11px] text-slate-400">Mean Real Coverage</div>
              <div className="font-mono text-slate-100 mt-0.5">{d3Readiness.separated_readiness_scores.mean_city_data_coverage_score} / 100</div>
            </div>
            <div className="p-2.5 rounded bg-navy-950 border border-slate-800">
              <div className="text-[11px] text-slate-400">Mean Verified Freshness</div>
              <div className="font-mono text-slate-100 mt-0.5">{d3Readiness.separated_readiness_scores.mean_city_data_freshness_score} / 100</div>
            </div>
            <div className="p-2.5 rounded bg-navy-950 border border-slate-800">
              <div className="text-[11px] text-slate-400">Mean Provenance Score</div>
              <div className="font-mono text-slate-100 mt-0.5">{d3Readiness.separated_readiness_scores.mean_city_provenance_score} / 100</div>
            </div>
          </div>

          <div className="flex flex-wrap gap-2 text-[11px]">
            {d3Readiness.credentials.map((cred) => (
              <span
                key={cred.env_var}
                className={`px-2 py-1 rounded border font-mono ${
                  cred.is_configured
                    ? "bg-emerald-950/40 border-emerald-700/60 text-emerald-300"
                    : "bg-navy-950 border-slate-700 text-slate-400"
                }`}
              >
                {cred.env_var}: {cred.is_configured ? "CONFIGURED" : "MISSING"}
              </span>
            ))}
          </div>

          <div className="text-[11px] text-slate-400 border-t border-slate-800 pt-2">
            Manual Official Import Staging:{" "}
            <span className="font-mono text-slate-300">
              data/raw/rbi/, data/raw/mospi/, data/raw/data_gov_in/, data/raw/licensed_provider/
            </span>{" "}
            — requires explicit registered <span className="font-mono">source_slug</span> +{" "}
            <span className="font-mono">dataset_key</span> and verified licence approval before ingestion.
          </div>

          {/* D3.9 Controlled Manual Property-Level Import (Preview -> Confirm) */}
          <div className="border-t border-slate-800 pt-3 space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-xs font-semibold text-slate-200">
                Controlled Property-Level Dataset Import (Preview &amp; Explicit Confirmation Required)
              </div>
              <span className="text-[11px] text-slate-400">
                Enforces schema, provenance, geo mapping, dedup, and licence gates
              </span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2 text-xs">
              <select
                aria-label="Import Source"
                value={impSourceSlug}
                onChange={(e) => setImpSourceSlug(e.target.value)}
                className="bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
              >
                {sources.map((s) => (
                  <option key={s.slug} value={s.slug}>{s.name} ({s.slug})</option>
                ))}
              </select>
              <select
                aria-label="Import Dataset"
                value={impDatasetKey}
                onChange={(e) => setImpDatasetKey(e.target.value)}
                className="bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
              >
                {(officialDatasets?.datasets || []).map((d) => (
                  <option key={d.dataset_key} value={d.dataset_key}>
                    {d.dataset_key} [{d.license_status}]
                  </option>
                ))}
              </select>
              <select
                aria-label="Import Dataset Type"
                value={impDatasetType}
                onChange={(e) => setImpDatasetType(e.target.value)}
                className="bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
              >
                <option value="property_listing">B. Property Listings (asking)</option>
                <option value="transaction">C. Registered Deeds (transaction)</option>
                <option value="market_observation">D. Locality Market Observations</option>
                <option value="rental_observation">E. Rental Observations</option>
              </select>
              <input
                type="file"
                aria-label="Upload CSV, JSON, or XLSX dataset"
                accept=".csv,.json,.xlsx"
                onChange={(e) => handleImportFileSelect(e.target.files?.[0] || null)}
                className="bg-navy-950 border border-slate-700 rounded px-2 py-1 text-[11px] text-slate-300"
              />
            </div>
            {selectedDatasetMeta && (
              <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono">
                <Badge
                  label={
                    selectedDatasetMeta.is_ingestion_permitted ?? selectedDatasetMeta.approved_for_ingestion
                      ? `AUTH READY: ${selectedDatasetMeta.license_status.toUpperCase()}`
                      : `AUTH BLOCKED: ${selectedDatasetMeta.license_status.toUpperCase()}`
                  }
                  tone={selectedDatasetMeta.is_ingestion_permitted ?? selectedDatasetMeta.approved_for_ingestion ? "emerald" : "rose"}
                />
                <span className="text-slate-400">
                  Category: <span className="text-slate-200">{selectedDatasetMeta.data_category}</span> •{" "}
                  Review: <span className="text-slate-200">{selectedDatasetMeta.authorization_review_status || "unreviewed"}</span>
                  {selectedDatasetMeta.approved_by_email ? ` (${selectedDatasetMeta.approved_by_email})` : ""} •{" "}
                  Storage: <span className="text-slate-200">{selectedDatasetMeta.allow_storage ? "permitted" : "restricted"}</span> •{" "}
                  Commercial: <span className="text-slate-200">{selectedDatasetMeta.allow_commercial_use ? "permitted" : "non-commercial"}</span>
                </span>
              </div>
            )}
            {impFileError && (
              <div role="alert" className="p-2 rounded bg-rose-950/60 border border-rose-700/60 text-[11px] font-mono text-rose-200">
                {impFileError}
              </div>
            )}
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <button
                type="button"
                disabled={!user || user.role === "viewer" || !impFileContent || !!impFileError || impBusy}
                onClick={runImportPreview}
                className="px-3 py-1.5 rounded bg-sky-700 hover:bg-sky-600 disabled:opacity-40 text-white font-medium"
              >
                Preview &amp; Validate
              </button>
              {impPreview?.requires_confirmation && impPreview?.preview_token && (
                <button
                  type="button"
                  disabled={!user || user.role === "viewer" || impBusy || impPreview.outcome_status !== "preview_ready"}
                  onClick={runImportConfirm}
                  className="px-3 py-1.5 rounded bg-emerald-700 hover:bg-emerald-600 disabled:opacity-40 text-white font-medium"
                >
                  Confirm &amp; Execute Ingestion
                </button>
              )}
              {!user || user.role === "viewer" ? (
                <span className="text-[11px] text-slate-500">Analyst or Admin login required to preview/confirm imports.</span>
              ) : null}
            </div>
            {impResult && (
              <div className="p-2 rounded bg-navy-950 border border-slate-700 text-[11px] font-mono text-slate-200">{impResult}</div>
            )}
            {impPreview && (
              <div className="p-2.5 rounded bg-navy-950 border border-slate-700 text-[11px] space-y-1">
                <div className="font-mono text-slate-200">
                  Preview status: <span className="text-teal-300">{impPreview.outcome_status}</span> • File: {impPreview.file_name} •
                  Accepted est: <span className="text-emerald-300">{impPreview.estimated_accepted ?? 0}</span> • Quarantined est:{" "}
                  <span className="text-rose-300">{impPreview.estimated_quarantined ?? 0}</span> • Dedup est:{" "}
                  <span className="text-slate-300">{impPreview.estimated_deduplicated ?? 0}</span>
                </div>
                {impPreview.error && <div className="text-rose-300">{impPreview.error}</div>}
                {impPreview.sample_issues && impPreview.sample_issues.length > 0 && (
                  <div className="text-amber-300">
                    Sample rejections: {impPreview.sample_issues.map((x) => `${x.source_record_id || x.entity_type}: ${x.reason}`).join(" | ")}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {/* City & Locality Coverage Matrix */}
      <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-slate-100">City-Wise &amp; Locality-Wise Coverage &amp; Missing Data</h2>
            <p className="text-[11px] text-slate-400">
              Honest coverage status across all {data.city_coverage?.length || 0} tracked Indian cities and {data.locality_coverage?.length || 0} tracked localities
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <a
              href="/api/v1/system/location-inventory?format=csv"
              download="prophecy_missing_data_report.csv"
              className="px-2.5 py-1 rounded border border-teal-500/40 bg-teal-600/15 text-teal-200 hover:bg-teal-600/25"
            >
              Export Missing-Data CSV
            </a>
            <button
              type="button"
              onClick={() => setCovTab("cities")}
              className={`px-2.5 py-1 rounded border ${
                covTab === "cities" ? "bg-teal-600/20 border-teal-500 text-teal-200" : "bg-navy-950 border-slate-700 text-slate-400"
              }`}
            >
              Cities ({data.city_coverage?.length || 0})
            </button>
            <button
              type="button"
              onClick={() => setCovTab("localities")}
              className={`px-2.5 py-1 rounded border ${
                covTab === "localities" ? "bg-teal-600/20 border-teal-500 text-teal-200" : "bg-navy-950 border-slate-700 text-slate-400"
              }`}
            >
              Localities ({data.locality_coverage?.length || 0})
            </button>
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-500 absolute left-2 top-2" />
              <input
                type="text"
                aria-label="Filter Coverage"
                value={covSearch}
                onChange={(e) => setCovSearch(e.target.value)}
                placeholder="Search city, locality, PIN..."
                className="bg-navy-950 border border-slate-700 rounded pl-7 pr-2.5 py-1 text-slate-100"
              />
            </div>
            <select
              aria-label="Filter Coverage Status"
              value={covStatus}
              onChange={(e) => setCovStatus(e.target.value)}
              className="bg-navy-950 border border-slate-700 rounded px-2 py-1 text-slate-100"
            >
              <option value="">All Statuses</option>
              <option value="demonstration_data_only">Demo Data Only</option>
              <option value="partial_data_available">Partial Data</option>
              <option value="data_collection_pending">Collection Pending</option>
            </select>
          </div>
        </div>

        <div className="overflow-x-auto max-h-72 overflow-y-auto">
          {covTab === "cities" ? (
            <table className="w-full text-xs text-left">
              <thead className="text-slate-400 border-b border-slate-800 sticky top-0 bg-navy-900">
                <tr>
                  <th className="py-2 pr-3">City / State</th>
                  <th className="py-2 pr-3">Availability &amp; Model Gate</th>
                  <th className="py-2 pr-3 text-right">Asking / Reg Months</th>
                  <th className="py-2 pr-3 text-right">Verified / Demo Listings</th>
                  <th className="py-2 pr-3 text-right">RBI HPI / MoSPI CPI</th>
                  <th className="py-2 pr-3">Obs Date &amp; Freshness</th>
                  <th className="py-2">Blockers &amp; Missing Indicators</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {filteredCities.map((c) => {
                  const d3c = d3ByCity.get(c.city_id);
                  return (
                    <tr key={c.city_id}>
                      <td className="py-2 pr-3 font-medium text-slate-200">
                        {c.city_name} <span className="text-slate-500">({c.state_name})</span>
                      </td>
                      <td className="py-2 pr-3 space-y-1">
                        <Badge
                          label={c.data_availability_status.replace(/_/g, " ")}
                          tone={c.data_availability_status === "demonstration_data_only" ? "amber" : "slate"}
                        />
                        {d3c && (
                          <div className="text-[10px] font-mono text-slate-400">
                            {d3c.real_data_training_ready ? (
                              <span className="text-emerald-300">READY ({d3c.historical_months_verified}m)</span>
                            ) : (
                              <span>{d3c.training_eligibility_status} ({d3c.historical_months_verified}m/24m)</span>
                            )}
                          </div>
                        )}
                      </td>
                      <td className="py-2 pr-3 text-right font-mono text-slate-300">
                        {c.asking_months}m / {c.registered_months}m
                      </td>
                      <td className="py-2 pr-3 text-right font-mono text-slate-300">
                        <span className="text-emerald-300">{c.verified_listings_count}</span> /{" "}
                        <span className="text-amber-300">{c.synthetic_listings_count}</span>
                      </td>
                      <td className="py-2 pr-3 text-right font-mono text-[11px] text-sky-300">
                        {d3c ? `${d3c.official_hpi_city_rows} / ${d3c.state_economic_indicators}` : "—"}
                      </td>
                      <td className="py-2 pr-3 font-mono text-[11px] text-slate-400">
                        {c.latest_observation_period || "—"} ({c.freshness_status})
                      </td>
                      <td className="py-2 text-[11px] text-slate-400">
                        {d3c ? d3c.primary_blocker : c.missing_dimensions.slice(0, 3).join(", ")}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          ) : (
            <table className="w-full text-xs text-left">
              <thead className="text-slate-400 border-b border-slate-800 sticky top-0 bg-navy-900">
                <tr>
                  <th className="py-2 pr-3">Locality (City / PIN)</th>
                  <th className="py-2 pr-3">Availability</th>
                  <th className="py-2 pr-3 text-right">Asking / Reg Months</th>
                  <th className="py-2 pr-3 text-right">Listings / Txns</th>
                  <th className="py-2 pr-3">Latest Obs</th>
                  <th className="py-2">Missing Indicators</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {filteredLocalities.map((l) => (
                  <tr key={l.locality_id}>
                    <td className="py-2 pr-3 font-medium text-slate-200">
                      {l.locality_name} <span className="text-slate-500">({l.city_name}{l.pin_code ? ` • ${l.pin_code}` : ""})</span>
                    </td>
                    <td className="py-2 pr-3">
                      <Badge label={l.data_availability_status.replace(/_/g, " ")} tone="amber" />
                    </td>
                    <td className="py-2 pr-3 text-right font-mono text-slate-300">
                      {l.asking_months}m / {l.registered_months}m
                    </td>
                    <td className="py-2 pr-3 text-right font-mono text-slate-300">
                      {l.listings_count} / {l.transactions_count}
                    </td>
                    <td className="py-2 pr-3 font-mono text-[11px] text-slate-400">
                      {l.latest_observation_period || "—"} ({l.freshness_status})
                    </td>
                    <td className="py-2 text-[11px] text-slate-400">{l.missing_dimensions.join(", ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>

      {/* Quality Checks, Quarantined Violations & Ingestion History */}
      {checks.length > 0 && (
        <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 space-y-3">
          <h2 className="text-sm font-semibold text-slate-100 flex items-center gap-1.5">
            <CheckCircle2 className="w-4 h-4 text-teal-400" /> Automated Data-Quality Checks
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2.5 text-xs">
            {checks.map((chk) => (
              <div key={chk.check_id} className="p-3 rounded bg-navy-950 border border-slate-800 space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium text-slate-200">{chk.label}</span>
                  <span className="font-mono text-teal-300 shrink-0">{chk.pass_rate_pct}%</span>
                </div>
                <div className="text-[11px] text-slate-400">
                  {chk.entity} • Violations: <span className="font-mono text-amber-300">{chk.violations}</span> / {chk.total_evaluated}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-navy-900 border border-slate-800 rounded-lg p-4">
          <h2 className="text-sm font-semibold text-slate-100 mb-3">Quarantined Records (Pipeline Quality Checks)</h2>
          <div className="space-y-2 text-xs max-h-60 overflow-y-auto">
            {quarantined.length === 0 ? (
              <div className="text-slate-400">No quarantined records logged.</div>
            ) : (
              quarantined.map((q) => (
                <div key={q.id} className="p-2.5 rounded bg-navy-950 border border-slate-800">
                  <div className="flex justify-between">
                    <span className="font-mono text-rose-300">{q.check_name}</span>
                    <span className="text-slate-500">{q.record_ref}</span>
                  </div>
                  <div className="text-slate-300 mt-1">{q.details}</div>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="bg-navy-900 border border-slate-800 rounded-lg p-4">
          <h2 className="text-sm font-semibold text-slate-100 mb-3">Recent Ingestion Runs</h2>
          <div className="space-y-2 text-xs max-h-60 overflow-y-auto">
            {runs.length === 0 ? (
              <div className="text-slate-400">No ingestion runs recorded.</div>
            ) : (
              runs.map((r) => (
                <div key={r.id} className="p-2.5 rounded bg-navy-950 border border-slate-800 flex justify-between gap-2">
                  <div>
                    <div className="font-medium text-slate-200">{r.source_name}</div>
                    <div className="text-[11px] text-slate-400">
                      Fetched {r.records_fetched} • Accepted {r.records_accepted} • Quarantined {r.records_quarantined} • Deduped {r.records_deduplicated}
                    </div>
                  </div>
                  <Badge label={r.status} tone={r.status === "completed" ? "emerald" : "slate"} />
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
