import { useEffect } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

function getAuthorizedHome(user) {
  if (user.role === "admin") return "/admin/dashboard";
  if (user.approval_status === "approved" && user.is_email_verified) {
    return "/surveyor/dashboard";
  }
  return "/surveyor/status";
}

export default function ProtectedRoute({ children, allowedRoles, requireApproved = false }) {
  const { user, loading, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const token = localStorage.getItem("smart_survey_token");

  useEffect(() => {
    if (loading || !user || !token) return undefined;

    // Keep a history entry on the current protected page so Back is handled
    // here even when the dashboard was opened directly.
    window.history.pushState(window.history.state, "", window.location.href);
    const handleBack = () => {
      navigate("/", { replace: true });
      logout();
    };

    window.addEventListener("popstate", handleBack);
    return () => {
      window.removeEventListener("popstate", handleBack);
    };
  }, [navigate, user, loading, token]);

  if (loading) {
    return (
      <div style={{ padding: "48px", textAlign: "center", color: "var(--text-secondary)" }}>
        Loading session...
      </div>
    );
  }

  if (!user || !token) {
    const requestedPath = `${location.pathname}${location.search}${location.hash}`;
    return <Navigate to="/login" replace state={{ from: requestedPath }} />;
  }

  if (allowedRoles && !allowedRoles.includes(user.role)) {
    return <Navigate to={getAuthorizedHome(user)} replace />;
  }

  if (
    requireApproved &&
    user.role === "surveyor" &&
    (user.approval_status !== "approved" || !user.is_email_verified)
  ) {
    return <Navigate to="/surveyor/status" replace />;
  }

  return children;
}
