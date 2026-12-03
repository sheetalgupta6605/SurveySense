import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import api, { BACKEND_ORIGIN, extractErrorMessage } from "../../api/client";
import DashboardLayout from "../../components/DashboardLayout";
import FieldSessionMap from "../../components/FieldSessionMap";
import { formatDateTime } from "../../utils/dateTime";

function websocketUrl() {
  const base = BACKEND_ORIGIN ? BACKEND_ORIGIN.replace(/^http/, "ws") : `${window.location.protocol === "https:" ? "wss:" : "ws:"}//${window.location.host}`;
  return `${base}/api/v1/ws/live-map?token=${encodeURIComponent(localStorage.getItem("smart_survey_token") || "")}`;
}

export function SessionInformation({ session }) {
  if (!session) return <p style={{ fontSize: 13, color: "var(--text-muted)" }}>Select a fieldwork session to see its details.</p>;
  return <div className="field-session-meta">
    <strong>{session.surveyor_name}</strong>
    <span>Survey: {session.survey_title}</span><span>Area: {session.assigned_area || "—"}</span>
    <span>Status: {session.is_active ? (session.online ? "Online" : "Offline / no recent GPS") : "Completed"}</span>
    <span>Last GPS: {session.last_ping_at ? formatDateTime(session.last_ping_at) : "—"}</span>
    <span>Responses: {session.response_count}</span><span>Distance: {(session.distance_m / 1000).toFixed(2)} km</span>
    <span>Started: {formatDateTime(session.started_at)}</span><span>Ended: {session.ended_at ? formatDateTime(session.ended_at) : "In progress"}</span>
  </div>;
}

