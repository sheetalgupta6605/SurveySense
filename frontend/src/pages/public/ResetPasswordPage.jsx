import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import api, { extractErrorMessage } from "../../api/client";
import PasswordInput from "../../components/PasswordInput";

export default function ResetPasswordPage() {
  const [searchParams] = useSearchParams();
  const [token, setToken] = useState(searchParams.get("token") || "");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setMessage("");
    if (newPassword !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    setLoading(true);
    try {
      const res = await api.post("/auth/reset-password", { token, new_password: newPassword });
      setMessage(res.data.message);
    } catch (err) {
      setError(extractErrorMessage(err, "Password reset failed."));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-page">
      <div className="auth-card">
        <h2 style={{ fontSize: "24px", color: "var(--emerald-900)", marginBottom: "8px" }}>
          Reset Password
        </h2>
        <p style={{ fontSize: "14px", color: "var(--text-secondary)", marginBottom: "20px" }}>
          Choose a strong new password (minimum 8 characters).
        </p>

        {error && <div className="alert alert-error">{error}</div>}
        {message && (
          <div className="alert alert-success">
            <div>{message}</div>
            <div style={{ marginTop: "10px" }}>
              <Link to="/login" className="btn btn-primary btn-sm">
                Sign In
              </Link>
            </div>
          </div>
        )}

        <form onSubmit={handleSubmit}>
          {!searchParams.get("token") && (
            <div className="form-group">
              <label>Reset Token</label>
              <input
                className="form-control"
                required
                value={token}
                onChange={(e) => setToken(e.target.value)}
              />
            </div>
          )}
          <div className="form-group">
            <label>New Password</label>
            <PasswordInput
              className="form-control"
              required
              minLength={8}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
            />
          </div>
          <div className="form-group">
            <label>Confirm New Password</label>
            <PasswordInput
              className="form-control"
              required
              minLength={8}
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
            />
          </div>
          <button type="submit" className="btn btn-primary" style={{ width: "100%" }} disabled={loading}>
            {loading ? "Updating Password..." : "Reset Password"}
          </button>
        </form>
      </div>
    </div>
  );
}
