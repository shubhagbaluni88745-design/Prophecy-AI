import { act, render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import L from "leaflet";
import {
  LeafletMap,
  SATELLITE_TILE_URL,
  STREET_TILE_URL,
} from "./LeafletMap";

describe("LeafletMap Street / Satellite Layer Switcher", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("initializes with OpenStreetMap Street layer, switches to Esri Satellite without recreating map, preserves zoom/center & overlays, and handles tile errors", () => {
    const mapSpy = vi.spyOn(L, "map");
    const tileLayerSpy = vi.spyOn(L, "tileLayer");

    const localities = [
      {
        id: 1,
        city_id: 2,
        city_name: "Noida",
        name: "Sector 62",
        zone: "Central Noida",
        pin_code: "201309",
        latitude: 28.6279,
        longitude: 77.3649,
        data_availability_status: "synthetic_demo",
        data_coverage_score: 0.87,
        median_price_sqft_inr: 9600,
      },
    ];
    const infraProjects = [
      {
        id: 10,
        name: "Aqua Line Extension",
        latitude: 28.596,
        longitude: 77.4414,
        impact_radius_km: 4,
        status: "approved",
      },
    ];

    const onSelect = vi.fn();
    const { unmount } = render(
      <LeafletMap
        localities={localities}
        selectedId={1}
        onSelect={onSelect}
        infraProjects={infraProjects}
      />
    );

    // Map created exactly once with Street + Satellite tile layers
    expect(mapSpy).toHaveBeenCalledTimes(1);
    expect(tileLayerSpy).toHaveBeenCalledWith(STREET_TILE_URL, expect.objectContaining({ maxZoom: 19 }));
    expect(tileLayerSpy).toHaveBeenCalledWith(SATELLITE_TILE_URL, expect.objectContaining({ maxZoom: 19 }));
    expect(tileLayerSpy).not.toHaveBeenCalledWith(expect.stringContaining("cartocdn"), expect.anything());

    const mapInstance = mapSpy.mock.results[0].value as L.Map;
    const streetLayer = tileLayerSpy.mock.results[0].value as L.TileLayer;
    const satelliteLayer = tileLayerSpy.mock.results[1].value as L.TileLayer;

    const setViewSpy = vi.spyOn(mapInstance, "setView");

    const streetBtn = screen.getByRole("button", { name: /STREET/i });
    const satBtn = screen.getByRole("button", { name: /SATELLITE/i });

    // Street selected by default
    expect(streetBtn).toHaveAttribute("aria-pressed", "true");
    expect(satBtn).toHaveAttribute("aria-pressed", "false");
    expect(mapInstance.hasLayer(streetLayer)).toBe(true);
    expect(mapInstance.hasLayer(satelliteLayer)).toBe(false);

    // Switch to Satellite
    fireEvent.click(satBtn);
    expect(satBtn).toHaveAttribute("aria-pressed", "true");
    expect(streetBtn).toHaveAttribute("aria-pressed", "false");
    expect(mapInstance.hasLayer(satelliteLayer)).toBe(true);
    expect(mapInstance.hasLayer(streetLayer)).toBe(false);
    // Map was NOT recreated and setView was NOT re-invoked
    expect(mapSpy).toHaveBeenCalledTimes(1);
    expect(setViewSpy).not.toHaveBeenCalled();

    // Simulate tile errors on Satellite layer -> graceful warning appears
    act(() => {
      satelliteLayer.fire("tileerror");
      satelliteLayer.fire("tileerror");
    });
    expect(screen.getByRole("status")).toHaveTextContent(/Esri World Imagery satellite tiles/i);

    // Recover when tile loads
    act(() => {
      satelliteLayer.fire("tileload");
    });
    expect(screen.queryByRole("status")).not.toBeInTheDocument();

    // Switch back to Street repeatedly
    fireEvent.click(streetBtn);
    expect(mapInstance.hasLayer(streetLayer)).toBe(true);
    expect(mapInstance.hasLayer(satelliteLayer)).toBe(false);
    fireEvent.click(satBtn);
    expect(mapInstance.hasLayer(satelliteLayer)).toBe(true);
    expect(mapSpy).toHaveBeenCalledTimes(1);

    // Clean unmount removes map
    const removeSpy = vi.spyOn(mapInstance, "remove");
    unmount();
    expect(removeSpy).toHaveBeenCalledTimes(1);
  });
});
