import React, { useState } from "react";
import { Send, Bot, Wrench, ShieldCheck } from "lucide-react";
import { apiFetch } from "../api/client";
import { Badge } from "../components/Badge";

interface AgentResponse {
  intent: string;
  answer_markdown: string;
  key_findings: string[];
  tools_executed: Array<{ tool_name: string; arguments: Record<string, unknown>; status: string; summary: string }>;
  citations: Array<{ source: string; data_origin: string; timestamp?: string; url?: string; note: string }>;
  data_freshness: string;
  model_info?: Record<string, unknown> | null;
  limitations: string[];
  refusal_or_caution?: string | null;
  session_id: string;
}

const SAMPLE_PROMPTS = [
  "What is happening in the Noida real-estate market?",
  "Compare Sector 62 and Sector 150",
  "What is the estimated value of a 3 BHK 1600 sqft apartment in Dwarka?",
  "How reliable is the 12 month forecast for Gurugram?",
  "Which infrastructure developments affect Sector 150?",
];

export const AIAssistantModule: React.FC = () => {
  const [query, setQuery] = useState("");
  const [sessionId, setSessionId] = useState<string | undefined>(undefined);
  const [messages, setMessages] = useState<Array<{ q: string; res: AgentResponse }>>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submitQuery = async (text: string) => {
    if (!text.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<AgentResponse>("/agent/query", {
        method: "POST",
        body: JSON.stringify({ query: text, session_id: sessionId }),
      });
      setSessionId(res.session_id);
      setMessages((prev) => [...prev, { q: text, res }]);
      setQuery("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold text-slate-50">AI Research Assistant</h1>
          <p className="text-xs text-slate-400">
            Evidence-grounded orchestrator executing 10 verified backend tools with strict citation & limitation checks
          </p>
        </div>
        <Badge label="TOOL-GROUNDED • ZERO HALLUCINATION MODE" tone="teal" />
      </div>

      <div className="flex flex-wrap gap-2">
        {SAMPLE_PROMPTS.map((p) => (
          <button
            key={p}
            onClick={() => submitQuery(p)}
            disabled={loading}
            className="text-xs px-2.5 py-1.5 rounded bg-navy-900 border border-slate-700 hover:border-teal-500 text-slate-300 transition"
          >
            {p}
          </button>
        ))}
      </div>

      <div className="bg-navy-900 border border-slate-800 rounded-lg p-4 min-h-[380px] max-h-[540px] overflow-y-auto space-y-5">
        {messages.length === 0 ? (
          <div className="text-center py-16 text-xs text-slate-400 space-y-2">
            <Bot className="w-8 h-8 text-teal-400 mx-auto" />
            <div>Ask any Indian real-estate research question or select a prompt above.</div>
            <div className="text-[11px] text-slate-500">All numbers are fetched dynamically from FastAPI & ML engines.</div>
          </div>
        ) : (
          messages.map((m, idx) => (
            <div key={idx} className="space-y-3 border-b border-slate-800/80 pb-4 last:border-0">
              <div className="bg-navy-800/70 border border-slate-700 rounded-lg px-3.5 py-2 text-xs text-slate-100 font-medium">
                {m.q}
              </div>

              <div className="bg-navy-950 border border-slate-800 rounded-lg p-3.5 text-xs space-y-3">
                <div className="flex items-center justify-between flex-wrap gap-2">
                  <div className="flex items-center gap-2">
                    <ShieldCheck className="w-4 h-4 text-teal-400" />
                    <span className="font-semibold text-teal-300">Intent: {m.res.intent}</span>
                  </div>
                  <span className="text-[11px] text-slate-400">{m.res.data_freshness}</span>
                </div>

                {m.res.refusal_or_caution && (
                  <div className="p-2 rounded bg-rose-950/40 border border-rose-700 text-rose-200">
                    {m.res.refusal_or_caution}
                  </div>
                )}

                <div className="whitespace-pre-line text-slate-200 leading-relaxed">{m.res.answer_markdown}</div>

                {m.res.tools_executed.length > 0 && (
                  <div className="pt-2 border-t border-slate-800/80">
                    <div className="text-[11px] text-slate-400 flex items-center gap-1 mb-1.5">
                      <Wrench className="w-3 h-3" /> Backend Tools Executed
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {m.res.tools_executed.map((t, i) => (
                        <span key={i} className="px-2 py-0.5 rounded bg-navy-900 border border-slate-700 font-mono text-[11px] text-slate-300">
                          {t.tool_name}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {m.res.citations.length > 0 && (
                  <div className="text-[11px] text-slate-400 space-y-1">
                    <div className="font-medium text-slate-300">Citations & Provenance:</div>
                    {m.res.citations.map((c, i) => (
                      <div key={i}>• {c.source} [{c.data_origin}] — {c.note}</div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ))
        )}
      </div>

      {error && <div className="text-xs text-rose-300">{error}</div>}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          submitQuery(query);
        }}
        className="flex gap-2"
      >
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Ask PROPHECY AI about Delhi NCR trends, property valuation, forecasts, or infrastructure..."
          className="flex-1 bg-navy-900 border border-slate-700 rounded-lg px-3.5 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-teal-500"
        />
        <button
          type="submit"
          disabled={loading}
          className="px-4 py-2.5 rounded-lg bg-teal-600 hover:bg-teal-500 text-white text-xs font-medium flex items-center gap-1.5 disabled:opacity-50"
        >
          <Send className="w-3.5 h-3.5" /> {loading ? "Querying..." : "Ask Agent"}
        </button>
      </form>
    </div>
  );
};
