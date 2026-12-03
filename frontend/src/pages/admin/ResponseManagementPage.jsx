import { formatDateTime, formatDate, formatTime, istDateKey } from "../../utils/dateTime";
import { useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import api, { extractErrorMessage } from "../../api/client";
import DashboardLayout from "../../components/DashboardLayout";
import { enableMapArrowKeys } from "../../components/mapKeyboard";

function ResponseGpsMap({ responses }) {
  const containerRef = useRef(null);
  const locations = useMemo(() => responses.filter((response) =>
    Number.isFinite(response.visit_latitude) && Number.isFinite(response.visit_longitude) &&
    Math.abs(response.visit_latitude) <= 90 && Math.abs(response.visit_longitude) <= 180
  ), [responses]);

  useEffect(() => {
    if (!locations.length || !containerRef.current) return undefined;
    const map = L.map(containerRef.current);
    enableMapArrowKeys(map);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(map);

    const overlapping = new Map();
    locations.forEach((response) => {
      const key = `${response.visit_latitude.toFixed(7)},${response.visit_longitude.toFixed(7)}`;
      if (!overlapping.has(key)) overlapping.set(key, []);
      overlapping.get(key).push(response);
    });
    const bounds = [];
    overlapping.forEach((group) => group.forEach((response, index) => {
      const position = [response.visit_latitude, response.visit_longitude];
      bounds.push(position);
      // Offset coincident marker icons in screen pixels; their GPS coordinates stay unchanged.
      const angle = (index / group.length) * Math.PI * 2;
      const radius = group.length > 1 ? Math.max(18, group.length * 5) : 0;
      const markerIcon = L.divIcon({
        className: "field-map-icon",
        html: '<span style="background:#927140" aria-hidden="true">R</span>',
        iconSize: [30, 30],
        iconAnchor: [15 - Math.round(radius * Math.cos(angle)), 15 - Math.round(radius * Math.sin(angle))],
      });
      const popup = document.createElement("div");
      const heading = document.createElement("strong");
      heading.textContent = `Response #${response.response_number ?? response.id}`;
      popup.appendChild(heading);
      [response.surveyor_name || `Surveyor #${response.surveyor_id}`, `Submitted: ${formatDateTime(response.submitted_at)}`, formatGpsLocation(response)].forEach((text) => {
        const line = document.createElement("div");
        line.textContent = text;
        popup.appendChild(line);
      });
      L.marker(position, { icon: markerIcon, title: `Response #${response.response_number ?? response.id}`, keyboard: true }).addTo(map).bindPopup(popup);
    }));
    map.fitBounds(bounds, { padding: [40, 40], maxZoom: 15 });

    const resizeTimer = setTimeout(() => {
      map.invalidateSize();
    }, 150);

    return () => {
      clearTimeout(resizeTimer);
      map.remove();
    };
  }, [locations]);

  if (!locations.length) {
    return (
      <div style={{ padding: "10px 12px", borderRadius: "8px", background: "var(--ivory)", color: "var(--text-muted)", fontSize: "12.5px" }}>
        No GPS coordinates were recorded for the matching responses.
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      style={{
        width: "100%",
        height: "340px",
        borderRadius: "10px",
        border: "1px solid var(--border)",
        overflow: "hidden",
      }}
    />
  );
}

function formatGpsLocation(r) {
  const hasCoords = r.visit_latitude != null && r.visit_longitude != null;
  if (r.location_description && hasCoords) {
    return `${r.location_description} (${r.visit_latitude.toFixed(4)}, ${r.visit_longitude.toFixed(4)})`;
  }
  if (r.location_description) return r.location_description;
  if (hasCoords) return `${r.visit_latitude.toFixed(5)}, ${r.visit_longitude.toFixed(5)}`;
  return "—";
}

function formatAnswer(a) {
  if (a.is_skipped) return null;
  if (a.selected_option_texts && a.selected_option_texts.length > 0) {
    return a.selected_option_texts.join(", ");
  }
  if (a.answer_text) return a.answer_text;
  if (a.number_value !== null && a.number_value !== undefined) return String(a.number_value);
  if (a.boolean_value !== null && a.boolean_value !== undefined) return a.boolean_value ? "Yes" : "No";
  if (a.rating_value !== null && a.rating_value !== undefined) return `Rating: ${a.rating_value}`;
  if (a.selected_option_ids) return `Selected: ${a.selected_option_ids}`;
  return "No answer";
}

function groupResponsesByDate(items) {
  const groups = [];
  const byKey = {};
  items.forEach((r) => {
    const key = istDateKey(r.submitted_at);
    if (!byKey[key]) {
      byKey[key] = {
        dateKey: key,
        dateLabel: formatDate(r.submitted_at, {
          weekday: "long",
          day: "numeric",
          month: "short",
          year: "numeric",
        }),
        items: [],
      };
      groups.push(byKey[key]);
    }
    byKey[key].items.push(r);
  });
  return groups;
}

export default function ResponseManagementPage() {
  const [surveyGroups, setSurveyGroups] = useState([]);
  const [surveys, setSurveys] = useState([]);
  const [surveyors, setSurveyors] = useState([]);
  const [filters, setFilters] = useState({ survey_id: "", surveyor_id: "", district: "", date_from: "", date_to: "" });
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState("");
  const [exporting, setExporting] = useState(false);
  const [exportSurveyIds, setExportSurveyIds] = useState([]);
  const [selectingSurveys, setSelectingSurveys] = useState(false);
  const loadVersion = useRef(0);

  const [selectedGroup, setSelectedGroup] = useState(null);
  const [detailResponses, setDetailResponses] = useState([]);
  const [detailLoading, setDetailLoading] = useState(false);

  const load = async () => {
    const requestId = ++loadVersion.current;
    setLoading(true);
    setErr("");
    try {
      const params = {};
      if (filters.survey_id) params.survey_id = filters.survey_id;
      if (filters.surveyor_id) params.surveyor_id = filters.surveyor_id;
      if (filters.district) params.district = filters.district;
      if (filters.date_from) params.date_from = filters.date_from;
      if (filters.date_to) params.date_to = filters.date_to;
      const res = await api.get("/admin/responses/grouped-by-survey", { params });
      if (requestId === loadVersion.current) setSurveyGroups(res.data.items);
    } catch (e) {
      if (requestId === loadVersion.current) setErr(extractErrorMessage(e, "Failed to load responses."));
    } finally {
      if (requestId === loadVersion.current) setLoading(false);
    }
  };

  useEffect(() => {
    const init = async () => {
      try {
        const [sRes, uRes] = await Promise.all([
          api.get("/admin/surveys", { params: { page_size: 100 } }),
          api.get("/admin/users", { params: { role: "surveyor", page_size: 100 } }),
        ]);
        const allSurveys = [...sRes.data.items];
        const pages = Math.ceil(sRes.data.total / 100);
        for (let page = 2; page <= pages; page += 1) {
          const next = await api.get("/admin/surveys", { params: { page, page_size: 100 } });
          allSurveys.push(...next.data.items);
        }
        setSurveys(allSurveys);
        setSurveyors(uRes.data.items);
      } catch {
        // ignore filter bootstrap errors
      }
    };
    init();
  }, []);

  useEffect(() => {
    load();
    setExportSurveyIds([]);
  }, [filters]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => () => { loadVersion.current += 1; }, []);

  const handleViewGroup = async (group) => {
    setSelectedGroup(group);
    setDetailResponses([]);
    setDetailLoading(true);
    setErr("");
    try {
      const res = await api.get("/admin/responses", {
        params: {
          survey_id: group.survey_id,
          surveyor_id: filters.surveyor_id || undefined,
          district: filters.district || undefined,
          date_from: filters.date_from || undefined,
          date_to: filters.date_to || undefined,
          all: true,
        },
      });
      setDetailResponses(res.data?.items || []);
    } catch (e) {
      setErr(extractErrorMessage(e, "Failed to load survey responses."));
    } finally {
      setDetailLoading(false);
    }
  };

  const dateGroups = groupResponsesByDate(detailResponses);
  const groupedSurveys = useMemo(() => {
    const groups = new Map();
    surveyGroups.forEach((group) => {
      if (!groups.has(group.survey_id)) groups.set(group.survey_id, { survey_id: group.survey_id, survey_title: group.survey_title, surveyor_names: [], total_responses: 0 });
      const survey = groups.get(group.survey_id);
      survey.surveyor_names.push(group.surveyor_name);
      survey.total_responses += group.total_responses;
    });
    return [...groups.values()];
  }, [surveyGroups]);

  const handleExport = async (surveyIds = []) => {
    setExporting(true);
    setErr("");
    try {
      const params = new URLSearchParams(Object.entries(filters).filter(([, value]) => value));
      if (selectedGroup) {
        params.set("survey_id", selectedGroup.survey_id);
      }
      surveyIds.forEach((id) => params.append("survey_ids", String(id)));
      const response = await api.get("/admin/responses/export.xlsx", { params, responseType: "blob" });
      const url = URL.createObjectURL(response.data);
      const link = document.createElement("a");
      const disposition = response.headers["content-disposition"] || "";
      link.href = url;
      link.download = disposition.match(/filename="?([^";]+)"?/)?.[1] || "SurveySense_Responses.xlsx";
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      let detail;
      if (error.response?.data instanceof Blob) {
        try { detail = JSON.parse(await error.response.data.text()).detail; } catch { /* Use the fallback message. */ }
      }
      setErr(typeof detail === "string" ? detail : "Could not export responses. Please try again.");
    } finally {
      setExporting(false);
    }
  };

  const exportButtons = (
    <div className="response-export-actions">
      <button type="button" className="btn btn-primary" onClick={() => handleExport()} disabled={exporting || loading}>{exporting ? "Downloading..." : "Download Excel"}</button>
    </div>
  );

  return (
    <DashboardLayout title="Responses">
      {err && <div className="alert alert-error">{err}</div>}

      {selectedGroup ? (
        <div style={{ display: "flex", flexDirection: "column", gap: "18px" }}>
          <div className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "12px" }}>
            <div>
              <div style={{ fontSize: "12px", color: "var(--text-muted)", fontWeight: 600 }}>
                Survey #{selectedGroup.survey_id} &middot; Surveyors: {selectedGroup.surveyor_names.join(", ")}
              </div>
              <h2 style={{ fontSize: "20px", color: "var(--text-primary)", marginTop: "2px" }}>
                {selectedGroup.survey_title}
              </h2>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
              <span className="badge badge-info">{detailResponses.length} Responses</span>
              {exportButtons}
              <button type="button" className="btn btn-secondary" onClick={() => setSelectedGroup(null)}>
                &larr; Back to Responses
              </button>
            </div>
          </div>

          {!detailLoading && detailResponses.length > 0 && (
            <div className="card">
              <h3 style={{ fontSize: "16px", marginBottom: "8px" }}>Response Locations</h3>
              <p style={{ fontSize: "13px", color: "var(--text-secondary)", marginBottom: "12px" }}>
                {detailResponses.filter((r) => Number.isFinite(r.visit_latitude) && Number.isFinite(r.visit_longitude) && Math.abs(r.visit_latitude) <= 90 && Math.abs(r.visit_longitude) <= 180).length} of {detailResponses.length} responses have GPS coordinates. Select a marker for details.
              </p>
              <ResponseGpsMap responses={detailResponses} />
            </div>
          )}

          {detailLoading ? (
            <div className="card">Loading individual responses...</div>
          ) : dateGroups.length === 0 ? (
            <div className="card" style={{ color: "var(--text-muted)" }}>
              No individual responses found.
            </div>
          ) : (
            dateGroups.map((dg) => (
              <div key={dg.dateKey} style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    padding: "8px 14px",
                    borderRadius: "8px",
                    background: "var(--soft-mint)",
                    color: "var(--text-primary)",
                    fontWeight: 700,
                    fontSize: "14px",
                  }}
                >
                  <span>{dg.dateLabel}</span>
                  <span>
                    {dg.items.length} {dg.items.length === 1 ? "response" : "responses"}
                  </span>
                </div>

                {dg.items.map((r) => (
                  <div
                    key={r.id}
                    className="card"
                    style={{ display: "flex", flexDirection: "column", gap: "12px" }}
                  >
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        flexWrap: "wrap",
                        gap: "8px",
                        borderBottom: "1px solid var(--border)",
                        paddingBottom: "8px",
                      }}
                    >
                      <div style={{ display: "flex", gap: "10px", alignItems: "center", flexWrap: "wrap", fontSize: "14px" }}>
                        <span className="badge badge-info">Response #{r.response_number ?? r.id}</span>
                        <strong>{r.surveyor_name || `#${r.surveyor_id}`}</strong>
                      </div>
                      <span style={{ color: "var(--text-muted)", fontSize: "13px" }}>
                        {formatDateTime(r.submitted_at)}
                      </span>
                    </div>

                    <div style={{ fontSize: "13px", color: "var(--text-secondary)" }}>
                      <strong>GPS Location:</strong> {formatGpsLocation(r)}
                      {r.visit_accuracy ? ` (±${r.visit_accuracy.toFixed(0)}m)` : ""}
                    </div>

                    <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
                      {r.answers?.map((a, idx) => (
                        <div
                          key={`${r.id}_${a.question_id}_${idx}`}
                          style={{ background: "var(--bg-light)", borderRadius: "8px", padding: "10px 12px" }}
                        >
                          <div style={{ fontWeight: 600, fontSize: "13px" }}>
                            {idx + 1}. {a.question_text}
                          </div>
                          <div style={{ marginTop: "4px", fontSize: "13px", color: "var(--text-secondary)" }}>
                            {a.is_skipped ? <span className="badge badge-warning">Skipped</span> : formatAnswer(a)}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            ))
          )}
        </div>
      ) : (
        <>
          <div className="card" style={{ marginBottom: "18px" }}>
            <div className="response-filter-scroll"><form
              onSubmit={(e) => e.preventDefault()}
              className="response-filters"
            >
              <select
                className="form-control"
                aria-label="Filter by survey"
                value={filters.survey_id}
                onChange={(e) => setFilters((f) => ({ ...f, survey_id: e.target.value }))}
              >
                <option value="">All Surveys</option>
                {surveys.map((s) => (
                  <option key={s.id} value={s.id}>
                    #{s.id} — {s.title}
                  </option>
                ))}
              </select>
              <select
                className="form-control"
                aria-label="Filter by surveyor"
                value={filters.surveyor_id}
                onChange={(e) => setFilters((f) => ({ ...f, surveyor_id: e.target.value }))}
              >
                <option value="">All Surveyors</option>
                {surveyors.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.full_name}
                  </option>
                ))}
              </select>
              <input className="form-control" placeholder="Area / district" aria-label="Area or district" title="Searches the assigned area" value={filters.district} onChange={(e) => setFilters((f) => ({ ...f, district: e.target.value }))} />
              <label className="response-date-filter">From <input type="date" className="form-control" aria-label="From date, India time" value={filters.date_from} onChange={(e) => setFilters((f) => ({ ...f, date_from: e.target.value }))} /></label>
              <label className="response-date-filter">To <input type="date" className="form-control" aria-label="To date, India time" value={filters.date_to} onChange={(e) => setFilters((f) => ({ ...f, date_to: e.target.value }))} /></label>
              <div className="response-export-actions">
                <button type="button" className="btn btn-secondary" aria-expanded={selectingSurveys} onClick={() => { setSelectingSurveys((value) => !value); setExportSurveyIds([]); }}>{selectingSurveys ? "Cancel Selection" : "Select Surveys for Excel"}</button>
                {selectingSurveys && <button type="button" className="btn btn-primary" disabled={!exportSurveyIds.length || exporting || loading} onClick={() => handleExport(exportSurveyIds)}>{exporting ? "Downloading..." : "Download Excel"}</button>}
              </div>
            </form></div>
          </div>

          <div className="card">
            {loading ? (
              <div>Loading responses...</div>
            ) : surveyGroups.length === 0 ? (
              <div style={{ color: "var(--text-muted)" }}>No responses found with these filters.</div>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      {selectingSurveys && <th>Choose</th>}
                      <th>Survey ID</th>
                      <th>Survey Title</th>
                      <th>Surveyor</th>
                      <th>Total Responses</th>
                      <th>View</th>
                    </tr>
                  </thead>
                  <tbody>
                    {groupedSurveys.map((g) => (
                      <tr key={g.survey_id}>
                        {selectingSurveys && <td><input type="checkbox" aria-label={`Select ${g.survey_title} for Excel`} checked={exportSurveyIds.includes(g.survey_id)} onChange={(event) => setExportSurveyIds((ids) => event.target.checked ? [...ids, g.survey_id] : ids.filter((id) => id !== g.survey_id))} /></td>}
                        <td style={{ fontWeight: 600 }}>#{g.survey_id}</td>
                        <td style={{ fontWeight: 600 }}>{g.survey_title}</td>
                        <td style={{ fontSize: "13px" }}>{g.surveyor_names.join(", ")}</td>
                        <td>
                          <span className="badge badge-info">{g.total_responses}</span>
                        </td>
                        <td>
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() => handleViewGroup(g)}
                          >
                            View
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}
    </DashboardLayout>
  );
}
