import { useEffect, useState } from "react";
import api, { extractErrorMessage } from "../api/client";
import { SecureImage } from "./SecureFile";
import { useAuth } from "../context/AuthContext";
import StatusBadge from "./StatusBadge";
import { useAutoDismiss } from "../hooks/useAutoDismiss";
import PasswordInput from "./PasswordInput";

export default function ProfileSettingsPanel() {
  const { user, refreshMe } = useAuth();

  useEffect(() => {
    refreshMe();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const approvalLabel =
    user?.approval_status === "approved"
      ? "Approved"
      : user?.approval_status === "rejected"
      ? "Rejected"
      : user?.approval_status === "suspended"
      ? "Suspended"
      : "Pending";
  const [form, setForm] = useState({
    full_name: user?.full_name || "",
    email: user?.email || "",
    phone_number: user?.phone_number || "",
    address_city: user?.address_city || "",
  });
  const [pwForm, setPwForm] = useState({
    current_password: "",
    new_password: "",
    confirm_password: "",
  });
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  useAutoDismiss(msg, setMsg);
  const [saving, setSaving] = useState(false);

  const handleProfileSave = async (e) => {
    e.preventDefault();
    setMsg("");
    setErr("");
    setSaving(true);
    try {
      const payload = {
        full_name: form.full_name,
        phone_number: form.phone_number,
        address_city: form.address_city,
      };
      if (user?.role === "admin") {
        payload.email = form.email;
      }
      await api.patch("/profile", payload);
      await refreshMe();
      setMsg("Profile details updated successfully.");
    } catch (error) {
      setErr(extractErrorMessage(error, "Failed to update profile."));
    } finally {
      setSaving(false);
    }
  };

  const handlePhotoRemove = async () => {
    setMsg("");
    setErr("");
    try {
      await api.delete("/profile/photo");
      await refreshMe();
      setMsg("Profile photograph removed.");
    } catch (error) {
      setErr(extractErrorMessage(error, "Failed to remove photograph."));
    }
  };

  const handlePhotoUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setMsg("");
    setErr("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      await api.post("/profile/photo", fd, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      await refreshMe();
      setMsg("Profile photograph updated.");
    } catch (error) {
      setErr(extractErrorMessage(error, "Failed to upload photograph."));
    }
  };

  const handlePasswordChange = async (e) => {
    e.preventDefault();
    setMsg("");
    setErr("");
    if (pwForm.new_password !== pwForm.confirm_password) {
      setErr("New passwords do not match.");
      return;
    }
    try {
      const res = await api.post("/profile/change-password", {
        current_password: pwForm.current_password,
        new_password: pwForm.new_password,
      });
      setMsg(res.data.message);
      setPwForm({ current_password: "", new_password: "", confirm_password: "" });
    } catch (error) {
      setErr(extractErrorMessage(error, "Failed to change password."));
    }
  };

  return (
    <div>
      {msg && <div className="alert alert-success alert-toast" role="status">{msg}</div>}
      {err && <div className="alert alert-error">{err}</div>}

      {user?.role === "surveyor" && (
        <div className="card" style={{ marginBottom: "20px" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "12px", marginBottom: "12px", flexWrap: "wrap" }}>
            <h3 style={{ fontSize: "17px", color: "var(--emerald-900)" }}>
              Account Approval Status
            </h3>
          </div>

          <div style={{ display: "flex", gap: "18px", flexWrap: "wrap", fontSize: "14px", marginBottom: "12px" }}>
            <div>
              <strong>Approval Status:</strong>{" "}
              <span
                className={`badge ${
                  user?.approval_status === "approved"
                    ? "badge-success"
                    : user?.approval_status === "pending_approval"
                    ? "badge-warning"
                    : "badge-danger"
                }`}
              >
                {approvalLabel}
              </span>
            </div>
            <div>
              <strong>Email Verification:</strong>{" "}
              <StatusBadge value={user?.is_email_verified ? "verified" : "pending"} />
            </div>
          </div>

          {user?.approval_status === "pending_approval" && (
            <div className="alert alert-warning" style={{ marginBottom: 0 }}>
              Your registration is currently <strong>Pending</strong> administrator review. Once approved, you will gain access to the Surveyor Dashboard and published surveys.
            </div>
          )}

          {user?.approval_status === "rejected" && (
            <div className="alert alert-error" style={{ marginBottom: 0 }}>
              <strong>Rejected:</strong> {user?.rejection_reason || "No rejection reason provided."}
            </div>
          )}

          {user?.approval_status === "suspended" && (
            <div className="alert alert-error" style={{ marginBottom: 0 }}>
              Your surveyor account is currently suspended. Please contact an administrator.
            </div>
          )}

          {user?.approval_status === "approved" && (
            <div className="alert alert-success" style={{ marginBottom: 0 }}>
              Your surveyor account is <strong>Approved</strong>.{" "}
              {!user?.is_email_verified
                ? "Please verify your email address to access field survey features."
                : "You have full access to surveyor features."}
            </div>
          )}
        </div>
      )}

      <div className="grid-2">
        <div className="card">
          <h3 style={{ fontSize: "17px", color: "var(--emerald-900)", marginBottom: "16px" }}>
            Personal Details
          </h3>
          <div style={{ display: "flex", alignItems: "center", gap: "16px", marginBottom: "20px" }}>
            {user?.profile_photo_path ? (
              <SecureImage
                path={user.profile_photo_path}
                alt={user.full_name}
                style={{ width: 64, height: 64, borderRadius: "50%", objectFit: "cover" }}
              />
            ) : (
              <div
                style={{
                  width: 64,
                  height: 64,
                  borderRadius: "50%",
                  background: "var(--emerald-100)",
                  color: "var(--emerald-900)",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontWeight: 700,
                  fontSize: "20px",
                }}
              >
                {user?.full_name?.slice(0, 2).toUpperCase()}
              </div>
            )}
            <div>
              <div style={{ fontWeight: 600 }}>{user?.email}</div>
              <div style={{ display: "flex", gap: "8px", marginTop: "6px" }}>
                <StatusBadge value={user?.role} />
                {user?.role === "surveyor" && <StatusBadge value={user?.approval_status} />}
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: "12px", marginTop: "8px", flexWrap: "wrap" }}>
                <label
                  style={{
                    display: "inline-block",
                    fontSize: "13px",
                    color: "var(--emerald-700)",
                    cursor: "pointer",
                    fontWeight: 600,
                  }}
                >
                  Update Profile Photo
                  <input
                    type="file"
                    accept=".jpg,.jpeg,.png,.webp"
                    onChange={handlePhotoUpload}
                    style={{ display: "none" }}
                  />
                </label>
                {user?.profile_photo_path && (
                  <button
                    type="button"
                    onClick={handlePhotoRemove}
                    style={{
                      background: "none",
                      border: "none",
                      padding: 0,
                      fontSize: "13px",
                      color: "var(--danger)",
                      cursor: "pointer",
                      fontWeight: 600,
                    }}
                  >
                    Remove Photo
                  </button>
                )}
              </div>
            </div>
          </div>

          <form onSubmit={handleProfileSave}>
            <div className="form-group">
              <label>Full Name</label>
              <input
                className="form-control"
                required
                value={form.full_name}
                onChange={(e) => setForm({ ...form, full_name: e.target.value })}
              />
            </div>
            {user?.role === "admin" && (
              <div className="form-group">
                <label>Admin Email</label>
                <input
                  type="email"
                  className="form-control"
                  required
                  value={form.email}
                  onChange={(e) => setForm({ ...form, email: e.target.value })}
                />
              </div>
            )}
            <div className="form-group">
              <label>Phone Number (optional)</label>
              <input
                className="form-control"
                value={form.phone_number}
                onChange={(e) => setForm({ ...form, phone_number: e.target.value })}
              />
            </div>
            <div className="form-group">
              <label>Address / City</label>
              <input
                className="form-control"
                value={form.address_city}
                onChange={(e) => setForm({ ...form, address_city: e.target.value })}
              />
            </div>
           
            <button type="submit" className="btn btn-primary" disabled={saving}>
              {saving ? "Saving..." : "Save Profile"}
            </button>
          </form>
        </div>

        <div className="card">
          <h3 style={{ fontSize: "17px", color: "var(--emerald-900)", marginBottom: "16px" }}>
            Change Password
          </h3>
          <form onSubmit={handlePasswordChange}>
            <div className="form-group">
              <label>Current Password</label>
              <PasswordInput
                className="form-control"
                required
                value={pwForm.current_password}
                onChange={(e) => setPwForm({ ...pwForm, current_password: e.target.value })}
              />
            </div>
            <div className="form-group">
              <label>New Password (min 8 chars)</label>
              <PasswordInput
                className="form-control"
                required
                minLength={8}
                value={pwForm.new_password}
                onChange={(e) => setPwForm({ ...pwForm, new_password: e.target.value })}
              />
            </div>
            <div className="form-group">
              <label>Confirm New Password</label>
              <PasswordInput
                className="form-control"
                required
                minLength={8}
                value={pwForm.confirm_password}
                onChange={(e) => setPwForm({ ...pwForm, confirm_password: e.target.value })}
              />
            </div>
            <button type="submit" className="btn btn-primary">
              Update Password
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
