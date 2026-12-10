import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { AIAssistantModule } from "./AIAssistantModule";

const mockTurn1 = {
  intent: "compare_geographies",
  answer_markdown: "### PROPHECY AI Analysis (Compare Geographies)\n- Noida vs Gurugram",
  key_findings: [
    "Noida (Noida, demonstration_data_only): Asking ₹8,900/sqft, Registered ₹8,200/sqft.",
    "Gurugram (Gurugram, demonstration_data_only): Asking ₹12,500/sqft, Registered ₹11,600/sqft.",
  ],
  tools_executed: [
    { tool_name: "check_data_freshness", arguments: {}, status: "success", summary: "Checked 7 sources." },
    {
      tool_name: "compare_geographies",
      arguments: { entity_a: "Noida", entity_b: "Gurugram" },
      status: "success",
      summary: "Compared Noida vs Gurugram.",
    },
  ],
  citations: [
    {
      source: "PROPHECY Market Series — Noida",
      data_origin: "synthetic_demo",
      timestamp: "2026-12-01",
      url: "https://data.rbi.org.in/",
      note: "Pilot demonstration dataset.",
    },
  ],
  data_freshness: "Latest collected: 2026-12-10T10:00:00Z | Period: 2026-12-01 (synthetic_demo)",
  limitations: ["Coverage uses synthetic_demo NCR baselines."],
  refusal_or_caution: null,
  session_id: "sess-abc12345",
  conversation_turn: 1,
  synthesis_mode: "deterministic_evidence_synthesis",
  active_context: { cities: ["Noida", "Gurugram"], localities: [] },
};

const mockTurn2 = {
  ...mockTurn1,
  intent: "market_forecast_and_reliability",
  answer_markdown: "### PROPHECY AI Analysis (Market Forecast And Reliability)",
  key_findings: ["Forecast withheld: Mumbai has insufficient history (8m / 18m required)."],
  refusal_or_caution: "Horizon 12m requires at least 18 monthly observations; only 8 validated months exist.",
  conversation_turn: 2,
};

describe("AIAssistantModule Milestone 6", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders suggested questions, executes grounded query, preserves session_id on follow-up, and shows citations/timestamps", async () => {
    const fetchMock = vi.fn((_input: RequestInfo | URL, init?: RequestInit) => {
      const bodyStr = String(init?.body || "");
      const payload = bodyStr ? JSON.parse(bodyStr) : {};
      if (payload.session_id === "sess-abc12345") {
        return Promise.resolve({ ok: true, json: async () => mockTurn2 } as Response);
      }
      return Promise.resolve({ ok: true, json: async () => mockTurn1 } as Response);
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<AIAssistantModule />);

    expect(screen.getByText("Compare Noida and Gurugram")).toBeInTheDocument();
    expect(screen.getByText("What is the forecast for Mumbai?")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Compare Noida and Gurugram"));

    await waitFor(() => {
      expect(screen.getByText(/Intent: compare_geographies/i)).toBeInTheDocument();
    });

    expect(screen.getByText("DETERMINISTIC TOOL SYNTHESIS")).toBeInTheDocument();
    expect(screen.getByText("compare_geographies")).toBeInTheDocument();
    expect(screen.getByText(/PROPHECY Market Series — Noida/)).toBeInTheDocument();
    expect(screen.getByText("[2026-12-01]")).toBeInTheDocument();
    expect(screen.getByText("Context: Noida, Gurugram")).toBeInTheDocument();

    // Submit follow-up and check session_id is carried forward
    const input = screen.getByLabelText("AI Research Question");
    fireEvent.change(input, { target: { value: "What about Mumbai forecast?" } });
    fireEvent.click(screen.getByRole("button", { name: /Ask Agent/i }));

    await waitFor(() => {
      expect(screen.getByText(/Forecast withheld: Mumbai/i)).toBeInTheDocument();
    });

    const secondCallBody = JSON.parse(String(fetchMock.mock.calls[1][1]?.body));
    expect(secondCallBody.session_id).toBe("sess-abc12345");

    // Reset session restores empty state cleanly
    fireEvent.click(screen.getByRole("button", { name: /New Session/i }));
    expect(screen.getByText(/Ask about Indian cities, locality trends/i)).toBeInTheDocument();
  });

  it("displays an error alert with retry when backend fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve({ ok: false, status: 500, json: async () => ({ detail: "Backend error" }) } as Response))
    );

    render(<AIAssistantModule />);

    const input = screen.getByLabelText("AI Research Question");
    fireEvent.change(input, { target: { value: "What is happening in Noida?" } });
    fireEvent.click(screen.getByRole("button", { name: /Ask Agent/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/Backend error/i);
      expect(screen.getByRole("button", { name: /Retry/i })).toBeInTheDocument();
    });
  });
});
