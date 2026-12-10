import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { LocalityExplorerModule } from "./LocalityExplorerModule";
import * as apiClient from "../api/client";
import { GeoHierarchy } from "../types/api";

vi.mock("leaflet", () => {
  const layerMock = () => ({
    addTo: vi.fn().mockReturnThis(),
    remove: vi.fn(),
    setZIndex: vi.fn(),
    bringToFront: vi.fn(),
    bringToBack: vi.fn().mockReturnThis(),
    bindPopup: vi.fn().mockReturnThis(),
    on: vi.fn().mockReturnThis(),
    off: vi.fn().mockReturnThis(),
    clearLayers: vi.fn().mockReturnThis(),
  });
  const mapObj = {
    setView: vi.fn().mockReturnThis(),
    remove: vi.fn(),
    hasLayer: vi.fn(() => false),
    removeLayer: vi.fn(),
    getCenter: vi.fn(() => ({ lat: 28.5355, lng: 77.391 })),
    getZoom: vi.fn(() => 11),
  };
  return {
    default: {
      map: vi.fn(() => mapObj),
      tileLayer: vi.fn(() => layerMock()),
      layerGroup: vi.fn(() => layerMock()),
      circleMarker: vi.fn(() => layerMock()),
      circle: vi.fn(() => layerMock()),
      geoJSON: vi.fn(() => layerMock()),
    },
  };
});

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
      locality_count: 2,
      data_availability_status: "demonstration_only",
      data_coverage_score: 0.78,
      is_pilot: true,
      boundary_geojson: null,
    },
  ],
  localities: [],
};

const analysisMock = {
  metric: "median_psf",
  anchor_locality: { id: 10, name: "Sector 150", latitude: 28.43, longitude: 77.48 },
  heatmap_points: [
    {
      locality_id: 10,
      locality_name: "Sector 150",
      latitude: 28.43,
      longitude: 77.48,
      intensity: 1.0,
      metric_value: 9200,
      market_segment_band: "upper_mid",
      spatial_cluster_id: 0,
      is_synthetic: true,
    },
  ],
  clustering: {
    status: "computed",
    algorithm: "DBSCAN(eps=1.35, min_samples=3)",
    summary: { cluster_0: 5 },
  },
  infrastructure_proximity: [
    {
      id: 1,
      name: "Noida International Airport (Jewar)",
      category: "airport",
      status: "under_construction",
      corridor_or_line: "Yamuna Expressway",
      expected_completion_year: 2025,
      impact_radius_km: 15,
      distance_km: 21.4,
      within_impact_radius: false,
      verification_status: "verified_official_source",
      source_url: "https://example.gov.in/jewar",
      retrieved_at: "2026-04-10T09:00:00Z",
    },
  ],
  neighbouring_localities: [
    {
      locality_id: 11,
      locality_name: "Sector 137",
      city_name: "Noida",
      distance_km: 4.8,
      asking_psf_inr: 7800,
      registered_psf_inr: 6900,
      price_gap_inr: -1400,
      price_gap_pct: -15.2,
      is_synthetic: true,
    },
  ],
  provenance: {
    boundary_polygons_available: 0,
    boundary_status: "point_coordinates_only_no_polygons_ingested",
    amenities_status: "verified_infrastructure_corridors_only_no_unverified_pois",
    latest_observation_period: "2026-03-01",
    latest_collection_timestamp: "2026-04-10T10:00:00Z",
    sources: [
      {
        name: "Synthetic Demo Dataset",
        slug: "synthetic-demo",
        connection_status: "connected",
        verification_status: "synthetic_demo",
        source_attribution: "Synthetic development dataset",
        last_success_at: "2026-04-10T10:00:00Z",
      },
    ],
    limitations: ["Prices labelled synthetic_demo are demonstration data, not live verified market feeds."],
  },
};

describe("LocalityExplorerModule Phase 3 Geospatial Intelligence", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders geospatial overlay toggles, DBSCAN summary, proximity panel, and non-fabrication disclosures", async () => {
    vi.spyOn(apiClient, "apiFetch").mockImplementation(async (path: string) => {
      if (path.startsWith("/localities/geospatial/analysis")) return analysisMock;
      if (path.startsWith("/localities/10")) {
        return {
          locality: {
            id: 10,
            name: "Sector 150",
            city_id: 2,
            city: "Noida",
            state: "Uttar Pradesh",
            latitude: 28.43,
            longitude: 77.48,
            data_availability_status: "demonstration_only",
            data_coverage_score: 0.78,
            latest_collection_timestamp: "2026-04-10T10:00:00Z",
          },
          summary_metrics: {
            avg_asking_price_sqft_inr: 9200,
            median_asking_obs_psf_inr: 9200,
            median_registered_psf_inr: 8100,
            asking_yoy_change_pct: 11.4,
            asking_qoq_change_pct: 2.3,
            available_property_count: 10,
            registered_transaction_count: 8,
            growth_category: "high_growth",
            rental_indicator: { available: false, yield_pct: null, note: "Unavailable" },
          },
          sources: [],
          historical_trend: [],
          infrastructure_projects: [],
          recent_listings: [],
          recent_transactions: [],
        };
      }
      if (path.startsWith("/localities")) {
        return {
          items: [
            {
              id: 10,
              name: "Sector 150",
              city_id: 2,
              city_name: "Noida",
              latitude: 28.43,
              longitude: 77.48,
              data_availability_status: "demonstration_only",
              data_coverage_score: 0.78,
              median_price_sqft_inr: 9200,
            },
          ],
        };
      }
      return { items: [] };
    });

    render(<LocalityExplorerModule geo={geoMock} />);

    // Overlay toggle controls and Street/Satellite toggle preserved
    expect(screen.getByRole("button", { name: "Heatmap" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "DBSCAN Clusters" })).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByRole("button", { name: "STREET" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "SATELLITE" })).toBeInTheDocument();

    // Infrastructure proximity & Neighbour comparison render from geospatial endpoint
    await waitFor(() => {
      expect(screen.getByText("Noida International Airport (Jewar)")).toBeInTheDocument();
      expect(screen.getByText("21.4 km")).toBeInTheDocument();
      expect(screen.getByText("Sector 137")).toBeInTheDocument();
      expect(screen.getByText("4.8 km")).toBeInTheDocument();
    });

    // Non-fabrication boundary disclosure & DBSCAN summary
    expect(screen.getByText(/0 GeoJSON polygons ingested/i)).toBeInTheDocument();
    expect(screen.getByText(/Cluster 0: 5/i)).toBeInTheDocument();

    // Toggling DBSCAN Clusters & switching heatmap metric updates API call and pressed state
    fireEvent.click(screen.getByRole("button", { name: "DBSCAN Clusters" }));
    expect(screen.getByRole("button", { name: "DBSCAN Clusters" })).toHaveAttribute("aria-pressed", "true");

    fireEvent.change(screen.getByLabelText("Heatmap metric"), { target: { value: "yoy_movement" } });
    await waitFor(() => {
      expect(apiClient.apiFetch).toHaveBeenCalledWith(expect.stringContaining("metric=yoy_movement"));
    });
  });

  it("displays an explicit error alert if geospatial analysis endpoint fails", async () => {
    vi.spyOn(apiClient, "apiFetch").mockImplementation(async (path: string) => {
      if (path.startsWith("/localities/geospatial/analysis")) {
        throw new Error("Geospatial DB query failed");
      }
      return { items: [] };
    });

    render(<LocalityExplorerModule geo={geoMock} />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/Geospatial analysis unavailable: Geospatial DB query failed/i);
    });
  });
});
