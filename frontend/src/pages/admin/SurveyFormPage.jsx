import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import api, { extractErrorMessage } from "../../api/client";
import DashboardLayout from "../../components/DashboardLayout";

export default function SurveyFormPage() {
  const { id } = useParams();
  const isEdit = Boolean(id);
  const navigate = useNavigate();

  const [form, setForm] = useState({
    title: "",
    description: "",
    instructions: "",
    category: "",
    target_area: "",
  });
  const [loading, setLoading] = useState(isEdit);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!isEdit) return;
    const load = async () => {
      try {
        const res = await api.get(`/admin/surveys/${id}`);
        setForm({
          title: res.data.title || "",
          description: res.data.description || "",
          instructions: res.data.instructions || "",
          category: res.data.category || "",
          target_area: res.data.target_area || "",
        });
      } catch (err) {
        setError(extractErrorMessage(err, "Failed to load survey."));
      } finally {
        setLoading(false);
      }
    };
    load();
  }, [id, isEdit]);

  const handleSubmit = async (publishNow) => {
    setError("");
    setSaving(true);
    try {
      if (isEdit) {
        await api.put(`/admin/surveys/${id}`, form);
        if (publishNow) {
          await api.post(`/admin/surveys/${id}/publish`);
        }
      } else {
        await api.post("/admin/surveys", { ...form, publish_now: publishNow });
      }
      navigate("/admin/surveys");
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to save survey."));
    } finally {
      setSaving(false);
    }
  };

  return (
    <DashboardLayout title={isEdit ? "Edit Survey" : "Create New Survey"}>
      <div className="card" style={{ maxWidth: "760px" }}>
        {error && <div className="alert alert-error">{error}</div>}
        {loading ? (
          <div>Loading survey...</div>
        ) : (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSubmit(false);
            }}
          >
            <div className="form-group">
              <label>Survey Title *</label>
              <input
                className="form-control"
                required
                minLength={3}
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
                placeholder="e.g., Household Water Quality Assessment 2026"
              />
            </div>

            <div className="grid-2">
              <div className="form-group">
                <label>Category *</label>
                <input
                  className="form-control"
                  required
                  value={form.category}
                  onChange={(e) => setForm({ ...form, category: e.target.value })}
                  placeholder="e.g., Public Health, Infrastructure"
                />
              </div>
              <div className="form-group">
                <label>Target Area *</label>
                <input
                  className="form-control"
                  required
                  value={form.target_area}
                  onChange={(e) => setForm({ ...form, target_area: e.target.value })}
                  placeholder="e.g., Ward 14, Pune East"
                />
              </div>
            </div>

            <div className="form-group">
              <label>Description</label>
              <textarea
                rows={3}
                className="form-control"
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
              />
            </div>

            <div className="form-group">
              <label>Field Instructions for Surveyors</label>
              <textarea
                rows={4}
                className="form-control"
                value={form.instructions}
                onChange={(e) => setForm({ ...form, instructions: e.target.value })}
              />
            </div>

            <div style={{ display: "flex", gap: "10px", flexWrap: "wrap" }}>
              <button type="submit" className="btn btn-secondary" disabled={saving}>
                Save as Draft
              </button>
              <button
                type="button"
                className="btn btn-primary"
                disabled={saving}
                onClick={() => handleSubmit(true)}
              >
                Publish Survey
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => navigate("/admin/surveys")}
              >
                Cancel
              </button>
            </div>
          </form>
        )}
      </div>
    </DashboardLayout>
  );
}
