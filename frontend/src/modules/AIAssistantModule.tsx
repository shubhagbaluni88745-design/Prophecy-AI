import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Clock,
  ExternalLink,
  FileDown,
  FileText,
  GitBranch,
  History,
  Info,
  RotateCcw,
  Send,
  ShieldCheck,
  Sparkles,
  Wrench,
} from "lucide-react";
import { apiFetch } from "../api/client";
import { Badge } from "../components/Badge";
import { AuthUser, GeoHierarchy, SavedReportSummary } from "../types/api";

export interface OperationalResponse {
  investigation_type: string;
  summary: string;
  severity: "info" | "warning" | "critical";
  findings: Array<{
    finding_id: string;
    category: string;
    statement: string;
    evidence_id: string;
    data_classification: string;
  }>;
  evidence: Array<{
    evidence_id: string;
    source_service: string;
    record_id?: string | null;
    observation_timestamp?: string | null;
    data_classification: string;
    location?: string | null;
    evidence_status: string;
    summary: string;
  }>;
  interpretation: string;
  confidence: string;
  limitations: string[];
  recommended_actions: Array<{
    action: string;
    priority: string;
    requires_human_approval: boolean;
    reason: string;
  }>;
  requires_human_review: boolean;
  read_only_enforced: boolean;
  historical_vs_current_note: string;
  tools_executed: Array<{
    tool_name: string;
    arguments: Record<string, unknown>;
    status: string;
    summary: string;
  }>;
  synthesis_mode: string;
  llm_status: string;
  session_id: string;
  conversation_turn: number;
  generated_at: string;
}

export interface AgentResponse {
  intent: string;
  answer_markdown: string;
  key_findings: string[];
  tools_executed: Array<{
    tool_name: string;
    arguments: Record<string, unknown>;
    status: string;
    summary: string;
  }>;
  research_steps?: Array<{
    step: number;
    title: string;
    tool: string;
    status: string;
    detail: string;
  }>;
  citations: Array<{
    source: string;
    data_origin: string;
    verification_status?: string | null;
    observation_period?: string | null;
    timestamp?: string | null;
    url?: string | null;
    note: string;
  }>;
  source_discrepancies?: string[];
  data_freshness: string;
  model_info?: Record<string, unknown> | null;
  limitations: string[];
  refusal_or_caution?: string | null;
  clarification_needed?: string | null;
  suggested_follow_ups?: string[];
  session_id: string;
  conversation_turn?: number;
  synthesis_mode?: string;
  active_context?: { cities?: string[]; localities?: string[] };
  operational_response?: OperationalResponse;
}

interface HistoryItem {
  id: number;
  session_id: string;
  user_query: string;
  intent: string;
  data_freshness: string;
  created_at: string;
}

interface ResearchReportResponse {
  report_id: string;
  report_type: string;
  title: string;
  generated_at: string;
  generated_by: string;
  scope: {
    city: string;
    state: string;
    locality: string | null;
    property_category: string;
    property_segment: string;
    data_availability_status: string;
  };
  executive_summary: string;
  key_findings: Array<{ text: string; fact_type: string }>;
  metrics_table: Array<{ metric: string; value: string | number; unit: string; origin: string; period: string | null }>;
  chart_series: Array<{ label: string; primary_value: number | null; secondary_value: number | null; series_a?: string }>;
  sources_and_timestamps: Array<{ name: string; connection_status: string; verification_status: string; last_success_at: string | null }>;
  methodology_and_assumptions: string[];
  model_info: Record<string, unknown> | null;
  limitations_and_disclosures: string[];
}

interface PromptChip {
  category: string;
  text: string;
}

const SUGGESTED_PROMPTS: PromptChip[] = [
  { category: "Market", text: "What is happening in the Noida real-estate market?" },
  { category: "Compare", text: "Compare Noida and Gurugram" },
  { category: "Compare", text: "Compare Sector 62 and Sector 150" },
  { category: "Valuation", text: "What is the estimated value of a 3 BHK 1600 sqft apartment in Dwarka?" },
  { category: "Forecast", text: "How reliable is the 12 month forecast for Gurugram?" },
  { category: "Yield", text: "What is the rental yield and historical appreciation in Noida Sector 150?" },
  { category: "Scenario", text: "What happens if interest rates increase by 1% in Noida?" },
  { category: "Gating", text: "What is the forecast for Mumbai?" },
  { category: "Infra", text: "Which infrastructure developments affect Sector 150?" },
  { category: "Trust", text: "Check data freshness and source reliability for Noida" },
  { category: "Coverage", text: "Which cities currently have verified or demo data?" },
];

const OPS_SUGGESTED_PROMPTS: PromptChip[] = [
  { category: "Failed Job", text: "Why did the latest failed job fail and what should I investigate first?" },
  { category: "Sources", text: "Which data sources are currently unavailable?" },
  { category: "Quality", text: "Explain the latest data-quality warning and quarantined records" },
  { category: "Drift", text: "What caused the current model drift or reliability warning?" },
  { category: "Anomalies", text: "Are detected market anomalies based on verified or synthetic data?" },
  { category: "Compare 24h", text: "Compare today's system health with the previous 24 hours" },
];

