import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { MarketSurveillanceModule } from "./MarketSurveillanceModule";
import type { AuthUser, GeoHierarchy } from "../types/api";

const mockUser: AuthUser = {
  id: 1,
  email: "analyst@prophecyai.in",
  full_name: "Analyst",
  role: "analyst",
};

const mockGeo: GeoHierarchy = {
  states: [{ id: 1, name: "Uttar Pradesh", code: "UP", region: "North" }],
  cities: [
    {
      id: 1,
      state_id: 1,
      name: "Noida",
      tier: "Tier-1",
      region: "Delhi NCR",
      city_group: "Group A",
      latitude: 28.5355,
      longitude: 77.391,
      is_pilot: true,
      data_availability_status: "demonstration_data_only",
      data_coverage_score: 0.9,
      forecast_available: true,
    },
    {
      id: 2,
      state_id: 1,
      name: "Kochi",
      tier: "Tier-2",
      region: "South",
      city_group: "Group C",
      latitude: 9.9312,
      longitude: 76.2673,
      is_pilot: false,
      data_availability_status: "data_collection_pending",
      data_coverage_score: 0.0,
      forecast_available: false,
    },
  ],
  localities: [
    {
      id: 10,
      city_id: 1,
      name: "Sector 62",
      zone: "Central Noida",
      pin_code: "201309",
      latitude: 28.6279,
      longitude: 77.3649,
      data_availability_status: "demonstration_data_only",
      data_coverage_score: 0.9,
      median_price_sqft_inr: 7800,
    },
  ],
};

const mockAnomalies = {
  total: 1,
  summary: {
    market_shift: 1,
    data_quality: 0,
    open: 1,
    reviewed: 0,
    dismissed: 0,
    synthetic_count: 1,
    verified_count: 0,
  },
  timeline: [{ period: "2026-11", market_shift: 1, data_quality: 0, total: 1 }],
  items: [
    {
      id: 99,
      locality_id: 10,
      locality_name: "Sector 62",
      city_id: 1,
      city_name: "Noida",
      entity_type: "market_observation",
      anomaly_type: "unexpected_locality_price_shift",
      anomaly_category: "market_shift",
      severity: "high",
      detector_name: "ChangePointQoQThreshold",
      anomaly_score: 1.25,
      explanation: "Sector 62 registered a +10.2% QoQ shift on 2026-11-01.",
      evidence: { qoq_change_pct: 10.2, is_synthetic: true },
      is_synthetic: true,
      data_origin: "synthetic_demo",
      status: "open",
      detected_at: "2026-11-01T00:00:00Z",
    },
  ],
};

const mockIntel = {
  available: true,
  scope: "Noida",
  city_availability_status: "demonstration_data_only",
  has_sufficient_trend_history: true,
  locality_trends: [
    {
      locality_id: 10,
      locality_name: "Sector 62",
      city_name: "Noida",
      classification: "accelerating",
      months_observed: 42,
      latest_asking_psf: 7800,
      latest_registered_psf: 7100,
      latest_yoy_pct: 11.4,
      qoq_change_pct: 2.5,
      data_availability_status: "demonstration_data_only",
    },
  ],
  neighbour_divergences: [
    {
      locality_a: "Sector 62",
      city_a: "Noida",
      locality_b: "Sector 150",
      city_b: "Noida",
      distance_km: 14.2,
      psf_a: 7800,
      psf_b: 9800,
      price_gap_inr: -2000,
      price_gap_pct: -20.4,
      unusual_divergence: false,
      data_origin: "synthetic_demo",
    },
  ],
  infrastructure_intelligence: [
    {
      id: 1,
      name: "Aqua Line Metro Extension",
      city: "Noida",
      category: "metro",
      status: "under_construction",
      corridor_or_line: "Sector 62 – Noida Ext",
      expected_completion_year: 2027,
      distance_km: 2.1,
      within_radius: true,
      proximity_basis: "verified_haversine_coordinates",
      verification_status: "curated_public_reference",
      data_origin: "curated_public_reference",
      retrieved_at: "2026-12-01T00:00:00Z",
      source_url: "https://nmrcnoida.com/",
    },
  ],
  economic_indicators: [
    {
      indicator_name: "RBI Repo Rate",
      indicator_code: "RBI_REPO",
      geography: "India",
      period_date: "2026-10-01",
      value: 6.25,
      unit: "%",
      is_synthetic: true,
      data_origin: "synthetic_demo",
    },
  ],
  detector_validation: {
    validation_available: true,
    model_name: "Prophecy-Anomaly-Surveillance-v1",
    version: "v1.1.0",
    precision: 0.92,
    recall: 0.88,
    f1_score: 0.9,
    false_positive_rate: 0.01,
  },
  non_causation_disclosure:
    "Co-occurrence near infrastructure corridors does not establish direct causation.",
};

describe("MarketSurveillanceModule Milestone 7", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders anomalies, validation benchmark, infra non-causation disclosure, and acknowledges anomaly", async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/surveillance/anomalies/99") && init?.method === "PATCH") {
        return Promise.resolve({ ok: true, json: async () => ({ id: 99, status: "reviewed" }) } as Response);
      }
      if (url.includes("/surveillance/intelligence")) {
        return Promise.resolve({ ok: true, json: async () => mockIntel } as Response);
      }
      return Promise.resolve({ ok: true, json: async () => mockAnomalies } as Response);
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<MarketSurveillanceModule user={mockUser} geo={mockGeo} />);

    await waitFor(() => {
      expect(screen.getAllByText(/Sector 62 registered a \+10.2% QoQ shift/i).length).toBeGreaterThanOrEqual(1);
    });

    expect(screen.getByText(/P=0.92 R=0.88 FPR=0.01/i)).toBeInTheDocument();
    expect(screen.getByText("ACCELERATING")).toBeInTheDocument();
    expect(screen.getByText("Aqua Line Metro Extension")).toBeInTheDocument();
    expect(screen.getByText(/does not establish direct causation/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Acknowledge/i }));
    await waitFor(() => {
      expect(screen.getByText(/Anomaly #99 updated to 'reviewed'/i)).toBeInTheDocument();
    });
  });

  it("displays retry error alert cleanly when surveillance fetch fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve({ ok: false, status: 500, json: async () => ({ detail: "Surveillance error" }) } as Response))
    );

    render(<MarketSurveillanceModule user={mockUser} geo={mockGeo} />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/Surveillance error/i);
      expect(screen.getByRole("button", { name: /Retry/i })).toBeInTheDocument();
    });
  });
});
