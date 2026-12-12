import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { getStoredToken, setStoredAuth } from "../api/client";
import { AIAssistantModule } from "./AIAssistantModule";
import { MarketSimulationModule } from "./MarketSimulationModule";
import type { GeoHierarchy } from "../types/api";

const GEO_MOCK: GeoHierarchy = {
  states: [{ id: 1, name: "Uttar Pradesh", code: "UP", region: "North", is_union_territory: false }],
  cities: [
    {
      id: 2,
      name: "Noida",
      state_id: 1,
      state_name: "Uttar Pradesh",
      state_code: "UP",
      region: "North",
      city_group: "group_a_ncr",
      tier: "Tier-1",
      latitude: 28.5355,
      longitude: 77.391,
      data_availability_status: "demonstration_data_only",
      data_coverage_score: 0.9,
      real_data_coverage_score: 0,
      forecast_available: true,
      nhb_residex_covered: true,
      rbi_hpi_covered: false,
      smart_city: false,
      is_pilot: true,
      locality_count: 1,
    },
  ],
  localities: [
    {
      id: 10,
      name: "Sector 62",
      city_id: 2,
      zone: "Noida North",
      pin_code: "201309",
      latitude: 28.6279,
      longitude: 77.3649,
      data_availability_status: "demonstration_data_only",
      data_coverage_score: 0.9,
      median_price_sqft_inr: 9200,
    },
  ],
};

