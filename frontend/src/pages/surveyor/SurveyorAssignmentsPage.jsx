import { formatDateTime, formatDate, formatTime } from "../../utils/dateTime";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api, { extractErrorMessage } from "../../api/client";
import DashboardLayout from "../../components/DashboardLayout";

export default function SurveyorAssignmentsPage() {
  const [assignments, setAssignments] = useState([]);
  const [statusFilter, setStatusFilter] = useState("all");
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState("");

  const load = async () => {
    setLoading(true); setErr("");
    try {
      const res = await api.get("/surveyor/assignments", { params: { status: statusFilter, page_size: 50 } });
      setAssignments(res.data.items);
    } catch (e) { setErr(extractErrorMessage(e, "Failed to load assignments.")); }
    finally { setLoading(false); }
  };

  useEffect(() => { load(); }, [statusFilter]);

  const statusColor = (s) => {
    if (s === "completed") return "badge-success";
    if (["in_progress", "scheduled"].includes(s)) return "badge-info";
    if (s === "overdue") return "badge-danger";
    if (["paused", "cancelled"].includes(s)) return "badge-neutral";
    return "badge-warning";
  };

  return (
    <DashboardLayout title="My Assignments">
      {err && <div className="alert alert-error">{err}</div>}

      <div className="card" style={{ marginBottom: "16px" }}>
        <select className="form-control" style={{ width: "180px" }} value={statusFilter}
          onChange={e => setStatusFilter(e.target.value)}>
          <option value="all">All Statuses</option>
          <option value="not_started">Not Started</option>
          <option value="scheduled">Scheduled</option>
          <option value="in_progress">In Progress</option>
          <option value="completed">Completed</option>
          <option value="overdue">Overdue</option>
          <option value="paused">Paused</option>
        </select>
      </div>

      <div className="card">
        {loading ? <div>Loading your assignments...</div> : assignments.length === 0 ? (
          <div style={{ color: "var(--text-muted)" }}>No assignments found.</div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Survey</th><th>Area</th><th>Status</th><th>Deadline</th><th>Target</th><th>Responses</th><th>Actions</th></tr>
              </thead>
              <tbody>
                {assignments.map(a => (
                  <tr key={a.id}>
                    <td style={{ fontWeight: 600 }}>{a.survey_title || `Survey #${a.survey_id}`} {!a.viewed_at && <span className="badge badge-info">New</span>}</td>
                    <td>{a.assigned_area}</td>
                    <td><span className={`badge ${statusColor(a.status)}`}>{a.status.replace(/_/g, " ")}</span></td>
                    <td style={{ fontSize: "13px" }}>{a.deadline_at ? formatDate(a.deadline_at) : "—"}</td>
                    <td>{a.visit_target || "—"}</td>
                    <td>{a.response_count ?? 0}</td>
                    <td>
                      <Link to={`/surveyor/assignments/${a.id}`} className="btn btn-primary btn-sm">Open</Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </DashboardLayout>
  );
}