const REPORT_TYPES = [
  { id: "city_market", label: "City Market Research" },
  { id: "locality_intelligence", label: "Locality Intelligence" },
  { id: "property_valuation", label: "Property Valuation" },
  { id: "forecast_analysis", label: "Forecast Analysis" },
  { id: "locality_comparison", label: "Locality Comparison" },
  { id: "investment_yield", label: "Investment & Rental Yield" },
  { id: "market_surveillance", label: "Market Surveillance" },
  { id: "market_scenario", label: "Hypothetical Market Scenario" },
  { id: "operational_health", label: "Operational Health & Automation (Admin/Analyst)" },
];

function originBadgeTone(origin: string): "amber" | "teal" | "emerald" | "slate" {
  const lower = (origin || "").toLowerCase();
  if (lower.includes("synthetic") || lower.includes("assumption") || lower.includes("hypothetical")) return "amber";
  if (lower.includes("curated") || lower.includes("verified") || lower.includes("model")) return "teal";
  if (lower.includes("live") || lower.includes("official")) return "emerald";
  return "slate";
}

function synthesisLabel(mode?: string): { label: string; tone: "teal" | "emerald" | "rose" | "slate" } {
  if (mode === "llm_tool_grounded" || mode === "llm_ops_grounded") return { label: "LLM + TOOL GROUNDED", tone: "emerald" };
  if (mode === "security_guardrail") return { label: "SECURITY GUARDRAIL", tone: "rose" };
  if (mode === "deterministic_ops_synthesis") return { label: "OFFLINE DETERMINISTIC OPS SYNTHESIS", tone: "teal" };
  return { label: "DETERMINISTIC TOOL SYNTHESIS", tone: "teal" };
}

function opsSeverityTone(sev: string): "rose" | "amber" | "emerald" {
  if (sev === "critical") return "rose";
  if (sev === "warning") return "amber";
  return "emerald";
}

