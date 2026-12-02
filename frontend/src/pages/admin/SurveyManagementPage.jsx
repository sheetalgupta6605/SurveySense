import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api, { extractErrorMessage } from "../../api/client";
import DashboardLayout from "../../components/DashboardLayout";
import StatusBadge from "../../components/StatusBadge";
import { useAutoDismiss } from "../../hooks/useAutoDismiss";

export default function SurveyManagementPage() {
  const [surveys, setSurveys] = useState([]);
  const [statusFilter, setStatusFilter] = useState("all");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  useAutoDismiss(msg, setMsg);

  const loadSurveys = async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.get("/admin/surveys", {
        params: { status: statusFilter, search: search || undefined, page_size: 50 },
      });
      setSurveys(res.data.items);
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load surveys."));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadSurveys();
  }, [statusFilter]);

  const handlePublish = async (id) => {
    setMsg("");
    setError("");
    try {
      await api.post(`/admin/surveys/${id}/publish`);
      setMsg("Survey published.");
      await loadSurveys();
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to publish survey."));
    }
  };

  const handleDraft = async (id) => {
    setMsg("");
    setError("");
    try {
      await api.post(`/admin/surveys/${id}/draft`);
      setMsg("Survey moved to draft.");
      await loadSurveys();
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to move survey to draft."));
    }
  };

  const handleDelete = async (id) => {
    if (!window.confirm("Delete this draft survey?")) return;
    setMsg("");
    setError("");
    try {
      await api.delete(`/admin/surveys/${id}`);
      setMsg("Draft survey deleted.");
      await loadSurveys();
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to delete survey."));
    }
  };

  return (
    <DashboardLayout title="Survey Management">
      {msg && <div className="alert alert-success alert-toast" role="status">{msg}</div>}
      {error && <div className="alert alert-error">{error}</div>}

      <div className="card" style={{ marginBottom: "18px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "12px" }}>
          <div style={{ display: "flex", gap: "10px", flexWrap: "wrap" }}>
            <select
              className="form-control"
              style={{ width: "170px" }}
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              <option value="all">All Statuses</option>
              <option value="draft">Draft</option>
              <option value="published">Published</option>
            </select>
            <input
              className="form-control"
              style={{ width: "240px" }}
              placeholder="Search title, category, area..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <button type="button" className="btn btn-secondary" onClick={loadSurveys}>
              Search
            </button>
          </div>
          <Link to="/admin/surveys/new" className="btn btn-primary">
            + Create Survey
          </Link>
        </div>
      </div>

      <div className="card" style={{ padding: "16px" }}>
        {loading ? (
          <div>Loading surveys...</div>
        ) : surveys.length === 0 ? (
          <div style={{ color: "var(--text-muted)" }}>
            No surveys created yet. Click &ldquo;Create Survey&rdquo; to get started.
          </div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Title</th>
                  <th>Category</th>
                  <th>Target Area</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {surveys.map((s) => (
                  <tr key={s.id}>
                    <td>
                      <div style={{ fontWeight: 600 }}>{s.title}</div>
                      <div style={{ fontSize: "12px", color: "var(--text-muted)" }}>
                        v{s.version} &middot; {s.description?.slice(0, 60) || "No description"}
                      </div>
                    </td>
                    <td>{s.category}</td>
                    <td>{s.target_area}</td>
                    <td><StatusBadge value={s.status} /></td>
                    <td>
                      <div style={{ display: "flex", gap: "6px", flexWrap: "nowrap", whiteSpace: "nowrap" }}>
                        <Link to={`/admin/surveys/${s.id}/edit`} className="btn btn-secondary btn-sm">
                          Edit
                        </Link>
                        {s.status !== "published" ? (
                          <button
                            type="button"
                            className="btn btn-primary btn-sm"
                            onClick={() => handlePublish(s.id)}
                          >
                            Publish
                          </button>
                        ) : (
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() => handleDraft(s.id)}
                          >
                            Save as Draft
                          </button>
                        )}
                        {s.status === "draft" && (
                          <button
                            type="button"
                            className="btn btn-danger btn-sm"
                            onClick={() => handleDelete(s.id)}
                          >
                            Delete
                          </button>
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
    </DashboardLayout>
  );
}