export default function LiveTrackingPage() {
  const [sessions, setSessions] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [expandedId, setExpandedId] = useState(null);
  const [focusRequest, setFocusRequest] = useState(0);
  const [status, setStatus] = useState("connecting");
  const [error, setError] = useState("");
  const timerRef = useRef(null);
  const mapContainerRef = useRef(null);
  const inFlightRef = useRef(false);
  const pendingLoadRef = useRef(null);
  const load = useCallback(async (activeOnly = false) => {
    if (inFlightRef.current) {
      pendingLoadRef.current = pendingLoadRef.current === false ? false : activeOnly;
      return;
    }
    inFlightRef.current = true;
    try {
      const response = await api.get("/admin/live-map/sessions", { params: activeOnly ? { active_only: true } : {} });
      setSessions((previous) => activeOnly ? [...response.data, ...previous.filter((session) => !session.is_active)] : response.data);
      setError("");
    } catch (err) { setError(extractErrorMessage(err, "Unable to load fieldwork locations.")); }
    finally {
      inFlightRef.current = false;
      if (pendingLoadRef.current !== null) {
        const next = pendingLoadRef.current;
        pendingLoadRef.current = null;
        load(next);
      }
    }
  }, []);

  useEffect(() => {
    let stopped = false, socket, reconnect, ping;
    const connect = () => {
      if (stopped) return;
      setStatus("connecting");
      try { socket = new WebSocket(websocketUrl()); } catch { setStatus("reconnecting"); reconnect = setTimeout(connect, 3000); return; }
      socket.onopen = () => { setStatus("connected"); load(); ping = setInterval(() => { if (socket.readyState === WebSocket.OPEN) socket.send("ping"); }, 25000); };
      socket.onmessage = (event) => {
        if (event.data === "pong") return;
        try {
          const message = JSON.parse(event.data);
          if (message.event === "location_update" || message.event === "session_changed") {
            const fullReload = message.event === "session_changed";
            if (fullReload) pendingLoadRef.current = false;
            if (!timerRef.current) timerRef.current = setTimeout(() => {
              timerRef.current = null;
              const needsFullReload = pendingLoadRef.current === false;
              pendingLoadRef.current = null;
              load(!needsFullReload);
            }, 500);
          }
        } catch { /* Ignore malformed updates. */ }
      };
      socket.onclose = () => { clearInterval(ping); if (!stopped) { setStatus("reconnecting"); reconnect = setTimeout(connect, 3000); } };
      socket.onerror = () => socket.close();
    };
    load();
    connect();
    const poll = setInterval(() => load(false), 30000);
    return () => { stopped = true; clearTimeout(reconnect); clearTimeout(timerRef.current); clearInterval(ping); clearInterval(poll); socket?.close(); };
  }, [load]);
  const selected = sessions.find((session) => session.session_id === selectedId) || null;
  const activeSessions = sessions.filter((session) => session.is_active);
  const completedSessions = sessions.filter((session) => !session.is_active);
  const selectSession = (id) => { setSelectedId(id); setFocusRequest((value) => value + 1); };
  const toggleDetails = (id) => setExpandedId((current) => current === id ? null : id);
  const viewRoute = (event, id) => {
    event.stopPropagation();
    setExpandedId(null);
    selectSession(id);
    mapContainerRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  return <DashboardLayout title="Live Field Map">
    <div style={{ display: "flex", justifyContent: "space-between", gap: 10, flexWrap: "wrap", marginBottom: 14 }}>
      <span className="badge">{status === "connected" ? "● Live connected" : `○ ${status}`}</span>
    </div>
    {error && <div className="alert alert-error">{error}</div>}
    <div className="field-tracking-grid" ref={mapContainerRef}>
      <FieldSessionMap selected={selected} liveSessions={activeSessions} focusRequest={focusRequest} />
      <div className="card"><h3>Current Activity ({activeSessions.length})</h3>
        {activeSessions.length ? <div className="field-session-list" style={{ marginTop: 12 }}>{activeSessions.map((session) => <button type="button" className="field-session-button" aria-pressed={session.session_id === selectedId} key={session.session_id} onClick={() => selectSession(session.session_id)}>
          <strong>{session.surveyor_name}</strong><br />{session.survey_title}<br /><small>{session.assigned_area || "—"} · {session.online ? "Online" : "Offline / no recent GPS"}</small><br /><small>Last GPS: {session.last_ping_at ? formatDateTime(session.last_ping_at) : "—"}</small>
        </button>)}</div> : <p style={{ marginTop: 10 }}>No active fieldwork sessions.</p>}
        {selected?.is_active && <><hr style={{ margin: "16px 0", border: 0, borderTop: "1px solid var(--border)" }} /><SessionInformation session={selected} /></>}
      </div>
    </div>
    <div className="card" style={{ marginTop: 16 }}>
      <h3>Fieldwork History</h3>
      {completedSessions.length ? <div className="table-wrap" style={{ marginTop: 12 }}><table>
        <thead><tr><th>Surveyor</th><th>Survey</th><th>Started</th><th>Ended</th><th>Status</th><th>Route</th></tr></thead>
        <tbody>{completedSessions.map((session) => <Fragment key={session.session_id}><tr tabIndex={0} aria-expanded={expandedId === session.session_id} onClick={() => toggleDetails(session.session_id)} onKeyDown={(event) => { if (event.target === event.currentTarget && (event.key === "Enter" || event.key === " ")) { event.preventDefault(); toggleDetails(session.session_id); } }} style={{ cursor: "pointer" }}>
          <td>{session.surveyor_name}</td><td>{session.survey_title}</td><td>{formatDateTime(session.started_at)}</td><td>{session.ended_at ? formatDateTime(session.ended_at) : "—"}</td><td><span className="badge">Completed</span></td>
          <td><button type="button" className="btn btn-secondary btn-sm" aria-pressed={selectedId === session.session_id} onClick={(event) => viewRoute(event, session.session_id)}>View Route</button></td>
        </tr>{expandedId === session.session_id && <tr><td colSpan={6}><div className="field-history-details" role="button" tabIndex={0} aria-label="Close session details" onClick={() => toggleDetails(session.session_id)} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); toggleDetails(session.session_id); } }} style={{ cursor: "pointer" }}><h4>Session Details</h4><SessionInformation session={session} /></div></td></tr>}</Fragment>)}</tbody>
      </table></div> : <p style={{ marginTop: 10 }}>No completed fieldwork sessions yet.</p>}
    </div>
  </DashboardLayout>;
}
