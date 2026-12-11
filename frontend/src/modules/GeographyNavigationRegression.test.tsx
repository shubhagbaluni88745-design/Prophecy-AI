import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { App } from "../App";
import { MarketIntelligenceModule } from "./MarketIntelligenceModule";
import { LocalityExplorerModule } from "./LocalityExplorerModule";
import { PropertyValuationModule } from "./PropertyValuationModule";
import { PriceForecastingModule } from "./PriceForecastingModule";
import type { GeoHierarchy } from "../types/api";

const MULTI_STATE_GEO: GeoHierarchy = {
  states: [
    { id: 15, name: "Andhra Pradesh", code: "AP", region: "South", is_union_territory: false, capital: "Amaravati" },
    { id: 11, name: "Chandigarh", code: "CH", region: "North", is_union_territory: true, capital: "Chandigarh" },
    { id: 22, name: "Himachal Pradesh", code: "HP", region: "North", is_union_territory: false, capital: "Shimla" },
    { id: 33, name: "Jammu and Kashmir", code: "JK", region: "North", is_union_territory: true, capital: "Srinagar / Jammu" },
    { id: 5, name: "Karnataka", code: "KA", region: "South", is_union_territory: false, capital: "Bengaluru" },
    { id: 4, name: "Maharashtra", code: "MH", region: "West", is_union_territory: false, capital: "Mumbai" },
    { id: 8, name: "Rajasthan", code: "RJ", region: "North", is_union_territory: false, capital: "Jaipur" },
    { id: 6, name: "Telangana", code: "TS", region: "South", is_union_territory: false, capital: "Hyderabad" },
    { id: 2, name: "Uttar Pradesh", code: "UP", region: "North", is_union_territory: false, capital: "Lucknow" },
    { id: 16, name: "Uttarakhand", code: "UK", region: "North", is_union_territory: false, capital: "Dehradun" },
  ],
  cities: [
    { id: 2, state_id: 2, state_name: "Uttar Pradesh", state_code: "UP", name: "Noida", region: "North", tier: "Tier-1", latitude: 28.5355, longitude: 77.391, is_pilot: true, data_availability_status: "demonstration_data_only", data_coverage_score: 0.84, forecast_available: true, locality_count: 1 },
    { id: 14, state_id: 2, state_name: "Uttar Pradesh", state_code: "UP", name: "Meerut", region: "North", tier: "Tier-2", latitude: 28.9845, longitude: 77.7064, is_pilot: false, data_availability_status: "data_collection_pending", data_coverage_score: 0, forecast_available: false, locality_count: 0 },
    { id: 26, state_id: 16, state_name: "Uttarakhand", state_code: "UK", name: "Dehradun", region: "North", tier: "Tier-2", latitude: 30.3165, longitude: 78.0322, is_pilot: false, data_availability_status: "data_collection_pending", data_coverage_score: 0, forecast_available: false, locality_count: 0 },
    { id: 8, state_id: 4, state_name: "Maharashtra", state_code: "MH", name: "Mumbai", region: "West", tier: "Tier-1", latitude: 19.076, longitude: 72.8777, is_pilot: false, data_availability_status: "partial_data_available", data_coverage_score: 0.3, forecast_available: false, locality_count: 1 },
    { id: 10, state_id: 5, state_name: "Karnataka", state_code: "KA", name: "Bengaluru", region: "South", tier: "Tier-1", latitude: 12.9716, longitude: 77.5946, is_pilot: false, data_availability_status: "partial_data_available", data_coverage_score: 0.25, forecast_available: false, locality_count: 0 },
    { id: 11, state_id: 6, state_name: "Telangana", state_code: "TS", name: "Hyderabad", region: "South", tier: "Tier-1", latitude: 17.385, longitude: 78.4867, is_pilot: false, data_availability_status: "data_collection_pending", data_coverage_score: 0, forecast_available: false, locality_count: 0 },
    { id: 16, state_id: 8, state_name: "Rajasthan", state_code: "RJ", name: "Jaipur", region: "North", tier: "Tier-2", latitude: 26.9124, longitude: 75.7873, is_pilot: false, data_availability_status: "data_collection_pending", data_coverage_score: 0, forecast_available: false, locality_count: 0 },
    { id: 18, state_id: 11, state_name: "Chandigarh", state_code: "CH", is_union_territory: true, capital_of_states: ["Chandigarh", "Haryana", "Punjab"], name: "Chandigarh", region: "North", tier: "Tier-2", latitude: 30.7333, longitude: 76.7794, is_pilot: false, data_availability_status: "data_collection_pending", data_coverage_score: 0, forecast_available: false, locality_count: 0 },
    { id: 25, state_id: 15, state_name: "Andhra Pradesh", state_code: "AP", name: "Visakhapatnam", region: "South", tier: "Tier-2", latitude: 17.6868, longitude: 83.2185, is_pilot: false, data_availability_status: "data_collection_pending", data_coverage_score: 0, forecast_available: false, locality_count: 0 },
    { id: 45, state_id: 22, state_name: "Himachal Pradesh", state_code: "HP", name: "Shimla", region: "North", tier: "Tier-2", latitude: 31.1048, longitude: 77.1734, is_pilot: false, data_availability_status: "data_collection_pending", data_coverage_score: 0, forecast_available: false, locality_count: 0 },
    { id: 76, state_id: 33, state_name: "Jammu and Kashmir", state_code: "JK", is_union_territory: true, name: "Srinagar", region: "North", tier: "Tier-2", latitude: 34.0837, longitude: 74.7973, is_pilot: false, data_availability_status: "data_collection_pending", data_coverage_score: 0, forecast_available: false, locality_count: 0 },
  ],
  localities: [
    { id: 6, city_id: 2, city_name: "Noida", state_name: "Uttar Pradesh", name: "Sector 62", zone: "Central Noida", pin_code: "201309", latitude: 28.6279, longitude: 77.3649, data_availability_status: "demonstration_data_only", data_coverage_score: 0.87, median_price_sqft_inr: 9600 },
    { id: 20, city_id: 8, city_name: "Mumbai", state_name: "Maharashtra", name: "Bandra West", zone: "Western Suburbs", pin_code: "400050", latitude: 19.0596, longitude: 72.8295, data_availability_status: "partial_data_available", data_coverage_score: 0.32, median_price_sqft_inr: 54000 },
  ],
};