describe("Phase H1.1 Client Auth & PDF Authorization Security", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    localStorage.clear();
  });

  it("opens Sign In modal with empty email/password fields, stores token in prophecy_access_token, and clears on logout", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, _init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/auth/login")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            access_token: "test-jwt-h1-token",
            user: { id: 9, email: "user@example.in", full_name: "Test User", role: "analyst" },
          }),
        };
      }
      return { ok: true, status: 200, json: async () => ({ states: [], cities: [], localities: [] }) };
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: /Sign In/i }));

    const emailInput = screen.getByLabelText("Email") as HTMLInputElement;
    const passwordInput = screen.getByLabelText("Password") as HTMLInputElement;
    expect(emailInput.value).toBe("");
    expect(passwordInput.value).toBe("");
    expect(screen.queryByRole("button", { name: /Use Demo Analyst/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Use Demo Admin/i })).not.toBeInTheDocument();

    fireEvent.change(emailInput, { target: { value: "user@example.in" } });
    fireEvent.change(passwordInput, { target: { value: "StrongPass!2026" } });
    fireEvent.click(screen.getByRole("button", { name: /Authenticate/i }));

    await waitFor(() => {
      expect(getStoredToken()).toBe("test-jwt-h1-token");
    });
    expect(localStorage.getItem("prophecy_token")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: /Sign Out/i }));
    expect(getStoredToken()).toBeNull();
  });

  it("sends Authorization Bearer token from prophecy_access_token on AI Assistant PDF export and clears stale token on 401", async () => {
    setStoredAuth("valid-h1-pdf-jwt", { id: 1, email: "analyst@example.in", full_name: "Analyst", role: "analyst" });
    const origCreate = URL.createObjectURL;
    const origRevoke = URL.revokeObjectURL;
    (URL as unknown as Record<string, unknown>).createObjectURL = vi.fn(() => "blob:mock-url");
    (URL as unknown as Record<string, unknown>).revokeObjectURL = vi.fn();
    try {

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/agent/reports/export-pdf")) {
        const hdrs = (init?.headers || {}) as Record<string, string>;
        if (hdrs["Authorization"] === "Bearer valid-h1-pdf-jwt") {
          return { ok: true, status: 200, blob: async () => new Blob(["%PDF-1.4"], { type: "application/pdf" }) };
        }
        return { ok: false, status: 401, json: async () => ({ detail: "Authentication credentials required." }) };
      }
      if (url.includes("/agent/history")) return { ok: true, status: 200, json: async () => ({ items: [] }) };
      if (url.includes("/workspace/reports")) return { ok: true, status: 200, json: async () => ({ items: [] }) };
      return { ok: true, status: 200, json: async () => GEO_MOCK };
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<AIAssistantModule geo={GEO_MOCK} user={{ id: 1, email: "analyst@example.in", full_name: "Analyst", role: "analyst" }} />);
    fireEvent.click(screen.getByRole("button", { name: /Research Reports & PDF/i }));
    fireEvent.click(screen.getByRole("button", { name: /Export PDF/i }));

    await waitFor(() => {
      const pdfCall = fetchMock.mock.calls.find((c) => String(c[0]).includes("/agent/reports/export-pdf"));
      expect(pdfCall).toBeTruthy();
      expect((pdfCall?.[1]?.headers as Record<string, string>)["Authorization"]).toBe("Bearer valid-h1-pdf-jwt");
    });

    // Simulate expired token -> 401 clears stored token without leaking JWT in alert
    setStoredAuth("expired-secret-jwt", { id: 1, email: "analyst@example.in", full_name: "Analyst", role: "analyst" });
    fetchMock.mockImplementationOnce(async () => ({
      ok: false,
      status: 401,
      json: async () => ({ detail: "Invalid or expired credentials." }),
    }));
    fireEvent.click(screen.getByRole("button", { name: /Export PDF/i }));
    await waitFor(() => {
      expect(getStoredToken()).toBeNull();
    });
    expect(screen.getByText(/Invalid or expired credentials/i)).toBeInTheDocument();
    expect(screen.queryByText(/expired-secret-jwt/)).not.toBeInTheDocument();

    } finally {
      (URL as unknown as Record<string, unknown>).createObjectURL = origCreate;
      (URL as unknown as Record<string, unknown>).revokeObjectURL = origRevoke;
    }
  });

  it("sends Authorization Bearer token from prophecy_access_token on Market Simulation scenario PDF export", async () => {
    setStoredAuth("sim-pdf-jwt-999", { id: 1, email: "analyst@example.in", full_name: "Analyst", role: "analyst" });
    const origCreate = URL.createObjectURL;
    const origRevoke = URL.revokeObjectURL;
    (URL as unknown as Record<string, unknown>).createObjectURL = vi.fn(() => "blob:mock-sim");
    (URL as unknown as Record<string, unknown>).revokeObjectURL = vi.fn();
    try {

    const fetchMock = vi.fn(async (input: RequestInfo | URL, _init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/simulation/scenarios")) return { ok: true, status: 200, json: async () => ({ items: [] }) };
      if (url.includes("/simulation/run")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            city: { id: 2, name: "Noida" },
            locality: null,
            horizon_months: 12,
            is_hypothetical_simulation: true,
            is_synthetic_baseline: true,
            data_origin: "synthetic_demo",
            data_freshness: "2026-12-01",
            scenarios: [
              {
                scenario_key: "custom",
                label: "Custom",
                price_adjustment_pct: 2.5,
                baseline_psf_inr: 9000,
                projected_psf_inr: 9225,
                absolute_psf_delta_inr: 225,
                gross_rental_yield_pct: null,
                rental_yield_available: false,
                monthly_cash_flow_inr: null,
                demand_supply_regime: "balanced",
              },
            ],
            sensitivity: [],
            geospatial_points: [],
            limitations: [],
          }),
        };
      }
      if (url.includes("/agent/reports/export-pdf")) {
        return { ok: true, status: 200, blob: async () => new Blob(["%PDF-1.4"], { type: "application/pdf" }) };
      }
      return { ok: true, status: 200, json: async () => GEO_MOCK };
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<MarketSimulationModule geo={GEO_MOCK} initialStateId={1} initialCityId={2} user={{ id: 1, email: "analyst@example.in", full_name: "Analyst", role: "analyst" }} />);
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Export Hypothetical Scenario PDF/i })).toBeEnabled();
    });
    fireEvent.click(screen.getByRole("button", { name: /Export Hypothetical Scenario PDF/i }));

    await waitFor(() => {
      const pdfCall = fetchMock.mock.calls.find((c) => String(c[0]).includes("/agent/reports/export-pdf"));
      expect(pdfCall).toBeTruthy();
      expect((pdfCall?.[1]?.headers as Record<string, string>)["Authorization"]).toBe("Bearer sim-pdf-jwt-999");
    });

    } finally {
      (URL as unknown as Record<string, unknown>).createObjectURL = origCreate;
      (URL as unknown as Record<string, unknown>).revokeObjectURL = origRevoke;
    }
  });
});
