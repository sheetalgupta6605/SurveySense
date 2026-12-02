import { formatDateTime, formatDate, formatTime, istDateKey } from "../../utils/dateTime";
import { useEffect, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import api, { extractErrorMessage } from "../../api/client";
import DashboardLayout from "../../components/DashboardLayout";

function ResponseGpsMap({ latitude, longitude, label }) {
  const containerRef = useRef(null);

  useEffect(() => {
    if (latitude == null || longitude == null || !containerRef.current) return undefined;

    const map = L.map(containerRef.current, {
      center: [latitude, longitude],
      zoom: 15,
    });
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(map);

    const marker = L.circleMarker([latitude, longitude], {
      radius: 9,
      fillColor: "#C78368",
      color: "#49372F",
      weight: 2,
      opacity: 1,
      fillOpacity: 0.9,
    }).addTo(map);

    marker.bindPopup(label || `${latitude.toFixed(5)}, ${longitude.toFixed(5)}`).openPopup();

    const resizeTimer = setTimeout(() => {
      map.invalidateSize();
    }, 150);

    return () => {
      clearTimeout(resizeTimer);
      map.remove();
    };
  }, [latitude, longitude, label]);

  if (latitude == null || longitude == null) {
    return (
      <div style={{ padding: "10px 12px", borderRadius: "8px", background: "var(--ivory)", color: "var(--text-muted)", fontSize: "12.5px" }}>
        No GPS coordinates recorded for this response.
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      style={{
        width: "100%",
        height: "200px",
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
  const [filters, setFilters] = useState({ survey_id: "", surveyor_id: "", search: "" });
  const [searchInput, setSearchInput] = useState("");
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState("");

  const [selectedGroup, setSelectedGroup] = useState(null);
  const [detailResponses, setDetailResponses] = useState([]);
  const [detailLoading, setDetailLoading] = useState(false);

  const load = async () => {
    setLoading(true);
    setErr("");
    try {
      const params = {};
      if (filters.survey_id) params.survey_id = filters.survey_id;
      if (filters.surveyor_id) params.surveyor_id = filters.surveyor_id;
      if (filters.search) params.search = filters.search;
      const res = await api.get("/admin/responses/grouped-by-survey", { params });
      setSurveyGroups(res.data.items);
    } catch (e) {
      setErr(extractErrorMessage(e, "Failed to load responses."));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const init = async () => {
      try {
        const [sRes, uRes] = await Promise.all([
          api.get("/admin/surveys", { params: { page_size: 100 } }),
          api.get("/admin/users", { params: { role: "surveyor", page_size: 100 } }),
        ]);
        setSurveys(sRes.data.items);
        setSurveyors(uRes.data.items);
      } catch {
        // ignore filter bootstrap errors
      }
    };
    init();
  }, []);

  useEffect(() => {
    load();
  }, [filters]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleViewGroup = async (group) => {
    setSelectedGroup(group);
    setDetailResponses([]);
    setDetailLoading(true);
    setErr("");
    try {
      const res = await api.get("/admin/responses", {
        params: {
          survey_id: group.survey_id,
          surveyor_id: group.surveyor_id,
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

  return (
    <DashboardLayout title="Responses">
      {err && <div className="alert alert-error">{err}</div>}

      {selectedGroup ? (
        <div style={{ display: "flex", flexDirection: "column", gap: "18px" }}>
          <div className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "12px" }}>
            <div>
              <div style={{ fontSize: "12px", color: "var(--text-muted)", fontWeight: 600 }}>
                Survey #{selectedGroup.survey_id} &middot; Surveyor: {selectedGroup.surveyor_name}
              </div>
              <h2 style={{ fontSize: "20px", color: "var(--text-primary)", marginTop: "2px" }}>
                {selectedGroup.survey_title}
              </h2>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
              <span className="badge badge-info">{detailResponses.length} Responses</span>
              <button type="button" className="btn btn-secondary" onClick={() => setSelectedGroup(null)}>
                &larr; Back to Responses
              </button>
            </div>
          </div>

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
                        <span className="badge badge-info">Response #{r.id}</span>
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

                    <ResponseGpsMap
                      latitude={r.visit_latitude}
                      longitude={r.visit_longitude}
                      label={formatGpsLocation(r)}
                    />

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
            <form
              onSubmit={(e) => {
                e.preventDefault();
                setFilters((f) => ({ ...f, search: searchInput.trim() }));
              }}
              style={{ display: "flex", gap: "10px", flexWrap: "wrap", alignItems: "center" }}
            >
              <input
                className="form-control"
                style={{ width: "240px" }}
                placeholder="Search survey ID, title, surveyor..."
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
              />
              <select
                className="form-control"
                style={{ width: "220px" }}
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
                style={{ width: "200px" }}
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
              <button type="submit" className="btn btn-secondary">
                Search
              </button>
            </form>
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
                      <th>Survey ID</th>
                      <th>Survey Title</th>
                      <th>Surveyor</th>
                      <th>Total Responses</th>
                      <th>View</th>
                    </tr>
                  </thead>
                  <tbody>
                    {surveyGroups.map((g) => (
                      <tr key={`${g.survey_id}_${g.surveyor_id}`}>
                        <td style={{ fontWeight: 600 }}>#{g.survey_id}</td>
                        <td style={{ fontWeight: 600 }}>{g.survey_title}</td>
                        <td style={{ fontSize: "13px" }}>{g.surveyor_name}</td>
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
