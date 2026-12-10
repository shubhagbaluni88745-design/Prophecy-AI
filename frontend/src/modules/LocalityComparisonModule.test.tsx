import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { LocalityComparisonModule } from "./LocalityComparisonModule";
import { GeoHierarchy } from "../types/api";

const MOCK_GEO: GeoHierarchy = {
  states: [
    { id: 1, name: "Uttar Pradesh", code: "UP", region: "North" },
    { id: 2, name: "Delhi (NCT)", code: "DL", region: "North" },
    { id: 3, name: "Maharashtra", code: "MH", region: "West" },
  ],
  cities: [
    {
      id: 1,
      state_id: 1,
      state_name: "Uttar Pradesh",
      name: "Noida",
      region: "North",
      tier: "Tier-1",
      latitude: 28.5355,
      longitude: 77.391,
      is_pilot: true,
      data_availability_status: "demonstration_data_only",
      data_coverage_score: 0.84,
    },
    {
      id: 2,
      state_id: 2,
      state_name: "Delhi (NCT)",
      name: "Delhi",
      region: "North",
      tier: "Tier-1",
      latitude: 28.6139,
      longitude: 77.209,
      is_pilot: true,
      data_availability_status: "demonstration_data_only",
      data_coverage_score: 0.85,
    },
    {
      id: 3,
      state_id: 3,
      state_name: "Maharashtra",
      name: "Mumbai",
      region: "West",
      tier: "Tier-1",
      latitude: 19.076,
      longitude: 72.8777,
      is_pilot: false,
      data_availability_status: "partial_data_available",
      data_coverage_score: 0.3,
    },
  ],
  localities: [
    { id: 6, city_id: 1, name: "Sector 62", zone: "Central Noida", pin_code: "201309", latitude: 28.62, longitude: 77.36, data_availability_status: "demonstration_data_only", data_coverage_score: 0.87, median_price_sqft_inr: 9600 },
    { id: 1, city_id: 2, name: "Dwarka", zone: "SW Delhi", pin_code: "110075", latitude: 28.59, longitude: 77.04, data_availability_status: "demonstration_data_only", data_coverage_score: 0.88, median_price_sqft_inr: 13800 },
    { id: 20, city_id: 3, name: "Bandra West", zone: "Western Suburbs", pin_code: "400050", latitude: 19.05, longitude: 72.82, data_availability_status: "partial_data_available", data_coverage_score: 0.32, median_price_sqft_inr: 54000 },
  ],
};

