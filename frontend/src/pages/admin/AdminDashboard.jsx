import { formatDateTime, formatDate, formatTime } from "../../utils/dateTime";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  ClipboardCheck,
  ClipboardList,
  Clock,
  FileCheck2,
  Map,
  Plus,
  Users,
} from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import api, { extractErrorMessage } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import DashboardLayout from "../../components/DashboardLayout";
import StatusBadge from "../../components/StatusBadge";

export default function AdminDashboard() {
  const { user } = useAuth();
  const [stats, setStats] = useState(null);
  const [overview, setOverview] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const load = async () => {
      try {
        const [dashRes, analyticsRes] = await Promise.all([
          api.get("/admin/dashboard"),
          api.get("/admin/analytics/overview").catch(() => ({ data: null })),
        ]);
        setStats(dashRes.data);
        setOverview(analyticsRes.data);
      } catch (err) {
        setError(extractErrorMessage(err, "Failed to load dashboard."));
      } finally {
        setLoading(false);
      }
    };
    load();
  }, []);

  const todayFormatted = formatDate(new Date(), {
      weekday: "long",
      day: "numeric",
      month: "long",
      year: "numeric",
    })
    .toUpperCase();

  const totalSurveys = stats?.total_surveys ?? 0;
  const activeSurveys = stats?.active_surveys ?? 0;
  const draftOrOtherSurveys = Math.max(0, totalSurveys - activeSurveys);
  const livePercent = totalSurveys > 0 ? Math.round((activeSurveys / totalSurveys) * 100) : 0;

  const totalAssignments = stats?.assignments_count ?? 0;
  const completedAssignments = stats?.completed_assignments_count ?? 0;
  const pendingAssignments = Math.max(0, totalAssignments - completedAssignments);
  const closedPercent = totalAssignments > 0 ? Math.round((completedAssignments / totalAssignments) * 100) : 0;

  const totalResponses = overview?.summary?.total_responses ?? 0;
  const gpsTaggedResponses = overview?.summary?.gps_tagged_responses ?? 0;

  const statusChartData = [
    { name: "Active Surveys", count: activeSurveys },
    { name: "Draft / Inactive", count: draftOrOtherSurveys },
    { name: "Completed Tasks", count: completedAssignments },
    { name: "Open Tasks", count: pendingAssignments },
  ];

  return (
    <DashboardLayout title="Dashboard">
      {error && <div className="alert alert-error">{error}</div>}
      {loading ? (
        <div className="card">Loading dashboard metrics from MySQL...</div>
      ) : stats ? (
        <>
          <section className="hero-banner">
            <div>
              <div className="hero-date">{todayFormatted}</div>
              <h2 className="hero-title">Welcome back, {user?.full_name || "Admin"}</h2>
              <p className="hero-subtitle">
                Monitor field operations, survey progress, and live response analytics.
              </p>
            </div>
            <div className="hero-actions">
              <Link to="/admin/surveys/new" className="hero-btn-primary">
                <Plus size={16} />
                New Survey
              </Link>
              <Link to="/admin/assignments" className="hero-btn-ghost">
                <ClipboardCheck size={15} />
                Assign Survey
              </Link>
              <Link to="/admin/live-map" className="hero-btn-ghost">
                <Map size={15} />
                Live Map
              </Link>
              <Link to="/admin/analytics" className="hero-btn-ghost">
                <BarChart3 size={15} />
                Analytics
              </Link>
            </div>
          </section>

          <div className="kpi-grid-3">
            <div className="kpi-card">
              <div className="kpi-top">
                <div>
                  <div className="kpi-label">Total Surveys</div>
                  <div className="kpi-value">{totalSurveys}</div>
                </div>
                <div className="kpi-icon-badge kpi-icon-green">
                  <ClipboardList size={18} />
                </div>
              </div>
              <div className="kpi-bottom">
                <span>All surveys in repository</span>
                <span className="kpi-pill kpi-pill-green">{draftOrOtherSurveys} non-live</span>
              </div>
            </div>

            <div className="kpi-card">
              <div className="kpi-top">
                <div>
                  <div className="kpi-label">Active Surveys</div>
                  <div className="kpi-value">{activeSurveys}</div>
                </div>
                <div className="kpi-icon-badge kpi-icon-green">
                  <CheckCircle2 size={18} />
                </div>
              </div>
              <div className="kpi-bottom">
                <span>Published &amp; collecting responses</span>
                <span className="kpi-pill kpi-pill-green">{livePercent}% live</span>
              </div>
            </div>

            <div className="kpi-card">
              <div className="kpi-top">
                <div>
                  <div className="kpi-label">Approved Surveyors</div>
                  <div className="kpi-value">{stats.approved_surveyors}</div>
                </div>
                <div className="kpi-icon-badge kpi-icon-green">
                  <Users size={18} />
                </div>
              </div>
              <div className="kpi-bottom">
                <span>{stats.total_users} total registered users</span>
                <span className={`kpi-pill ${stats.pending_approvals > 0 ? "kpi-pill-warning" : "kpi-pill-green"}`}>
                  {stats.pending_approvals} pending approval
                </span>
              </div>
            </div>

            <div className="kpi-card">
              <div className="kpi-top">
                <div>
                  <div className="kpi-label">Completed Assignments</div>
                  <div className="kpi-value">{completedAssignments}</div>
                </div>
                <div className="kpi-icon-badge kpi-icon-green">
                  <FileCheck2 size={18} />
                </div>
              </div>
              <div className="kpi-bottom">
                <span>{totalAssignments} total assignments</span>
                <span className="kpi-pill kpi-pill-green">{closedPercent}% closed</span>
              </div>
            </div>

            <div className="kpi-card">
              <div className="kpi-top">
                <div>
                  <div className="kpi-label">Open Assignments</div>
                  <div className="kpi-value">{pendingAssignments}</div>
                </div>
                <div className="kpi-icon-badge kpi-icon-warning">
                  <Clock size={18} />
                </div>
              </div>
              <div className="kpi-bottom">
                <span>Assignments awaiting completion</span>
                <span className="kpi-pill kpi-pill-green">{totalResponses} responses</span>
              </div>
            </div>

            <div className="kpi-card">
              <div className="kpi-top">
                <div>
                  <div className="kpi-label">GPS-Tagged Responses</div>
                  <div className="kpi-value">{gpsTaggedResponses}</div>
                </div>
                <div className="kpi-icon-badge kpi-icon-green">
                  <Map size={18} />
                </div>
              </div>
              <div className="kpi-bottom">
                <span>Responses with captured coordinates</span>
                <span className="kpi-pill kpi-pill-green">
                  {totalResponses} total
                </span>
              </div>
            </div>
          </div>

          <div className="grid-2" style={{ marginBottom: "20px" }}>
            <div className="card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "14px" }}>
                <h3 style={{ fontSize: "16px", color: "var(--text-primary)" }}>Survey &amp; Task Breakdown</h3>
                <Link to="/admin/analytics" className="btn btn-secondary btn-sm">
                  Full Analytics
                </Link>
              </div>
              <div style={{ width: "100%", height: 260 }}>
                <ResponsiveContainer>
                  <BarChart data={statusChartData} margin={{ top: 10, right: 12, left: -12, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis dataKey="name" tick={{ fontSize: 12, fill: "var(--text-secondary)" }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "var(--text-secondary)" }} />
                    <Tooltip />
                    <Bar dataKey="count" fill="#C78368" stroke="#49372F" strokeWidth={1} radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "14px" }}>
                <h3 style={{ fontSize: "16px", color: "var(--text-primary)" }}>Recent System Activities</h3>
                <Link to="/admin/audit-logs" className="btn btn-secondary btn-sm">
                  Audit Logs
                </Link>
              </div>
              {stats.recent_activities.length === 0 ? (
                <p style={{ color: "var(--text-muted)", fontSize: "14px" }}>No recent activities.</p>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Action</th>
                        <th>Actor</th>
                        <th>Entity</th>
                        <th>Time</th>
                      </tr>
                    </thead>
                    <tbody>
                      {stats.recent_activities.slice(0, 6).map((a) => (
                        <tr key={a.id}>
                          <td style={{ fontWeight: 500, fontSize: "13px" }}>{a.action}</td>
                          <td style={{ fontSize: "13px" }}>{a.actor_name || "System"}</td>
                          <td>
                            <span className="badge badge-success">{a.entity_type}</span>
                          </td>
                          <td style={{ fontSize: "12px", color: "var(--text-muted)", whiteSpace: "nowrap" }}>
                            {formatDateTime(a.created_at)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>

          <div className="card">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "14px" }}>
              <h3 style={{ fontSize: "16px", color: "var(--text-primary)" }}>Recent Registrations</h3>
              <Link to="/admin/users?status=pending_approval" className="btn btn-secondary btn-sm">
                Review Requests
              </Link>
            </div>
            {stats.recent_registrations.length === 0 ? (
              <p style={{ color: "var(--text-muted)", fontSize: "14px" }}>No registrations yet.</p>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Role</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {stats.recent_registrations.map((u) => (
                      <tr key={u.id}>
                        <td>
                          <div style={{ fontWeight: 600 }}>{u.full_name}</div>
                          <div style={{ fontSize: "12px", color: "var(--text-muted)" }}>{u.email}</div>
                        </td>
                        <td><StatusBadge value={u.role} /></td>
                        <td>{u.role !== "admin" && <StatusBadge value={u.approval_status} />}</td>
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
