import { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { formatDateTime } from "../utils/dateTime";
import { enableMapArrowKeys } from "./mapKeyboard";

const point = (latitude, longitude) => latitude != null && longitude != null ? [latitude, longitude] : null;
const icon = (color, label) => L.divIcon({ className: "field-map-icon", html: `<span style="background:${color}" aria-hidden="true">${label}</span>`, iconSize: [30, 30], iconAnchor: [15, 15] });
const icons = { start: icon("#37836b", "S"), end: icon("#ae5148", "E"), response: icon("#927140", "R"), current: icon("#285d88", "●") };

function popup(title, lines) {
  const container = document.createElement("div");
  const heading = document.createElement("strong");
  heading.textContent = title;
  container.appendChild(heading);
  lines.forEach((text) => { const row = document.createElement("div"); row.textContent = text; container.appendChild(row); });
  return container;
}

export default function FieldSessionMap({ selected, liveSessions = [], focusRequest = 0 }) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const layersRef = useRef(null);
  const currentRef = useRef({});
  const focusedRef = useRef(null);
  const animationRef = useRef({});

  useEffect(() => {
    const map = L.map(containerRef.current).setView([20.5937, 78.9629], 5);
    enableMapArrowKeys(map);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { attribution: "&copy; OpenStreetMap contributors", maxZoom: 19 }).addTo(map);
    mapRef.current = map;
    layersRef.current = L.layerGroup().addTo(map);
    return () => {
      Object.values(animationRef.current).forEach(cancelAnimationFrame);
      map.remove();
      mapRef.current = null;
      currentRef.current = {};
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const layers = layersRef.current;
    if (!map || !layers) return;
    layers.clearLayers();
    const bounds = [];
    const displayedSessions = selected ? [selected] : liveSessions;
    displayedSessions.forEach((session) => {
      const route = [...(session.trail || [])].sort((a, b) => new Date(a.recorded_at) - new Date(b.recorded_at)).map((p) => [p.latitude, p.longitude]);
      if (session.end_latitude != null && session.end_longitude != null && (!route.length || route[route.length - 1][0] !== session.end_latitude || route[route.length - 1][1] !== session.end_longitude)) route.push([session.end_latitude, session.end_longitude]);
      if (route.length > 1) L.polyline(route, { color: "#167a95", weight: 5, opacity: 0.95 }).addTo(layers);
      bounds.push(...route);
      const start = point(session.start_latitude, session.start_longitude);
      const end = point(session.end_latitude, session.end_longitude);
      if (start) { bounds.push(start); L.marker(start, { icon: icons.start }).addTo(layers).bindPopup(popup("Fieldwork started", [formatDateTime(session.started_at)])); }
      if (end) { bounds.push(end); L.marker(end, { icon: icons.end }).addTo(layers).bindPopup(popup("Fieldwork ended", [formatDateTime(session.ended_at)])); }
      (session.responses || []).forEach((response) => {
        const position = point(response.latitude, response.longitude);
        if (!position) return;
        bounds.push(position);
        L.marker(position, { icon: icons.response }).addTo(layers).bindPopup(popup(`Response #${response.response_number ?? response.id}`, [session.survey_title, `Captured: ${formatDateTime(response.capture_timestamp)}`, `Submitted: ${formatDateTime(response.submitted_at)}`, ...(response.location_description ? [response.location_description] : [])]));
      });
    });
    const sessions = selected ? (selected.is_active ? [selected] : []) : [...liveSessions];
    if (selected?.is_active && !sessions.some((s) => s.session_id === selected.session_id)) sessions.push(selected);
    const ids = new Set(sessions.map((s) => String(s.session_id)));
    Object.keys(currentRef.current).forEach((id) => {
      if (!ids.has(id)) { cancelAnimationFrame(animationRef.current[id]); currentRef.current[id].remove(); delete currentRef.current[id]; }
    });
    sessions.forEach((session) => {
      const position = point(session.latitude, session.longitude);
      if (!position) return;
      const id = String(session.session_id);
      let marker = currentRef.current[id];
      const content = popup(session.surveyor_name, [session.survey_title, session.assigned_area || "", `Last GPS: ${formatDateTime(session.last_ping_at)}`]);
      if (!marker) {
        marker = L.marker(position, { icon: icons.current }).addTo(map).bindPopup(content);
        currentRef.current[id] = marker;
      } else {
        marker.setPopupContent(content);
        cancelAnimationFrame(animationRef.current[id]);
        const origin = marker.getLatLng();
        const started = performance.now();
        const animate = (now) => {
          const progress = Math.min(1, (now - started) / 800);
          marker.setLatLng([origin.lat + (position[0] - origin.lat) * progress, origin.lng + (position[1] - origin.lng) * progress]);
          if (progress < 1) animationRef.current[id] = requestAnimationFrame(animate);
        };
        animationRef.current[id] = requestAnimationFrame(animate);
      }
      if (!selected) bounds.push(position);
    });
    const focusKey = `${selected?.session_id ?? "all"}:${focusRequest}`;
    if (bounds.length && focusKey !== focusedRef.current) {
      map.fitBounds(bounds, { padding: [35, 35], maxZoom: selected ? 16 : 15 });
      focusedRef.current = focusKey;
    }
  }, [selected, liveSessions, focusRequest]);

  return <div className="field-map-shell"><div ref={containerRef} className="field-map" aria-label="Fieldwork map" /><div className="field-map-legend"><span>🟢 Start</span><span>🔵 Current</span><span>🟤 Response</span><span>🔴 End</span></div></div>;
}
