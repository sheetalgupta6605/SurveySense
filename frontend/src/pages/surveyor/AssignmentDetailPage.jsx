import { formatDateTime, formatDate, formatTime } from "../../utils/dateTime";
import { useEffect, useState, useRef } from "react";
import { useParams, Link } from "react-router-dom";
import api, { extractErrorMessage } from "../../api/client";
import { openRealtimeSocket } from "../../utils/realtimeSocket";
import DashboardLayout from "../../components/DashboardLayout";
import ResponseFormPage from "./ResponseFormPage";
import { useAutoDismiss } from "../../hooks/useAutoDismiss";
import { queueGpsPoint, pendingGpsPoints, removeGpsPoint } from "../../utils/gpsQueue";
import { useAuth } from "../../context/AuthContext";
import { cacheSurveyQuestions, getPendingResponses } from "../../utils/offlineStorage";

export default function AssignmentDetailPage() {
  const { user } = useAuth();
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
  const gpsConnectionRef = useRef(null);
  const sessionRef = useRef(null);
  const trackingRef = useRef(false);
  const flushRef = useRef(null);
  const queueWritesRef = useRef(Promise.resolve());
  const gpsTimerRef = useRef(null);
  const gpsVisibilityRef = useRef(null);
  const recentGpsFixRef = useRef(null);
  const [gpsStatus, setGpsStatus] = useState("Waiting for GPS");
  const [lastGpsAt, setLastGpsAt] = useState(null);
  const [recentGpsFix, setRecentGpsFix] = useState(null);

  const load = async (silent = false) => {
    if (!silent) setLoading(true);
    setErr("");
    try {
      const [aRes, sRes] = await Promise.all([
        api.get(`/surveyor/assignments/${id}`),
        api.get("/surveyor/field-sessions", { params: { assignment_id: id } }),
      ]);
      setAssignment(aRes.data);
      if (sRes.data.some((session) => session.is_active)) {
        api.get(`/surveyor/surveys/${aRes.data.survey_id}/questions`)
          .then(({ data }) => cacheSurveyQuestions(user.id, aRes.data.survey_id, data)).catch(() => {});
      }
      if (!aRes.data.viewed_at) {
        try {
          await api.post(`/surveyor/assignments/${id}/viewed`);
          window.dispatchEvent(new Event("surveysense:counts-changed"));
        } catch { /* Leave the assignment unread if the update did not reach the server. */ }
      }
      setSessions(sRes.data);
      const active = sRes.data.find(s => s.is_active);
      setActiveSession(active || null);
      sessionRef.current = active || null;
    } catch (e) { setErr(extractErrorMessage(e, "Failed to load assignment.")); }
    finally { if (!silent) setLoading(false); }
  };

  useEffect(() => {
    load();
    const onResponsesSynced = () => load(true);
    window.addEventListener("surveysense:responses-synced", onResponsesSynced);
    return () => { window.removeEventListener("surveysense:responses-synced", onResponsesSynced); stopGPS(); };
  }, [id]);

  useEffect(() => {
    if (!activeSession?.id) return undefined;
    startGPS(activeSession.id);
    return () => stopGPS();
  }, [activeSession?.id]);

  const startGPS = (sessionId) => {
    if (!navigator.geolocation) { setGpsStatus("GPS unavailable in this browser"); return; }
    if (trackingRef.current) return;
    trackingRef.current = true;
    gpsConnectionRef.current = openRealtimeSocket({
      path: "/ws/surveyor-gps",
      gps: true,
      onOpen: () => { setGpsStatus("Live tracking connected"); flushGps(sessionId).catch(() => {}); },
      onStatus: (state) => {
        if (state === "reconnecting") setGpsStatus("Connection interrupted; retrying");
        else if (state === "disconnected") setGpsStatus("Tracking connection closed; please sign in again if needed");
      },
    });
    gpsTimerRef.current = setInterval(() => flushGps(sessionId).catch(() => {}), 5000);
    const startWatch = () => {
      if (watchIdRef.current !== null) navigator.geolocation.clearWatch(watchIdRef.current);
      watchIdRef.current = navigator.geolocation.watchPosition(
      (pos) => {
        if (!trackingRef.current) return;
        const payload = {
          session_id: sessionId,
          latitude: pos.coords.latitude,
          longitude: pos.coords.longitude,
          accuracy: pos.coords.accuracy,
          recorded_at: new Date(pos.timestamp).toISOString(),
        };
        setLastGpsAt(new Date(pos.timestamp).toISOString());
        const fix = { lat: pos.coords.latitude, lng: pos.coords.longitude, acc: pos.coords.accuracy, capturedAt: new Date(pos.timestamp).toISOString() };
        recentGpsFixRef.current = fix;
        setRecentGpsFix(fix);
        const { session_id, ...point } = payload;
        queueWritesRef.current = queueWritesRef.current.then(() => queueGpsPoint(user.id, sessionId, point));
        queueWritesRef.current
          .then(() => flushGps(sessionId))
          .catch(() => setGpsStatus("GPS points are waiting to sync; check your connection and browser storage"));
      },
      (error) => {
        if (!trackingRef.current) return;
        if (error.code === 1) { recentGpsFixRef.current = null; setRecentGpsFix(null); }
        setGpsStatus(error.code === 1 ? "Location permission denied; enable location access" : "GPS temporarily unavailable; waiting for a fix");
      },
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 },
      );
    };
    startWatch();
    gpsVisibilityRef.current = () => {
      if (document.visibilityState === "visible" && trackingRef.current) startWatch();
    };
    document.addEventListener("visibilitychange", gpsVisibilityRef.current);
  };

  const flushGps = (sessionId) => {
    if (flushRef.current) return flushRef.current;
    const operation = (async () => {
      let records;
      while ((records = await pendingGpsPoints(user.id, sessionId)).length) for (const record of records) {
        try {
          await api.post(`/surveyor/field-sessions/${sessionId}/location`, record.point);
          await removeGpsPoint(record.id);
        } catch (error) {
          if (error.response?.status === 422) {
            await removeGpsPoint(record.id);
            setGpsStatus("An unreliable GPS fix was skipped");
            continue;
          }
          setGpsStatus("Offline: GPS points are queued for sync");
          throw error;
        }
      }
      if (navigator.onLine) setGpsStatus("GPS points synced");
    })();
    flushRef.current = operation.finally(() => { flushRef.current = null; });
    return flushRef.current;
  };

  const stopGPS = () => {
    trackingRef.current = false;
    if (gpsVisibilityRef.current) { document.removeEventListener("visibilitychange", gpsVisibilityRef.current); gpsVisibilityRef.current = null; }
    recentGpsFixRef.current = null;
    setRecentGpsFix(null);
    if (gpsTimerRef.current) { clearInterval(gpsTimerRef.current); gpsTimerRef.current = null; }
    if (watchIdRef.current !== null && navigator.geolocation) {
      navigator.geolocation.clearWatch(watchIdRef.current);
      watchIdRef.current = null;
    }
    if (gpsConnectionRef.current) { gpsConnectionRef.current(); gpsConnectionRef.current = null; }
  };

  const handleStartSession = async () => {
    setMsg(""); setErr("");
    if (!navigator.geolocation) { setErr("GPS is unavailable in this browser."); return; }
    let position;
    try {
      position = await new Promise((res, rej) => navigator.geolocation.getCurrentPosition(res, rej, { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }));
    } catch { setErr("Could not get your starting location. Allow location access and try again."); return; }
    try {
      const res = await api.post("/surveyor/field-sessions", {
        assignment_id: parseInt(id),
        start_latitude: position.coords.latitude,
        start_longitude: position.coords.longitude,
        start_accuracy: position.coords.accuracy,
      });
      setActiveSession(res.data);
      sessionRef.current = res.data;
      setMsg("Field session started. GPS tracking is active.");
      await load();
    } catch (e) { setErr(extractErrorMessage(e, "Failed to start field session.")); }
  };

  const handleEndSession = async () => {
    if (!activeSession) return;
    setMsg(""); setErr("");
    let endLat = null, endLng = null, endAccuracy = null, endTime = null;
    if (navigator.geolocation) {
      try {
        const pos = await new Promise((res, rej) => navigator.geolocation.getCurrentPosition(res, rej, { timeout: 6000 }));
        endLat = pos.coords.latitude; endLng = pos.coords.longitude; endAccuracy = pos.coords.accuracy; endTime = new Date(pos.timestamp).toISOString();
      } catch { setErr("Could not get your final location. Allow location access and try again."); return; }
    }
    if (endLat === null || endLng === null) { setErr("GPS is unavailable. A final location is required to end fieldwork."); return; }
    try {
      stopGPS();
      await queueWritesRef.current;
      await flushGps(activeSession.id);
      await api.post(`/surveyor/field-sessions/${activeSession.id}/end`,
        { latitude: endLat, longitude: endLng, accuracy: endAccuracy, recorded_at: endTime });
      stopGPS();
      setActiveSession(null);
      sessionRef.current = null;
      setMsg("Field session ended. GPS tracking stopped.");
      await load();
    } catch (e) { startGPS(activeSession.id); setErr(extractErrorMessage(e, "Could not sync GPS points. Reconnect and try ending fieldwork again.")); }
  };

  const handleFinalSubmission = async () => {
    if (!window.confirm("Submit your completed fieldwork to Admin? This will end any active session and mark the assignment completed.")) {
      return;
    }
    setMsg(""); setErr("");
    setSubmitting(true);
    try {
      const pending = await getPendingResponses(user.id);
      if (pending.some((response) => String(response.assignment_id) === String(id))) {
        throw new Error("Sync your saved offline responses before final submission.");
      }
      if (activeSession) {
        if (!navigator.geolocation) throw new Error("GPS is unavailable; end fieldwork with a final location first.");
        const pos = await new Promise((resolve, reject) => navigator.geolocation.getCurrentPosition(resolve, reject, { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }));
        stopGPS();
        try {
          await queueWritesRef.current;
          await flushGps(activeSession.id);
          await api.post(`/surveyor/field-sessions/${activeSession.id}/end`, { latitude: pos.coords.latitude, longitude: pos.coords.longitude, accuracy: pos.coords.accuracy, recorded_at: new Date(pos.timestamp).toISOString() });
        } catch (error) { startGPS(activeSession.id); throw error; }
        stopGPS();
        setActiveSession(null);
        sessionRef.current = null;
      }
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
                  <strong>Active Session #{activeSession.session_number ?? activeSession.id}</strong>
                  <div style={{ fontSize: "13px", color: "var(--text-secondary)" }}>{gpsStatus}{lastGpsAt ? ` · Last GPS: ${formatDateTime(lastGpsAt)}` : ""}</div>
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
              recentGpsFix={recentGpsFix}
              getLatestGpsFix={() => recentGpsFixRef.current}
              onDone={async ({ offline } = {}) => { setShowForm(false); setMsg(offline ? "Saved offline. This response will sync when you reconnect." : "Response saved."); if (!offline) await load(); }}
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
                        <td>#{s.session_number ?? s.id}</td>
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
