import { formatDateTime } from "../../utils/dateTime";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import api, { extractErrorMessage } from "../../api/client";
import { SecureFileButton, SecureImage } from "../../components/SecureFile";
import DashboardLayout from "../../components/DashboardLayout";
import Modal from "../../components/Modal";
import StatusBadge from "../../components/StatusBadge";
import { useAutoDismiss } from "../../hooks/useAutoDismiss";
import PasswordInput from "../../components/PasswordInput";

export default function UserManagementPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const statusFilter = searchParams.get("status") || "all";
  const [users, setUsers] = useState([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  useAutoDismiss(msg, setMsg);

  const [createOpen, setCreateOpen] = useState(false);
  const [newUser, setNewUser] = useState({
    full_name: "",
    email: "",
    phone_number: "",
    password: "",
    role: "surveyor",
    address_city: "",
    auto_approve: true,
    send_invitation_email: true,
  });

  const [viewUser, setViewUser] = useState(null);
  const [editUser, setEditUser] = useState(null);
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [passwordSaving, setPasswordSaving] = useState(false);
  const [passwordMessage, setPasswordMessage] = useState("");
  const [rejectUser, setRejectUser] = useState(null);
  const [rejectReason, setRejectReason] = useState("");
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);

  const loadUsers = async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.get("/admin/surveyor-requests", {
        params: { approval_status: statusFilter, search: search || undefined, page, page_size: 50 },
      });
      setUsers(res.data.items);
      setTotal(res.data.total);
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load users."));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadUsers();
  }, [statusFilter, page]);

  const handleApprovalAction = async (userId, action, payload) => {
    setMsg("");
    setError("");
    try {
      await api.post(`/admin/surveyors/${userId}/${action}`, payload);
      setMsg(`Surveyor ${action} action completed.`);
      setRejectUser(null);
      setRejectReason("");
      setViewUser(null);
      await loadUsers();
    } catch (err) {
      setError(extractErrorMessage(err, `Failed to ${action} surveyor.`));
    }
  };

  const handleCreate = async (e) => {
    e.preventDefault();
    setMsg("");
    setError("");
    try {
      await api.post("/admin/users", {
        ...newUser,
        phone_number: newUser.phone_number.trim() || null,
        password: newUser.password || null,
      });
      setMsg("User account created successfully.");
      setCreateOpen(false);
      setNewUser({
        full_name: "",
        email: "",
        phone_number: "",
        password: "",
        role: "surveyor",
        address_city: "",
        auto_approve: true,
        send_invitation_email: true,
      });
      await loadUsers();
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to create user."));
    }
  };

  const handleEditSave = async (e) => {
    e.preventDefault();
    if (!editUser) return;
    setMsg("");
    setError("");
    try {
      await api.patch(`/admin/users/${editUser.id}`, {
        full_name: editUser.full_name,
        email: editUser.email,
        phone_number: editUser.phone_number?.trim() || null,
        address_city: editUser.address_city,
        role: editUser.role,
      });
      setMsg("User updated.");
      setEditUser(null);
      await loadUsers();
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to update user."));
    }
  };

  const handleAdminPasswordChange = async () => {
    if (!editUser || passwordSaving) return;
    setPasswordMessage("");
    if (newPassword.length < 8 || newPassword !== confirmPassword) {
      setPasswordMessage("Enter matching passwords of at least 8 characters.");
      return;
    }
    setPasswordSaving(true);
    try {
      const res = await api.post(`/admin/users/${editUser.id}/set-password`, { new_password: newPassword });
      setNewPassword("");
      setConfirmPassword("");
      setPasswordMessage(res.data.message);
    } catch (err) {
      setPasswordMessage(extractErrorMessage(err, "Could not change the password."));
    } finally {
      setPasswordSaving(false);
    }
  };

  const toggleActive = async (userId) => {
    setMsg("");
    setError("");
    try {
      await api.post(`/admin/users/${userId}/toggle-active`);
      setMsg("Account status updated.");
      await loadUsers();
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to update status."));
    }
  };

  const triggerEmail = async (userId, endpoint) => {
    setMsg("");
    setError("");
    try {
      const res = await api.post(`/admin/users/${userId}/${endpoint}`);
      setMsg(res.data.message);
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to send email."));
    }
  };

  const handleDeleteUser = async (u) => {
    if (!window.confirm(`Delete user "${u.full_name}" (${u.email})? This cannot be undone.`)) {
      return;
    }
    setMsg("");
    setError("");
    try {
      const res = await api.delete(`/admin/users/${u.id}`);
      setMsg(res.data?.message || "User deleted.");
      await loadUsers();
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to delete user."));
    }
  };

  return (
    <DashboardLayout title="Surveyor Management">
      {msg && <div className="alert alert-success alert-toast" role="status">{msg}</div>}
      {error && <div className="alert alert-error">{error}</div>}

      <div className="card" style={{ marginBottom: "18px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "12px" }}>
          <div style={{ display: "flex", gap: "10px", flexWrap: "wrap" }}>
            <select className="form-control" style={{ width: "190px" }} value={statusFilter} onChange={(e) => { setPage(1); setSearchParams(e.target.value === "all" ? {} : { status: e.target.value }); }} aria-label="Filter by approval status">
              <option value="all">All Surveyors</option>
              <option value="pending_approval">Pending Approval</option>
              <option value="approved">Approved</option>
              <option value="rejected">Rejected</option>
              <option value="suspended">Suspended</option>
            </select>
            <input
              className="form-control"
              style={{ width: "260px" }}
              placeholder="Search surveyors..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <button type="button" className="btn btn-secondary" onClick={() => page === 1 ? loadUsers() : setPage(1)}>
              Search
            </button>
          </div>
          <button type="button" className="btn btn-primary" onClick={() => setCreateOpen(true)}>
            + Create Surveyor
          </button>
        </div>
      </div>

      <div className="card">
        {loading ? (
          <div>Loading surveyors...</div>
        ) : users.length === 0 ? (
          <div style={{ color: "var(--text-muted)" }}>No surveyors found for this filter.</div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>User</th>
                  <th>Approval</th>
                  <th>Account</th>
                  <th style={{ textAlign: "right" }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {users.map((u) => (
                  <tr key={u.id}>
                    <td>
                      <div style={{ fontWeight: 600 }}>{u.full_name}</div>
                      <div style={{ fontSize: "12px", color: "var(--text-muted)" }}>{u.email}</div>
                    </td>
                    <td><StatusBadge value={u.approval_status} /></td>
                    <td><StatusBadge value={u.is_active ? "active" : "deactivated"} /></td>
                    <td>
                      <div style={{ display: "flex", gap: "6px", flexWrap: "wrap", justifyContent: "flex-end" }}>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => setViewUser(u)}
                        >
                          Review
                        </button>
                        {u.approval_status === "pending_approval" && <><button type="button" className="btn btn-primary btn-sm" onClick={() => handleApprovalAction(u.id, "approve")}>Approve</button><button type="button" className="btn btn-danger btn-sm" onClick={() => setRejectUser(u)}>Reject</button></>}
                        {u.approval_status === "approved" && <button type="button" className="btn btn-danger btn-sm" onClick={() => handleApprovalAction(u.id, "suspend")}>Suspend</button>}
                        {(u.approval_status === "suspended" || u.approval_status === "rejected") && <button type="button" className="btn btn-primary btn-sm" onClick={() => handleApprovalAction(u.id, "reactivate")}>Reactivate</button>}
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => { setNewPassword(""); setConfirmPassword(""); setPasswordMessage(""); setEditUser({ ...u }); }}
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => toggleActive(u.id)}
                        >
                          {u.is_active ? "Deactivate" : "Activate"}
                        </button>
                        {!u.is_email_verified && (
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() => triggerEmail(u.id, "send-verification")}
                          >
                            Verify Email
                          </button>
                        )}
                        <button
                          type="button"
                          className="btn btn-danger btn-sm"
                          onClick={() => handleDeleteUser(u)}
                        >
                          Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {total > 50 && <div style={{ display: "flex", alignItems: "center", gap: "12px", marginTop: "16px" }}><button type="button" className="btn btn-secondary btn-sm" disabled={page <= 1} onClick={() => setPage((value) => value - 1)}>Previous</button><span>Page {page} of {Math.ceil(total / 50)}</span><button type="button" className="btn btn-secondary btn-sm" disabled={page * 50 >= total} onClick={() => setPage((value) => value + 1)}>Next</button></div>}
      </div>

      <Modal open={Boolean(rejectUser)} title={`Reject ${rejectUser?.full_name || "Surveyor"}`} onClose={() => { setRejectUser(null); setRejectReason(""); }}>
        <form onSubmit={(e) => { e.preventDefault(); if (rejectUser) handleApprovalAction(rejectUser.id, "reject", { reason: rejectReason }); }}>
          <div className="form-group"><label>Rejection Reason *</label><textarea rows={3} required minLength={3} maxLength={500} className="form-control" value={rejectReason} onChange={(e) => setRejectReason(e.target.value)} /></div>
          <button type="submit" className="btn btn-danger">Confirm Rejection</button>
        </form>
      </Modal>

      <Modal open={createOpen} title="Create User Account" onClose={() => setCreateOpen(false)}>
        <form onSubmit={handleCreate}>
          <div className="form-group">
            <label>Full Name *</label>
            <input
              className="form-control"
              required
              value={newUser.full_name}
              onChange={(e) => setNewUser({ ...newUser, full_name: e.target.value })}
            />
          </div>
          <div className="form-group">
            <label>Email *</label>
            <input
              type="email"
              className="form-control"
              required
              value={newUser.email}
              onChange={(e) => setNewUser({ ...newUser, email: e.target.value })}
            />
          </div>
          <div className="form-group">
            <label>Phone Number (optional)</label>
            <input
              className="form-control"
              value={newUser.phone_number}
              onChange={(e) => setNewUser({ ...newUser, phone_number: e.target.value })}
            />
          </div>
          <div className="form-group">
            <label>Password (leave blank to auto-generate)</label>
            <PasswordInput
              className="form-control"
              minLength={8}
              value={newUser.password}
              onChange={(e) => setNewUser({ ...newUser, password: e.target.value })}
            />
          </div>
          <div className="form-group">
            <label>City</label>
            <input
              className="form-control"
              value={newUser.address_city}
              onChange={(e) => setNewUser({ ...newUser, address_city: e.target.value })}
            />
          </div>
          <div style={{ display: "flex", gap: "16px", marginBottom: "16px", fontSize: "14px" }}>
            <label style={{ display: "flex", alignItems: "center", gap: "6px" }}>
              <input
                type="checkbox"
                checked={newUser.auto_approve}
                onChange={(e) => setNewUser({ ...newUser, auto_approve: e.target.checked })}
              />
              Auto-approve
            </label>
            <label style={{ display: "flex", alignItems: "center", gap: "6px" }}>
              <input
                type="checkbox"
                checked={newUser.send_invitation_email}
                onChange={(e) => setNewUser({ ...newUser, send_invitation_email: e.target.checked })}
              />
              Send invitation &amp; verification email
            </label>
          </div>
          <button type="submit" className="btn btn-primary">
            Create Account
          </button>
        </form>
      </Modal>

      <Modal open={Boolean(editUser)} title="Edit User" onClose={() => setEditUser(null)}>
        {editUser && (
          <form onSubmit={handleEditSave}>
            <div className="form-group">
              <label>Full Name</label>
              <input
                className="form-control"
                required
                value={editUser.full_name}
                onChange={(e) => setEditUser({ ...editUser, full_name: e.target.value })}
              />
            </div>
            <div className="form-group">
              <label>Email</label>
              <input
                type="email"
                className="form-control"
                required
                value={editUser.email || ""}
                onChange={(e) => setEditUser({ ...editUser, email: e.target.value })}
              />
            </div>
            <div className="form-group">
              <label>Phone Number (optional)</label>
              <input
                className="form-control"
                value={editUser.phone_number || ""}
                onChange={(e) => setEditUser({ ...editUser, phone_number: e.target.value })}
              />
            </div>
            <div className="form-group">
              <label>City / Address</label>
              <input
                className="form-control"
                value={editUser.address_city || ""}
                onChange={(e) => setEditUser({ ...editUser, address_city: e.target.value })}
              />
            </div>
            <button type="submit" className="btn btn-primary">
              Save Changes
            </button>
            <div style={{ borderTop: "1px solid var(--border)", marginTop: "20px", paddingTop: "18px" }}>
              <h3 style={{ fontSize: "16px", marginBottom: "8px" }}>Change Password</h3>
              <p style={{ fontSize: "13px", color: "var(--text-secondary)", marginBottom: "12px" }}>The new password will be emailed to the surveyor's saved email address. Existing sessions will be signed out.</p>
              {passwordMessage && <div className="alert" role="status">{passwordMessage}</div>}
              <div className="form-group"><label>New Password</label><PasswordInput className="form-control" autoComplete="new-password" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} /></div>
              <div className="form-group"><label>Confirm New Password</label><PasswordInput className="form-control" autoComplete="new-password" value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} /></div>
              <button type="button" className="btn btn-secondary" disabled={passwordSaving} onClick={handleAdminPasswordChange}>{passwordSaving ? "Changing..." : "Change Password"}</button>
            </div>
          </form>
        )}
      </Modal>

      <Modal open={Boolean(viewUser)} title="Surveyor Details" onClose={() => setViewUser(null)}>
        {viewUser && (
          <div style={{ fontSize: "14px", display: "flex", flexDirection: "column", gap: "10px" }}>
            {viewUser.profile_photo_path && <SecureImage path={viewUser.profile_photo_path} alt={viewUser.full_name} style={{ width: 84, height: 84, borderRadius: "12px", objectFit: "cover" }} />}
            <div><strong>Full Name:</strong> {viewUser.full_name}</div>
            <div><strong>Email:</strong> {viewUser.email}</div>
            <div><strong>Phone Number:</strong> {viewUser.phone_number || "—"}</div>
            <div><strong>City / Address:</strong> {viewUser.address_city || "—"}</div>
            <div><strong>Approval Status:</strong> <StatusBadge value={viewUser.approval_status} /></div>
            <div><strong>Account Status:</strong> <StatusBadge value={viewUser.is_active ? "active" : "deactivated"} /></div>
            <div><strong>Email Verified:</strong> {viewUser.is_email_verified ? "Yes" : "No"}</div>
            {viewUser.skills_experience && <div><strong>Skills / Experience:</strong> {viewUser.skills_experience}</div>}
            {viewUser.rejection_reason && <div className="alert alert-error"><strong>Rejection Reason:</strong> {viewUser.rejection_reason}</div>}
            {viewUser.supporting_doc_path && <div><SecureFileButton path={viewUser.supporting_doc_path} className="btn btn-secondary btn-sm">View Supporting Document</SecureFileButton></div>}
            <div><strong>Registered:</strong> {viewUser.created_at ? formatDateTime(viewUser.created_at) : "—"}</div>
            <div><strong>Last Login:</strong> {viewUser.last_login_at ? formatDateTime(viewUser.last_login_at) : "Never"}</div>
          </div>
        )}
      </Modal>
    </DashboardLayout>
  );
}
