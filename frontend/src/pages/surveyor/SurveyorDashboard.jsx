import { formatDateTime, formatDate, formatTime } from "../../utils/dateTime";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Briefcase, CheckCircle2, ClipboardList } from "lucide-react";
import api, { extractErrorMessage } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import DashboardLayout from "../../components/DashboardLayout";

export default function SurveyorDashboard() {
  const { user } = useAuth();
  const [stats, setStats] = useState(null);
  const [assignments, setAssignments] = useState([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const load = async () => {
      try {
        const [dRes, aRes] = await Promise.all([
          api.get("/surveyor/dashboard"),
          api.get("/surveyor/assignments", { params: { page_size: 10 } }),
        ]);
        setStats(dRes.data);
        setAssignments(aRes.data.items);
      } catch (err) {
        setError(extractErrorMessage(err, "Failed to load surveyor dashboard."));
      } finally {
        setLoading(false);
      }
    };
    load();
  }, []);

  const statusColor = (s) => {
    if (s === "completed") return "badge-success";
    if (["in_progress", "scheduled"].includes(s)) return "badge-info";
    if (s === "overdue") return "badge-danger";
    return "badge-warning";
  };

  const todayFormatted = formatDate(new Date(), {
      weekday: "long",
      day: "numeric",
      month: "long",
      year: "numeric",
    })
    .toUpperCase();

  return (
    <DashboardLayout title="Dashboard">
      {error && <div className="alert alert-error">{error}</div>}
      {loading ? (
        <div className="card">Loading...</div>
      ) : stats ? (
        <>
          <section className="hero-banner">
            <div>
              <div className="hero-date">{todayFormatted}</div>
              <h2 className="hero-title">Welcome back, {user?.full_name || "Surveyor"}</h2>
              <p className="hero-subtitle">
                View your assigned survey areas, start field sessions, and submit verified responses.
              </p>
            </div>
            <div className="hero-actions">
              <Link to="/surveyor/assignments" className="hero-btn-primary">
                <Briefcase size={15} />
                My Assignments
              </Link>
              <Link to="/surveyor/surveys" className="hero-btn-ghost">
                <ClipboardList size={15} />
                Published Surveys
              </Link>
            </div>
          </section>

          <div className="kpi-grid-3">
            <div className="kpi-card">
              <div className="kpi-top">
                <div>
                  <div className="kpi-label">My Assignments</div>
                  <div className="kpi-value">{stats.assigned_count}</div>
                </div>
                <div className="kpi-icon-badge kpi-icon-green">
                  <Briefcase size={18} />
                </div>
              </div>
              <div className="kpi-bottom">
                <span>Assigned field tasks</span>
                <span className="kpi-pill kpi-pill-green">Active</span>
              </div>
            </div>

            <div className="kpi-card">
              <div className="kpi-top">
                <div>
                  <div className="kpi-label">Completed</div>
                  <div className="kpi-value">{stats.completed_assignments_count}</div>
                </div>
                <div className="kpi-icon-badge kpi-icon-green">
                  <CheckCircle2 size={18} />
                </div>
              </div>
              <div className="kpi-bottom">
                <span>Assignments finished</span>
                <span className="kpi-pill kpi-pill-green">Done</span>
              </div>
            </div>

            <div className="kpi-card">
              <div className="kpi-top">
                <div>
                  <div className="kpi-label">Published Surveys</div>
                  <div className="kpi-value">{stats.published_surveys_count}</div>
                </div>
                <div className="kpi-icon-badge kpi-icon-green">
                  <ClipboardList size={18} />
                </div>
              </div>
              <div className="kpi-bottom">
                <span>Available survey templates</span>
                <span className="kpi-pill kpi-pill-green">Live</span>
              </div>
            </div>
          </div>

          <div className="card">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "14px" }}>
              <h3 style={{ fontSize: "16px", color: "var(--text-primary)" }}>My Assignments</h3>
              <Link to="/surveyor/assignments" className="btn btn-secondary btn-sm">
                View All
              </Link>
            </div>
            {assignments.length === 0 ? (
              <p style={{ color: "var(--text-muted)", fontSize: "14px" }}>No assignments yet.</p>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Survey</th>
                      <th>Area</th>
                      <th>Status</th>
                      <th>Deadline</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {assignments.map((a) => (
                      <tr key={a.id}>
                        <td style={{ fontWeight: 600 }}>{a.survey_title || `Survey #${a.survey_id}`}</td>
                        <td>{a.assigned_area}</td>
                        <td>
                          <span className={`badge ${statusColor(a.status)}`}>{a.status.replace(/_/g, " ")}</span>
                        </td>
                        <td style={{ fontSize: "13px" }}>
                          {a.deadline_at ? formatDate(a.deadline_at) : "—"}
                        </td>
                        <td>
                          <Link to={`/surveyor/assignments/${a.id}`} className="btn btn-primary btn-sm">
                            Open
                          </Link>
                        </td>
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
