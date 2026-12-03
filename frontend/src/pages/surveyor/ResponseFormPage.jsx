import { useEffect, useState, useRef } from "react";
import api, { extractErrorMessage } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { cacheSurveyQuestions, getCachedSurveyQuestions, saveOfflineResponse } from "../../utils/offlineStorage";

async function reverseGeocode(lat, lng) {
  try {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 4000);
    const res = await fetch(
      `https://nominatim.openstreetmap.org/reverse?format=jsonv2&lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lng)}`,
      { signal: controller.signal }
    );
    clearTimeout(timer);
    if (!res.ok) return null;
    const data = await res.json();
    return data.display_name || null;
  } catch {
    return null;
  }
}

async function getCurrentGps(recentFix = null) {
  if (!navigator.geolocation) return { error: "Location is unavailable. Use a browser that supports location services." };
  const request = (options) => new Promise((resolve) => {
    try {
      navigator.geolocation.getCurrentPosition(
        (pos) => resolve({ coords: { lat: pos.coords.latitude, lng: pos.coords.longitude, acc: pos.coords.accuracy, capturedAt: new Date(pos.timestamp).toISOString() } }),
        (error) => resolve({ code: error.code }), options
      );
    } catch { resolve({ code: 2 }); }
  });
  const highAccuracy = await request({ enableHighAccuracy: true, timeout: 10000, maximumAge: 0 });
  if (highAccuracy.coords) return highAccuracy;
  if (highAccuracy.code === 1) return { error: "Location permission is blocked. Allow location access for this site in your browser and try again." };
  const fallback = await request({ enableHighAccuracy: false, timeout: 15000, maximumAge: 30000 });
  if (fallback.coords) return fallback;
  if (fallback.code === 1) return { error: "Location permission is blocked. Allow location access for this site in your browser and try again." };
  const age = recentFix ? Date.now() - Date.parse(recentFix.capturedAt) : Infinity;
  if (recentFix && Number.isFinite(age) && age >= 0 && age <= 30000) return { coords: recentFix };
  return { error: "Your device could not get a current location. Check device location services and your signal, then try again." };
}

