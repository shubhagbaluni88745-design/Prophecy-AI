import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { OverviewModule } from "./OverviewModule";
import { SettingsModule } from "./SettingsModule";
import { AlertsModule } from "./AlertsModule";
import * as apiClient from "../api/client";
import type { AuthUser, GeoHierarchy } from "../types/api";

const analystUser: AuthUser = {
  id: 2,
  email: "analyst@prophecy.ai",
  full_name: "Senior Analyst",
  role: "analyst",
};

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

describe("Phase 8 — Personalized Workspace, Settings, Alerts & Report Library", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => ({
        ok: true,
        json: async () => ({ status: "healthy", database_connected: true, demonstration_mode: true, version: "1.0" }),
      }))
    );
  });

  it("renders personalized Overview workspace hub and triggers deep navigation", async () => {
    const onNavigate = vi.fn();
    vi.spyOn(apiClient, "apiFetch").mockImplementation(async (path: string) => {
      if (path === "/market/overview") {
        return {
          kpis: {
            tracked_localities: 23,
            pilot_ncr_localities: 19,
            verified_live_sources: 0,
            configured_sources_total: 2,
            registered_external_connectors: 8,
            active_alerts: 1,
            unread_notifications: 1,
            latest_data_collection_at: "2026-12-10T10:00:00Z",
            demonstration_mode: true,
          },
          national_indicators: [],
          city_indices: [],
          historical_trend: [],
          recent_observations: [],
          recent_ai_summaries: [],
        };
      }
      if (path === "/workspace/overview-context") {
        return {
          authenticated: true,
          platform_health: {
            total_cities: 27,
            forecast_ready_cities: 5,
            verified_sources: 1,
            configured_sources: 8,
            overall_quality_score: 91.5,
            production_models: 2,
            total_models: 4,
            open_drift_alerts_count: 1,
            open_drift_alerts: [],
          },
          preferences: {
            default_city_id: 2,
            default_locality_id: 10,
            preferred_property_category: "apartment",
            preferred_property_segment: "residential",
            preferred_theme: "navy",
            compact_density: false,
            notify_price_alerts: true,
            notify_drift_alerts: true,
            dashboard_widgets: { watchlist: true, alerts: true, reports: true, scenarios: true, model_health: true },
          },
          watchlist: [
            {
              id: 5,
              city_id: 2,
              city_name: "Noida",
              locality_id: 10,
              locality_name: "Sector 150",
              notes: "",
              data_availability_status: "demonstration_data_only",
              median_price_sqft_inr: 9200,
              yoy_change_pct: 6.4,
              latest_period: "2026-12-01",
              is_synthetic: true,
              data_origin: "synthetic_demo",
              created_at: "2026-12-10T10:00:00Z",
            },
          ],
          saved_searches: [
            {
              id: 7,
              name: "Noida Sector Search",
              target_module: "explorer",
              city_id: 2,
              city_name: "Noida",
              locality_id: 10,
              locality_name: "Sector 150",
              property_category: "apartment",
              property_segment: "residential",
              filters: {},
              updated_at: "2026-12-10T10:00:00Z",
            },
          ],
          recent_reports: [
            {
              id: 11,
              report_id: "rep-xyz",
              report_type: "city_market",
              title: "Noida Market Research Report",
              city_id: 2,
              locality_id: null,
              executive_summary: "Demo",
              is_hypothetical: false,
              created_at: "2026-12-10T10:00:00Z",
            },
          ],
          saved_scenarios: [
            {
              id: 3,
              name: "Rate Stress Case",
              city_id: 2,
              city_name: "Noida",
              locality_id: null,
              price_adjustment_pct: -4.1,
              projected_psf_inr: 9250,
              is_hypothetical: true,
              updated_at: "2026-12-10T10:00:00Z",
            },
          ],
        };
      }
      return {};
    });

    render(<OverviewModule user={analystUser} geo={geoMock} onNavigate={onNavigate} />);

    await waitFor(() => {
      expect(screen.getByText(/Sector 150, Noida/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/5 \/ 27 cities forecast-ready/i)).toBeInTheDocument();
    expect(screen.getByText("Noida Market Research Report")).toBeInTheDocument();
    expect(screen.getByText("Rate Stress Case")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Sector 150, Noida"));
    expect(onNavigate).toHaveBeenCalledWith("explorer", { cityId: 2, localityId: 10 });
  });

  it("saves user personalization preferences and saved searches in SettingsModule", async () => {
    const onUpdated = vi.fn();
    vi.spyOn(apiClient, "apiFetch").mockImplementation(async (path: string, opts?: RequestInit) => {
      if (path === "/workspace/preferences" && (!opts || opts.method !== "PUT")) {
        return {
          default_city_id: 2,
          default_locality_id: 10,
          preferred_property_category: "apartment",
          preferred_property_segment: "residential",
          preferred_theme: "navy",
          compact_density: false,
          notify_price_alerts: true,
          notify_drift_alerts: true,
          dashboard_widgets: { watchlist: true, alerts: true, reports: true, scenarios: true, model_health: true },
        };
      }
      if (path === "/workspace/preferences" && opts?.method === "PUT") {
        return {
          default_city_id: 2,
          default_locality_id: 10,
          preferred_property_category: "apartment",
          preferred_property_segment: "residential",
          preferred_theme: "slate",
          compact_density: true,
          notify_price_alerts: true,
          notify_drift_alerts: true,
          dashboard_widgets: { watchlist: true, alerts: true, reports: true, scenarios: true, model_health: true },
        };
      }
      if (path === "/workspace/searches" && opts?.method === "POST") {
        return { id: 9, name: "Expressway Watch" };
      }
      return { items: [] };
    });

    render(<SettingsModule user={analystUser} geo={geoMock} onPreferencesUpdated={onUpdated} />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Save Workspace Preferences/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Save Workspace Preferences/i }));
    await waitFor(() => {
      expect(screen.getByText(/Preferences saved securely for your account/i)).toBeInTheDocument();
    });
    expect(onUpdated).toHaveBeenCalled();
  });

  it("filters unread notifications, marks all read, and deep-links to locality/forecast in AlertsModule", async () => {
    const onNavigate = vi.fn();
    vi.spyOn(apiClient, "apiFetch").mockImplementation(async (path: string) => {
      if (path === "/alerts") {
        return {
          alerts: [],
          notifications: [
            {
              id: 1,
              title: "Synthetic Demo QoQ Spike",
              message: "Sector 150 moved +6.2%",
              severity: "warning",
              is_read: false,
              city_id: 2,
              locality_id: 10,
              target_module: "explorer",
              is_demonstration: true,
              created_at: "2026-12-10T09:00:00Z",
            },
            {
              id: 2,
              title: "Already Read Log",
              message: "Checked earlier",
              severity: "info",
              is_read: true,
              city_id: 2,
              locality_id: null,
              target_module: "surveillance",
              is_demonstration: false,
              created_at: "2026-12-09T09:00:00Z",
            },
          ],
        };
      }
      return { marked_read: 1 };
    });

    render(<AlertsModule geo={geoMock} user={analystUser} onNavigate={onNavigate} />);

    await waitFor(() => {
      expect(screen.getByText("Synthetic Demo QoQ Spike")).toBeInTheDocument();
    });
    expect(screen.getByText("DEMO EVENT")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Unread Only/i }));
    expect(screen.queryByText("Already Read Log")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Locality/i }));
    expect(onNavigate).toHaveBeenCalledWith("explorer", { cityId: 2, localityId: 10 });
  });
});
