import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import App from "./App";

describe("PROPHECY AI Dashboard Navigation", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.includes("/market/states")) {
          return {
            ok: true,
            json: async () => ({ states: [], cities: [], localities: [] }),
          };
        }
        if (url.includes("/market/overview")) {
          return {
            ok: true,
            json: async () => ({
              kpis: {
                tracked_localities: 23,
                pilot_ncr_localities: 19,
                verified_live_sources: 0,
                configured_sources_total: 2,
                registered_external_connectors: 8,
                active_alerts: 1,
                unread_notifications: 1,
                latest_data_collection_at: "2026-12-10T00:00:00Z",
                demonstration_mode: true,
              },
              national_indicators: [],
              city_indices: [],
              historical_trend: [],
              recent_observations: [],
              recent_ai_summaries: [],
            }),
          };
        }
        return { ok: true, json: async () => ({ items: [], alerts: [], notifications: [], models: [], sources: [], inventory: {}, recent_ingestion_runs: [], quarantined_records: [] }) };
      })
    );
  });

  it("renders all 12 navigation modules and switches views", async () => {
    render(<App />);
    const expectedTabs = [
      "Overview",
      "Market Intelligence",
      "Price Forecasting",
      "Property Valuation",
      "Locality Explorer",
      "Market Surveillance",
      "News & Infrastructure",
      "AI Research Assistant",
      "Alerts & Notifications",
      "Data Reliability",
      "Model Performance",
      "Settings",
    ];
    for (const tab of expectedTabs) {
      expect(screen.getByRole("button", { name: tab })).toBeInTheDocument();
    }

    fireEvent.click(screen.getByRole("button", { name: "Property Valuation" }));
    expect(await screen.findByText(/Property Valuation \(Engine A\)/i, {}, { timeout: 4000 })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "AI Research Assistant" }));
    expect(await screen.findByText(/Evidence-grounded orchestrator/i, {}, { timeout: 4000 })).toBeInTheDocument();
  });
});
