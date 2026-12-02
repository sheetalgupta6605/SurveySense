import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import api, { extractErrorMessage } from "../../api/client";

export default function VerifyEmailPage() {
  const [searchParams] = useSearchParams();
  const tokenFromUrl = searchParams.get("token") || "";
  const emailFromUrl = searchParams.get("email") || "";

  const [email, setEmail] = useState(emailFromUrl);
  const [otp, setOtp] = useState("");
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [verified, setVerified] = useState(false);

  useEffect(() => {
    if (!tokenFromUrl) return;
    const verifyByToken = async () => {
      setLoading(true);
      setError("");
      try {
        const res = await api.post("/auth/verify-email", { token: tokenFromUrl });
        setMessage(res.data.message);
        setVerified(true);
      } catch (err) {
        setError(extractErrorMessage(err, "Email verification failed."));
      } finally {
        setLoading(false);
      }
    };
    verifyByToken();
  }, [tokenFromUrl]);

  const handleOtpSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    setMessage("");
    try {
      const res = await api.post("/auth/verify-email", { email, otp });
      setMessage(res.data.message);
      setOtp("");
      setVerified(true);
    } catch (err) {
      setError(extractErrorMessage(err, "OTP verification failed."));
    } finally {
      setLoading(false);
    }
  };

  const handleResend = async () => {
    if (!email) {
      setError("Enter your email address to resend verification.");
      return;
    }
    setError("");
    setMessage("");
    setLoading(true);
    try {
      const res = await api.post("/auth/resend-verification", { email });
      setMessage(res.data.message);
    } catch (err) {
      setError(extractErrorMessage(err, "Could not resend verification email."));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-page">
      <div className="auth-card">
        <h2 style={{ fontSize: "24px", color: "var(--emerald-900)", marginBottom: "8px" }}>
          Email Verification
        </h2>
        <p style={{ fontSize: "14px", color: "var(--text-secondary)", marginBottom: "20px" }}>
          Verify your email address using the link sent to you or your 6-digit OTP code.
        </p>

        {error && <div className="alert alert-error">{error}</div>}
        {message && (
          <div className="alert alert-success">
            <div>{message}</div>
            {verified && <div style={{ marginTop: "10px" }}>
              <Link to="/login" className="btn btn-primary btn-sm">
                Proceed to Login
              </Link>
            </div>}
          </div>
        )}

        {!tokenFromUrl && (
          <form onSubmit={handleOtpSubmit}>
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
            <div className="form-group">
              <label>6-Digit Verification OTP</label>
              <input
                className="form-control"
                required
                maxLength={6}
                value={otp}
                onChange={(e) => setOtp(e.target.value)}
                placeholder="123456"
              />
            </div>
            <div style={{ display: "flex", gap: "10px" }}>
              <button type="submit" className="btn btn-primary" style={{ flex: 1 }} disabled={loading}>
                {loading ? "Verifying..." : "Verify Email"}
              </button>
              <button type="button" className="btn btn-secondary" onClick={handleResend} disabled={loading}>
                Resend
              </button>
            </div>
          </form>
        )}

        {tokenFromUrl && error && <Link to="/verify-email">Use OTP or request a new email</Link>}

        <div style={{ marginTop: "18px", fontSize: "14px", textAlign: "center" }}>
          <Link to="/login">Back to Login</Link>
        </div>
      </div>
    </div>
  );
}