describe("India 36-State & 89-City Geographical Navigation Regression", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.history.replaceState(null, "", "/");
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        const u = String(url);
        if (u.includes("/market/states")) return { ok: true, json: async () => MULTI_STATE_GEO };
        if (u.includes("/market/trends")) {
          const stateMatch = u.match(/state_id=(\d+)/);
          const sid = stateMatch ? Number(stateMatch[1]) : null;
          return {
            ok: true,
            json: async () => ({
              filters: { state_id: sid, city_id: null, locality_id: null, property_category: "apartment" },
              freshness: { latest_observation_period: null, latest_collection_timestamp: null, months_available: 0 },
              series: sid === 16 ? [] : [{ period_date: "2026-10-01", asking_median_psf_inr: 9600, registered_median_psf_inr: 9000, listing_count: 10, transaction_count: 5, data_origin: "synthetic_demo", is_synthetic: true }],
              market_indices: [],
              sources: [],
            }),
          };
        }
        if (u.includes("/property/coverage")) {
          return {
            ok: true,
            json: async () => ({
              total_cities: 89,
              modeled_cities: 5,
              gated_cities: 84,
              cities: MULTI_STATE_GEO.cities.map((c) => ({
                city_id: c.id,
                city_name: c.name,
                state_name: c.state_name || "",
                region: c.region || "North",
                data_availability_status: c.data_availability_status,
                data_coverage_score: c.data_coverage_score,
                valuation_model_available: c.id === 2,
                training_data_origin: c.id === 2 ? "synthetic_demo" : null,
              })),
            }),
          };
        }
        if (u.includes("/market/forecast/coverage")) {
          return {
            ok: true,
            json: async () => ({
              total_cities: 89,
              forecast_ready_cities: 5,
              unavailable_cities: 84,
              cities: MULTI_STATE_GEO.cities.map((c) => ({
                city_id: c.id,
                city_name: c.name,
                state_name: c.state_name || "",
                region: c.region || "North",
                data_availability_status: c.data_availability_status,
                data_coverage_score: c.data_coverage_score,
                forecast_available: Boolean(c.forecast_available),
                available_months: c.id === 2 ? 24 : 0,
              })),
            }),
          };
        }
        if (u.includes("/market/forecast?")) {
          return {
            ok: true,
            json: async () => ({
              status: "unavailable",
              data_sufficiency_status: "insufficient_history",
              reason: "Insufficient historical months",
              geography_type: "city",
              geography_name: "Dehradun",
              observation_type: "asking_price",
              property_category: "apartment",
              property_segment: "residential",
              horizon_months: 12,
              historical_months: 0,
              historical: [],
              forecast: [],
              limitations: ["Forecast unavailable"],
            }),
          };
        }
        if (u.includes("/localities/geospatial/analysis")) {
          return {
            ok: true,
            json: async () => ({
              metric: "median_psf",
              anchor_locality: null,
              heatmap_points: [],
              clustering: { status: "insufficient_points", algorithm: "DBSCAN", summary: {} },
              infrastructure_proximity: [],
              neighbouring_localities: [],
              provenance: { boundary_polygons_available: 0, boundary_status: "point_only", amenities_status: "none", latest_observation_period: null, latest_collection_timestamp: null, sources: [], limitations: [] },
            }),
          };
        }
        if (u.includes("/localities?")) {
          const isState16 = u.includes("state_id=16");
          const isCity8 = u.includes("city_id=8");
          return {
            ok: true,
            json: async () => ({
              items: isState16 ? [] : isCity8 ? [MULTI_STATE_GEO.localities[1]] : [MULTI_STATE_GEO.localities[0]],
            }),
          };
        }
        if (/\/localities\/\d+/.test(u)) {
          return {
            ok: true,
            json: async () => ({
              locality: { ...MULTI_STATE_GEO.localities[0], city: "Noida", state: "Uttar Pradesh", latest_collection_timestamp: null },
              summary_metrics: {
                avg_asking_price_sqft_inr: 9600,
                median_asking_obs_psf_inr: 9600,
                median_registered_psf_inr: 9000,
                asking_yoy_change_pct: 5.0,
                asking_qoq_change_pct: 1.2,
                available_property_count: 10,
                registered_transaction_count: 5,
                growth_category: "moderate",
                rental_indicator: { available: false, yield_pct: null, note: "Unavailable" },
              },
              sources: [],
              historical_trend: [],
              infrastructure_projects: [],
              recent_listings: [],
              recent_transactions: [],
            }),
          };
        }
        if (u.includes("/infrastructure")) return { ok: true, json: async () => ({ items: [] }) };
        return { ok: true, json: async () => ({}) };
      })
    );
  });

  it("selecting Uttarakhand in MarketIntelligenceModule never redirects back to Uttar Pradesh", async () => {
    render(<MarketIntelligenceModule geo={MULTI_STATE_GEO} />);

    const stateSelect = screen.getByLabelText("State or Union Territory") as HTMLSelectElement;
    const citySelect = screen.getByLabelText("Market Intelligence City") as HTMLSelectElement;

    // Wait for initial Noida default load
    await waitFor(() => expect(citySelect.value).toBe("2"));

    // Select Uttarakhand (16) -> must stay 16 and filter cities exclusively to Dehradun
    fireEvent.change(stateSelect, { target: { value: "16" } });
    await waitFor(() => {
      expect(stateSelect.value).toBe("16");
      expect(citySelect.value).toBe("");
    });
    const cityOptions = Array.from(citySelect.options).map((o) => o.textContent || "");
    expect(cityOptions.some((t) => t.includes("Dehradun"))).toBe(true);
    expect(cityOptions.some((t) => t.includes("Noida") || t.includes("Meerut"))).toBe(false);

    // Switch repeatedly across J&K, Himachal Pradesh, Chandigarh UT, Maharashtra
    fireEvent.change(stateSelect, { target: { value: "33" } });
    expect(stateSelect.value).toBe("33");
    expect(Array.from(citySelect.options).map((o) => o.textContent).join(" ")).toContain("Srinagar");

    fireEvent.change(stateSelect, { target: { value: "11" } });
    expect(stateSelect.value).toBe("11");
    expect(Array.from(citySelect.options).map((o) => o.textContent).join(" ")).toContain("Chandigarh");
  });

  it("CitySelector & LocalityExplorer filter strictly by state_id and show Chandigarh shared-capital disclosure", async () => {
    render(<LocalityExplorerModule geo={MULTI_STATE_GEO} />);

    const stateSelect = await screen.findByLabelText("Filter by State or Union Territory") as HTMLSelectElement;
    fireEvent.change(stateSelect, { target: { value: "16" } });

    await waitFor(() => {
      expect(stateSelect.value).toBe("16");
      expect(screen.getByText(/Uttarakhand • 1 Tracked City/i)).toBeInTheDocument();
    });

    // Switch to Chandigarh UT (11) and select Chandigarh city -> displays shared capital context cleanly
    fireEvent.change(stateSelect, { target: { value: "11" } });
    fireEvent.click(screen.getByRole("button", { name: /Switch Indian city/i }));
    fireEvent.click(await screen.findByText("Chandigarh", { selector: "span" }));
    expect(await screen.findByText(/SHARED CAPITAL: Chandigarh \/ Haryana \/ Punjab/i)).toBeInTheDocument();
  });

  it("PropertyValuationModule & PriceForecastingModule isolate cities per selected State/UT", async () => {
    render(<PropertyValuationModule geo={MULTI_STATE_GEO} />);
    const valState = await screen.findByLabelText("Valuation State or UT") as HTMLSelectElement;
    const valCity = screen.getByLabelText("Valuation City") as HTMLSelectElement;

    fireEvent.change(valState, { target: { value: "16" } });
    await waitFor(() => expect(valState.value).toBe("16"));
    expect(valCity.value).toBe("26"); // Dehradun

    render(<PriceForecastingModule geo={MULTI_STATE_GEO} />);
    const fcState = await screen.findByLabelText("Forecast State or UT") as HTMLSelectElement;
    const fcCity = screen.getByLabelText("Forecast City") as HTMLSelectElement;

    fireEvent.change(fcState, { target: { value: "22" } });
    await waitFor(() => expect(fcState.value).toBe("22"));
    expect(fcCity.value).toBe("45"); // Shimla
  });

  it("preserves ?module=market&state_id=16 directly from URL and across simulated browser refresh", async () => {
    window.history.replaceState(null, "", "/?module=market&state_id=16");
    const { unmount } = render(<App />);

    const stateSelect = (await screen.findByLabelText("State or Union Territory")) as HTMLSelectElement;
    await waitFor(() => expect(stateSelect.value).toBe("16"));
    expect(window.location.search).toContain("state_id=16");

    // Simulate browser refresh with persisted URL
    unmount();
    render(<App />);
    const afterRefreshSelect = (await screen.findByLabelText("State or Union Territory")) as HTMLSelectElement;
    await waitFor(() => expect(afterRefreshSelect.value).toBe("16"));
  });
});
