import { formatDateTime, formatDate, formatTime } from "../../utils/dateTime";
import { useEffect, useState, useRef } from "react";
import { useParams, Link } from "react-router-dom";
import api, { BACKEND_ORIGIN, extractErrorMessage } from "../../api/client";
import DashboardLayout from "../../components/DashboardLayout";
import ResponseFormPage from "./ResponseFormPage";
import { useAutoDismiss } from "../../hooks/useAutoDismiss";

function buildGpsWsUrl() {
  const token = localStorage.getItem("smart_survey_token") || "";
  if (BACKEND_ORIGIN) {
    return `${BACKEND_ORIGIN.replace(/^http/, "ws")}/api/v1/ws/surveyor-gps?token=${encodeURIComponent(token)}`;
  }
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}/api/v1/ws/surveyor-gps?token=${encodeURIComponent(token)}`;
}

export default function AssignmentDetailPage() {
  const { id } = useParams();
  const [assignment, setAssignment] = useState(null);
  const [sessions, setSessions] = useState([]);
  const [activeSession, setActiveSession] = useState(null);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");
  useAutoDismiss(msg, setMsg);
  const [showForm, setShowForm] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const watchIdRef = useRef(null);
  const gpsWsRef = useRef(null);
  const sessionRef = useRef(null);

  const load = async () => {
    setLoading(true); setErr("");
    try {
      const [aRes, sRes] = await Promise.all([
        api.get(`/surveyor/assignments/${id}`),
        api.get("/surveyor/field-sessions", { params: { assignment_id: id } }),
      ]);
      setAssignment(aRes.data);
      setSessions(sRes.data);
      const active = sRes.data.find(s => s.is_active);
      setActiveSession(active || null);
      sessionRef.current = active || null;
    } catch (e) { setErr(extractErrorMessage(e, "Failed to load assignment.")); }
    finally { setLoading(false); }
  };

  useEffect(() => { load(); return () => stopGPS(); }, [id]);

  const startGPS = (sessionId) => {
    if (!navigator.geolocation) return;
    try {
      if (!gpsWsRef.current || gpsWsRef.current.readyState !== WebSocket.OPEN) {
        gpsWsRef.current = new WebSocket(buildGpsWsUrl());
      }
    } catch {}
    watchIdRef.current = navigator.geolocation.watchPosition(
      (pos) => {
        const payload = {
          session_id: sessionId,
          latitude: pos.coords.latitude,
          longitude: pos.coords.longitude,
          accuracy: pos.coords.accuracy,
        };
        if (gpsWsRef.current && gpsWsRef.current.readyState === WebSocket.OPEN) {
          gpsWsRef.current.send(JSON.stringify(payload));
        } else {
          api.post(`/surveyor/field-sessions/${sessionId}/location`, {
            latitude: pos.coords.latitude,
            longitude: pos.coords.longitude,
            accuracy: pos.coords.accuracy,
          }).catch(() => {});
        }
      },
      () => {},
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 },
    );
  };

  const stopGPS = () => {
    if (watchIdRef.current && navigator.geolocation) {
      navigator.geolocation.clearWatch(watchIdRef.current);
      watchIdRef.current = null;
    }
    if (gpsWsRef.current) {
      gpsWsRef.current.close();
      gpsWsRef.current = null;
    }
  };

  const handleStartSession = async () => {
    setMsg(""); setErr("");
    let startLat = null, startLng = null;
    if (navigator.geolocation) {
      try {
        const pos = await new Promise((res, rej) => navigator.geolocation.getCurrentPosition(res, rej, { timeout: 8000 }));
        startLat = pos.coords.latitude;
        startLng = pos.coords.longitude;
      } catch {}
    }
    try {
      const res = await api.post("/surveyor/field-sessions", {
        assignment_id: parseInt(id),
        start_latitude: startLat,
        start_longitude: startLng,
      });
      setActiveSession(res.data);
      sessionRef.current = res.data;
      startGPS(res.data.id);
      setMsg("Field session started. GPS tracking is active.");
      await load();
    } catch (e) { setErr(extractErrorMessage(e, "Failed to start field session.")); }
  };

  const handleEndSession = async () => {
    if (!activeSession) return;
    setMsg(""); setErr("");
    stopGPS();
    let endLat = null, endLng = null;
    if (navigator.geolocation) {
      try {
        const pos = await new Promise((res, rej) => navigator.geolocation.getCurrentPosition(res, rej, { timeout: 6000 }));
        endLat = pos.coords.latitude; endLng = pos.coords.longitude;
      } catch {}
    }
    try {
      await api.post(`/surveyor/field-sessions/${activeSession.id}/end`,
        endLat ? { latitude: endLat, longitude: endLng } : null);
      setActiveSession(null);
      sessionRef.current = null;
      setMsg("Field session ended. GPS tracking stopped.");
      await load();
    } catch (e) { setErr(extractErrorMessage(e, "Failed to end field session.")); }
  };

  const handleFinalSubmission = async () => {
    if (!window.confirm("Submit your completed fieldwork to Admin? This will end any active session and mark the assignment completed.")) {
      return;
    }
    setMsg(""); setErr("");
    setSubmitting(true);
    stopGPS();
    try {
      await api.post(`/surveyor/assignments/${id}/submit`);
      setActiveSession(null);
      sessionRef.current = null;
      setShowForm(false);
      setMsg("Final fieldwork submitted to Admin.");
      await load();
    } catch (e) {
      setErr(extractErrorMessage(e, "Failed to submit final fieldwork."));
    } finally {
      setSubmitting(false);
    }
  };

  const statusColor = (s) => {
    if (s === "completed") return "badge-success";
    if (["in_progress", "scheduled"].includes(s)) return "badge-info";
    if (s === "overdue") return "badge-danger";
    return "badge-warning";
  };

  return (
    <DashboardLayout title="Assignment Detail">
      {err && <div className="alert alert-error">{err}</div>}
      {msg && <div className="alert alert-success alert-toast" role="status">{msg}</div>}

      {loading ? <div>Loading assignment...</div> : assignment ? (
        <>
          <div className="card" style={{ marginBottom: "16px" }}>
            <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "12px" }}>
              <div>
                <h3 style={{ fontSize: "18px", color: "var(--emerald-900)" }}>
                  {assignment.survey_title || `Survey #${assignment.survey_id}`}
                </h3>
                <div style={{ display: "flex", gap: "8px", marginTop: "6px", flexWrap: "wrap" }}>
                  <span className={`badge ${statusColor(assignment.status)}`}>{assignment.status.replace(/_/g, " ")}</span>
                  <span style={{ fontSize: "13px", color: "var(--text-muted)" }}>Area: {assignment.assigned_area}</span>
                  {assignment.deadline_at && (
                    <span style={{ fontSize: "13px", color: "var(--text-muted)" }}>
                      Deadline: {formatDateTime(assignment.deadline_at)}
                    </span>
                  )}
                  {assignment.visit_target && (
                    <span style={{ fontSize: "13px", color: "var(--text-muted)" }}>
                      Target: {assignment.response_count}/{assignment.visit_target} visits
                    </span>
                  )}
                </div>
                {assignment.notes && (
                  <div className="alert alert-info" style={{ marginTop: "10px", fontSize: "13px" }}>
                    <strong>Notes:</strong> {assignment.notes}
                  </div>
                )}
              </div>

              <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
                {!activeSession ? (
                  <button className="btn btn-primary" onClick={handleStartSession}
                    disabled={["cancelled", "completed"].includes(assignment.status)}>
                    ▶ Start Field Session
                  </button>
                ) : (
                  <>
                    <div className="alert alert-success" style={{ margin: 0, padding: "8px 14px" }}>
                      🟢 Field Session Active
                    </div>
                    <button className="btn btn-danger" onClick={handleEndSession}>⏹ End Field Session</button>
                  </>
                )}
                {!["cancelled", "completed"].includes(assignment.status) && (
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={handleFinalSubmission}
                    disabled={submitting || (assignment.response_count || 0) < 1}
                    title={(assignment.response_count || 0) < 1 ? "Collect at least one response first" : "Submit completed fieldwork to Admin"}
                  >
                    {submitting ? "Submitting..." : "Final Submission"}
                  </button>
                )}
              </div>
            </div>
          </div>

          {activeSession && (
            <div className="card" style={{ marginBottom: "16px" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <div>
                  <strong>Active Session #{activeSession.id}</strong>
                  <div style={{ fontSize: "13px", color: "var(--text-secondary)", marginTop: "4px" }}>
                    Started: {formatTime(activeSession.started_at)}
                    {activeSession.start_latitude && (
                      <span style={{ marginLeft: "10px" }}>
                        GPS: {activeSession.start_latitude.toFixed(5)}, {activeSession.start_longitude.toFixed(5)}
                      </span>
                    )}
                  </div>
                </div>
                <button className="btn btn-primary" onClick={() => setShowForm(true)}>
                  + Collect Response
                </button>
              </div>
            </div>
          )}

          {showForm && activeSession && (
            <ResponseFormPage
              assignmentId={parseInt(id)}
              surveyId={assignment.survey_id}
              sessionId={activeSession.id}
              onDone={async () => { setShowForm(false); setMsg("Response saved."); await load(); }}
              onCancel={() => setShowForm(false)}
            />
          )}

          <div className="card">
            <h3 style={{ fontSize: "16px", color: "var(--emerald-900)", marginBottom: "12px" }}>
              Field Session History ({sessions.length})
            </h3>
            {sessions.length === 0 ? (
              <div style={{ color: "var(--text-muted)", fontSize: "14px" }}>No sessions started yet.</div>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr><th>Session</th><th>Started</th><th>Ended</th><th>Status</th><th>Responses</th></tr>
                  </thead>
                  <tbody>
                    {sessions.map(s => (
                      <tr key={s.id}>
                        <td>#{s.id}</td>
                        <td style={{ fontSize: "13px" }}>{formatDateTime(s.started_at)}</td>
                        <td style={{ fontSize: "13px" }}>{s.ended_at ? formatDateTime(s.ended_at) : "—"}</td>
                        <td><span className={`badge ${s.is_active ? "badge-success" : "badge-neutral"}`}>{s.is_active ? "Active" : "Ended"}</span></td>
                        <td>{s.response_count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      ) : null}
    </DashboardLayout>
  );
}
