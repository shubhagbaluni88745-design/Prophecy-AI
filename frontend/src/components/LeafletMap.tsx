import React, { useEffect, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { AlertTriangle, Layers, Map as MapIcon, Satellite } from "lucide-react";
import { LocalityItem } from "../types/api";
import { formatPSF } from "../api/client";

export type MapMode = "street" | "satellite";
export type HeatmapMetric = "median_psf" | "yoy_movement" | "listing_activity";

export const STREET_TILE_URL = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
export const STREET_ATTRIBUTION =
  '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a> contributors';

export const SATELLITE_TILE_URL =
  "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}";
export const SATELLITE_ATTRIBUTION =
  "Tiles &copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics, and the GIS User Community";

export interface HeatmapPoint {
  locality_id: number;
  locality_name: string;
  latitude: number;
  longitude: number;
  intensity: number;
  metric_value: number | null;
  market_segment_band: string;
  spatial_cluster_id: number | null;
  is_synthetic: boolean;
}

export interface ScenarioMapPoint {
  locality_id: number;
  locality_name: string;
  latitude: number;
  longitude: number;
  baseline_psf_inr: number;
  scenario_psf_inr: number;
  price_adjustment_pct: number;
  is_synthetic: boolean;
}

interface LeafletMapProps {
  localities: LocalityItem[];
  selectedId: number | null;
  onSelect: (loc: LocalityItem) => void;
  infraProjects?: Array<{
    id: number;
    name: string;
    latitude: number | null;
    longitude: number | null;
    impact_radius_km: number;
    status: string;
  }>;
  boundaryGeoJson?: GeoJSON.GeoJsonObject | null;
  focusCenter?: { lat: number; lon: number; zoom?: number; key: string | number } | null;
  heatmapPoints?: HeatmapPoint[];
  heatmapMetric?: HeatmapMetric;
  showHeatmap?: boolean;
  showClusters?: boolean;
  showInfra?: boolean;
  showBoundaries?: boolean;
  scenarioPoints?: ScenarioMapPoint[];
}

function heatColor(intensity: number): string {
  if (intensity >= 0.75) return "#f43f5e";
  if (intensity >= 0.5) return "#f59e0b";
  if (intensity >= 0.25) return "#14b8a6";
  return "#38bdf8";
}

function clusterColor(clusterId: number | null): string {
  if (clusterId === -1) return "#fb7185";
  const palette = ["#a855f7", "#38bdf8", "#2dd4bf", "#facc15"];
  if (clusterId === null) return "#64748b";
  return palette[Math.abs(clusterId) % palette.length];
}

export const LeafletMap: React.FC<LeafletMapProps> = ({
  localities,
  selectedId,
  onSelect,
  infraProjects = [],
  boundaryGeoJson = null,
  focusCenter = null,
  heatmapPoints = [],
  heatmapMetric = "median_psf",
  showHeatmap = false,
  showClusters = false,
  showInfra = true,
  showBoundaries = true,
  scenarioPoints = [],
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const overlayGroupRef = useRef<L.LayerGroup | null>(null);
  const streetLayerRef = useRef<L.TileLayer | null>(null);
  const satelliteLayerRef = useRef<L.TileLayer | null>(null);
  const activeModeRef = useRef<MapMode>("street");
  const lastCenteredIdRef = useRef<number | null>(null);
  const lastFocusKeyRef = useRef<string | number | null>(null);
  const onSelectRef = useRef(onSelect);
  onSelectRef.current = onSelect;

  const [mapMode, setMapMode] = useState<MapMode>("street");
  const [tileError, setTileError] = useState<string | null>(null);
  const errorCountRef = useRef<number>(0);

  // Initialize Leaflet map and persistent tile layers once
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      center: [28.5355, 77.25],
      zoom: 10,
      zoomControl: true,
    });

    const streetLayer = L.tileLayer(STREET_TILE_URL, {
      attribution: STREET_ATTRIBUTION,
      maxZoom: 19,
      crossOrigin: true,
    });

    const satelliteLayer = L.tileLayer(SATELLITE_TILE_URL, {
      attribution: SATELLITE_ATTRIBUTION,
      maxZoom: 19,
      crossOrigin: true,
    });

    const handleTileError = (mode: MapMode) => () => {
      if (activeModeRef.current !== mode) return;
      errorCountRef.current += 1;
      if (errorCountRef.current >= 2) {
        setTileError(
          mode === "street"
            ? "OpenStreetMap street tiles could not be loaded (network offline or provider unavailable). Overlays remain interactive."
            : "Esri World Imagery satellite tiles could not be loaded (network offline or provider unavailable). Overlays remain interactive."
        );
      }
    };

    const handleTileLoad = (mode: MapMode) => () => {
      if (activeModeRef.current !== mode) return;
      if (errorCountRef.current > 0) {
        errorCountRef.current = 0;
        setTileError(null);
      }
    };

    const onStreetErr = handleTileError("street");
    const onStreetLoad = handleTileLoad("street");
    const onSatErr = handleTileError("satellite");
    const onSatLoad = handleTileLoad("satellite");

    streetLayer.on("tileerror", onStreetErr);
    streetLayer.on("tileload", onStreetLoad);
    satelliteLayer.on("tileerror", onSatErr);
    satelliteLayer.on("tileload", onSatLoad);

    // Street View is active by default
    streetLayer.addTo(map);
    const overlayGroup = L.layerGroup().addTo(map);

    mapRef.current = map;
    overlayGroupRef.current = overlayGroup;
    streetLayerRef.current = streetLayer;
    satelliteLayerRef.current = satelliteLayer;

    return () => {
      streetLayer.off("tileerror", onStreetErr);
      streetLayer.off("tileload", onStreetLoad);
      satelliteLayer.off("tileerror", onSatErr);
      satelliteLayer.off("tileload", onSatLoad);
      map.remove();
      mapRef.current = null;
      overlayGroupRef.current = null;
      streetLayerRef.current = null;
      satelliteLayerRef.current = null;
      lastCenteredIdRef.current = null;
    };
  }, []);

  // Switch basemap layers without recreating the map or resetting zoom/center
  useEffect(() => {
    const map = mapRef.current;
    const streetLayer = streetLayerRef.current;
    const satelliteLayer = satelliteLayerRef.current;
    if (!map || !streetLayer || !satelliteLayer) return;

    activeModeRef.current = mapMode;
    errorCountRef.current = 0;
    setTileError(null);

    if (mapMode === "street") {
      if (map.hasLayer(satelliteLayer)) {
        map.removeLayer(satelliteLayer);
      }
      if (!map.hasLayer(streetLayer)) {
        streetLayer.addTo(map);
      }
      streetLayer.bringToBack();
    } else {
      if (map.hasLayer(streetLayer)) {
        map.removeLayer(streetLayer);
      }
      if (!map.hasLayer(satelliteLayer)) {
        satelliteLayer.addTo(map);
      }
      satelliteLayer.bringToBack();
    }
  }, [mapMode]);

  // Render locality markers, heatmap, clusters, GeoJSON boundaries, and infrastructure buffers
  useEffect(() => {
    const map = mapRef.current;
    const lg = overlayGroupRef.current;
    if (!map || !lg) return;
    lg.clearLayers();

    if (showBoundaries && boundaryGeoJson) {
      L.geoJSON(boundaryGeoJson, {
        style: {
          color: "#14b8a6",
          weight: 1.5,
          fillColor: "#14b8a6",
          fillOpacity: 0.08,
        },
      }).addTo(lg);
    }

    if (showBoundaries) {
      localities.forEach((loc) => {
        if (loc.boundary_geojson) {
          L.geoJSON(loc.boundary_geojson, {
            style: {
              color: loc.id === selectedId ? "#2dd4bf" : "#0ea5e9",
              weight: loc.id === selectedId ? 2 : 1,
              fillOpacity: loc.id === selectedId ? 0.16 : 0.06,
            },
          }).addTo(lg);
        }
      });
    }

    if (showHeatmap && heatmapPoints.length > 0) {
      heatmapPoints.forEach((hp) => {
        if (hp.metric_value === null) return;
        const c = heatColor(hp.intensity);
        const radius = 1600 + hp.intensity * 1900;
        L.circle([hp.latitude, hp.longitude], {
          radius,
          color: c,
          weight: 0.5,
          fillColor: c,
          fillOpacity: 0.24 + hp.intensity * 0.24,
          interactive: false,
        }).addTo(lg);
      });
    }

    if (showClusters && heatmapPoints.length > 0) {
      heatmapPoints.forEach((hp) => {
        if (hp.spatial_cluster_id === null) return;
        const c = clusterColor(hp.spatial_cluster_id);
        L.circle([hp.latitude, hp.longitude], {
          radius: 1350,
          color: c,
          weight: 2,
          dashArray: hp.spatial_cluster_id === -1 ? "4 4" : undefined,
          fillOpacity: 0.04,
          interactive: false,
        }).addTo(lg);
      });
    }

    if (scenarioPoints.length > 0) {
      scenarioPoints.forEach((sp) => {
        const up = sp.price_adjustment_pct >= 0;
        const color = up ? "#2dd4bf" : "#fb7185";
        L.circle([sp.latitude, sp.longitude], {
          radius: 1700,
          color,
          weight: 2,
          dashArray: "5 3",
          fillColor: color,
          fillOpacity: 0.16,
        })
          .bindPopup(
            `<div><strong>${sp.locality_name} (Hypothetical)</strong><br/>Baseline: ${formatPSF(sp.baseline_psf_inr)}<br/>Scenario: <b>${formatPSF(sp.scenario_psf_inr)}</b> (${sp.price_adjustment_pct >= 0 ? "+" : ""}${sp.price_adjustment_pct}%)</div>`
          )
          .addTo(lg);
      });
    }

    if (showInfra) {
      infraProjects.forEach((p) => {
        if (p.latitude != null && p.longitude != null) {
          L.circle([p.latitude, p.longitude], {
            radius: (p.impact_radius_km || 3) * 1000,
            color: "#38bdf8",
            weight: 1.5,
            fillColor: "#0ea5e9",
            fillOpacity: 0.1,
          })
            .bindPopup(`<strong>${p.name}</strong><br/>Status: ${p.status}<br/>Buffer: ${p.impact_radius_km} km`)
            .addTo(lg);

          L.circleMarker([p.latitude, p.longitude], {
            radius: 5,
            color: "#0f172a",
            weight: 1.5,
            fillColor: "#38bdf8",
            fillOpacity: 0.95,
          })
            .bindPopup(`<strong>${p.name}</strong><br/>Status: ${p.status}`)
            .addTo(lg);
        }
      });
    }

    localities.forEach((loc) => {
      const isSelected = loc.id === selectedId;
      const color = isSelected
        ? "#2dd4bf"
        : loc.data_coverage_score >= 0.7
        ? "#14b8a6"
        : "#f59e0b";
      const marker = L.circleMarker([loc.latitude, loc.longitude], {
        radius: isSelected ? 10 : 7,
        color: "#0f172a",
        weight: 2,
        fillColor: color,
        fillOpacity: 0.92,
      });
      marker.bindPopup(
        `<div style="min-width:160px">
          <div style="font-weight:600;color:#f8fafc">${loc.name}</div>
          <div style="font-size:12px;color:#94a3b8">${loc.city_name || ""}</div>
          <div style="margin-top:4px;font-size:12px">Median: <b>${formatPSF(loc.median_price_sqft_inr)}</b></div>
          <div style="font-size:11px;color:#94a3b8">Coverage: ${Math.round(loc.data_coverage_score * 100)}% (${loc.data_availability_status})</div>
        </div>`
      );
      marker.on("click", () => onSelectRef.current(loc));
      marker.addTo(lg);

      if (isSelected && lastCenteredIdRef.current !== loc.id) {
        lastCenteredIdRef.current = loc.id;
        map.setView([loc.latitude, loc.longitude], Math.max(map.getZoom(), 11), { animate: true });
      }
    });
  }, [
    localities,
    selectedId,
    infraProjects,
    boundaryGeoJson,
    heatmapPoints,
    showHeatmap,
    showClusters,
    showInfra,
    showBoundaries,
    scenarioPoints,
  ]);

  // Move map to newly selected city without recreating the map or active tile layer
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !focusCenter) return;
    if (lastFocusKeyRef.current === focusCenter.key) return;
    lastFocusKeyRef.current = focusCenter.key;
    lastCenteredIdRef.current = null;
    map.setView([focusCenter.lat, focusCenter.lon], focusCenter.zoom ?? 11, { animate: true });
  }, [focusCenter]);

  return (
    <div className="relative w-full h-[380px] rounded-lg border border-slate-800 overflow-hidden bg-navy-950">
      <div ref={containerRef} className="w-full h-full z-0" data-testid="locality-leaflet-map" />

      {/* Street / Satellite Layer Switcher */}
      <div
        role="group"
        aria-label="Map layer switcher"
        className="absolute top-3 right-3 z-[1000] flex items-center gap-1 p-1 rounded-md bg-navy-900/95 backdrop-blur border border-slate-700/90 shadow-lg"
      >
        <Layers className="w-3.5 h-3.5 text-slate-400 ml-1.5 mr-0.5 hidden sm:block" />
        <button
          type="button"
          onClick={() => setMapMode("street")}
          aria-pressed={mapMode === "street"}
          className={`px-2.5 py-1 rounded text-[11px] font-semibold tracking-wider flex items-center gap-1 transition ${
            mapMode === "street"
              ? "bg-teal-600 text-white shadow-sm"
              : "text-slate-300 hover:text-white hover:bg-navy-800"
          }`}
        >
          <MapIcon className="w-3 h-3" />
          STREET
        </button>
        <button
          type="button"
          onClick={() => setMapMode("satellite")}
          aria-pressed={mapMode === "satellite"}
          className={`px-2.5 py-1 rounded text-[11px] font-semibold tracking-wider flex items-center gap-1 transition ${
            mapMode === "satellite"
              ? "bg-teal-600 text-white shadow-sm"
              : "text-slate-300 hover:text-white hover:bg-navy-800"
          }`}
        >
          <Satellite className="w-3 h-3" />
          SATELLITE
        </button>
      </div>

      {/* Heatmap & Spatial Overlay Legend */}
      {(showHeatmap || showClusters) && (
        <div className="absolute bottom-3 left-3 z-[1000] px-2.5 py-1.5 rounded-md bg-navy-900/95 backdrop-blur border border-slate-700 text-[10px] text-slate-200 flex flex-wrap items-center gap-2.5 shadow-lg">
          {showHeatmap && (
            <div className="flex items-center gap-1.5">
              <span className="font-semibold text-slate-300">
                {heatmapMetric === "median_psf"
                  ? "Heat (₹/sqft):"
                  : heatmapMetric === "yoy_movement"
                  ? "Heat (YoY %):"
                  : "Heat (Activity):"}
              </span>
              <span className="inline-block w-2.5 h-2.5 rounded-full bg-sky-400" /> Low
              <span className="inline-block w-2.5 h-2.5 rounded-full bg-teal-400" /> Mid
              <span className="inline-block w-2.5 h-2.5 rounded-full bg-amber-400" /> Warm
              <span className="inline-block w-2.5 h-2.5 rounded-full bg-rose-500" /> High
            </div>
          )}
          {showClusters && (
            <div className="flex items-center gap-1.5">
              <span className="font-semibold text-slate-300">DBSCAN:</span>
              <span className="inline-block w-2.5 h-2.5 rounded-full border border-purple-400" /> Cluster
              <span className="inline-block w-2.5 h-2.5 rounded-full border border-dashed border-rose-400" /> Outlier
            </div>
          )}
        </div>
      )}

      {/* Graceful Tile Error Banner */}
      {tileError && (
        <div
          role="status"
          className="absolute bottom-7 left-3 right-3 sm:right-auto sm:max-w-md z-[1000] px-3 py-2 rounded-md bg-navy-900/95 border border-amber-500/50 text-amber-200 text-[11px] flex items-start justify-between gap-2 shadow-lg"
        >
          <div className="flex items-start gap-2">
            <AlertTriangle className="w-3.5 h-3.5 text-amber-400 shrink-0 mt-0.5" />
            <span>{tileError}</span>
          </div>
          <button
            type="button"
            onClick={() => setTileError(null)}
            className="text-slate-400 hover:text-slate-200 font-semibold px-1"
            aria-label="Dismiss tile warning"
          >
            ×
          </button>
        </div>
      )}
    </div>
  );
};
