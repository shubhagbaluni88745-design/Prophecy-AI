import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AIAssistantModule } from "./AIAssistantModule";
import { GeoHierarchy } from "../types/api";

const geoMock: GeoHierarchy = {
  states: [{ id: 1, name: "Uttar Pradesh", code: "UP", region: "North India" }],
  cities: [
    {
      id: 2,
      name: "Noida",
      state_id: 1,
      state_name: "Uttar Pradesh",
      region: "Delhi NCR",
      tier: "Tier 1",
      latitude: 28.5355,
      longitude: 77.391,
      locality_count: 1,
      data_availability_status: "demonstration_data_only",
      data_coverage_score: 0.78,
      is_pilot: true,
      boundary_geojson: null,
    },
  ],
  localities: [
    {
      id: 10,
      city_id: 2,
      name: "Sector 150",
      zone: "Expressway",
      pin_code: "201310",
      latitude: 28.43,
      longitude: 77.48,
      data_availability_status: "demonstration_data_only",
      data_coverage_score: 0.78,
      median_price_sqft_inr: 9200,
    },
  ],
};

const phase5TurnMock = {
  intent: "investment_and_rental_yield",
  answer_markdown: "### PROPHECY AI Analysis\n- Rental yield missing without user rent.",
  key_findings: ["Verified/Asking Rental Feed: Unavailable (0 feeds)."],
  tools_executed: [
    { tool_name: "check_data_freshness", arguments: {}, status: "success", summary: "Checked 8 sources." },
    { tool_name: "analyze_investment_yield", arguments: { locality_name: "Sector 150" }, status: "success", summary: "Retrieved locality context." },
  ],
  research_steps: [
    { step: 1, title: "Source Freshness Check", tool: "check_data_freshness", status: "success", detail: "Checked 8 sources." },
    { step: 2, title: "Analyze Investment Yield", tool: "analyze_investment_yield", status: "success", detail: "Retrieved context." },
  ],
  citations: [
    {
      source: "Synthetic Demo Dataset",
      data_origin: "synthetic_demo",
      verification_status: "synthetic_baseline",
      timestamp: "2026-04-10T10:00:00Z",
      note: "Pilot demonstration dataset",
    },
  ],
  source_discrepancies: ["Asking quotes diverge from registered deeds by +11.2%."],
  data_freshness: "Latest collected: 2026-04-10T10:00:00Z | Period: 2026-03-01 (synthetic_demo)",
  limitations: ["No verified rental feed integrated."],
  clarification_needed: "Provide expected monthly rent and purchase price to calculate yields.",
  suggested_follow_ups: ["How reliable is the 12 month forecast for Noida?"],
  session_id: "sess-phase5",
  conversation_turn: 1,
  synthesis_mode: "deterministic_evidence_synthesis",
  active_context: { cities: ["Noida"], localities: ["Sector 150"] },
};

const reportMock = {
  report_id: "rep-123",
  report_type: "city_market",
  title: "PROPHECY AI — City Market Report (Noida)",
  generated_at: "2026-12-10T12:00:00Z",
  generated_by: "an***@prophecy.ai",
  scope: { city: "Noida", state: "Uttar Pradesh", locality: null, property_category: "apartment", property_segment: "residential", data_availability_status: "demonstration_data_only" },
  executive_summary: "City Market Report for Noida separating asking and registered series.",
  key_findings: [{ text: "Latest Asking Median: ₹9,200/sqft.", fact_type: "observation_synthetic" }],
  metrics_table: [],
  chart_series: [{ label: "2026-03", primary_value: 9200, secondary_value: 8100, series_a: "Asking PSF" }],
  sources_and_timestamps: [],
  methodology_and_assumptions: ["Separates asking and registered deeds."],
  model_info: null,
  limitations_and_disclosures: ["Uses synthetic_demo pilot dataset."],
};

describe("AIAssistantModule Phase 5 Enhancements", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders multi-step research workflow, source discrepancies, clarification prompt, follow-ups, and report preview", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: RequestInfo | URL) => {
        const s = String(url);
        if (s.includes("/agent/query")) {
          return { ok: true, json: async () => phase5TurnMock } as Response;
        }
        if (s.includes("/agent/reports/generate")) {
          return { ok: true, json: async () => reportMock } as Response;
        }
        return { ok: true, json: async () => ({ items: [] }) } as Response;
      })
    );

    render(
      <AIAssistantModule
        user={{ id: 1, email: "analyst@prophecy.ai", full_name: "Analyst", role: "analyst" }}
        geo={geoMock}
      />
    );

    fireEvent.click(screen.getByText("What is the rental yield and historical appreciation in Noida Sector 150?"));

    await waitFor(() => {
      expect(screen.getByText(/1\. Source Freshness Check/i)).toBeInTheDocument();
      expect(screen.getByText(/2\. Analyze Investment Yield/i)).toBeInTheDocument();
    });

    expect(screen.getByText(/Source & Metric Discrepancies Detected/i)).toBeInTheDocument();
    expect(screen.getByText(/Clarification Needed:/i)).toBeInTheDocument();
    expect(screen.getByText("synthetic_baseline")).toBeInTheDocument();
    expect(screen.getByText("How reliable is the 12 month forecast for Noida?")).toBeInTheDocument();

    // Open Research Reports & PDF panel and generate structured report
    fireEvent.click(screen.getByRole("button", { name: /Research Reports & PDF/i }));
    fireEvent.click(screen.getByRole("button", { name: "Generate Report" }));

    await waitFor(() => {
      expect(screen.getByText("PROPHECY AI — City Market Report (Noida)")).toBeInTheDocument();
      expect(screen.getByText("observation_synthetic")).toBeInTheDocument();
    });
  });
});
