import { useLayoutEffect } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import ProtectedRoute from "./components/ProtectedRoute";

import LandingPage from "./pages/public/LandingPage";
import RegisterPage from "./pages/public/RegisterPage";
import LoginPage from "./pages/public/LoginPage";
import VerifyEmailPage from "./pages/public/VerifyEmailPage";
import ForgotPasswordPage from "./pages/public/ForgotPasswordPage";
import ResetPasswordPage from "./pages/public/ResetPasswordPage";

import AdminDashboard from "./pages/admin/AdminDashboard";
import UserManagementPage from "./pages/admin/UserManagementPage";
import SurveyManagementPage from "./pages/admin/SurveyManagementPage";
import SurveyBuilderWrapper from "./pages/admin/SurveyBuilderWrapper";
import AssignmentManagementPage from "./pages/admin/AssignmentManagementPage";
import ResponseManagementPage from "./pages/admin/ResponseManagementPage";
import LiveMapPage from "./pages/admin/LiveTrackingPage";
import FieldworkHistoryPage from "./pages/FieldworkHistoryPage";
import TeamsPermissionsPage from "./pages/admin/TeamsPermissionsPage";
import AuditLogsPage from "./pages/admin/AuditLogsPage";
import AnalyticsReportsPage from "./pages/admin/AnalyticsReportsPage";
import AdminProfilePage from "./pages/admin/AdminProfilePage";

import SurveyorDashboard from "./pages/surveyor/SurveyorDashboard";
import SurveyorProfilePage from "./pages/surveyor/SurveyorProfilePage";
import ApprovalStatusPage from "./pages/surveyor/ApprovalStatusPage";
import SurveyorSurveysPage from "./pages/surveyor/SurveyorSurveysPage";
import SurveyorAssignmentsPage from "./pages/surveyor/SurveyorAssignmentsPage";
import AssignmentDetailPage from "./pages/surveyor/AssignmentDetailPage";

function VerifyPrivateNavigation() {
  const location = useLocation();
  const { verifySession, logout } = useAuth();
  useLayoutEffect(() => {
    const token = localStorage.getItem("smart_survey_token");
    if (!token) return;
    if (location.pathname === "/" || location.pathname === "/login") {
      // Clear local credentials immediately, then revoke the server session.
      logout();
    } else if (location.pathname === "/admin" || location.pathname.startsWith("/admin/") || location.pathname === "/surveyor" || location.pathname.startsWith("/surveyor/")) {
      verifySession();
    }
  }, [location.key]); // Check every browser history entry, including Back and Forward.
  return null;
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <VerifyPrivateNavigation />
        <Routes>
          {/* Public routes */}
          <Route path="/" element={<LandingPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/verify-email" element={<VerifyEmailPage />} />
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />
          <Route path="/reset-password" element={<ResetPasswordPage />} />

          {/* Admin routes */}
          <Route
            path="/admin"
            element={
              <ProtectedRoute allowedRoles={["admin"]}>
                <Navigate to="/admin/dashboard" replace />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/dashboard"
            element={
              <ProtectedRoute allowedRoles={["admin"]}>
                <AdminDashboard />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/approvals"
            element={
              <ProtectedRoute allowedRoles={["admin"]}>
                <Navigate to="/admin/users?status=pending_approval" replace />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/users"
            element={
              <ProtectedRoute allowedRoles={["admin"]}>
                <UserManagementPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/surveys"
            element={
              <ProtectedRoute allowedRoles={["admin"]}>
                <SurveyManagementPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/surveys/new"
            element={
              <ProtectedRoute allowedRoles={["admin"]}>
                <SurveyBuilderWrapper />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/surveys/:id/edit"
            element={
              <ProtectedRoute allowedRoles={["admin"]}>
                <SurveyBuilderWrapper />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/surveys/:id/builder"
            element={
              <ProtectedRoute allowedRoles={["admin"]}>
                <SurveyBuilderWrapper />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/assignments"
            element={
              <ProtectedRoute allowedRoles={["admin"]}>
                <AssignmentManagementPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/responses"
            element={
              <ProtectedRoute allowedRoles={["admin"]}>
                <ResponseManagementPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/live-map"
            element={
              <ProtectedRoute allowedRoles={["admin"]}>
                <LiveMapPage />
              </ProtectedRoute>
            }
          />
          <Route path="/admin/fieldwork-history" element={<ProtectedRoute allowedRoles={["admin"]}><FieldworkHistoryPage /></ProtectedRoute>} />
          <Route
            path="/admin/teams"
            element={
              <ProtectedRoute allowedRoles={["admin"]}>
                <TeamsPermissionsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/audit-logs"
            element={
              <ProtectedRoute allowedRoles={["admin"]}>
                <AuditLogsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/analytics"
            element={
              <ProtectedRoute allowedRoles={["admin"]}>
                <AnalyticsReportsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/profile"
            element={
              <ProtectedRoute allowedRoles={["admin"]}>
                <AdminProfilePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/*"
            element={
              <ProtectedRoute allowedRoles={["admin"]}>
                <Navigate to="/admin/dashboard" replace />
              </ProtectedRoute>
            }
          />

          {/* Surveyor routes */}
          <Route
            path="/surveyor"
            element={
              <ProtectedRoute allowedRoles={["surveyor"]} requireApproved={true}>
                <Navigate to="/surveyor/dashboard" replace />
              </ProtectedRoute>
            }
          />
          <Route
            path="/surveyor/status"
            element={
              <ProtectedRoute allowedRoles={["surveyor"]}>
                <ApprovalStatusPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/surveyor/profile"
            element={
              <ProtectedRoute allowedRoles={["surveyor"]}>
                <SurveyorProfilePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/surveyor/dashboard"
            element={
              <ProtectedRoute allowedRoles={["surveyor"]} requireApproved={true}>
                <SurveyorDashboard />
              </ProtectedRoute>
            }
          />
          <Route
            path="/surveyor/surveys"
            element={
              <ProtectedRoute allowedRoles={["surveyor"]} requireApproved={true}>
                <SurveyorSurveysPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/surveyor/assignments"
            element={
              <ProtectedRoute allowedRoles={["surveyor"]} requireApproved={true}>
                <SurveyorAssignmentsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/surveyor/assignments/:id"
            element={
              <ProtectedRoute allowedRoles={["surveyor"]} requireApproved={true}>
                <AssignmentDetailPage />
              </ProtectedRoute>
            }
          />
          <Route path="/surveyor/fieldwork-history" element={<ProtectedRoute allowedRoles={["surveyor"]} requireApproved={true}><FieldworkHistoryPage /></ProtectedRoute>} />
          <Route
            path="/surveyor/*"
            element={
              <ProtectedRoute allowedRoles={["surveyor"]} requireApproved={true}>
                <Navigate to="/surveyor/dashboard" replace />
              </ProtectedRoute>
            }
          />

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
