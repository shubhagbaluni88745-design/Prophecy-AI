import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import L from "leaflet";
import { LocalityExplorerModule } from "./LocalityExplorerModule";
import { GeoHierarchy } from "../types/api";

const MOCK_GEO: GeoHierarchy = {
  states: [
    { id: 1, name: "Uttar Pradesh", code: "UP", region: "North" },
    { id: 2, name: "Kerala", code: "KL", region: "South" },
  ],
  cities: [
    {
      id: 2,
      state_id: 1,
      state_name: "Uttar Pradesh",
      state_code: "UP",
      name: "Noida",
      region: "North",
      city_group: "group_a_ncr",
      tier: "Tier-1",
      latitude: 28.5355,
      longitude: 77.391,
      is_pilot: true,
      data_availability_status: "demonstration_data_only",
      data_coverage_score: 0.84,
      forecast_available: true,
      last_data_update_at: "2026-12-10T08:00:00Z",
      locality_count: 1,
    },
    {
      id: 20,
      state_id: 2,
      state_name: "Kerala",
      state_code: "KL",
      name: "Kochi",
      region: "South",
      city_group: "group_c_tier2",
      tier: "Tier-2",
      latitude: 9.9312,
      longitude: 76.2673,
      is_pilot: false,
      data_availability_status: "data_collection_pending",
      data_coverage_score: 0.0,
      forecast_available: false,
      last_data_update_at: null,
      locality_count: 0,
    },
  ],
  localities: [],
};

const NOIDA_LOC = {
  id: 6,
  city_id: 2,
  city_name: "Noida",
  state_name: "Uttar Pradesh",
  region: "North",
  name: "Sector 62",
  zone: "Central Noida",
  pin_code: "201309",
  latitude: 28.6279,
  longitude: 77.3649,
  is_pilot: true,
  data_availability_status: "demonstration_data_only",
  data_coverage_score: 0.87,
  median_price_sqft_inr: 9600,
  available_property_count: 48,
  registered_txn_count: 22,
  latest_asking_yoy_pct: 10.5,
  growth_category: "high_growth",
  nearest_infra_km: 1.8,
  nearest_infra_name: "Aqua Line",
};

describe("LocalityExplorerModule Milestone 2", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.includes("/localities/6")) {
          return {
            ok: true,
            json: async () => ({
              locality: { ...NOIDA_LOC, city: "Noida", state: "Uttar Pradesh", latest_collection_timestamp: "2026-12-10T08:00:00Z" },
              summary_metrics: {
                avg_asking_price_sqft_inr: 9850,
                median_asking_obs_psf_inr: 9600,
                median_registered_psf_inr: 8800,
                asking_yoy_change_pct: 10.5,
                asking_qoq_change_pct: 2.3,
                available_property_count: 48,
                registered_transaction_count: 22,
                growth_category: "high_growth",
                rental_indicator: {
                  available: false,
                  yield_pct: null,
                  note: "No verified rental yield feed integrated yet",
                },
              },
              sources: [{ name: "PROPHECY Synthetic Demonstration Generator", slug: "synthetic_demo_engine", connection_status: "demonstration_mode", license_notes: "" }],
              historical_trend: [{ period_date: "2026-11-01", asking_psf: 9600, registered_psf: 8800, data_origin: "synthetic_demo" }],
              infrastructure_projects: [],
              recent_listings: [],
              recent_transactions: [],
            }),
          };
        }
        if (url.includes("/localities?")) {
          const isKochi = url.includes("city_id=20");
          const isCommercial = url.includes("property_segment=commercial");
          return {
            ok: true,
            json: async () => ({
              total: isKochi || isCommercial ? 0 : 1,
              items: isKochi || isCommercial ? [] : [NOIDA_LOC],
            }),
          };
        }
        if (url.includes("/infrastructure")) {
          return { ok: true, json: async () => ({ items: [] }) };
        }
        return { ok: true, json: async () => ({ items: [] }) };
      })
    );
  });

  it("supports searchable city switching, pending-city empty state, filters, detail panel, and preserves Street/Satellite map", async () => {
    const mapSpy = vi.spyOn(L, "map");

    render(<LocalityExplorerModule geo={MOCK_GEO} />);

    // Initial locality list & detail panel load
    expect(await screen.findByText(/Avg Asking Price \(Listings\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Registered Txn Median/i)).toBeInTheDocument();
    expect(screen.getByText(/No verified rental yield feed integrated yet/i)).toBeInTheDocument();

    // Switch to Satellite mode and verify map not recreated
    const satBtn = screen.getByRole("button", { name: /SATELLITE/i });
    fireEvent.click(satBtn);
    expect(satBtn).toHaveAttribute("aria-pressed", "true");

    // Open searchable national city selector and select pending city Kochi
    fireEvent.click(screen.getByRole("button", { name: /Switch Indian city/i }));
    const searchInput = screen.getByPlaceholderText(/Indian cities/i);
    fireEvent.change(searchInput, { target: { value: "Kochi" } });
    fireEvent.click(screen.getByRole("button", { name: /Kochi/i }));

    await waitFor(() => {
      expect(screen.getByText(/Kochi \(Kerala\): Data collection pending/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/FORECAST UNAVAILABLE/i)).toBeInTheDocument();

    // Map instance stayed intact and Satellite mode stayed selected across city switch
    expect(mapSpy).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("button", { name: /SATELLITE/i })).toHaveAttribute("aria-pressed", "true");
  });
});
