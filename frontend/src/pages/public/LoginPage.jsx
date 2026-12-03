import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { extractErrorMessage } from "../../api/client";
import PasswordInput from "../../components/PasswordInput";
import AccountGreeting from "../../components/AccountGreeting";

function getDefaultDashboardPath(userData) {
  if (userData?.role === "admin") {
    return "/admin/dashboard";
  }
  if (userData?.role === "surveyor") {
    return userData.approval_status === "approved" && userData.is_email_verified
      ? "/surveyor/dashboard"
      : "/surveyor/status";
  }
  throw new Error("The account role could not be verified. Please try again.");
}

function isAuthorizedDestination(path, userData) {
  if (!path || typeof path !== "string" || !path.startsWith("/") || path.startsWith("//")) {
    return false;
  }
  if (userData?.role === "admin") {
    return path === "/admin" || path.startsWith("/admin/");
  }
  if (userData?.role === "surveyor") {
    if (userData.approval_status === "approved" && userData.is_email_verified) {
      return path === "/surveyor" || path.startsWith("/surveyor/");
    }
    return path === "/surveyor/status" || path === "/surveyor/profile";
  }
  return false;
}

export default function LoginPage({ onSwitch, onClose }) {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    // A directly opened login page has no earlier SurveySense page in history.
    // Put Home behind it while preserving any protected destination for login.
    if (!onClose && location.pathname === "/login" && window.history.state?.idx === 0) {
      const loginUrl = `${location.pathname}${location.search}${location.hash}`;
      navigate("/", { replace: true });
      navigate(loginUrl, { state: location.state });
    }
  }, [location.key]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const userData = await login(identifier.trim(), password);
      const requestedPath =
        typeof location.state?.from === "string"
          ? location.state.from
          : location.state?.from?.pathname
          ? `${location.state.from.pathname}${location.state.from.search || ""}${location.state.from.hash || ""}`
          : null;
      const defaultPath = getDefaultDashboardPath(userData);
      const targetPath =
        requestedPath && isAuthorizedDestination(requestedPath, userData)
          ? requestedPath
          : defaultPath;
      navigate(targetPath);
    } catch (err) {
      setError(extractErrorMessage(err, "Login failed."));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-page">
      <div className="auth-card">
        <div style={{ marginBottom: "22px" }}>
          <h2 style={{ fontSize: "24px", color: "var(--emerald-900)" }}>
            Login
          </h2>
          <p style={{ fontSize: "14px", color: "var(--text-secondary)" }}>
            Access the SurveySense Admin Console or Surveyor Portal.
          </p>
          {onClose && <AccountGreeting />}
        </div>

        {error && <div className="alert alert-error">{error}</div>}

        <form onSubmit={handleSubmit}>
          <div className="form-group">
            <label>Email or Mobile Number</label>
            <input
              type="text"
              className="form-control"
              required
              autoComplete="username"
              value={identifier}
              onChange={(e) => setIdentifier(e.target.value)}
              placeholder="name@example.com or +91 98765 43210"
            />
          </div>
          <div className="form-group">
            <label>Password</label>
            <PasswordInput
              className="form-control"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>

          <div style={{ textAlign: "right", marginBottom: "16px", fontSize: "13px" }}>
            <Link to="/forgot-password">Forgot password?</Link>
          </div>

          <button type="submit" className="btn btn-primary" style={{ width: "100%" }} disabled={loading}>
            {loading ? "Signing in..." : "Login"}
          </button>
        </form>

        <div style={{ marginTop: "18px", fontSize: "14px", textAlign: "center", color: "var(--text-secondary)" }}>
          Need a surveyor account? <Link to="/register" onClick={onSwitch ? (e) => { e.preventDefault(); onSwitch("register"); } : undefined}>Get Started</Link>
          <br />
          Need to verify email? <Link to="/verify-email">Verify with OTP</Link>
        </div>
      </div>
    </div>
  );
}