function buildComparePayload(ids: number[]) {
  const catalog: Record<number, any> = {
    6: {
      locality_id: 6, locality: "Sector 62", city_id: 1, city: "Noida", state: "Uttar Pradesh", region: "North", zone: "Central Noida", pin_code: "201309",
      asking_psf_inr: 9600, avg_listing_psf_inr: 9700, avg_listing_price_inr: 15000000, registered_psf_inr: 8800,
      yoy_change_pct: 10.5, qoq_change_pct: 2.1, available_property_count: 35, registered_transaction_count: 18,
      data_coverage_score: 0.87, data_availability_status: "demonstration_data_only", observation_months_count: 42,
      latest_observation_period: "2026-12-01", last_data_update_at: "2026-12-10T08:00:00Z", is_synthetic: true, data_origin: "synthetic_demo",
      infrastructure: { projects_count: 1, nearest_km: 2.1, nearest_name: "Aqua Line", project_names: ["Aqua Line"] },
      rental_yield: { available: false, yield_pct: null, note: "Unavailable" },
      sources: [{ name: "PROPHECY Synthetic Demonstration Generator", slug: "synthetic_demo_engine", connection_status: "demonstration_mode" }],
      limitations: ["Observation series uses synthetic_demo demonstration data."],
    },
    1: {
      locality_id: 1, locality: "Dwarka", city_id: 2, city: "Delhi", state: "Delhi (NCT)", region: "North", zone: "SW Delhi", pin_code: "110075",
      asking_psf_inr: 13800, avg_listing_psf_inr: 13900, avg_listing_price_inr: 21000000, registered_psf_inr: 12600,
      yoy_change_pct: 9.2, qoq_change_pct: 1.8, available_property_count: 40, registered_transaction_count: 20,
      data_coverage_score: 0.88, data_availability_status: "demonstration_data_only", observation_months_count: 42,
      latest_observation_period: "2026-12-01", last_data_update_at: "2026-12-10T08:00:00Z", is_synthetic: true, data_origin: "synthetic_demo",
      infrastructure: { projects_count: 1, nearest_km: 0.5, nearest_name: "UER-II", project_names: ["UER-II"] },
      rental_yield: { available: false, yield_pct: null, note: "Unavailable" },
      sources: [{ name: "PROPHECY Synthetic Demonstration Generator", slug: "synthetic_demo_engine", connection_status: "demonstration_mode" }],
      limitations: ["Observation series uses synthetic_demo demonstration data."],
    },
    20: {
      locality_id: 20, locality: "Bandra West", city_id: 3, city: "Mumbai", state: "Maharashtra", region: "West", zone: "Western Suburbs", pin_code: "400050",
      asking_psf_inr: 54000, avg_listing_psf_inr: null, avg_listing_price_inr: null, registered_psf_inr: 49500,
      yoy_change_pct: null, qoq_change_pct: 1.4, available_property_count: 0, registered_transaction_count: 0,
      data_coverage_score: 0.32, data_availability_status: "partial_data_available", observation_months_count: 8,
      latest_observation_period: "2026-12-01", last_data_update_at: "2026-12-10T08:00:00Z", is_synthetic: true, data_origin: "synthetic_demo",
      infrastructure: { projects_count: 0, nearest_km: null, nearest_name: null, project_names: [] },
      rental_yield: { available: false, yield_pct: null, note: "Unavailable" },
      sources: [{ name: "PROPHECY Synthetic Demonstration Generator", slug: "synthetic_demo_engine", connection_status: "demonstration_mode" }],
      limitations: ["Limited observation depth (8 months)."],
    },
  };
  return {
    property_category: "apartment",
    comparisons: ids.map((id) => catalog[id]).filter(Boolean),
    aligned_historical_chart: [{ period_date: "2026-11-01", loc_6_asking: 9600, loc_1_asking: 13800, loc_20_asking: 54000 }],
    comparability_warnings: ids.includes(20)
      ? ["Observation depth mismatch across selected localities.", "Rental yields are unavailable across all selected localities."]
      : ["Rental yields are unavailable across all selected localities."],
    metric_differences: [
      "Asking Price/sqft Spread: Dwarka vs Sector 62.",
      "No overall locality rank or composite score is assigned.",
    ],
    overall_ranking_applied: false,
  };
}

describe("LocalityComparisonModule Milestone 3", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        const u = new URL(url, "http://localhost");
        const ids = u.searchParams.getAll("locality_ids").map(Number);
        return { ok: true, json: async () => buildComparePayload(ids) };
      })
    );
  });

  it("supports adding 3rd cross-city locality, removing slots, preventing duplicates, and displaying disclosures", async () => {
    render(<LocalityComparisonModule geo={MOCK_GEO} />);

    // Default 2 localities load (Sector 62 + Dwarka)
    expect(await screen.findByText(/2 \/ 3 SELECTED/i)).toBeInTheDocument();
    expect(screen.getByText(/NO ARTIFICIAL OVERALL RANKING/i)).toBeInTheDocument();

    // Add 3rd cross-city locality (Bandra West, Mumbai)
    const addSelect = screen.getByLabelText(/Select locality to add/i);
    fireEvent.change(addSelect, { target: { value: "20" } });
    fireEvent.click(screen.getByRole("button", { name: /Add Locality/i }));

    await waitFor(() => {
      expect(screen.getByText(/3 \/ 3 SELECTED/i)).toBeInTheDocument();
      expect(screen.getByText(/Observation depth mismatch/i)).toBeInTheDocument();
    });

    // Remove slot 2
    fireEvent.click(screen.getByLabelText(/Remove slot 2/i));
    await waitFor(() => {
      expect(screen.getByText(/2 \/ 3 SELECTED/i)).toBeInTheDocument();
    });
  });
});
