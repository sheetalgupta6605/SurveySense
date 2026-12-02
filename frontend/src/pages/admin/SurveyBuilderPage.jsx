import { useEffect, useState, useRef } from "react";
import api, { extractErrorMessage } from "../../api/client";
import DashboardLayout from "../../components/DashboardLayout";
import Modal from "../../components/Modal";
import StatusBadge from "../../components/StatusBadge";
import { useAutoDismiss } from "../../hooks/useAutoDismiss";

const QUESTION_TYPES = [
  { value: "single_choice", label: "Single Choice" },
  { value: "multiple_choice", label: "Multiple Choice" },
  { value: "checkbox", label: "Checkbox" },
  { value: "short_text", label: "Short Text" },
  { value: "long_text", label: "Long Text" },
  { value: "number", label: "Number" },
  { value: "yes_no", label: "Yes / No" },
  { value: "rating", label: "Rating" },
];

const needsOptions = (type) =>
  ["single_choice", "multiple_choice", "checkbox"].includes(type);

export default function SurveyBuilderPage({ surveyId }) {
  const [survey, setSurvey] = useState(null);
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  useAutoDismiss(msg, setMsg);
  const [addOpen, setAddOpen] = useState(false);
  const [editQuestion, setEditQuestion] = useState(null);
  const [preview, setPreview] = useState(false);

  const blankQ = { question_text: "", question_type: "short_text", is_required: false, min_rating: 1, max_rating: 5, options: [] };
  const [form, setForm] = useState(blankQ);

  const load = async () => {
    setLoading(true);
    setErr("");
    try {
      const res = await api.get(`/admin/surveys/${surveyId}/questions`);
      setSurvey(res.data);
    } catch (e) {
      setErr(extractErrorMessage(e, "Failed to load survey."));
    } finally { setLoading(false); }
  };

  useEffect(() => { load(); }, [surveyId]);

  const openAdd = () => { setForm(blankQ); setEditQuestion(null); setAddOpen(true); };
  const openEdit = (q) => {
    setForm({ ...q, options: q.options || [] });
    setEditQuestion(q);
    setAddOpen(true);
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setMsg(""); setErr("");
    try {
      if (editQuestion) {
        await api.put(`/admin/surveys/${surveyId}/questions/${editQuestion.id}`, form);
        setMsg("Question updated.");
      } else {
        await api.post(`/admin/surveys/${surveyId}/questions`, { ...form, order_index: survey?.questions?.length || 0 });
        setMsg("Question added.");
      }
      setAddOpen(false);
      await load();
    } catch (e) {
      setErr(extractErrorMessage(e, "Failed to save question."));
    }
  };

  const handleDelete = async (qId) => {
    if (!window.confirm("Delete this question?")) return;
    setMsg(""); setErr("");
    try {
      await api.delete(`/admin/surveys/${surveyId}/questions/${qId}`);
      setMsg("Question deleted.");
      await load();
    } catch (e) {
      setErr(extractErrorMessage(e, "Failed to delete question."));
    }
  };

  const addOption = () => setForm(f => ({ ...f, options: [...f.options, { option_text: "", order_index: f.options.length }] }));
  const updateOption = (i, text) => setForm(f => {
    const opts = [...f.options];
    opts[i] = { ...opts[i], option_text: text };
    return { ...f, options: opts };
  });
  const removeOption = (i) => setForm(f => ({ ...f, options: f.options.filter((_, idx) => idx !== i) }));

  return (
    <div>
      {msg && <div className="alert alert-success alert-toast" role="status">{msg}</div>}
      {err && <div className="alert alert-error">{err}</div>}

      {loading ? <div>Loading survey builder...</div> : survey ? (
        <>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "16px", flexWrap: "wrap", gap: "10px" }}>
            <div>
              <h3 style={{ fontSize: "18px", color: "var(--emerald-900)" }}>{survey.title}</h3>
              <div style={{ display: "flex", gap: "8px", marginTop: "4px" }}>
                <StatusBadge value={survey.status} />
                <span style={{ fontSize: "12px", color: "var(--text-muted)" }}>v{survey.version} · {survey.questions?.length || 0} questions</span>
              </div>
            </div>
            <div style={{ display: "flex", gap: "8px" }}>
              <button type="button" className="btn btn-secondary" onClick={() => setPreview(v => !v)}>
                {preview ? "Edit Mode" : "Preview Survey"}
              </button>
              <button type="button" className="btn btn-primary" onClick={openAdd}>+ Add Question</button>
            </div>
          </div>

          {preview ? (
            <SurveyPreview survey={survey} />
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
              {(!survey.questions || survey.questions.length === 0) ? (
                <div className="card" style={{ color: "var(--text-muted)", textAlign: "center", padding: "40px" }}>
                  No questions yet. Click &quot;Add Question&quot; to build your survey.
                </div>
              ) : survey.questions.map((q, idx) => (
                <div key={q.id} className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "12px" }}>
                  <div style={{ flex: 1 }}>
                    <div style={{ display: "flex", gap: "8px", alignItems: "center", marginBottom: "4px" }}>
                      <span style={{ fontWeight: 700, color: "var(--emerald-800)", fontSize: "13px" }}>Q{idx + 1}</span>
                      <span className="badge badge-info" style={{ fontSize: "11px" }}>{q.question_type.replace(/_/g, " ")}</span>
                    </div>
                    <div style={{ fontWeight: 600 }}>{q.question_text}</div>
                    {q.options?.length > 0 && (
                      <div style={{ marginTop: "6px", fontSize: "13px", color: "var(--text-secondary)" }}>
                        Options: {q.options.map(o => o.option_text).join(" · ")}
                      </div>
                    )}
                    {q.question_type === "rating" && (
                      <div style={{ fontSize: "13px", color: "var(--text-secondary)", marginTop: "4px" }}>
                        Rating: {q.min_rating || 1}–{q.max_rating || 5}
                      </div>
                    )}
                  </div>
                  <div style={{ display: "flex", gap: "6px" }}>
                    <button type="button" className="btn btn-secondary btn-sm" onClick={() => openEdit(q)}>Edit</button>
                    <button type="button" className="btn btn-danger btn-sm" onClick={() => handleDelete(q.id)}>Delete</button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </>
      ) : null}

      <Modal open={addOpen} title={editQuestion ? "Edit Question" : "Add Question"} onClose={() => setAddOpen(false)}>
        <form onSubmit={handleSave}>
          <div className="form-group">
            <label>Question Text *</label>
            <textarea rows={3} required className="form-control" value={form.question_text}
              onChange={e => setForm(f => ({ ...f, question_text: e.target.value }))} />
          </div>
          <div className="form-group">
            <label>Question Type *</label>
            <select className="form-control" value={form.question_type}
              onChange={e => setForm(f => ({ ...f, question_type: e.target.value, options: [] }))}>
              {QUESTION_TYPES.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}
            </select>
          </div>

          {form.question_type === "rating" && (
            <div className="grid-2">
              <div className="form-group">
                <label>Min Rating</label>
                <input type="number" className="form-control" value={form.min_rating || 1}
                  onChange={e => setForm(f => ({ ...f, min_rating: parseInt(e.target.value) }))} />
              </div>
              <div className="form-group">
                <label>Max Rating</label>
                <input type="number" className="form-control" value={form.max_rating || 5}
                  onChange={e => setForm(f => ({ ...f, max_rating: parseInt(e.target.value) }))} />
              </div>
            </div>
          )}

          {needsOptions(form.question_type) && (
            <div className="form-group">
              <label>Options</label>
              {form.options.map((opt, i) => (
                <div key={i} style={{ display: "flex", gap: "6px", marginBottom: "6px" }}>
                  <input className="form-control" placeholder={`Option ${i + 1}`} value={opt.option_text}
                    onChange={e => updateOption(i, e.target.value)} />
                  <button type="button" className="btn btn-danger btn-sm" onClick={() => removeOption(i)}>✕</button>
                </div>
              ))}
              <button type="button" className="btn btn-secondary btn-sm" onClick={addOption}>+ Add Option</button>
            </div>
          )}

          <button type="submit" className="btn btn-primary">
            {editQuestion ? "Update Question" : "Add Question"}
          </button>
        </form>
      </Modal>
    </div>
  );
}

function SurveyPreview({ survey }) {
  return (
    <div className="card" style={{ maxWidth: "680px" }}>
      <h3 style={{ fontSize: "20px", color: "var(--emerald-900)", marginBottom: "4px" }}>{survey.title}</h3>
      {survey.description && <p style={{ fontSize: "14px", color: "var(--text-secondary)", marginBottom: "10px" }}>{survey.description}</p>}
      {survey.instructions && (
        <div className="alert alert-info" style={{ marginBottom: "16px", fontSize: "13px" }}>
          <strong>Instructions:</strong> {survey.instructions}
        </div>
      )}
      {survey.questions?.map((q, idx) => (
        <div key={q.id} style={{ marginBottom: "20px", paddingBottom: "20px", borderBottom: "1px solid var(--border)" }}>
          <div style={{ fontWeight: 600, marginBottom: "8px" }}>
            {idx + 1}. {q.question_text}
          </div>
          {["short_text"].includes(q.question_type) && (
            <input disabled placeholder="Short text answer..." className="form-control" />
          )}
          {q.question_type === "long_text" && (
            <textarea disabled rows={3} placeholder="Long text answer..." className="form-control" />
          )}
          {q.question_type === "number" && (
            <input type="number" disabled placeholder="0" className="form-control" style={{ maxWidth: "160px" }} />
          )}
          {q.question_type === "yes_no" && (
            <div style={{ display: "flex", gap: "12px" }}>
              {["Yes", "No"].map(v => (
                <label key={v} style={{ display: "flex", alignItems: "center", gap: "6px", cursor: "pointer" }}>
                  <input type="radio" name={`q${q.id}`} disabled /> {v}
                </label>
              ))}
            </div>
          )}
          {["single_choice"].includes(q.question_type) && q.options?.map(opt => (
            <label key={opt.id} style={{ display: "flex", alignItems: "center", gap: "6px", marginBottom: "4px", cursor: "pointer" }}>
              <input type="radio" name={`q${q.id}`} disabled /> {opt.option_text}
            </label>
          ))}
          {["multiple_choice", "checkbox"].includes(q.question_type) && q.options?.map(opt => (
            <label key={opt.id} style={{ display: "flex", alignItems: "center", gap: "6px", marginBottom: "4px", cursor: "pointer" }}>
              <input type="checkbox" disabled /> {opt.option_text}
            </label>
          ))}
          {q.question_type === "rating" && (
            <div style={{ display: "flex", gap: "10px" }}>
              {Array.from({ length: (q.max_rating || 5) - (q.min_rating || 1) + 1 }, (_, i) => i + (q.min_rating || 1)).map(v => (
                <label key={v} style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: "4px", cursor: "pointer" }}>
                  <input type="radio" name={`q${q.id}`} disabled />
                  <span style={{ fontSize: "12px" }}>{v}</span>
                </label>
              ))}
            </div>
          )}
          <label style={{ display: "inline-flex", alignItems: "center", gap: "6px", marginTop: "10px", fontSize: "13px", color: "var(--text-secondary)" }}>
            <input type="checkbox" disabled />
            Skip this question
          </label>
        </div>
      ))}
    </div>
  );
}