export default function ResponseFormPage({ surveyId, assignmentId, sessionId, recentGpsFix, onDone, onCancel }) {
  const { user } = useAuth();
  const [survey, setSurvey] = useState(null);
  const [answers, setAnswers] = useState({});
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [err, setErr] = useState("");
  const [gpsCoords, setGpsCoords] = useState(null);
  const [locationDesc, setLocationDesc] = useState("");
  const [readableLocation, setReadableLocation] = useState("");
  const captureTime = useRef(new Date().toISOString());

  useEffect(() => {
    const load = async () => {
      try {
        const res = await api.get(`/surveyor/surveys/${surveyId}/questions`);
        setSurvey(res.data);
        cacheSurveyQuestions(user.id, surveyId, res.data).catch(() => {});
      } catch (e) {
        if (!e.response || e.response.status >= 500) {
          const cached = await getCachedSurveyQuestions(user.id, surveyId).catch(() => null);
          if (cached) { setSurvey(cached); return; }
        }
        setErr(extractErrorMessage(e, "Survey questions are unavailable. Open this assignment online first."));
      } finally {
        setLoading(false);
      }
    };
    load();

    getCurrentGps().then(async ({ coords }) => {
      if (!coords) return;
      setGpsCoords(coords);
      const addr = await reverseGeocode(coords.lat, coords.lng);
      if (addr) {
        setReadableLocation(addr);
        setLocationDesc((prev) => prev || addr);
      }
    });
  }, [surveyId]);

  const setAnswer = (qId, field, value) => {
    setAnswers((prev) => ({
      ...prev,
      [qId]: { ...(prev[qId] || {}), [field]: value, is_skipped: false },
    }));
  };

  const toggleOption = (qId, optId) => {
    setAnswers((prev) => {
      const current = prev[qId]?.selected_option_ids || [];
      const updated = current.includes(optId) ? current.filter((x) => x !== optId) : [...current, optId];
      return { ...prev, [qId]: { ...(prev[qId] || {}), selected_option_ids: updated, is_skipped: false } };
    });
  };

  const toggleSkip = (qId, skipped) => {
    setAnswers((prev) => ({
      ...prev,
      [qId]: skipped ? { is_skipped: true } : { ...(prev[qId] || {}), is_skipped: false },
    }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setErr("");
    setSubmitting(true);

    const { coords: freshCoords, error: gpsError } = await getCurrentGps(recentGpsFix);
    if (!freshCoords) {
      setErr(gpsError);
      setSubmitting(false);
      return;
    }
    let finalLocationDesc = locationDesc.trim();
    if (freshCoords) {
      setGpsCoords(freshCoords);
      if (!finalLocationDesc) {
        const addr = await reverseGeocode(freshCoords.lat, freshCoords.lng);
        if (addr) {
          finalLocationDesc = addr;
          setReadableLocation(addr);
          setLocationDesc(addr);
        } else {
          finalLocationDesc = `${freshCoords.lat.toFixed(5)}, ${freshCoords.lng.toFixed(5)}`;
        }
      }
    }

    const payload = {
      assignment_id: assignmentId,
      field_session_id: sessionId,
      visit_latitude: freshCoords.lat,
      visit_longitude: freshCoords.lng,
      visit_accuracy: freshCoords.acc,
      location_description: finalLocationDesc || null,
      capture_timestamp: freshCoords.capturedAt,
      sync_id: `resp_${Date.now()}_${Math.random().toString(36).slice(2)}`,
      answers: (survey?.questions || []).map((q) => {
        const a = answers[q.id] || {};
        const isSkipped = Boolean(a.is_skipped);
        if (isSkipped) {
          return {
            question_id: q.id,
            answer_text: null,
            selected_option_ids: null,
            number_value: null,
            boolean_value: null,
            rating_value: null,
            is_skipped: true,
          };
        }
        return {
          question_id: q.id,
          answer_text: a.answer_text || null,
          selected_option_ids: a.selected_option_ids || null,
          number_value: a.number_value !== undefined && a.number_value !== "" ? parseFloat(a.number_value) : null,
          boolean_value: a.boolean_value !== undefined ? a.boolean_value : null,
          rating_value: a.rating_value !== undefined ? parseInt(a.rating_value) : null,
          is_skipped: false,
        };
      }),
    };

    try {
      if (!navigator.onLine) throw Object.assign(new Error("Offline"), { offline: true });
      await api.post(`/surveyor/responses/${surveyId}`, payload);
      onDone({ offline: false });
    } catch (e) {
      if (e.offline || !e.response || e.response.status >= 500) {
        try {
          await saveOfflineResponse({ ...payload, surveyId, ownerId: user.id });
          window.dispatchEvent(new Event("surveysense:offline-response-saved"));
          onDone({ offline: true });
        } catch {
          setErr("Could not save this response on your device. Keep this form open and try again.");
        }
      } else {
        setErr(extractErrorMessage(e, "Failed to submit response."));
      }
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) return <div className="card">Loading questions...</div>;
  if (!survey) return <div className="alert alert-error">{err}</div>;

  return (
    <div className="card" style={{ marginBottom: "16px" }}>
      <h3 style={{ fontSize: "17px", color: "var(--emerald-900)", marginBottom: "4px" }}>Collect Anonymous Response</h3>
      <p style={{ fontSize: "13px", color: "var(--text-secondary)", marginBottom: "16px" }}>
        {survey.title} — Respondent data is fully anonymous.
      </p>
      {err && <div className="alert alert-error">{err}</div>}

      {gpsCoords && (
        <div className="alert alert-success" style={{ fontSize: "13px", marginBottom: "12px" }}>
          <div>
            <strong>GPS:</strong> {gpsCoords.lat.toFixed(5)}, {gpsCoords.lng.toFixed(5)}
            {gpsCoords.acc ? ` (±${gpsCoords.acc.toFixed(0)}m)` : ""}
          </div>
          {readableLocation && (
            <div style={{ marginTop: "4px", fontSize: "12.5px" }}>
              <strong>Location:</strong> {readableLocation}
            </div>
          )}
        </div>
      )}

      <form onSubmit={handleSubmit}>
        <div className="form-group">
          <label>Location Description (Auto-detected from GPS or enter manually)</label>
          <input
            className="form-control"
            placeholder="Detecting GPS location..."
            value={locationDesc}
            onChange={(e) => setLocationDesc(e.target.value)}
          />
        </div>

        {survey.questions?.map((q, idx) => {
          const isSkipped = Boolean(answers[q.id]?.is_skipped);
          return (
            <div key={q.id} style={{ marginBottom: "20px", paddingBottom: "20px", borderBottom: "1px solid var(--border)" }}>
              <div style={{ fontWeight: 600, marginBottom: "8px", fontSize: "14px" }}>
                {idx + 1}. {q.question_text}
                {isSkipped && (
                  <span className="badge badge-warning" style={{ marginLeft: "8px", fontSize: "11px" }}>
                    Skipped
                  </span>
                )}
              </div>

              <div style={{ opacity: isSkipped ? 0.5 : 1 }}>
                {q.question_type === "short_text" && (
                  <input
                    className="form-control"
                    disabled={isSkipped}
                    value={answers[q.id]?.answer_text || ""}
                    onChange={(e) => setAnswer(q.id, "answer_text", e.target.value)}
                  />
                )}
                {q.question_type === "long_text" && (
                  <textarea
                    rows={4}
                    className="form-control"
                    disabled={isSkipped}
                    value={answers[q.id]?.answer_text || ""}
                    onChange={(e) => setAnswer(q.id, "answer_text", e.target.value)}
                  />
                )}
                {q.question_type === "number" && (
                  <input
                    type="number"
                    className="form-control"
                    disabled={isSkipped}
                    style={{ maxWidth: "200px" }}
                    value={answers[q.id]?.number_value ?? ""}
                    onChange={(e) => setAnswer(q.id, "number_value", e.target.value)}
                  />
                )}
                {q.question_type === "yes_no" && (
                  <div style={{ display: "flex", gap: "16px" }}>
                    {[true, false].map((v) => (
                      <label key={String(v)} style={{ display: "flex", alignItems: "center", gap: "6px", cursor: "pointer" }}>
                        <input
                          type="radio"
                          name={`q${q.id}`}
                          disabled={isSkipped}
                          checked={answers[q.id]?.boolean_value === v}
                          onChange={() => setAnswer(q.id, "boolean_value", v)}
                        />
                        {v ? "Yes" : "No"}
                      </label>
                    ))}
                  </div>
                )}
                {q.question_type === "single_choice" &&
                  q.options?.map((opt) => (
                    <label key={opt.id} style={{ display: "flex", alignItems: "center", gap: "6px", marginBottom: "6px", cursor: "pointer" }}>
                      <input
                        type="radio"
                        name={`q${q.id}`}
                        disabled={isSkipped}
                        checked={(answers[q.id]?.selected_option_ids || [])[0] === opt.id}
                        onChange={() => setAnswer(q.id, "selected_option_ids", [opt.id])}
                      />
                      {opt.option_text}
                    </label>
                  ))}
                {["multiple_choice", "checkbox"].includes(q.question_type) &&
                  q.options?.map((opt) => (
                    <label key={opt.id} style={{ display: "flex", alignItems: "center", gap: "6px", marginBottom: "6px", cursor: "pointer" }}>
                      <input
                        type="checkbox"
                        disabled={isSkipped}
                        checked={(answers[q.id]?.selected_option_ids || []).includes(opt.id)}
                        onChange={() => toggleOption(q.id, opt.id)}
                      />
                      {opt.option_text}
                    </label>
                  ))}
                {q.question_type === "rating" && (
                  <div style={{ display: "flex", gap: "10px", flexWrap: "wrap" }}>
                    {Array.from(
                      { length: (q.max_rating || 5) - (q.min_rating || 1) + 1 },
                      (_, i) => i + (q.min_rating || 1)
                    ).map((v) => (
                      <label key={v} style={{ display: "flex", flexDirection: "column", alignItems: "center", cursor: "pointer" }}>
                        <input
                          type="radio"
                          name={`q${q.id}`}
                          disabled={isSkipped}
                          checked={answers[q.id]?.rating_value === v}
                          onChange={() => setAnswer(q.id, "rating_value", v)}
                        />
                        <span style={{ fontSize: "12px", marginTop: "2px" }}>{v}</span>
                      </label>
                    ))}
                  </div>
                )}
              </div>

              <label
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: "6px",
                  marginTop: "10px",
                  fontSize: "13px",
                  fontWeight: 500,
                  color: "var(--text-secondary)",
                  cursor: "pointer",
                }}
              >
                <input
                  type="checkbox"
                  checked={isSkipped}
                  onChange={(e) => toggleSkip(q.id, e.target.checked)}
                />
                Skip this question
              </label>
            </div>
          );
        })}

        <div style={{ display: "flex", gap: "10px" }}>
          <button type="submit" className="btn btn-primary" disabled={submitting}>
            {submitting ? "Submitting..." : "Submit Response"}
          </button>
          <button type="button" className="btn btn-secondary" onClick={onCancel}>
            Cancel
          </button>
        </div>
      </form>
    </div>
  );
}
