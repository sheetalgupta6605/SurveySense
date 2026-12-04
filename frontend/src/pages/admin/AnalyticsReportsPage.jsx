import { useEffect, useRef, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import api, { BACKEND_ORIGIN, extractErrorMessage } from "../../api/client";
import { resolvePublicApiUrl } from "../../api/apiBaseUrl";
import DashboardLayout from "../../components/DashboardLayout";
import { useAutoDismiss } from "../../hooks/useAutoDismiss";
import { useAuth } from "../../context/AuthContext";

const PIE_COLORS = ["#C78368", "#49372F", "#B54A3A"];

export default function AnalyticsReportsPage() {
  const { user } = useAuth();
  const shareStorageKey = `surveySenseReportLink:${user?.id}`;
  const shareTimer = useRef(null);
  const [surveys, setSurveys] = useState([]);
  const [selectedSurveyId, setSelectedSurveyId] = useState("");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");
  useAutoDismiss(msg, setMsg);

  const [pdfPreviewUrl, setPdfPreviewUrl] = useState("");
  const [shareUrl, setShareUrl] = useState("");
  const [emailTo, setEmailTo] = useState("");
  const [emailMsg, setEmailMsg] = useState("");
  const [busyPdf, setBusyPdf] = useState(false);

  const loadAnalytics = async (sid = selectedSurveyId) => {
    setLoading(true); setErr("");
    try {
      const [sRes, aRes] = await Promise.all([
        api.get("/admin/surveys", { params: { page_size: 100 } }),
        api.get("/admin/analytics/overview", { params: sid ? { survey_id: sid } : {} }),
      ]);
      const surveyList = sRes.data?.items || [];
      setSurveys(surveyList);
      setData(aRes.data);
      if (!sid && surveyList.length > 0 && !selectedSurveyId) {
        // keep "All Surveys" by default
      }
    } catch (e) {
      setErr(extractErrorMessage(e, "Failed to load analytics."));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAnalytics(selectedSurveyId);
    setPdfPreviewUrl("");
    clearTimeout(shareTimer.current);
    setShareUrl("");
  }, [selectedSurveyId]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    try { sessionStorage.removeItem(shareStorageKey); } catch { /* Storage may be unavailable. */ }
    return () => clearTimeout(shareTimer.current);
  }, [shareStorageKey]);

  useEffect(() => {
    return () => {
      if (pdfPreviewUrl) URL.revokeObjectURL(pdfPreviewUrl);
    };
  }, [pdfPreviewUrl]);

  const handlePreviewPdf = async () => {
    if (!selectedSurveyId) return;
    setBusyPdf(true); setErr(""); setMsg("");
    try {
      const res = await api.get(`/admin/reports/survey/${selectedSurveyId}/pdf`, {
        responseType: "blob",
      });
      const blobUrl = URL.createObjectURL(new Blob([res.data], { type: "application/pdf" }));
      setPdfPreviewUrl(blobUrl);
    } catch (e) {
      setErr(extractErrorMessage(e, "Failed to generate PDF preview."));
    } finally {
      setBusyPdf(false);
    }
  };

  const handleDownloadPdf = async () => {
    if (!selectedSurveyId) return;
    setBusyPdf(true); setErr("");
    try {
      const res = await api.get(`/admin/reports/survey/${selectedSurveyId}/pdf`, {
        params: { download: true },
        responseType: "blob",
      });
      const url = URL.createObjectURL(new Blob([res.data], { type: "application/pdf" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = `survey_${selectedSurveyId}_report.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setErr(extractErrorMessage(e, "Failed to download PDF."));
    } finally {
      setBusyPdf(false);
    }
  };

  const handleSharePdf = async () => {
    if (!selectedSurveyId) return;
    setBusyPdf(true); setErr(""); setMsg("");
    try {
      const res = await api.post(`/admin/reports/survey/${selectedSurveyId}/share`);
      const fullUrl = resolvePublicApiUrl(res.data.share_url, api.defaults.baseURL, BACKEND_ORIGIN, window.location.origin);
      clearTimeout(shareTimer.current);
      setShareUrl(fullUrl);
      shareTimer.current = setTimeout(() => setShareUrl(""), 10000);
      if (navigator.clipboard) {
        navigator.clipboard.writeText(fullUrl).catch(() => {});
      }
      setMsg("Shareable PDF link generated (valid 7 days).");
    } catch (e) {
      setErr(extractErrorMessage(e, "Failed to create shareable link."));
    } finally {
      setBusyPdf(false);
    }
  };

  const handleEmailPdf = async (e) => {
    e.preventDefault();
    if (!selectedSurveyId || !emailTo) return;
    setBusyPdf(true); setErr(""); setMsg("");
    try {
      const res = await api.post(`/admin/reports/survey/${selectedSurveyId}/email`, {
        recipient_email: emailTo,
        message: emailMsg || undefined,
      });
      setMsg(res.data?.message || "PDF report emailed.");
      setEmailTo("");
      setEmailMsg("");
    } catch (e2) {
      setErr(extractErrorMessage(e2, "Failed to email PDF report."));
    } finally {
      setBusyPdf(false);
    }
  };

  const s = data?.summary;

  return (
    <DashboardLayout title="Analytics & PDF Reports">
      <div className="card" style={{ marginBottom: "16px", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "12px" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
          <label style={{ fontWeight: 600, fontSize: "14px" }}>Filter by Survey:</label>
          <select
            className="form-control"
            style={{ width: "280px" }}
            value={selectedSurveyId}
            onChange={(e) => setSelectedSurveyId(e.target.value)}
          >
            <option value="">All Surveys (System Overview)</option>
            {surveys.map((sv) => (
              <option key={sv.id} value={sv.id}>
                {sv.title} ({sv.status})
              </option>
            ))}
          </select>
        </div>

        <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
          <button className="btn btn-primary btn-sm" disabled={!selectedSurveyId || busyPdf} onClick={handlePreviewPdf}>
            Preview PDF
          </button>
          <button className="btn btn-secondary btn-sm" disabled={!selectedSurveyId || busyPdf} onClick={handleDownloadPdf}>
            Download PDF
          </button>
          <button className="btn btn-secondary btn-sm" disabled={!selectedSurveyId || busyPdf} onClick={handleSharePdf}>
            Share PDF Link
          </button>
        </div>
      </div>

      {!selectedSurveyId && (
        <div className="alert alert-info" style={{ marginBottom: "16px" }}>
          Select a specific survey above to Preview, Download, Share, or Email its ReportLab PDF report and view question-level analytics.
        </div>
      )}

      {err && <div className="alert alert-error">{err}</div>}
      {msg && <div className="alert alert-success alert-toast" role="status">{msg}</div>}

      {shareUrl && (
        <div className="card" style={{ marginBottom: "16px", background: "var(--soft-mint)" }}>
          <strong style={{ fontSize: "13px", color: "var(--emerald-900)" }}>Shareable PDF Link (7 days):</strong>
          <div style={{ marginTop: "6px", wordBreak: "break-all", fontSize: "13px" }}>
            <a href={shareUrl} target="_blank" rel="noreferrer">{shareUrl}</a>
          </div>
        </div>
      )}

      {selectedSurveyId && (
        <div className="card" style={{ marginBottom: "16px" }}>
          <h3 style={{ fontSize: "15px", color: "var(--emerald-900)", marginBottom: "10px" }}>Email PDF Report</h3>
          <form onSubmit={handleEmailPdf} style={{ display: "flex", gap: "10px", flexWrap: "wrap", alignItems: "center" }}>
            <input
              type="email"
              className="form-control"
              style={{ width: "240px" }}
              placeholder="Recipient email..."
              required
              value={emailTo}
              onChange={(e) => setEmailTo(e.target.value)}
            />
            <input
              className="form-control"
              style={{ flex: 1, minWidth: "220px" }}
              placeholder="Optional note..."
              value={emailMsg}
              onChange={(e) => setEmailMsg(e.target.value)}
            />
            <button className="btn btn-primary btn-sm" type="submit" disabled={busyPdf}>
              Send PDF Report
            </button>
          </form>
        </div>
      )}

      {pdfPreviewUrl && (
        <div className="card" style={{ marginBottom: "16px" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "10px" }}>
            <h3 style={{ fontSize: "15px", color: "var(--emerald-900)" }}>PDF Report Preview</h3>
            <button className="btn btn-secondary btn-sm" onClick={() => setPdfPreviewUrl("")}>Close Preview</button>
          </div>
          <iframe title="PDF Preview" src={pdfPreviewUrl} style={{ width: "100%", height: "540px", border: "1px solid var(--border)", borderRadius: "8px" }} />
        </div>
      )}

      {loading || !data ? (
        <div className="card">Loading analytics...</div>
      ) : (
        <>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: "12px", marginBottom: "16px" }}>
            <div className="card">
              <div style={{ fontSize: "12px", color: "var(--text-muted)" }}>Total Responses</div>
              <div style={{ fontSize: "24px", fontWeight: 700, color: "var(--emerald-900)" }}>{s.total_responses}</div>
            </div>
            <div className="card">
              <div style={{ fontSize: "12px", color: "var(--text-muted)" }}>GPS-Tagged Visits</div>
              <div style={{ fontSize: "24px", fontWeight: 700, color: "var(--emerald-800)" }}>{s.gps_tagged_responses}</div>
            </div>
            <div className="card">
              <div style={{ fontSize: "12px", color: "var(--text-muted)" }}>Without GPS</div>
              <div style={{ fontSize: "24px", fontWeight: 700, color: "var(--text-secondary)" }}>{s.without_gps_responses ?? 0}</div>
            </div>
            <div className="card">
              <div style={{ fontSize: "12px", color: "var(--text-muted)" }}>Assignments</div>
              <div style={{ fontSize: "24px", fontWeight: 700, color: "var(--emerald-900)" }}>{s.total_assignments}</div>
            </div>
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(340px, 1fr))", gap: "16px", marginBottom: "16px" }}>
            <div className="card">
              <h3 style={{ fontSize: "15px", color: "var(--emerald-900)", marginBottom: "12px" }}>Responses Over Time</h3>
              <div style={{ height: 260 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={data.responses_by_date}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="date" fontSize={11} />
                    <YAxis allowDecimals={false} fontSize={11} />
                    <Tooltip />
                    <Area type="monotone" dataKey="count" stroke="#49372F" fill="#C78368" fillOpacity={0.35} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card">
              <h3 style={{ fontSize: "15px", color: "var(--emerald-900)", marginBottom: "12px" }}>GPS Coverage</h3>
              <div style={{ height: 260 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={data.verification_breakdown} dataKey="count" nameKey="status" cx="50%" cy="50%" outerRadius={85} label>
                      {data.verification_breakdown.map((_, idx) => (
                        <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip />
                    <Legend />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card" style={{ gridColumn: "1 / -1" }}>
              <h3 style={{ fontSize: "15px", color: "var(--emerald-900)", marginBottom: "12px" }}>Responses by Survey</h3>
              <div style={{ height: 260 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.responses_by_survey}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="title" fontSize={11} />
                    <YAxis allowDecimals={false} fontSize={11} />
                    <Tooltip />
                    <Bar dataKey="count" fill="#C78368" stroke="#49372F" strokeWidth={1} radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {data.question_analytics?.length > 0 && (
            <div className="card" style={{ marginBottom: "16px" }}>
              <h3 style={{ fontSize: "16px", color: "var(--emerald-900)", marginBottom: "12px" }}>Question-Level Analytics</h3>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: "12px" }}>
                {data.question_analytics.map((q) => (
                  <div key={q.question_id} style={{ padding: "12px", border: "1px solid var(--border)", borderRadius: "8px" }}>
                    <div style={{ fontWeight: 600, fontSize: "14px" }}>{q.question_text}</div>
                    <div style={{ fontSize: "11px", color: "var(--text-muted)", marginBottom: "8px" }}>
                      {q.question_type} • {q.total_answers} answer(s)
                    </div>
                    {q.average !== null && (
                      <div style={{ fontSize: "15px", fontWeight: 700, color: "var(--emerald-700)" }}>
                        Average: {q.average}
                      </div>
                    )}
                    {q.breakdown?.map((b, i) => (
                      <div key={i} style={{ display: "flex", justifyContent: "space-between", fontSize: "13px", padding: "2px 0" }}>
                        <span>{b.label}</span>
                        <strong>{b.count}</strong>
                      </div>
                    ))}
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="card">
            <h3 style={{ fontSize: "16px", color: "var(--emerald-900)", marginBottom: "12px" }}>Surveyor Performance</h3>
            <table className="table">
              <thead>
                <tr>
                  <th>Surveyor</th>
                  <th>Assignments</th>
                  <th>Total Responses</th>
                </tr>
              </thead>
              <tbody>
                {data.surveyor_performance.map((sp) => (
                  <tr key={sp.surveyor_id}>
                    <td>{sp.surveyor_name}</td>
                    <td>{sp.assignments_count}</td>
                    <td>{sp.responses_count}</td>
                  </tr>
                ))}
                {data.surveyor_performance.length === 0 && (
                  <tr><td colSpan={3} style={{ textAlign: "center", color: "var(--text-muted)" }}>No surveyor activity yet.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </>
      )}
    </DashboardLayout>
  );
}
