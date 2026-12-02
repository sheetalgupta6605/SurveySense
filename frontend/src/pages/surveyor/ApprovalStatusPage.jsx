import { useEffect } from "react";
import { Link } from "react-router-dom";
import DashboardLayout from "../../components/DashboardLayout";
import StatusBadge from "../../components/StatusBadge";
import { useAuth } from "../../context/AuthContext";

export default function ApprovalStatusPage() {
  const { user, refreshMe } = useAuth();

  useEffect(() => {
    refreshMe();
  }, []);

  const isApproved = user?.approval_status === "approved" && user?.is_email_verified;

  return (
    <DashboardLayout title="Account Approval Status">
      <div className="card" style={{ maxWidth: "640px" }}>
        <h3 style={{ fontSize: "18px", color: "var(--emerald-900)", marginBottom: "12px" }}>
          Surveyor Onboarding Status
        </h3>

        <div style={{ display: "flex", flexDirection: "column", gap: "12px", fontSize: "14px" }}>
          <div>
            <strong>Email Verification:</strong>{" "}
            <StatusBadge value={user?.is_email_verified ? "verified" : "pending"} />
          </div>
          <div>
            <strong>Administrator Approval:</strong>{" "}
            <StatusBadge value={user?.approval_status} />
          </div>

          {user?.approval_status === "pending_approval" && (
            <div className="alert alert-warning">
              Your registration is currently under administrator review. Once approved, you will gain access to the Surveyor Dashboard and published surveys.
            </div>
          )}

          {user?.approval_status === "rejected" && (
            <div className="alert alert-error">
              <strong>Application Rejected:</strong> {user?.rejection_reason || "No reason provided."}
            </div>
          )}

          {user?.approval_status === "suspended" && (
            <div className="alert alert-error">
              Your surveyor account is currently suspended. Please contact an administrator.
            </div>
          )}

          {isApproved && (
            <div className="alert alert-success">
              Your account is approved! You have full access to surveyor functionality.
              <div style={{ marginTop: "10px" }}>
                <Link to="/surveyor/dashboard" className="btn btn-primary btn-sm">
                  Go to Surveyor Dashboard
                </Link>
              </div>
            </div>
          )}
        </div>
      </div>
    </DashboardLayout>
  );
}
