import { formatDateTime, formatDate, formatTime } from "../../utils/dateTime";
import { useEffect, useState } from "react";
import api, { extractErrorMessage } from "../../api/client";
import DashboardLayout from "../../components/DashboardLayout";
import { useAutoDismiss } from "../../hooks/useAutoDismiss";

export default function AuditLogsPage() {
  const [logs, setLogs] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [entityType, setEntityType] = useState("");
  const [selectedIds, setSelectedIds] = useState([]);
  const [deleting, setDeleting] = useState(false);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState("");
  const [reminderMsg, setReminderMsg] = useState("");

  useAutoDismiss(reminderMsg, setReminderMsg);

  const load = async (p = page) => {
    setLoading(true);
    setErr("");
    try {
      const res = await api.get("/admin/audit-logs", {
        params: {
          page: p,
          page_size: 20,
          search: search || undefined,
          entity_type: entityType || undefined,
        },
      });
      setLogs(res.data?.items || []);
      setTotal(res.data?.total || 0);
      setSelectedIds([]);
    } catch (e) {
      setErr(extractErrorMessage(e, "Failed to load audit logs."));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load(page);
  }, [page, entityType]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleSendReminders = async () => {
    setReminderMsg("");
    setErr("");
    try {
      const res = await api.post("/admin/reminders/send", { also_email: true, also_sms: false });
      setReminderMsg(res.data?.message || "Reminders sent.");
      load(1);
    } catch (e) {
      setErr(extractErrorMessage(e, "Failed to send reminders."));
    }
  };

  const allOnPageSelected = logs.length > 0 && logs.every((l) => selectedIds.includes(l.id));

  const toggleSelectAllOnPage = () => {
    if (allOnPageSelected) {
      setSelectedIds([]);
    } else {
      setSelectedIds(logs.map((l) => l.id));
    }
  };

  const toggleOne = (id) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const handleDeleteSelected = async () => {
    if (selectedIds.length === 0) return;
    if (!window.confirm(`Delete ${selectedIds.length} selected audit log(s)? This cannot be undone.`)) {
      return;
    }
    setDeleting(true);
    setErr("");
    setReminderMsg("");
    try {
      const res = await api.delete("/admin/audit-logs", {
        data: { ids: selectedIds },
      });
      setReminderMsg(res.data?.message || "Selected audit logs deleted.");
      await load(1);
      setPage(1);
    } catch (e) {
      setErr(extractErrorMessage(e, "Failed to delete selected audit logs."));
    } finally {
      setDeleting(false);
    }
  };

  const handleDeleteAll = async () => {
    if (total === 0) return;
    const scopeText = entityType || search ? "all matching" : "all";
    if (!window.confirm(`Delete ${scopeText} ${total} audit log(s)? This cannot be undone.`)) {
      return;
    }
    setDeleting(true);
    setErr("");
    setReminderMsg("");
    try {
      const res = await api.delete("/admin/audit-logs", {
        data: {
          delete_all: true,
          entity_type: entityType || undefined,
          search: search || undefined,
        },
      });
      setReminderMsg(res.data?.message || "All audit logs deleted.");
      await load(1);
      setPage(1);
    } catch (e) {
      setErr(extractErrorMessage(e, "Failed to delete audit logs."));
    } finally {
      setDeleting(false);
    }
  };

  return (
    <DashboardLayout title="Audit Logs & Reminders">
      <div className="card" style={{ marginBottom: "16px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "12px" }}>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              setPage(1);
              load(1);
            }}
            style={{ display: "flex", gap: "10px", flexWrap: "wrap" }}
          >
            <input
              className="form-control"
              style={{ width: "240px" }}
              placeholder="Search action or description..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <select
              className="form-control"
              style={{ width: "180px" }}
              value={entityType}
              onChange={(e) => {
                setEntityType(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All Entities</option>
              <option value="user">User</option>
              <option value="survey">Survey</option>
              <option value="assignment">Assignment</option>
              <option value="field_session">Field Session</option>
              <option value="response">Response</option>
              <option value="team">Team</option>
            </select>
            <button className="btn btn-primary btn-sm" type="submit">Filter</button>
          </form>

          <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={selectedIds.length === 0 || deleting}
              onClick={handleDeleteSelected}
            >
              Delete Selected ({selectedIds.length})
            </button>
          
          
          </div>
        </div>
      </div>

      {err && <div className="alert alert-error">{err}</div>}
      {reminderMsg && <div className="alert alert-success alert-toast" role="status">{reminderMsg}</div>}

      <div className="card">
        {loading ? (
          <p>Loading audit logs...</p>
        ) : (
          <>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th style={{ width: "42px" }}>
                      <input
                        type="checkbox"
                        checked={allOnPageSelected}
                        onChange={toggleSelectAllOnPage}
                        aria-label="Select all audit logs on page"
                      />
                    </th>
                    <th>Timestamp</th>
                    <th>Actor</th>
                    <th>Action</th>
                    <th>Description</th>
                  </tr>
                </thead>
                <tbody>
                  {logs.map((l) => (
                    <tr key={l.id}>
                      <td>
                        <input
                          type="checkbox"
                          checked={selectedIds.includes(l.id)}
                          onChange={() => toggleOne(l.id)}
                          aria-label={`Select audit log ${l.id}`}
                        />
                      </td>
                      <td style={{ fontSize: "12px", whiteSpace: "nowrap" }}>
                        {formatDateTime(l.created_at)}
                      </td>
                      <td>{l.actor_name || "System"}</td>
                      <td><span className="badge badge-warning">{l.action}</span></td>
                      <td style={{ fontSize: "13px" }}>{l.description}</td>
                    </tr>
                  ))}
                  {logs.length === 0 && (
                    <tr>
                      <td colSpan={5} style={{ textAlign: "center", color: "var(--text-muted)" }}>
                        No audit logs found.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: "12px" }}>
              <span style={{ fontSize: "13px", color: "var(--text-secondary)" }}>Total events: {total}</span>
              <div style={{ display: "flex", gap: "8px" }}>
                <button className="btn btn-secondary btn-sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                  Previous
                </button>
                <button className="btn btn-secondary btn-sm" disabled={page * 20 >= total} onClick={() => setPage((p) => p + 1)}>
                  Next
                </button>
              </div>
            </div>
          </>
        )}
      </div>
    </DashboardLayout>
  );
}
