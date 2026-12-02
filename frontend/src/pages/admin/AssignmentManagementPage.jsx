import { formatDateTime, formatDate, formatTime } from "../../utils/dateTime";
import { useEffect, useState } from "react";
import api, { extractErrorMessage } from "../../api/client";
import DashboardLayout from "../../components/DashboardLayout";
import Modal from "../../components/Modal";
import StatusBadge from "../../components/StatusBadge";
import { useAutoDismiss } from "../../hooks/useAutoDismiss";
import { istInputToUtc } from "../../utils/dateTime";

export default function AssignmentManagementPage() {
  const [assignments, setAssignments] = useState([]);
  const [surveys, setSurveys] = useState([]);
  const [surveyors, setSurveyors] = useState([]);
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  useAutoDismiss(msg, setMsg);
  const [createOpen, setCreateOpen] = useState(false);
  const [viewResponse, setViewResponse] = useState(null);
  const [statusFilter, setStatusFilter] = useState("all");

  const [form, setForm] = useState({
    survey_id: "", surveyor_id: "", assigned_area: "",
    deadline_at: "", visit_target: "", notes: "",
  });

  const load = async () => {
    setLoading(true);
    try {
      const [aRes, sRes, uRes] = await Promise.all([
        api.get("/admin/assignments", { params: { status: statusFilter, page_size: 50 } }),
        api.get("/admin/surveys", { params: { status: "published", page_size: 100 } }),
        api.get("/admin/users", { params: { role: "surveyor", page_size: 100 } }),
      ]);
      setAssignments(aRes.data.items);
      setSurveys(sRes.data.items);
      setSurveyors(uRes.data.items.filter(u => u.approval_status === "approved"));
    } catch (e) {
      setErr(extractErrorMessage(e, "Failed to load data."));
    } finally { setLoading(false); }
  };

  useEffect(() => { load(); }, [statusFilter]);

  const handleCreate = async (e) => {
    e.preventDefault();
    setMsg(""); setErr("");
    try {
      await api.post("/admin/assignments", {
        survey_id: parseInt(form.survey_id),
        surveyor_id: parseInt(form.surveyor_id),
        assigned_area: form.assigned_area,
        deadline_at: form.deadline_at ? istInputToUtc(form.deadline_at) : null,
        visit_target: form.visit_target ? parseInt(form.visit_target) : null,
        notes: form.notes || null,
      });
      setMsg("Assignment created successfully.");
      setCreateOpen(false);
      setForm({ survey_id: "", surveyor_id: "", assigned_area: "", deadline_at: "", visit_target: "", notes: "" });
      await load();
    } catch (e) {
      setErr(extractErrorMessage(e, "Failed to create assignment."));
    }
  };

  const handleAction = async (id, action) => {
    setMsg(""); setErr("");
    try {
      await api.post(`/admin/assignments/${id}/${action}`);
      setMsg(`Assignment ${action}d.`);
      await load();
    } catch (e) {
      setErr(extractErrorMessage(e, `Failed to ${action} assignment.`));
    }
  };

  const statusColor = (s) => {
    if (["completed"].includes(s)) return "badge-success";
    if (["in_progress", "scheduled"].includes(s)) return "badge-info";
    if (["overdue"].includes(s)) return "badge-danger";
    if (["paused", "cancelled"].includes(s)) return "badge-neutral";
    return "badge-warning";
  };

  return (
    <DashboardLayout title="Assignment Management">
      {msg && <div className="alert alert-success alert-toast" role="status">{msg}</div>}
      {err && <div className="alert alert-error">{err}</div>}

      <div className="card" style={{ marginBottom: "18px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "10px" }}>
          <select className="form-control" style={{ width: "180px" }} value={statusFilter}
            onChange={e => setStatusFilter(e.target.value)}>
            <option value="all">All Statuses</option>
            <option value="not_started">Not Started</option>
            <option value="scheduled">Scheduled</option>
            <option value="in_progress">In Progress</option>
            <option value="completed">Completed</option>
            <option value="overdue">Overdue</option>
            <option value="paused">Paused</option>
            <option value="cancelled">Cancelled</option>
          </select>
          <button type="button" className="btn btn-primary" onClick={() => setCreateOpen(true)}>
            + Create Assignment
          </button>
        </div>
      </div>

      <div className="card">
        {loading ? <div>Loading assignments...</div> : assignments.length === 0 ? (
          <div style={{ color: "var(--text-muted)" }}>No assignments found. Create one to get started.</div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Survey</th>
                  <th>Surveyor</th>
                  <th>Area</th>
                  <th>Status</th>
                  <th>Deadline</th>
                  <th>Responses</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {assignments.map(a => (
                  <tr key={a.id}>
                    <td>
                      <div style={{ fontWeight: 600 }}>{a.survey_title || `Survey #${a.survey_id}`}</div>
                    </td>
                    <td>{a.surveyor_name || `Surveyor #${a.surveyor_id}`}</td>
                    <td>{a.assigned_area}</td>
                    <td><span className={`badge ${statusColor(a.status)}`}>{a.status.replace(/_/g, " ")}</span></td>
                    <td style={{ fontSize: "13px" }}>
                      {a.deadline_at ? formatDate(a.deadline_at) : "No deadline"}
                    </td>
                    <td style={{ textAlign: "center" }}>{a.response_count ?? 0}</td>
                    <td>
                      <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                        {a.status === "in_progress" && (
                          <button className="btn btn-secondary btn-sm" onClick={() => handleAction(a.id, "pause")}>Pause</button>
                        )}
                        {a.status === "paused" && (
                          <button className="btn btn-primary btn-sm" onClick={() => handleAction(a.id, "resume")}>Resume</button>
                        )}
                        {!["cancelled", "completed"].includes(a.status) && (
                          <button className="btn btn-danger btn-sm" onClick={() => handleAction(a.id, "cancel")}>Cancel</button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <Modal open={createOpen} title="Create Assignment" onClose={() => setCreateOpen(false)}>
        <form onSubmit={handleCreate}>
          <div className="form-group">
            <label>Survey (Published) *</label>
            <select className="form-control" required value={form.survey_id}
              onChange={e => setForm({ ...form, survey_id: e.target.value })}>
              <option value="">Select survey...</option>
              {surveys.map(s => <option key={s.id} value={s.id}>{s.title}</option>)}
            </select>
          </div>
          <div className="form-group">
            <label>Approved Surveyor *</label>
            <select className="form-control" required value={form.surveyor_id}
              onChange={e => setForm({ ...form, surveyor_id: e.target.value })}>
              <option value="">Select surveyor...</option>
              {surveyors.map(u => <option key={u.id} value={u.id}>{u.full_name} ({u.email})</option>)}
            </select>
          </div>
          <div className="form-group">
            <label>Assigned Area *</label>
            <input className="form-control" required value={form.assigned_area}
              onChange={e => setForm({ ...form, assigned_area: e.target.value })} />
          </div>
          <div className="grid-2">
            <div className="form-group">
              <label>Deadline (IST)</label>
              <input type="datetime-local" className="form-control" value={form.deadline_at}
                onChange={e => setForm({ ...form, deadline_at: e.target.value })} />
            </div>
            <div className="form-group">
              <label>Visit Target</label>
              <input type="number" className="form-control" min={1} value={form.visit_target}
                onChange={e => setForm({ ...form, visit_target: e.target.value })} />
            </div>
          </div>
          <div className="form-group">
            <label>Notes / Instructions</label>
            <textarea rows={3} className="form-control" value={form.notes}
              onChange={e => setForm({ ...form, notes: e.target.value })} />
          </div>
          <button type="submit" className="btn btn-primary">Create Assignment</button>
        </form>
      </Modal>
    </DashboardLayout>
  );
}
