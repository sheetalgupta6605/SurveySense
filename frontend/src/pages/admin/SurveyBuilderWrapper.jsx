import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import api, { extractErrorMessage } from "../../api/client";
import DashboardLayout from "../../components/DashboardLayout";
import SurveyBuilderPage from "./SurveyBuilderPage";
import { useAutoDismiss } from "../../hooks/useAutoDismiss";

const INLINE_QUESTION_TYPES = [
  { value: "multiple_choice", label: "Multiple Choice" },
  { value: "single_choice", label: "Single Choice" },
  { value: "yes_no", label: "Yes/No" },
  { value: "short_text", label: "Short Answer" },
  { value: "long_text", label: "Long Answer" },
];

const EXTRA_QUESTION_TYPES = [
  { value: "checkbox", label: "Checkbox" },
  { value: "number", label: "Number" },
  { value: "rating", label: "Rating" },
];

const isChoiceType = (type) => ["multiple_choice", "single_choice", "checkbox"].includes(type);

function createBlankQuestion() {
  return {
    localKey: `q_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
    id: null,
    question_text: "",
    question_type: "multiple_choice",
    is_required: false,
    options: [{ option_text: "" }, { option_text: "" }],
  };
}

export default function SurveyBuilderWrapper() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [survey, setSurvey] = useState(null);
  const [form, setForm] = useState({ title: "", description: "", instructions: "", category: "", target_area: "" });
  const [questions, setQuestions] = useState([]);
  const [removedQuestionIds, setRemovedQuestionIds] = useState([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  useAutoDismiss(msg, setMsg);
  const [tab, setTab] = useState("info");

  useEffect(() => {
    if (!id) {
      setLoading(false);
      return;
    }
    const load = async () => {
      try {
        const res = await api.get(`/admin/surveys/${id}/questions`);
        setSurvey(res.data);
        setForm({
          title: res.data.title || "",
          description: res.data.description || "",
          instructions: res.data.instructions || "",
          category: res.data.category || "",
          target_area: res.data.target_area || "",
        });
        setQuestions(
          (res.data.questions || []).map((q) => ({
            localKey: `existing_${q.id}`,
            id: q.id,
            question_text: q.question_text || "",
            question_type: q.question_type || "short_text",
            is_required: Boolean(q.is_required),
            min_rating: q.min_rating,
            max_rating: q.max_rating,
            options: (q.options || []).map((o) => ({ option_text: o.option_text || "" })),
          }))
        );
        setRemovedQuestionIds([]);
      } catch (e) {
        setErr(extractErrorMessage(e, "Failed to load survey."));
      } finally {
        setLoading(false);
      }
    };
    load();
  }, [id]);

  const handleAddQuestion = () => {
    setQuestions((prev) => [...prev, createBlankQuestion()]);
  };

  const handleQuestionChange = (idx, field, value) => {
    setQuestions((prev) =>
      prev.map((q, i) => {
        if (i !== idx) return q;
        const updated = { ...q, [field]: value };
        if (field === "question_type" && isChoiceType(value) && (!updated.options || updated.options.length === 0)) {
          updated.options = [{ option_text: "" }, { option_text: "" }];
        }
        return updated;
      })
    );
  };

  const handleRemoveQuestion = (idx) => {
    setQuestions((prev) => {
      const target = prev[idx];
      if (target?.id) {
        setRemovedQuestionIds((r) => [...r, target.id]);
      }
      return prev.filter((_, i) => i !== idx);
    });
  };

  const handleMoveQuestion = (idx, direction) => {
    const targetIdx = idx + direction;
    setQuestions((prev) => {
      if (targetIdx < 0 || targetIdx >= prev.length) return prev;
      const next = [...prev];
      const [moved] = next.splice(idx, 1);
      next.splice(targetIdx, 0, moved);
      return next;
    });
  };

  const handleAddOption = (qIdx) => {
    setQuestions((prev) =>
      prev.map((q, i) =>
        i === qIdx ? { ...q, options: [...(q.options || []), { option_text: "" }] } : q
      )
    );
  };

  const handleOptionChange = (qIdx, optIdx, text) => {
    setQuestions((prev) =>
      prev.map((q, i) => {
        if (i !== qIdx) return q;
        const nextOpts = (q.options || []).map((opt, oi) =>
          oi === optIdx ? { ...opt, option_text: text } : opt
        );
        return { ...q, options: nextOpts };
      })
    );
  };

  const handleRemoveOption = (qIdx, optIdx) => {
    setQuestions((prev) =>
      prev.map((q, i) =>
        i === qIdx
          ? { ...q, options: (q.options || []).filter((_, oi) => oi !== optIdx) }
          : q
      )
    );
  };

  const validateBeforeSave = (publishNow) => {
    if (!form.title.trim() || form.title.trim().length < 3) {
      return "Survey Title must be at least 3 characters.";
    }
    if (!form.category.trim() || form.category.trim().length < 2) {
      return "Category is required.";
    }
    if (!form.target_area.trim() || form.target_area.trim().length < 2) {
      return "Target Area is required.";
    }
    if (!id) {
      if (publishNow && questions.length === 0) {
        return "Please add at least one question before publishing the survey.";
      }
      for (let i = 0; i < questions.length; i += 1) {
        const q = questions[i];
        if (!q.question_text || !q.question_text.trim()) {
          return `Question ${i + 1}: Question text is required.`;
        }
        if (isChoiceType(q.question_type)) {
          const rawOpts = q.options || [];
          const nonEmptyOpts = rawOpts.filter((o) => (o.option_text || "").trim().length > 0);
          if (nonEmptyOpts.length < 2 || nonEmptyOpts.length !== rawOpts.length) {
            return `Question ${i + 1}: Please provide at least 2 non-empty options and remove blank options.`;
          }
        }
      }
    }
    return null;
  };

  const buildQuestionsPayload = () =>
    questions.map((q, idx) => ({
      question_text: q.question_text.trim(),
      question_type: q.question_type,
      order_index: idx,
      is_required: Boolean(q.is_required),
      min_rating: q.min_rating ?? null,
      max_rating: q.max_rating ?? null,
      options: isChoiceType(q.question_type)
        ? (q.options || [])
            .map((o, optIdx) => ({
              option_text: (o.option_text || "").trim(),
              order_index: optIdx,
            }))
            .filter((o) => o.option_text.length > 0)
        : [],
    }));

  const handleSaveInfo = async (publishNow) => {
    setMsg("");
    setErr("");
    const validationErr = validateBeforeSave(publishNow);
    if (validationErr) {
      setErr(validationErr);
      return;
    }

    setSaving(true);
    try {
      if (id) {
        await api.put(`/admin/surveys/${id}`, form);
        if (publishNow) {
          await api.post(`/admin/surveys/${id}/publish`);
        }

        setMsg(publishNow ? "Survey published." : "Survey details saved.");
        const res = await api.get(`/admin/surveys/${id}`);
        setSurvey(res.data);
      } else {
        const formattedQuestions = buildQuestionsPayload();
        await api.post("/admin/surveys", {
          ...form,
          publish_now: publishNow,
          questions: formattedQuestions,
        });
        navigate("/admin/surveys");
      }
    } catch (e) {
      setErr(extractErrorMessage(e, "Failed to save survey."));
    } finally {
      setSaving(false);
    }
  };

  return (
    <DashboardLayout title={id ? "Survey Builder" : "Create New Survey"}>
      {msg && <div className="alert alert-success alert-toast" role="status">{msg}</div>}
      {err && <div className="alert alert-error">{err}</div>}

      {loading ? (
        <div>Loading...</div>
      ) : (
        <>
          {id && (
            <div style={{ display: "flex", gap: "0", marginBottom: "20px", borderBottom: "2px solid var(--border)" }}>
              {["info", "questions"].map((t) => (
                <button
                  key={t}
                  type="button"
                  onClick={() => setTab(t)}
                  style={{
                    padding: "10px 20px",
                    border: "none",
                    background: "transparent",
                    cursor: "pointer",
                    fontWeight: tab === t ? 700 : 400,
                    color: tab === t ? "var(--emerald-900)" : "var(--text-secondary)",
                    borderBottom: tab === t ? "2px solid var(--primary)" : "2px solid transparent",
                    marginBottom: "-2px",
                    fontSize: "14px",
                    textTransform: "capitalize",
                  }}
                >
                  {t === "info" ? "Survey Details" : "Questions Builder"}
                </button>
              ))}
            </div>
          )}

          {tab === "info" || !id ? (
            <div className="card" style={{ maxWidth: "820px" }}>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  handleSaveInfo(false);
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
                    />
                  </div>
                  <div className="form-group">
                    <label>Target Area *</label>
                    <input
                      className="form-control"
                      required
                      value={form.target_area}
                      onChange={(e) => setForm({ ...form, target_area: e.target.value })}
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
                  <label>Field Instructions</label>
                  <textarea
                    rows={4}
                    className="form-control"
                    value={form.instructions}
                    onChange={(e) => setForm({ ...form, instructions: e.target.value })}
                  />
                </div>

                {/* + Add Question immediately after Field Instructions (Create mode only) */}
                {!id && (
                <div
                  style={{
                    borderTop: "1px solid var(--border)",
                    borderBottom: "1px solid var(--border)",
                    padding: "18px 0",
                    margin: "18px 0",
                  }}
                >
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: "12px",
                      flexWrap: "wrap",
                      marginBottom: questions.length > 0 ? "16px" : "0",
                    }}
                  >
                    <div>
                      <h3 style={{ fontSize: "16px", color: "var(--text-primary)" }}>
                        Survey Questions ({questions.length})
                      </h3>
                      <div style={{ fontSize: "12.5px", color: "var(--text-secondary)" }}>
                        Add, edit, reorder, or remove questions before saving or publishing.
                      </div>
                    </div>
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      onClick={handleAddQuestion}
                    >
                      + Add Question
                    </button>
                  </div>

                  {questions.length > 0 && (
                    <div style={{ display: "flex", flexDirection: "column", gap: "14px" }}>
                      {questions.map((q, idx) => {
                        const availableTypes = EXTRA_QUESTION_TYPES.some((t) => t.value === q.question_type)
                          ? [...INLINE_QUESTION_TYPES, ...EXTRA_QUESTION_TYPES]
                          : INLINE_QUESTION_TYPES;
                        return (
                          <div
                            key={q.localKey}
                            style={{
                              background: "var(--ivory)",
                              border: "1px solid var(--border)",
                              borderRadius: "var(--radius-sm)",
                              padding: "16px",
                            }}
                          >
                            <div
                              style={{
                                display: "flex",
                                justifyContent: "space-between",
                                alignItems: "center",
                                gap: "10px",
                                flexWrap: "wrap",
                                marginBottom: "12px",
                              }}
                            >
                              <strong style={{ fontSize: "14px", color: "var(--text-primary)" }}>
                                Question {idx + 1}
                              </strong>
                              <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                                <button
                                  type="button"
                                  className="btn btn-secondary btn-sm"
                                  disabled={idx === 0}
                                  onClick={() => handleMoveQuestion(idx, -1)}
                                  title="Move Up"
                                >
                                  ↑
                                </button>
                                <button
                                  type="button"
                                  className="btn btn-secondary btn-sm"
                                  disabled={idx === questions.length - 1}
                                  onClick={() => handleMoveQuestion(idx, 1)}
                                  title="Move Down"
                                >
                                  ↓
                                </button>
                                <button
                                  type="button"
                                  className="btn btn-danger btn-sm"
                                  onClick={() => handleRemoveQuestion(idx)}
                                >
                                  Remove Question
                                </button>
                              </div>
                            </div>

                            <div className="grid-2" style={{ marginBottom: "10px" }}>
                              <div className="form-group" style={{ marginBottom: 0 }}>
                                <label>Question Text *</label>
                                <input
                                  className="form-control"
                                  required
                                  value={q.question_text}
                                  onChange={(e) => handleQuestionChange(idx, "question_text", e.target.value)}
                                  placeholder="Enter your question..."
                                />
                              </div>
                              <div className="form-group" style={{ marginBottom: 0 }}>
                                <label>Question Type</label>
                                <select
                                  className="form-control"
                                  value={q.question_type}
                                  onChange={(e) => handleQuestionChange(idx, "question_type", e.target.value)}
                                >
                                  {availableTypes.map((t) => (
                                    <option key={t.value} value={t.value}>
                                      {t.label}
                                    </option>
                                  ))}
                                </select>
                              </div>
                            </div>

                            {isChoiceType(q.question_type) && (
                              <div style={{ marginTop: "12px" }}>
                                <div
                                  style={{
                                    display: "flex",
                                    justifyContent: "space-between",
                                    alignItems: "center",
                                    marginBottom: "8px",
                                  }}
                                >
                                  <label style={{ fontSize: "13px", fontWeight: 600, color: "var(--text-primary)" }}>
                                    Options
                                  </label>
                                  <button
                                    type="button"
                                    className="btn btn-secondary btn-sm"
                                    onClick={() => handleAddOption(idx)}
                                  >
                                    + Add Option
                                  </button>
                                </div>
                                <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
                                  {(q.options || []).map((opt, optIdx) => (
                                    <div key={optIdx} style={{ display: "flex", gap: "8px", alignItems: "center" }}>
                                      <input
                                        className="form-control"
                                        value={opt.option_text}
                                        onChange={(e) => handleOptionChange(idx, optIdx, e.target.value)}
                                        placeholder={`Option ${optIdx + 1}`}
                                      />
                                      <button
                                        type="button"
                                        className="btn btn-secondary btn-sm"
                                        onClick={() => handleRemoveOption(idx, optIdx)}
                                        title="Remove Option"
                                      >
                                        ×
                                      </button>
                                    </div>
                                  ))}
                                </div>
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
                )}

                {/* Final Save as Draft, Save & Publish, and Cancel buttons after question builder */}
                <div style={{ display: "flex", gap: "10px", flexWrap: "wrap" }}>
                  <button type="submit" className="btn btn-secondary" disabled={saving}>
                    Save as Draft
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={saving}
                    onClick={() => handleSaveInfo(true)}
                  >
                    {survey?.status === "published" ? "Update & Keep Published" : "Save & Publish"}
                  </button>
                  <button type="button" className="btn btn-secondary" onClick={() => navigate("/admin/surveys")}>
                    Cancel
                  </button>
                </div>
              </form>
            </div>
          ) : (
            <SurveyBuilderPage surveyId={id} />
          )}
        </>
      )}
    </DashboardLayout>
  );
}
