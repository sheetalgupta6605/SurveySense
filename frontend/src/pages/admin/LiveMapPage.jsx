import { formatDateTime, formatDate, formatTime } from "../../utils/dateTime";
import { useEffect, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import api, { BACKEND_ORIGIN, extractErrorMessage } from "../../api/client";
import DashboardLayout from "../../components/DashboardLayout";
import { enableMapArrowKeys } from "../../components/mapKeyboard";

function buildWsUrl(path) {
  const token = localStorage.getItem("smart_survey_token") || "";
  if (BACKEND_ORIGIN) {
    const wsBase = BACKEND_ORIGIN.replace(/^http/, "ws");
    return `${wsBase}/api/v1${path}?token=${encodeURIComponent(token)}`;
  }
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}/api/v1${path}?token=${encodeURIComponent(token)}`;
}

export default function LiveMapPage() {
  const mapContainerRef = useRef(null);
  const mapRef = useRef(null);
  const layersRef = useRef({}); // session_id -> { marker, polyline }
  const [pins, setPins] = useState([]);
  const [selectedSessionId, setSelectedSessionId] = useState(null);
  const [wsStatus, setWsStatus] = useState("connecting");
  const [err, setErr] = useState("");

  const loadInitial = async () => {
    setErr("");
    try {
      const res = await api.get("/admin/live-map");
      setPins(res.data || []);
    } catch (e) {
      setErr(extractErrorMessage(e, "Failed to load live map data."));
    }
  };

  // Initialize Leaflet Map once
  useEffect(() => {
    if (!mapContainerRef.current || mapRef.current) return;
    const map = L.map(mapContainerRef.current).setView([20.5937, 78.9629], 5);
    enableMapArrowKeys(map);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
      layersRef.current = {};
    };
  }, []);

  // Load initial active sessions & open WebSocket
  useEffect(() => {
    loadInitial();

    let ws;
    let pingTimer;
    try {
      ws = new WebSocket(buildWsUrl("/ws/live-map"));
      ws.onopen = () => {
        setWsStatus("connected");
        pingTimer = setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) ws.send("ping");
        }, 25000);
      };
      ws.onclose = () => setWsStatus("disconnected");
      ws.onerror = () => setWsStatus("disconnected");
      ws.onmessage = (event) => {
        if (event.data === "pong") return;
        try {
          const msg = JSON.parse(event.data);
          if (msg.event === "location_update") {
            setPins((prev) => {
              const idx = prev.findIndex((p) => p.session_id === msg.session_id);
              const newPt = {
                latitude: msg.latitude,
                longitude: msg.longitude,
                accuracy: msg.accuracy,
                recorded_at: msg.recorded_at,
              };
              if (idx >= 0) {
                const updated = [...prev];
                const existing = updated[idx];
                updated[idx] = {
                  ...existing,
                  latitude: msg.latitude,
                  longitude: msg.longitude,
                  accuracy: msg.accuracy,
                  last_ping_at: msg.recorded_at,
                  trail: [...(existing.trail || []), newPt].slice(-50),
                };
                return updated;
              }
              return [
                {
                  session_id: msg.session_id,
                  assignment_id: msg.assignment_id,
                  survey_id: msg.survey_id,
                  survey_title: msg.survey_title,
                  assigned_area: msg.assigned_area,
                  surveyor_id: msg.surveyor_id,
                  surveyor_name: msg.surveyor_name,
                  surveyor_email: msg.surveyor_email,
                  latitude: msg.latitude,
                  longitude: msg.longitude,
                  accuracy: msg.accuracy,
                  started_at: msg.recorded_at,
                  last_ping_at: msg.recorded_at,
                  trail: [newPt],
                },
                ...prev,
              ];
            });
          }
        } catch {
          // ignore malformed messages
        }
      };
    } catch {
      setWsStatus("disconnected");
    }

    return () => {
      if (pingTimer) clearInterval(pingTimer);
      if (ws) ws.close();
    };
  }, []);

  // Sync markers & trails onto Leaflet map whenever pins change
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const activeIds = new Set(pins.map((p) => p.session_id));
    Object.keys(layersRef.current).forEach((sid) => {
      if (!activeIds.has(Number(sid))) {
        layersRef.current[sid].marker?.remove();
        layersRef.current[sid].polyline?.remove();
        delete layersRef.current[sid];
      }
    });

    const coordsForBounds = [];
    pins.forEach((pin) => {
      if (pin.latitude == null || pin.longitude == null) return;
      coordsForBounds.push([pin.latitude, pin.longitude]);

      const popupHtml = `
        <div style="min-width:180px">
          <strong>${pin.surveyor_name}</strong><br/>
          <span style="font-size:12px;color:#49372F">${pin.survey_title}</span><br/>
          <span style="font-size:12px">Area: ${pin.assigned_area || "-"}</span><br/>
          <span style="font-size:11px;color:#79665A">Accuracy: ${pin.accuracy ? `±${Math.round(pin.accuracy)}m` : "N/A"}</span><br/>
          <span style="font-size:11px;color:#79665A">Last ping: ${formatTime(pin.last_ping_at)}</span>
        </div>
      `;

      const existing = layersRef.current[pin.session_id];
      if (existing) {
        existing.marker.setLatLng([pin.latitude, pin.longitude]).setPopupContent(popupHtml);
        if (pin.trail?.length > 1) {
          existing.polyline.setLatLngs(pin.trail.map((t) => [t.latitude, t.longitude]));
        }
      } else {
        const marker = L.circleMarker([pin.latitude, pin.longitude], {
          radius: 9,
          fillColor: "#C78368",
          color: "#49372F",
          weight: 2,
          opacity: 1,
          fillOpacity: 0.9,
        })
          .addTo(map)
          .bindPopup(popupHtml);

        const polyline = L.polyline(
          (pin.trail || []).map((t) => [t.latitude, t.longitude]),
          { color: "#49372F", weight: 3, opacity: 0.75 }
        ).addTo(map);

        layersRef.current[pin.session_id] = { marker, polyline };
      }
    });

    if (coordsForBounds.length > 0 && !selectedSessionId) {
      map.fitBounds(coordsForBounds, { padding: [40, 40], maxZoom: 15 });
    }
  }, [pins, selectedSessionId]);

  const focusPin = (pin) => {
    setSelectedSessionId(pin.session_id);
    if (mapRef.current && pin.latitude != null && pin.longitude != null) {
      mapRef.current.setView([pin.latitude, pin.longitude], 16);
      layersRef.current[pin.session_id]?.marker?.openPopup();
    }
  };

  return (
    <DashboardLayout title="Live Field Map">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "14px", flexWrap: "wrap", gap: "10px" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
          <span
            className={`badge ${wsStatus === "connected" ? "badge-approved" : "badge-pending"}`}
          >
            {wsStatus === "connected" ? "● Live WebSocket Connected" : `○ ${wsStatus}`}
          </span>
          <span style={{ fontSize: "13px", color: "var(--text-secondary)" }}>
            Active Field Sessions: <strong>{pins.length}</strong>
          </span>
        </div>
        {/* <button className="btn btn-secondary btn-sm" onClick={loadInitial}>
          Refresh Active Sessions
        </button> */}
      </div>

      {err && <div className="alert alert-error">{err}</div>}

      <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 1fr) 320px", gap: "16px", alignItems: "start" }}>
        <div className="card" style={{ padding: 0, overflow: "hidden", position: "relative" }}>
          <div ref={mapContainerRef} style={{ height: "540px", width: "100%" }} />
          {pins.filter((p) => p.latitude != null && p.longitude != null).length === 0 && (
            <div
              style={{
                position: "absolute",
                top: "14px",
                left: "50%",
                transform: "translateX(-50%)",
                background: "rgba(255,255,255,0.94)",
                padding: "8px 16px",
                borderRadius: "8px",
                boxShadow: "0 2px 8px rgba(0,0,0,0.12)",
                fontSize: "13px",
                color: "var(--emerald-900)",
                zIndex: 500,
              }}
            >
              No active surveyors with GPS coordinates yet.
            </div>
          )}
        </div>

        <div className="card" style={{ maxHeight: "540px", overflowY: "auto" }}>
          <h3 style={{ fontSize: "15px", color: "var(--emerald-900)", marginBottom: "12px" }}>
            Active Surveyors ({pins.length})
          </h3>
          {pins.length === 0 ? (
            <p style={{ fontSize: "13px", color: "var(--text-muted)" }}>
              No active field sessions right now.
            </p>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
              {pins.map((p) => (
                <div
                  key={p.session_id}
                  onClick={() => focusPin(p)}
                  style={{
                    padding: "10px 12px",
                    borderRadius: "8px",
                    border: selectedSessionId === p.session_id ? "2px solid var(--emerald-600)" : "1px solid var(--border)",
                    cursor: "pointer",
                    background: selectedSessionId === p.session_id ? "var(--soft-mint)" : "var(--surface)",
                  }}
                >
                  <div style={{ fontWeight: 600, fontSize: "14px" }}>{p.surveyor_name}</div>
                  <div style={{ fontSize: "12px", color: "var(--emerald-700)" }}>{p.survey_title}</div>
                  <div style={{ fontSize: "12px", color: "var(--text-secondary)" }}>Area: {p.assigned_area}</div>
                  <div style={{ fontSize: "11px", color: "var(--text-muted)", marginTop: "4px" }}>
                    {p.latitude != null
                      ? `GPS: ${p.latitude.toFixed(4)}, ${p.longitude.toFixed(4)}`
                      : "Waiting for GPS fix..."}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </DashboardLayout>
  );
}
