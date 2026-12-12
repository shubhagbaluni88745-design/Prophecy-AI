import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { AIAssistantModule } from "./AIAssistantModule";
import type { AuthUser } from "../types/api";

const ADMIN_USER: AuthUser = {
  id: 1,
  email: "admin@prophecy.ai",
  full_name: "Admin User",
  role: "admin",
};

describe("Phase A3 Operational Intelligence UI in AIAssistantModule", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("runs operational investigation, renders severity/evidence/recommendations/offline fallback, history & report", async () => {
    const fetchMock = vi.fn(async (url: string) => {
      const u = String(url);
      if (u.includes("/agent/operational/investigate")) {
        return {
          ok: true,
          json: async () => ({
            investigation_type: "data_source_unavailable",
            summary: "2 external data sources remain unavailable in adapter_only mode.",
            severity: "warning",
            findings: [
              {
                finding_id: "F-SRC-1",
                category: "unavailable",
                statement: "RBI DBIE and NHB RESIDEX are adapter_only (0 live verified).",
                evidence_id: "EV-SRC-REG",
                data_classification: "unavailable_external_source",
              },
            ],
            evidence: [
              {
                evidence_id: "EV-SRC-REG",
                source_service: "DataSourceRegistry",
                record_id: "sources:8",
                observation_timestamp: "2026-12-12T08:55:00Z",
                data_classification: "unavailable_external_source",
                evidence_status: "unavailable",
                summary: "verified_live=0, unavailable_or_adapter=6",
              },
            ],
            interpretation: "Adapter-only sources require bulk workbooks before live ingestion.",
            confidence: "moderate",
            limitations: ["External LLM provider is not configured; deterministic backend diagnostics returned."],
            recommended_actions: [
              {
                action: "Supply verified RBI/NHB exports with Admin approval.",
                priority: "high",
                requires_human_approval: true,
                reason: "Admin action required.",
              },
            ],
            requires_human_review: true,
            read_only_enforced: true,
            historical_vs_current_note: "Live evidence snapshot queried at 2026-12-12T08:55:00Z.",
            tools_executed: [
              { tool_name: "get_data_source_health", arguments: {}, status: "success", summary: "Checked sources." },
            ],
            synthesis_mode: "deterministic_ops_synthesis",
            llm_status: "not_configured",
            session_id: "ops-sess-1234",
            conversation_turn: 1,
            generated_at: "2026-12-12T08:55:00Z",
          }),
        };
      }
      if (u.includes("/agent/reports/generate")) {
        return {
          ok: true,
          json: async () => ({
            report_id: "opsrep01",
            report_type: "operational_health",
            title: "PROPHECY AI — Operational Health Report (Platform Operations (last_24h))",
            generated_at: "2026-12-12T08:56:00Z",
            generated_by: "ad***@prophecy.ai",
            scope: {
              city: "India",
              state: "",
              locality: null,
              property_category: "apartment",
              property_segment: "residential",
              data_availability_status: "verified_system_telemetry",
            },
            executive_summary: "Operational Health Report (last_24h): Scheduler active, 0 failed events.",
            key_findings: [{ text: "Scheduler active.", fact_type: "verified_system_telemetry" }],
            metrics_table: [{ metric: "Job Executions", value: 5, unit: "runs", origin: "verified_system_telemetry", period: "last_24h" }],
            chart_series: [],
            sources_and_timestamps: [],
            methodology_and_assumptions: ["Read-only telemetry synthesis"],
            model_info: null,
            limitations_and_disclosures: ["External sources unconfigured."],
          }),
        };
      }
      if (u.includes("/agent/history")) {
        return {
          ok: true,
          json: async () => ({
            items: [
              {
                id: 1,
                session_id: "ops-sess-1234",
                user_query: "Which data sources are currently unavailable?",
                intent: "ops:data_source_unavailable",
                data_freshness: "Live snapshot",
                created_at: "2026-12-12T08:55:00Z",
              },
            ],
          }),
        };
      }
      if (u.includes("/workspace/reports")) {
        return { ok: true, json: async () => ({ items: [] }) };
      }
      return { ok: true, json: async () => ({ states: [], cities: [], localities: [] }) };
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<AIAssistantModule user={ADMIN_USER} />);

    // Switch to Operational Intelligence Mode
    fireEvent.click(screen.getByRole("button", { name: /Operational Intelligence Mode/i }));
    expect(screen.getByText(/READ-ONLY • ADMIN APPROVAL REQUIRED/i)).toBeInTheDocument();

    // Click suggested operational diagnostic prompt
    fireEvent.click(screen.getByText(/Which data sources are currently unavailable\?/i));

    expect(await screen.findByText(/SEVERITY: WARNING/i)).toBeInTheDocument();
    expect(screen.getByText("EV-SRC-REG")).toBeInTheDocument();
    expect(screen.getByText(/not_configured/i)).toBeInTheDocument();
    expect(screen.getByText(/Supply verified RBI\/NHB exports/i)).toBeInTheDocument();

    // Open History drawer
    fireEvent.click(screen.getByRole("button", { name: /Research History/i }));
    expect(await screen.findByText(/ops:data_source_unavailable/i)).toBeInTheDocument();

    // Generate Operational Health Report
    fireEvent.click(screen.getByRole("button", { name: /Generate Operational Health Report/i }));
    const genBtn = await screen.findByRole("button", { name: /^Generate Report$/i });
    fireEvent.click(genBtn);
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/agent/reports/generate"),
        expect.anything()
      );
    });
    expect(await screen.findByText(/Operational Health Report \(last_24h\)/i)).toBeInTheDocument();
  });

  it("surfaces API authorization failure cleanly in Operational Intelligence mode", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => ({
        ok: false,
        status: 403,
        json: async () => ({ detail: "Role 'viewer' lacks permission for Operational Intelligence." }),
      }))
    );

    render(<AIAssistantModule user={{ id: 2, email: "viewer@prophecy.ai", full_name: "Viewer", role: "viewer" }} />);
    fireEvent.click(screen.getByRole("button", { name: /Operational Intelligence Mode/i }));
    fireEvent.change(screen.getByLabelText("AI Research Question"), { target: { value: "Check health" } });
    fireEvent.click(screen.getByRole("button", { name: /Ask Agent/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/lacks permission for Operational Intelligence/i);
    });
  });
});
