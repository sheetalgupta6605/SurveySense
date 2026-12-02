import { useEffect, useState } from "react";
import api, { extractErrorMessage, resolveFileUrl } from "../../api/client";
import DashboardLayout from "../../components/DashboardLayout";
import Modal from "../../components/Modal";
import StatusBadge from "../../components/StatusBadge";
import { useAutoDismiss } from "../../hooks/useAutoDismiss";

export default function SurveyorApprovalsPage() {
  const [items, setItems] = useState([]);
  const [statusFilter, setStatusFilter] = useState("pending_approval");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");
  useAutoDismiss(msg, setMsg);

  const [selectedUser, setSelectedUser] = useState(null);
  const [rejectModalUser, setRejectModalUser] = useState(null);
  const [rejectReason, setRejectReason] = useState("");

  const loadRequests = async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.get("/admin/surveyor-requests", {
        params: {
          approval_status: statusFilter,
          search: search || undefined,
          page_size: 50,
        },
      });
      setItems(res.data.items);
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load surveyor requests."));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadRequests();
  }, [statusFilter]);

  const handleAction = async (userId, action) => {
    setMsg("");
    setError("");
    try {
      await api.post(`/admin/surveyors/${userId}/${action}`);
      setMsg(`Surveyor ${action} action completed.`);
      setSelectedUser(null);
      await loadRequests();
    } catch (err) {
      setError(extractErrorMessage(err, `Failed to ${action} surveyor.`));
    }
  };

  const handleRejectSubmit = async (e) => {
    e.preventDefault();
    if (!rejectModalUser) return;
    setMsg("");
    setError("");
    try {
      await api.post(`/admin/surveyors/${rejectModalUser.id}/reject`, { reason: rejectReason });
      setMsg(`Surveyor ${rejectModalUser.full_name} rejected.`);
      setRejectModalUser(null);
      setRejectReason("");
      await loadRequests();
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to reject surveyor."));
    }
  };

  return (
    <DashboardLayout title="Surveyor Approval Requests">
      {msg && <div className="alert alert-success alert-toast" role="status">{msg}</div>}
      {error && <div className="alert alert-error">{error}</div>}

      <div className="card" style={{ marginBottom: "18px" }}>
        <div style={{ display: "flex", gap: "12px", flexWrap: "wrap", alignItems: "center" }}>
          <select
            className="form-control"
            style={{ maxWidth: "220px" }}
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="pending_approval">Pending Approval</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
            <option value="suspended">Suspended</option>
            <option value="all">All Surveyors</option>
          </select>
          <input
            className="form-control"
            style={{ maxWidth: "280px" }}
            placeholder="Search name, email, city..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <button type="button" className="btn btn-secondary" onClick={loadRequests}>
            Search
          </button>
        </div>
      </div>

      <div className="card">
        {loading ? (
          <div>Loading surveyor applications...</div>
        ) : items.length === 0 ? (
          <div style={{ color: "var(--text-muted)" }}>No surveyor records found for this filter.</div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Surveyor</th>
                  <th>Phone / City</th>
                  <th>Email Verified</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {items.map((u) => (
                  <tr key={u.id}>
                    <td>
                      <div style={{ fontWeight: 600 }}>{u.full_name}</div>
                      <div style={{ fontSize: "12px", color: "var(--text-muted)" }}>{u.email}</div>
                    </td>
                    <td>
                      <div>{u.phone_number || "—"}</div>
                      <div style={{ fontSize: "12px", color: "var(--text-muted)" }}>
                        {u.address_city || "—"}
                      </div>
                    </td>
                    <td>{u.is_email_verified ? "Verified" : "Unverified"}</td>
                    <td><StatusBadge value={u.approval_status} /></td>
                    <td>
                      <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => setSelectedUser(u)}
                        >
                          Review
                        </button>
                        {u.approval_status === "pending_approval" && (
                          <>
                            <button
                              type="button"
                              className="btn btn-primary btn-sm"
                              onClick={() => handleAction(u.id, "approve")}
                            >
                              Approve
                            </button>
                            <button
                              type="button"
                              className="btn btn-danger btn-sm"
                              onClick={() => setRejectModalUser(u)}
                            >
                              Reject
                            </button>
                          </>
                        )}
                        {u.approval_status === "approved" && (
                          <button
                            type="button"
                            className="btn btn-danger btn-sm"
                            onClick={() => handleAction(u.id, "suspend")}
                          >
                            Suspend
                          </button>
                        )}
                        {(u.approval_status === "suspended" || u.approval_status === "rejected") && (
                          <button
                            type="button"
                            className="btn btn-primary btn-sm"
                            onClick={() => handleAction(u.id, "reactivate")}
                          >
                            Reactivate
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

      <Modal
        open={Boolean(selectedUser)}
        title="Surveyor Profile Review"
        onClose={() => setSelectedUser(null)}
      >
        {selectedUser && (
          <div style={{ display: "flex", flexDirection: "column", gap: "10px", fontSize: "14px" }}>
            {selectedUser.profile_photo_path && (
              <img
                src={resolveFileUrl(selectedUser.profile_photo_path)}
                alt={selectedUser.full_name}
                style={{ width: 84, height: 84, borderRadius: "12px", objectFit: "cover" }}
              />
            )}
            <div><strong>Full Name:</strong> {selectedUser.full_name}</div>
            <div><strong>Email:</strong> {selectedUser.email}</div>
            <div><strong>Phone:</strong> {selectedUser.phone_number || "—"}</div>
            <div><strong>City/Address:</strong> {selectedUser.address_city || "Not provided"}</div>
            <div><strong>Email Verified:</strong> {selectedUser.is_email_verified ? "Yes" : "No"}</div>
            <div><strong>Current Status:</strong> <StatusBadge value={selectedUser.approval_status} /></div>
            {selectedUser.rejection_reason && (
              <div className="alert alert-error">
                <strong>Rejection Reason:</strong> {selectedUser.rejection_reason}
              </div>
            )}
            {selectedUser.supporting_doc_path && (
              <div>
                <a
                  href={resolveFileUrl(selectedUser.supporting_doc_path)}
                  target="_blank"
                  rel="noreferrer"
                  className="btn btn-secondary btn-sm"
                >
                  View Supporting Document
                </a>
              </div>
            )}
          </div>
        )}
      </Modal>

      <Modal
        open={Boolean(rejectModalUser)}
        title={`Reject ${rejectModalUser?.full_name || "Surveyor"}`}
        onClose={() => setRejectModalUser(null)}
      >
        <form onSubmit={handleRejectSubmit}>
          <div className="form-group">
            <label>Rejection Reason *</label>
            <textarea
              rows={3}
              required
              minLength={3}
              className="form-control"
              value={rejectReason}
              onChange={(e) => setRejectReason(e.target.value)}
              placeholder="Provide a clear reason for the applicant..."
            />
          </div>
          <button type="submit" className="btn btn-danger">
            Confirm Rejection
          </button>
        </form>
      </Modal>
    </DashboardLayout>
  );
}
