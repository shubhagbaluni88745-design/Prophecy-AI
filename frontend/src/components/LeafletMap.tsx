import React, { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { LocalityItem } from "../types/api";
import { formatPSF } from "../api/client";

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
}

export const LeafletMap: React.FC<LeafletMapProps> = ({
  localities,
  selectedId,
  onSelect,
  infraProjects = [],
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current, {
      center: [28.5355, 77.25],
      zoom: 10,
      zoomControl: true,
    });
    L.tileLayer("https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png", {
      attribution: "&copy; OpenStreetMap &copy; CARTO",
      maxZoom: 18,
    }).addTo(map);
    const lg = L.layerGroup().addTo(map);
    mapRef.current = map;
    layerGroupRef.current = lg;

    return () => {
      map.remove();
      mapRef.current = null;
      layerGroupRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const lg = layerGroupRef.current;
    if (!map || !lg) return;
    lg.clearLayers();

    infraProjects.forEach((p) => {
      if (p.latitude != null && p.longitude != null) {
        L.circle([p.latitude, p.longitude], {
          radius: (p.impact_radius_km || 3) * 1000,
          color: "#0ea5e9",
          weight: 1,
          fillColor: "#0ea5e9",
          fillOpacity: 0.08,
        })
          .bindPopup(`<strong>${p.name}</strong><br/>Status: ${p.status}`)
          .addTo(lg);
      }
    });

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
        fillOpacity: 0.9,
      });
      marker.bindPopup(
        `<div style="min-width:160px">
          <div style="font-weight:600;color:#f8fafc">${loc.name}</div>
          <div style="font-size:12px;color:#94a3b8">${loc.city_name || ""}</div>
          <div style="margin-top:4px;font-size:12px">Median: <b>${formatPSF(loc.median_price_sqft_inr)}</b></div>
          <div style="font-size:11px;color:#94a3b8">Coverage: ${Math.round(loc.data_coverage_score * 100)}% (${loc.data_availability_status})</div>
        </div>`
      );
      marker.on("click", () => onSelect(loc));
      marker.addTo(lg);

      if (isSelected) {
        map.setView([loc.latitude, loc.longitude], Math.max(map.getZoom(), 11), { animate: true });
      }
    });
  }, [localities, selectedId, infraProjects, onSelect]);

  return (
    <div
      ref={containerRef}
      className="w-full h-[380px] rounded-lg border border-slate-800 overflow-hidden z-0"
    />
  );
};
