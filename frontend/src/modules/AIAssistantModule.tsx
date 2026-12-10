import React, { useState } from "react";
import {
  Send,
  Bot,
  Wrench,
  ShieldCheck,
  AlertTriangle,
  ExternalLink,
  RotateCcw,
  Clock,
  Info,
  CheckCircle2,
} from "lucide-react";
import { apiFetch } from "../api/client";
import { Badge } from "../components/Badge";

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
  citations: Array<{
    source: string;
    data_origin: string;
    timestamp?: string | null;
    url?: string | null;
    note: string;
  }>;
  data_freshness: string;
  model_info?: Record<string, unknown> | null;
  limitations: string[];
  refusal_or_caution?: string | null;
  session_id: string;
  conversation_turn?: number;
  synthesis_mode?: string;
  active_context?: { cities?: string[]; localities?: string[] };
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
  { category: "Gating", text: "What is the forecast for Mumbai?" },
  { category: "Infra", text: "Which infrastructure developments affect Sector 150?" },
  { category: "Coverage", text: "Which cities currently have verified or demo data?" },
];

function originBadgeTone(origin: string): "amber" | "teal" | "emerald" | "slate" {
  const lower = (origin || "").toLowerCase();
  if (lower.includes("synthetic")) return "amber";
  if (lower.includes("curated") || lower.includes("verified")) return "teal";
  if (lower.includes("live") || lower.includes("official")) return "emerald";
  return "slate";
}

function synthesisLabel(mode?: string): { label: string; tone: "teal" | "emerald" | "rose" | "slate" } {
  if (mode === "llm_tool_grounded") return { label: "LLM + TOOL GROUNDED", tone: "emerald" };
  if (mode === "security_guardrail") return { label: "SECURITY GUARDRAIL", tone: "rose" };
  return { label: "DETERMINISTIC TOOL SYNTHESIS", tone: "teal" };
}

export const AIAssistantModule: React.FC = () => {
  const [query, setQuery] = useState("");
  const [sessionId, setSessionId] = useState<string | undefined>(undefined);
  const [messages, setMessages] = useState<Array<{ q: string; res: AgentResponse; askedAt: string }>>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastFailedQuery, setLastFailedQuery] = useState<string | null>(null);

  const latestContext = messages.length > 0 ? messages[messages.length - 1].res.active_context : undefined;
  const activeGeoTags = [
    ...(latestContext?.cities || []),
    ...(latestContext?.localities || []),
  ];

  const submitQuery = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed) return;
    setLoading(true);
    setError(null);
    setLastFailedQuery(null);
    try {
      const res = await apiFetch<AgentResponse>("/agent/query", {
        method: "POST",
        body: JSON.stringify({ query: trimmed, session_id: sessionId }),
      });
      setSessionId(res.session_id);
      setMessages((prev) => [
        ...prev,
        { q: trimmed, res, askedAt: new Date().toLocaleTimeString() },
      ]);
      setQuery("");
    } catch (e) {
      setError((e as Error).message || "Failed to contact AI Research Assistant backend.");
      setLastFailedQuery(trimmed);
    } finally {
      setLoading(false);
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

      {/* Suggested Research Prompts */}
      <div className="space-y-1.5">
        <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
          Suggested Research Prompts
        </div>
        <div className="flex flex-wrap gap-2">
          {SUGGESTED_PROMPTS.map((p) => (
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
      <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 min-h-[380px] max-h-[580px] overflow-y-auto space-y-5">
        {messages.length === 0 && !loading ? (
          <div className="text-center py-14 text-xs text-slate-400 space-y-2.5 max-w-xl mx-auto">
            <Bot className="w-9 h-9 text-teal-400 mx-auto" />
            <div className="text-sm font-medium text-slate-200">
              Ask about Indian cities, locality trends, valuations, forecasts, or infrastructure
            </div>
            <p className="text-[11px] text-slate-400 leading-relaxed">
              Every response invokes allowlisted FastAPI &amp; ML tools, enforces anti-injection filters, separates{" "}
              <span className="text-amber-300">synthetic_demo</span> series from curated references, and refuses
              unsupported cities or autonomous property transactions. Follow-up questions automatically inherit your active session geography.
            </p>
          </div>
        ) : (
          messages.map((m, idx) => {
            const synth = synthesisLabel(m.res.synthesis_mode);
            const tools = m.res.tools_executed || [];
            const citations = m.res.citations || [];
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

                  {m.res.refusal_or_caution && (
                    <div
                      role="alert"
                      className="p-2.5 rounded bg-rose-950/40 border border-rose-700/70 text-rose-200 flex items-start gap-2"
                    >
                      <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
                      <span>{m.res.refusal_or_caution}</span>
                    </div>
                  )}

                  <div className="whitespace-pre-line text-slate-200 leading-relaxed">
                    {m.res.answer_markdown}
                  </div>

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
                      <div className="font-medium text-slate-300">Citations, Origin &amp; Timestamps:</div>
                      <div className="space-y-1">
                        {citations.map((c, i) => (
                          <div key={i} className="flex flex-wrap items-center gap-1.5">
                            <span className="text-slate-200">• {c.source}</span>
                            <Badge label={c.data_origin} tone={originBadgeTone(c.data_origin)} />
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
                </div>
              </div>
            );
          })
        )}

        {loading && (
          <div className="p-3 rounded-lg bg-navy-950 border border-teal-800/50 text-xs text-teal-200 flex items-center gap-2">
            <Bot className="w-4 h-4 animate-pulse text-teal-400" />
            <span>Executing validated backend tools, checking freshness, and verifying citations...</span>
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
          placeholder="Ask PROPHECY AI about Indian cities, valuations, forecasts, comparisons, or follow up..."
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
