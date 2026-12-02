import { useEffect, useState } from "react";
import api, { extractErrorMessage } from "../../api/client";
import DashboardLayout from "../../components/DashboardLayout";
import StatusBadge from "../../components/StatusBadge";

export default function SurveyorSurveysPage() {
  const [surveys, setSurveys] = useState([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadSurveys = async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.get("/surveyor/surveys", {
        params: { search: search || undefined, page_size: 50 },
      });
      setSurveys(res.data.items);
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load published surveys."));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadSurveys();
  }, []);

  return (
    <DashboardLayout title="Published Surveys">
      {error && <div className="alert alert-error">{error}</div>}

      <div className="card" style={{ marginBottom: "18px" }}>
        <div style={{ display: "flex", gap: "10px", flexWrap: "wrap" }}>
          <input
            className="form-control"
            style={{ maxWidth: "300px" }}
            placeholder="Search by title, category, or area..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <button type="button" className="btn btn-secondary" onClick={loadSurveys}>
            Search
          </button>
        </div>
      </div>

      <div className="card">
        {loading ? (
          <div>Loading published surveys...</div>
        ) : surveys.length === 0 ? (
          <div style={{ color: "var(--text-muted)" }}>No published surveys are available yet.</div>
        ) : (
          <div className="table-wrap">
            <table className="published-surveys-table">
              <thead>
                <tr>
                  <th>Title</th>
                  <th>Category</th>
                  <th>Target Area</th>
                  <th>Instructions</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {surveys.map((s) => (
                  <tr key={s.id}>
                    <td>
                      <div style={{ fontWeight: 600 }}>{s.title}</div>
                      <div className="published-surveys-description">{s.description || "—"}</div>
                    </td>
                    <td>{s.category}</td>
                    <td>{s.target_area}</td>
                    <td>
                      <div className="published-surveys-instructions">{s.instructions || "Follow standard field guidelines."}</div>
                    </td>
                    <td><StatusBadge value={s.status} /></td>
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