export const AIAssistantModule: React.FC<{
  user?: AuthUser | null;
  geo?: GeoHierarchy | null;
  initialReportRecordId?: number | null;
}> = ({ user = null, geo = null, initialReportRecordId = null }) => {
  const [internalGeo, setInternalGeo] = useState<GeoHierarchy | null>(geo);
  const activeGeo = geo || internalGeo;

  const [assistantMode, setAssistantMode] = useState<"research" | "operational">("research");
  const [query, setQuery] = useState("");
  const [sessionId, setSessionId] = useState<string | undefined>(undefined);
  const [messages, setMessages] = useState<Array<{ q: string; res: AgentResponse; askedAt: string }>>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastFailedQuery, setLastFailedQuery] = useState<string | null>(null);

  // History panel state
  const [showHistory, setShowHistory] = useState(false);
  const [historyItems, setHistoryItems] = useState<HistoryItem[]>([]);
  const [loadingHistory, setLoadingHistory] = useState(false);

  // Report generator panel state
  const [showReportPanel, setShowReportPanel] = useState(false);
  const [reportType, setReportType] = useState<string>("city_market");
  const [repPeriod, setRepPeriod] = useState<"last_24h" | "last_7d" | "last_30d">("last_24h");
  const [repCityId, setRepCityId] = useState<string>("");
  const didRepAutoInitRef = useRef<boolean>(false);
  const [repLocId, setRepLocId] = useState<string>("");
  const [repHorizon, setRepHorizon] = useState<number>(12);
  const [repPrice, setRepPrice] = useState<string>("12000000");
  const [repRent, setRepRent] = useState<string>("38000");
  const [reportData, setReportData] = useState<ResearchReportResponse | null>(null);
  const [savedReports, setSavedReports] = useState<SavedReportSummary[]>([]);
  const [reportLoading, setReportLoading] = useState(false);
  const [pdfLoading, setPdfLoading] = useState(false);
  const [reportError, setReportError] = useState<string | null>(null);

  const loadSavedReports = () => {
    if (!user) {
      setSavedReports([]);
      return;
    }
    apiFetch<{ items: SavedReportSummary[] }>("/workspace/reports")
      .then((res) => setSavedReports(res.items || []))
      .catch(() => {});
  };

  useEffect(() => {
    if (showReportPanel && user) loadSavedReports();
  }, [showReportPanel, user?.id]);

  const openSavedReportRecord = async (recordId: number) => {
    setShowReportPanel(true);
    setReportLoading(true);
    setReportError(null);
    try {
      const res = await apiFetch<{ report: ResearchReportResponse }>(`/workspace/reports/${recordId}`);
      setReportData(res.report);
    } catch (e) {
      setReportError((e as Error).message || "Failed to load saved report.");
    } finally {
      setReportLoading(false);
    }
  };

  useEffect(() => {
    if (initialReportRecordId && user) {
      void openSavedReportRecord(initialReportRecordId);
    }
  }, [initialReportRecordId, user?.id]);

  useEffect(() => {
    if (showReportPanel && !activeGeo) {
      apiFetch<GeoHierarchy>("/market/states")
        .then(setInternalGeo)
        .catch(() => {});
    }
  }, [showReportPanel, activeGeo]);

  useEffect(() => {
    if (activeGeo?.cities.length && !didRepAutoInitRef.current && !repCityId) {
      didRepAutoInitRef.current = true;
      const noida = activeGeo.cities.find((c) => c.name === "Noida") || activeGeo.cities[0];
      setRepCityId(String(noida.id));
    }
  }, [activeGeo, repCityId]);

  const repLocalities = useMemo(() => {
    if (!activeGeo || !repCityId) return [];
    return activeGeo.localities.filter((l) => String(l.city_id) === repCityId);
  }, [activeGeo, repCityId]);

  const latestContext = messages.length > 0 ? messages[messages.length - 1].res.active_context : undefined;
  const activeGeoTags = [
    ...(latestContext?.cities || []),
    ...(latestContext?.localities || []),
  ];

  const loadHistory = async () => {
    setLoadingHistory(true);
    try {
      const res = await apiFetch<{ items: HistoryItem[] }>("/agent/history?limit=15");
      setHistoryItems(res.items || []);
    } catch {
      setHistoryItems([]);
    } finally {
      setLoadingHistory(false);
    }
  };

  const openPastSession = async (sid: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<{
        session_id: string;
        turns: Array<{ user_query: string; response: AgentResponse; created_at: string }>;
      }>(`/agent/sessions/${sid}`);
      setSessionId(res.session_id);
      setMessages(
        (res.turns || []).map((t) => ({
          q: t.user_query,
          res: t.response,
          askedAt: new Date(t.created_at).toLocaleTimeString(),
        }))
      );
      setShowHistory(false);
    } catch (e) {
      setError((e as Error).message || "Failed to load saved session.");
    } finally {
      setLoading(false);
    }
  };

  const submitQuery = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed) return;
    setLoading(true);
    setError(null);
    setLastFailedQuery(null);
    try {
      if (assistantMode === "operational") {
        const opsRes = await apiFetch<OperationalResponse>("/agent/operational/investigate", {
          method: "POST",
          body: JSON.stringify({ query: trimmed, session_id: sessionId, mode: "operational" }),
        });
        const wrapped: AgentResponse = {
          intent: `ops:${opsRes.investigation_type}`,
          answer_markdown: `${opsRes.summary}\n\n${opsRes.interpretation}`,
          key_findings: opsRes.findings.map((f) => `[${f.evidence_id}] ${f.statement}`),
          tools_executed: opsRes.tools_executed,
          citations: opsRes.evidence.map((e) => ({
            source: e.source_service,
            data_origin: e.data_classification,
            verification_status: e.evidence_status,
            timestamp: e.observation_timestamp,
            note: e.summary,
          })),
          data_freshness: opsRes.historical_vs_current_note,
          limitations: opsRes.limitations,
          session_id: opsRes.session_id,
          conversation_turn: opsRes.conversation_turn,
          synthesis_mode: opsRes.synthesis_mode,
          operational_response: opsRes,
        };
        setSessionId(opsRes.session_id);
        setMessages((prev) => [
          ...prev,
          { q: trimmed, res: wrapped, askedAt: new Date().toLocaleTimeString() },
        ]);
      } else {
        const res = await apiFetch<AgentResponse>("/agent/query", {
          method: "POST",
          body: JSON.stringify({ query: trimmed, session_id: sessionId, mode: "research" }),
        });
        setSessionId(res.session_id);
        setMessages((prev) => [
          ...prev,
          { q: trimmed, res, askedAt: new Date().toLocaleTimeString() },
        ]);
      }
      setQuery("");
    } catch (e) {
      setError((e as Error).message || "Failed to contact AI Assistant backend.");
      setLastFailedQuery(trimmed);
    } finally {
      setLoading(false);
    }
  };

  const buildReportPayload = () => ({
    report_type: reportType,
    city_id: reportType === "operational_health" ? null : (repCityId ? Number(repCityId) : null),
    locality_id: reportType === "operational_health" ? null : (repLocId ? Number(repLocId) : null),
    horizon_months: repHorizon,
    period: repPeriod,
    purchase_price_inr: reportType === "investment_yield" && repPrice ? Number(repPrice) : null,
    expected_monthly_rent_inr: reportType === "investment_yield" && repRent ? Number(repRent) : null,
  });

  const handleGenerateReport = async () => {
    setReportLoading(true);
    setReportError(null);
    try {
      const res = await apiFetch<ResearchReportResponse>("/agent/reports/generate", {
        method: "POST",
        body: JSON.stringify(buildReportPayload()),
      });
      setReportData(res);
      loadSavedReports();
    } catch (e) {
      setReportError((e as Error).message || "Sign in (top bar) to generate audited research reports.");
    } finally {
      setReportLoading(false);
    }
  };

  const downloadSavedReportPdf = async (recordId: number, filenameHint: string) => {
    setPdfLoading(true);
    setReportError(null);
    try {
      const token = localStorage.getItem("prophecy_token");
      const headers: Record<string, string> = {};
      if (token) headers["Authorization"] = `Bearer ${token}`;
      const resp = await fetch(`/api/v1/workspace/reports/${recordId}/export-pdf`, {
        method: "POST",
        headers,
      });
      if (!resp.ok) throw new Error(`PDF download failed (HTTP ${resp.status})`);
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${filenameHint}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (e) {
      setReportError((e as Error).message);
    } finally {
      setPdfLoading(false);
    }
  };

  const deleteSavedReportRecord = async (recordId: number) => {
    await apiFetch(`/workspace/reports/${recordId}`, { method: "DELETE" }).catch(() => {});
    loadSavedReports();
  };

  const handleDownloadPdf = async () => {
    setPdfLoading(true);
    setReportError(null);
    try {
      const token = localStorage.getItem("prophecy_token");
      const headers: Record<string, string> = { "Content-Type": "application/json" };
      if (token) headers["Authorization"] = `Bearer ${token}`;

      const resp = await fetch("/api/v1/agent/reports/export-pdf", {
        method: "POST",
        headers,
        body: JSON.stringify(buildReportPayload()),
      });
      if (!resp.ok) {
        const errBody = await resp.json().catch(() => ({}));
        throw new Error(errBody.detail || `PDF export failed (HTTP ${resp.status}). Sign in first if required.`);
      }
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `prophecy_${reportType}_report.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (e) {
      setReportError((e as Error).message);
    } finally {
      setPdfLoading(false);
    }
  };

  const resetSession = () => {
    setSessionId(undefined);
    setMessages([]);
    setError(null);
    setLastFailedQuery(null);
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold text-slate-50">AI Research Assistant</h1>
          <p className="text-xs text-slate-400">
            Evidence-grounded orchestrator executing validated backend tools with session memory, strict citations &amp; guardrail enforcement
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {sessionId && (
            <span className="px-2.5 py-1 rounded bg-navy-900 border border-slate-700 text-[11px] font-mono text-slate-300">
              Session {sessionId.slice(0, 8)} • Turn {messages.length}
            </span>
          )}
          {activeGeoTags.length > 0 && (
            <span className="px-2.5 py-1 rounded bg-teal-950/40 border border-teal-800/70 text-[11px] text-teal-200">
              Context: {activeGeoTags.join(", ")}
            </span>
          )}
          <button
            type="button"
            onClick={() => {
              const next = !showHistory;
              setShowHistory(next);
              if (next) void loadHistory();
            }}
            className="px-2.5 py-1 rounded bg-navy-900 border border-slate-700 hover:border-teal-500 text-xs text-slate-200 flex items-center gap-1"
          >
            <History className="w-3 h-3 text-sky-400" /> Research History
          </button>
          <button
            type="button"
            onClick={() => setShowReportPanel((v) => !v)}
            className={`px-2.5 py-1 rounded border text-xs flex items-center gap-1 ${
              showReportPanel
                ? "bg-teal-600/20 border-teal-500 text-teal-200"
                : "bg-navy-900 border-slate-700 hover:border-teal-500 text-slate-200"
            }`}
          >
            <FileText className="w-3 h-3 text-teal-400" /> Research Reports &amp; PDF
          </button>
          {messages.length > 0 && (
            <button
              type="button"
              onClick={resetSession}
              className="px-2.5 py-1 rounded bg-navy-900 border border-slate-700 hover:border-teal-500 text-xs text-slate-200 flex items-center gap-1"
            >
              <RotateCcw className="w-3 h-3" /> New Session
            </button>
          )}
          <Badge label="TOOL-GROUNDED • ZERO HALLUCINATION MODE" tone="teal" />
        </div>
      </div>

      {/* Mode Switcher: Market Research vs Operational Intelligence (Phase A3) */}
      <div className="flex flex-wrap items-center justify-between gap-2 bg-navy-900 border border-slate-800 rounded-lg p-2.5 text-xs">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setAssistantMode("research")}
            className={`px-3 py-1.5 rounded border font-medium ${
              assistantMode === "research"
                ? "bg-teal-500/15 border-teal-500/40 text-teal-200"
                : "bg-navy-950 border-slate-800 text-slate-300"
            }`}
          >
            Market Research Mode
          </button>
          <button
            type="button"
            onClick={() => setAssistantMode("operational")}
            className={`px-3 py-1.5 rounded border font-medium ${
              assistantMode === "operational"
                ? "bg-sky-500/15 border-sky-500/40 text-sky-200"
                : "bg-navy-950 border-slate-800 text-slate-300"
            }`}
          >
            Operational Intelligence Mode
          </button>
        </div>
        {assistantMode === "operational" && (
          <div className="flex flex-wrap items-center gap-2">
            <Badge label="READ-ONLY • ADMIN APPROVAL REQUIRED" tone="amber" />
            <button
              type="button"
              onClick={() => {
                setReportType("operational_health");
                setShowReportPanel(true);
              }}
              className="px-2.5 py-1 rounded bg-navy-950 border border-slate-700 hover:border-sky-500 text-sky-200"
            >
              Generate Operational Health Report
            </button>
          </div>
        )}
      </div>

      {/* Collapsible Research History Drawer */}
      {showHistory && (
        <div className="bg-navy-900 border border-slate-800 rounded-lg p-3.5 text-xs space-y-2">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-slate-200">Saved Research Sessions</span>
            {loadingHistory && <span className="text-teal-400">Loading history...</span>}
          </div>
          {historyItems.length === 0 ? (
            <div className="text-slate-400">No saved research turns accessible for current user session.</div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2 max-h-44 overflow-y-auto">
              {historyItems.map((h) => (
                <button
                  key={h.id}
                  type="button"
                  onClick={() => openPastSession(h.session_id)}
                  className="text-left p-2 rounded bg-navy-950 border border-slate-800 hover:border-teal-500/60 space-y-0.5"
                >
                  <div className="text-slate-200 font-medium truncate">{h.user_query}</div>
                  <div className="text-[10px] text-slate-400 flex items-center justify-between">
                    <span>{h.intent}</span>
                    <span>{new Date(h.created_at).toLocaleDateString()}</span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Automated Research Report & PDF Generator */}
      {showReportPanel && (
        <div className="bg-navy-900 border border-teal-800/50 rounded-lg p-4 text-xs space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-800">
            <div>
              <h2 className="text-sm font-semibold text-slate-100 flex items-center gap-1.5">
                <FileText className="w-4 h-4 text-teal-400" /> Structured Research Report &amp; PDF Exporter
              </h2>
              <p className="text-[11px] text-slate-400">
                Audited backend compilation across all 7 PROPHECY AI domains. Requires sign-in ({user ? `Signed in: ${user.email}` : "currently unauthenticated"}).
              </p>
            </div>
            <Badge label="SYNTHETIC & HYPOTHETICAL LABELS PRESERVED" tone="amber" />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2.5">
            <div>
              <label className="text-[11px] text-slate-400 block mb-1" htmlFor="rep-type">
                Report Scope Type
              </label>
              <select
                id="rep-type"
                value={reportType}
                onChange={(e) => setReportType(e.target.value)}
                className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
              >
                {REPORT_TYPES.map((rt) => (
                  <option key={rt.id} value={rt.id}>
                    {rt.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="text-[11px] text-slate-400 block mb-1" htmlFor="rep-city">
                City
              </label>
              <select
                id="rep-city"
                value={repCityId}
                onChange={(e) => {
                  setRepCityId(e.target.value);
                  setRepLocId("");
                }}
                className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
              >
                {activeGeo?.cities.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="text-[11px] text-slate-400 block mb-1" htmlFor="rep-loc">
                Locality (Optional)
              </label>
              <select
                id="rep-loc"
                value={repLocId}
                onChange={(e) => setRepLocId(e.target.value)}
                className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
              >
                <option value="">City-wide Scope</option>
                {repLocalities.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.name}
                  </option>
                ))}
              </select>
            </div>

            {reportType === "investment_yield" ? (
              <>
                <div>
                  <label className="text-[11px] text-slate-400 block mb-1" htmlFor="rep-price">
                    Price Assumption (₹)
                  </label>
                  <input
                    id="rep-price"
                    type="number"
                    value={repPrice}
                    onChange={(e) => setRepPrice(e.target.value)}
                    className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100 font-mono"
                  />
                </div>
                <div>
                  <label className="text-[11px] text-slate-400 block mb-1" htmlFor="rep-rent">
                    Rent Assumption (₹/mo)
                  </label>
                  <input
                    id="rep-rent"
                    type="number"
                    value={repRent}
                    onChange={(e) => setRepRent(e.target.value)}
                    className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100 font-mono"
                  />
                </div>
              </>
            ) : reportType === "operational_health" ? (
              <div>
                <label className="text-[11px] text-slate-400 block mb-1" htmlFor="rep-period">
                  Reporting Window
                </label>
                <select
                  id="rep-period"
                  value={repPeriod}
                  onChange={(e) => setRepPeriod(e.target.value as "last_24h" | "last_7d" | "last_30d")}
                  className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
                >
                  <option value="last_24h">Last 24 Hours</option>
                  <option value="last_7d">Last 7 Days</option>
                  <option value="last_30d">Last 30 Days</option>
                </select>
              </div>
            ) : (
              <div>
                <label className="text-[11px] text-slate-400 block mb-1" htmlFor="rep-horizon">
                  Horizon (Forecast)
                </label>
                <select
                  id="rep-horizon"
                  value={repHorizon}
                  onChange={(e) => setRepHorizon(Number(e.target.value))}
                  className="w-full bg-navy-950 border border-slate-700 rounded px-2 py-1.5 text-slate-100"
                >
                  {[3, 6, 12, 24, 36].map((h) => (
                    <option key={h} value={h}>
                      {h} Months
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div className="flex items-end gap-2 lg:col-span-2">
              <button
                type="button"
                onClick={handleGenerateReport}
                disabled={reportLoading}
                className="px-3 py-1.5 rounded bg-teal-600 hover:bg-teal-500 text-white font-medium disabled:opacity-50"
              >
                {reportLoading ? "Compiling..." : "Generate Report"}
              </button>
              <button
                type="button"
                onClick={handleDownloadPdf}
                disabled={pdfLoading}
                className="px-3 py-1.5 rounded bg-sky-600/80 hover:bg-sky-500 text-white font-medium flex items-center gap-1 disabled:opacity-50"
              >
                <FileDown className="w-3.5 h-3.5" /> {pdfLoading ? "Exporting..." : "Export PDF"}
              </button>
            </div>
          </div>

          {reportError && (
            <div role="alert" className="p-2.5 rounded bg-rose-950/50 border border-rose-500/40 text-rose-200">
              {reportError}
            </div>
          )}

          {user && savedReports.length > 0 && (
            <div className="p-3 rounded bg-navy-950/80 border border-slate-800 space-y-2">
              <div className="text-[11px] font-semibold text-slate-300">
                Saved Report History Library ({savedReports.length})
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2 max-h-40 overflow-y-auto">
                {savedReports.map((sr) => (
                  <div key={sr.id} className="p-2 rounded bg-navy-900 border border-slate-800 flex items-center justify-between gap-2 text-[11px]">
                    <button
                      type="button"
                      onClick={() => openSavedReportRecord(sr.id)}
                      className="text-left min-w-0 flex-1 hover:text-teal-300"
                    >
                      <div className="font-medium text-slate-200 truncate">{sr.title}</div>
                      <div className="text-[10px] text-slate-400">
                        {sr.report_type} • {new Date(sr.created_at).toLocaleDateString()}
                      </div>
                    </button>
                    <div className="flex items-center gap-1 shrink-0">
                      <button
                        type="button"
                        aria-label={`Download PDF ${sr.title}`}
                        onClick={() => downloadSavedReportPdf(sr.id, `prophecy_${sr.report_type}_${sr.report_id}`)}
                        className="px-1.5 py-0.5 rounded bg-slate-800 hover:bg-slate-700 text-sky-300"
                      >
                        PDF
                      </button>
                      <button
                        type="button"
                        aria-label={`Delete report ${sr.title}`}
                        onClick={() => deleteSavedReportRecord(sr.id)}
                        className="px-1.5 py-0.5 rounded bg-slate-800 hover:text-rose-400 text-slate-400"
                      >
                        ×
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {reportData && (
            <div className="p-3.5 rounded bg-navy-950 border border-slate-800 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-2">
                <div>
                  <div className="font-semibold text-slate-100 text-sm">{reportData.title}</div>
                  <div className="text-[11px] text-slate-400">
                    ID: {reportData.report_id} • Scope: {reportData.scope.city}
                    {reportData.scope.locality ? ` / ${reportData.scope.locality}` : ""} • Generated:{" "}
                    {reportData.generated_at.slice(0, 19)}Z
                  </div>
                </div>
                <Badge label={reportData.scope.data_availability_status} tone="sky" />
              </div>

              <div className="text-slate-300 leading-relaxed">{reportData.executive_summary}</div>

              <div className="grid grid-cols-1 lg:grid-cols-12 gap-3">
                <div className="lg:col-span-7 space-y-1.5">
                  <div className="font-semibold text-slate-200 text-[11px]">Evidence-Labeled Key Findings</div>
                  {reportData.key_findings.map((kf, i) => (
                    <div key={i} className="p-2 rounded bg-navy-900 border border-slate-800 flex items-start gap-2">
                      <Badge label={kf.fact_type} tone={originBadgeTone(kf.fact_type)} />
                      <span className="text-slate-300">{kf.text}</span>
                    </div>
                  ))}
                </div>

                {reportData.chart_series.length > 0 && (
                  <div className="lg:col-span-5 bg-navy-900 border border-slate-800 rounded p-2.5">
                    <div className="text-[11px] font-medium text-slate-300 mb-1">
                      {reportData.chart_series[0].series_a || "Report Visual Series"}
                    </div>
                    <div className="h-40">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={reportData.chart_series}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                          <XAxis dataKey="label" tick={{ fill: "#94a3b8", fontSize: 9 }} />
                          <YAxis tick={{ fill: "#94a3b8", fontSize: 9 }} />
                          <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#1e293b", fontSize: 10 }} />
                          <Bar dataKey="primary_value" name={reportData.chart_series[0].series_a || "Value"} fill="#14b8a6" />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                )}
              </div>

              <div className="text-[11px] text-amber-300/90 space-y-0.5 pt-2 border-t border-slate-800">
                <div className="font-semibold">Explicit Limitations &amp; Non-Guarantee Disclosures</div>
                {reportData.limitations_and_disclosures.map((lim, i) => (
                  <div key={i} className="text-slate-400">
                    • {lim}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Suggested Research Prompts */}
      <div className="space-y-1.5">
        <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
          Suggested Research Prompts
        </div>
        <div className="flex flex-wrap gap-2">
          {(assistantMode === "operational" ? OPS_SUGGESTED_PROMPTS : SUGGESTED_PROMPTS).map((p) => (
            <button
              key={p.text}
              type="button"
              onClick={() => submitQuery(p.text)}
              disabled={loading}
              className="text-xs px-2.5 py-1.5 rounded bg-navy-900 border border-slate-700 hover:border-teal-500 text-slate-300 transition flex items-center gap-1.5 disabled:opacity-50 text-left"
            >
              <span className="text-[10px] font-mono uppercase text-teal-400">{p.category}</span>
              <span>{p.text}</span>
            </button>
          ))}
        </div>
      </div>

      {/* Conversation Transcript */}
      <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 min-h-[380px] max-h-[620px] overflow-y-auto space-y-5">
        {messages.length === 0 && !loading ? (
          <div className="text-center py-14 text-xs text-slate-400 space-y-2.5 max-w-xl mx-auto">
            <Bot className="w-9 h-9 text-teal-400 mx-auto" />
            <div className="text-sm font-medium text-slate-200">
              Ask about Indian cities, locality trends, valuations, forecasts, rental yields, or infrastructure
            </div>
            <p className="text-[11px] text-slate-400 leading-relaxed">
              Every response invokes allowlisted FastAPI &amp; ML tools in multi-step research pipelines, separates{" "}
              <span className="text-amber-300">synthetic_demo</span> series from curated references, surfaces
              asking-vs-registered discrepancies, and refuses unsupported cities or autonomous transactions.
            </p>
          </div>
        ) : (
          messages.map((m, idx) => {
            const synth = synthesisLabel(m.res.synthesis_mode);
            const tools = m.res.tools_executed || [];
            const steps = m.res.research_steps || [];
            const citations = m.res.citations || [];
            const discrepancies = m.res.source_discrepancies || [];
            const followUps = m.res.suggested_follow_ups || [];
            const findings = m.res.key_findings || [];
            const limitations = m.res.limitations || [];
            return (
              <div key={idx} className="space-y-3 border-b border-slate-800/80 pb-5 last:border-0">
                <div className="flex items-center justify-between gap-2 bg-navy-800/70 border border-slate-700 rounded-lg px-3.5 py-2 text-xs text-slate-100">
                  <span className="font-medium">{m.q}</span>
                  <span className="text-[10px] font-mono text-slate-400 shrink-0">
                    Turn {m.res.conversation_turn ?? idx + 1} • {m.askedAt}
                  </span>
                </div>

                <div className="bg-navy-950 border border-slate-800 rounded-lg p-4 text-xs space-y-3">
                  <div className="flex items-center justify-between flex-wrap gap-2">
                    <div className="flex items-center gap-2 flex-wrap">
                      <ShieldCheck className="w-4 h-4 text-teal-400" />
                      <span className="font-semibold text-teal-300">Intent: {m.res.intent}</span>
                      <Badge label={synth.label} tone={synth.tone} />
                    </div>
                    <span className="text-[11px] text-slate-400 flex items-center gap-1 font-mono">
                      <Clock className="w-3 h-3" /> {m.res.data_freshness}
                    </span>
                  </div>

                  {steps.length > 1 && (
                    <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-slate-300 bg-navy-900/70 border border-slate-800 rounded px-2.5 py-1.5">
                      <GitBranch className="w-3.5 h-3.5 text-teal-400 shrink-0" />
                      <span className="font-medium text-slate-400 mr-1">Workflow:</span>
                      {steps.map((st, si) => (
                        <span key={si} className="flex items-center gap-1">
                          <span className={st.status === "success" ? "text-teal-300" : "text-rose-300"}>
                            {st.step}. {st.title}
                          </span>
                          {si < steps.length - 1 && <span className="text-slate-600">→</span>}
                        </span>
                      ))}
                    </div>
                  )}

                  {m.res.refusal_or_caution && (
                    <div
                      role="alert"
                      className="p-2.5 rounded bg-rose-950/40 border border-rose-700/70 text-rose-200 flex items-start gap-2"
                    >
                      <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
                      <span>{m.res.refusal_or_caution}</span>
                    </div>
                  )}

                  {m.res.clarification_needed && (
                    <div className="p-2.5 rounded bg-sky-950/40 border border-sky-700/60 text-sky-200 flex items-start gap-2">
                      <Info className="w-4 h-4 text-sky-400 shrink-0 mt-0.5" />
                      <div>
                        <span className="font-semibold">Clarification Needed:</span> {m.res.clarification_needed}
                      </div>
                    </div>
                  )}

                  {discrepancies.length > 0 && (
                    <div className="p-2.5 rounded bg-amber-950/40 border border-amber-700/60 text-amber-200 space-y-1">
                      <div className="font-semibold text-[11px] flex items-center gap-1">
                        <AlertTriangle className="w-3.5 h-3.5 text-amber-400" /> Source &amp; Metric Discrepancies Detected
                      </div>
                      {discrepancies.map((d, di) => (
                        <div key={di} className="text-[11px]">
                          • {d}
                        </div>
                      ))}
                    </div>
                  )}

                  <div className="whitespace-pre-line text-slate-200 leading-relaxed">
                    {m.res.answer_markdown}
                  </div>

                  {m.res.operational_response && (
                    <div className="space-y-3 pt-2 border-t border-slate-800/80">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge
                          label={`SEVERITY: ${m.res.operational_response.severity.toUpperCase()}`}
                          tone={opsSeverityTone(m.res.operational_response.severity)}
                        />
                        <Badge
                          label={`CONFIDENCE: ${m.res.operational_response.confidence.toUpperCase()}`}
                          tone="slate"
                        />
                        <Badge label="READ-ONLY • NO AUTONOMOUS CHANGES" tone="amber" />
                      </div>

                      {m.res.operational_response.llm_status !== "used" && (
                        <div className="p-2 rounded bg-slate-900/80 border border-slate-700 text-[11px] text-slate-300">
                          LLM provider status: <strong>{m.res.operational_response.llm_status}</strong> — showing verified deterministic backend diagnostics (no AI fabrication).
                        </div>
                      )}

                      {m.res.operational_response.evidence.length > 0 && (
                        <div className="p-2.5 rounded bg-navy-900/70 border border-slate-800 space-y-1.5">
                          <div className="text-[11px] font-semibold text-sky-300">Verified Evidence &amp; Origin Classification</div>
                          <div className="space-y-1">
                            {m.res.operational_response.evidence.map((ev) => (
                              <div key={ev.evidence_id} className="p-2 rounded bg-navy-950 border border-slate-800 text-[11px] flex flex-wrap justify-between gap-2">
                                <div>
                                  <span className="font-mono font-semibold text-teal-300">{ev.evidence_id}</span>{" "}
                                  <span className="text-slate-200">({ev.source_service})</span> — {ev.summary}
                                </div>
                                <Badge label={ev.data_classification} tone={originBadgeTone(ev.data_classification)} />
                              </div>
                            ))}
                          </div>
                        </div>
                      )}

                      {m.res.operational_response.recommended_actions.length > 0 && (
                        <div className="p-2.5 rounded bg-navy-900/70 border border-slate-800 space-y-1">
                          <div className="text-[11px] font-semibold text-amber-300">Recommended Next Steps (Administrator Approval Required)</div>
                          <ul className="list-disc pl-4 space-y-0.5 text-slate-300 text-[11px]">
                            {m.res.operational_response.recommended_actions.map((rec, ri) => (
                              <li key={ri}>
                                <strong className="uppercase">[{rec.priority}]</strong> {rec.action} — <span className="text-slate-400">{rec.reason}</span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </div>
                  )}

                  {findings.length > 0 && (
                    <div className="p-2.5 rounded bg-navy-900/70 border border-slate-800 space-y-1">
                      <div className="text-[11px] font-medium text-teal-300 flex items-center gap-1">
                        <CheckCircle2 className="w-3.5 h-3.5" /> Structured Key Findings
                      </div>
                      <ul className="list-disc pl-4 space-y-0.5 text-slate-300">
                        {findings.map((kf, fi) => (
                          <li key={fi}>{kf}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {tools.length > 0 && (
                    <div className="pt-2 border-t border-slate-800/80 space-y-1.5">
                      <div className="text-[11px] text-slate-400 flex items-center gap-1">
                        <Wrench className="w-3 h-3" /> Backend Tools Executed ({tools.length})
                      </div>
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-1.5">
                        {tools.map((t, i) => (
                          <div
                            key={i}
                            className="px-2.5 py-1.5 rounded bg-navy-900 border border-slate-700/80 text-[11px] space-y-0.5"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-mono text-teal-300">{t.tool_name}</span>
                              <Badge
                                label={t.status}
                                tone={t.status === "success" ? "emerald" : "rose"}
                              />
                            </div>
                            {t.summary && <div className="text-slate-400">{t.summary}</div>}
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {citations.length > 0 && (
                    <div className="pt-2 border-t border-slate-800/80 text-[11px] text-slate-400 space-y-1.5">
                      <div className="font-medium text-slate-300">Citations, Verification &amp; Timestamps:</div>
                      <div className="space-y-1">
                        {citations.map((c, i) => (
                          <div key={i} className="flex flex-wrap items-center gap-1.5">
                            <span className="text-slate-200">• {c.source}</span>
                            <Badge label={c.data_origin} tone={originBadgeTone(c.data_origin)} />
                            {c.verification_status && (
                              <Badge label={c.verification_status} tone="slate" />
                            )}
                            {c.timestamp && (
                              <span className="font-mono text-[10px] text-slate-400">[{c.timestamp}]</span>
                            )}
                            {c.note && <span>— {c.note}</span>}
                            {c.url && (
                              <a
                                href={c.url}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-0.5 text-teal-400 hover:text-teal-300 underline"
                              >
                                Source <ExternalLink className="w-2.5 h-2.5" />
                              </a>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {limitations.length > 0 && (
                    <div className="pt-2 border-t border-slate-800/80 text-[11px] text-amber-200/90 space-y-1">
                      <div className="font-medium flex items-center gap-1 text-amber-300">
                        <Info className="w-3 h-3" /> Explicit Limitations
                      </div>
                      <ul className="list-disc pl-4 space-y-0.5 text-slate-400">
                        {limitations.map((lim, li) => (
                          <li key={li}>{lim}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {followUps.length > 0 && (
                    <div className="pt-2 border-t border-slate-800/80 space-y-1.5">
                      <div className="text-[11px] text-slate-400 flex items-center gap-1">
                        <Sparkles className="w-3 h-3 text-teal-400" /> Context-Aware Follow-Up Questions
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {followUps.map((fq) => (
                          <button
                            key={fq}
                            type="button"
                            onClick={() => submitQuery(fq)}
                            disabled={loading}
                            className="text-[11px] px-2 py-1 rounded bg-navy-900 border border-slate-700 hover:border-teal-500 text-teal-200 transition"
                          >
                            {fq}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            );
          })
        )}

        {loading && (
          <div className="p-3 rounded-lg bg-navy-950 border border-teal-800/50 text-xs text-teal-200 flex items-center gap-2">
            <Bot className="w-4 h-4 animate-pulse text-teal-400" />
            <span>Executing multi-step backend research tools, checking freshness, and verifying citations...</span>
          </div>
        )}
      </div>

      {error && (
        <div
          role="alert"
          className="p-3 rounded-lg bg-rose-950/40 border border-rose-700 text-xs text-rose-200 flex items-center justify-between gap-2"
        >
          <span>{error}</span>
          {lastFailedQuery && (
            <button
              type="button"
              onClick={() => submitQuery(lastFailedQuery)}
              className="px-2.5 py-1 rounded bg-rose-800/70 hover:bg-rose-700 text-white text-[11px]"
            >
              Retry
            </button>
          )}
        </div>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          submitQuery(query);
        }}
        className="flex gap-2"
      >
        <input
          type="text"
          aria-label="AI Research Question"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Ask PROPHECY AI about Indian cities, valuations, forecasts, yields, source trust, or follow up..."
          className="flex-1 bg-navy-900 border border-slate-700 rounded-lg px-3.5 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-teal-500"
        />
        <button
          type="submit"
          disabled={loading || !query.trim()}
          className="px-4 py-2.5 rounded-lg bg-teal-600 hover:bg-teal-500 text-white text-xs font-medium flex items-center gap-1.5 disabled:opacity-50"
        >
          <Send className="w-3.5 h-3.5" /> {loading ? "Querying..." : "Ask Agent"}
        </button>
      </form>
    </div>
  );
};
