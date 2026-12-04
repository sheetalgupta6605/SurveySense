import { useEffect, useState } from "react";
import api, { extractErrorMessage } from "../api/client";
import { useAuth } from "../context/AuthContext";
import DashboardLayout from "../components/DashboardLayout";
import FieldSessionMap from "../components/FieldSessionMap";
import { SessionInformation } from "./admin/LiveTrackingPage";
import { formatDateTime } from "../utils/dateTime";

export default function FieldworkHistoryPage() {
  const { user } = useAuth();
  const [sessions, setSessions] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!user?.role) return undefined;
    let cancelled = false;
    const path = user.role === "admin" ? "/admin/live-map/sessions" : "/surveyor/field-sessions/history";
    api.get(path).then((res) => { if (!cancelled) setSessions(res.data.filter((s) => !s.is_active)); })
      .catch((err) => { if (!cancelled) setError(extractErrorMessage(err, "Unable to load fieldwork history.")); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [user?.role]);
  const selected = sessions.find((session) => session.session_id === selectedId) || null;
  return <DashboardLayout title="Fieldwork History">
    {error && <div className="alert alert-error">{error}</div>}
    <div className="field-tracking-grid">
      <FieldSessionMap selected={selected} />
      <div className="card"><h3>Completed Fieldwork</h3>
        {loading ? <p>Loading fieldwork...</p> : sessions.length === 0 ? <p>No completed fieldwork sessions yet.</p> : <div className="field-session-list">{sessions.map((session) => <button type="button" className="field-session-button" aria-pressed={selectedId === session.session_id} key={session.session_id} onClick={() => setSelectedId(session.session_id)}><strong>{session.surveyor_name}</strong> · Session #{session.session_number ?? session.session_id}<br />{session.survey_title}<br /><small>{formatDateTime(session.started_at)} · {session.response_count} responses</small></button>)}</div>}
        <hr style={{ margin: "16px 0", border: 0, borderTop: "1px solid var(--border)" }} /><SessionInformation session={selected} />
      </div>
    </div>
  </DashboardLayout>;
}
