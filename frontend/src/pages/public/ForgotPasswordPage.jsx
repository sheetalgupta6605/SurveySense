import { useState } from "react";
import { Link } from "react-router-dom";
import api, { extractErrorMessage } from "../../api/client";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");
  const [devHint, setDevHint] = useState(null);
  const [error, setError] = useState("");

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    setMessage("");
    setDevHint(null);
    try {
      const res = await api.post("/auth/forgot-password", { email });
      setMessage(res.data.message);
      setDevHint(res.data.dev_hint || null);
    } catch (err) {
      setError(extractErrorMessage(err, "Request failed."));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-page">
      <div className="auth-card">
        <h2 style={{ fontSize: "24px", color: "var(--emerald-900)", marginBottom: "8px" }}>
          Forgot Password
        </h2>
        <p style={{ fontSize: "14px", color: "var(--text-secondary)", marginBottom: "20px" }}>
          Enter your account email and we will send you a single-use password reset link.
        </p>

        {error && <div className="alert alert-error">{error}</div>}
        {message && (
          <div className="alert alert-success">
            <div>{message}</div>
            {devHint?.token && (
              <div style={{ marginTop: "8px", fontSize: "13px" }}>
                <strong>Dev Mode Reset Link:</strong>{" "}
                <Link to={`/reset-password?token=${encodeURIComponent(devHint.token)}`}>
                  Reset Password Now
                </Link>
              </div>
            )}
          </div>
        )}

        <form onSubmit={handleSubmit}>
          <div className="form-group">
            <label>Email Address</label>
            <input
              type="email"
              className="form-control"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>
          <button type="submit" className="btn btn-primary" style={{ width: "100%" }} disabled={loading}>
            {loading ? "Sending..." : "Send Reset Link"}
          </button>
        </form>

        <div style={{ marginTop: "18px", fontSize: "14px", textAlign: "center" }}>
          <Link to="/login">Back to Login</Link>
        </div>
      </div>
    </div>
  );
}
