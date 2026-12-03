import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.core.config import get_settings
from app.core.deps import get_current_user, require_admin
from app.core.security import create_access_token
from app.main import app
from app.models.assignment import SurveyAssignment, AssignmentStatus
from app.models.survey import Survey, SurveyStatus
from app.models.token import UserSession
from app.models.user import User, UserRole, ApprovalStatus
from app.services.ws_manager import still_authorized
from app.models.permission import UserPermission, PermissionCode
from fastapi.routing import APIRoute
from tests import test_excel_export


class AccessControlTest(unittest.TestCase):
    def setUp(self):
        test_excel_export.ExcelExportTest.setUp(self)
        del app.dependency_overrides[require_admin]
        with self.session() as db:
            other = User(full_name="Another Surveyor", email="other@example.test", password_hash="unused", role=UserRole.SURVEYOR, approval_status=ApprovalStatus.APPROVED, is_active=True, is_email_verified=True)
            db.add(other)
            db.flush()
            self.other_id = other.id
            private = Survey(title="Private draft", category="General", target_area="Area", status=SurveyStatus.DRAFT, created_by=self.admin_id)
            db.add(private)
            db.flush()
            self.draft_id = private.id
            self.foreign_assignment = SurveyAssignment(survey_id=self.first_id, surveyor_id=other.id, assigned_area="Other area", status=AssignmentStatus.NOT_STARTED)
            db.add(self.foreign_assignment)
            db.add_all([UserSession(user_id=uid, jti=f"session-{uid}", expires_at=datetime.now(timezone.utc) + timedelta(hours=1)) for uid in (self.admin_id, self.surveyor_id, self.other_id)])
            db.commit()
            self.foreign_id = self.foreign_assignment.id

    def tearDown(self):
        test_excel_export.ExcelExportTest.tearDown(self)

    def auth(self, uid, role="surveyor", delta=None):
        token = create_access_token(str(uid), role, f"session-{uid}", expires_delta=delta)
        return {"Authorization": f"Bearer {token}"}

    def test_private_endpoints_and_revoked_session(self):
        path = "/api/v1/admin/responses"
        self.assertEqual(self.client.get(path).status_code, 401)
        self.assertEqual(self.client.get(path, headers=self.auth(self.surveyor_id)).status_code, 403)
        self.assertEqual(self.client.get(path, headers=self.auth(self.surveyor_id, "admin")).status_code, 403)
        self.assertEqual(self.client.get(path, headers=self.auth(self.admin_id, "admin")).status_code, 200)
        self.assertEqual(self.client.get(path, headers=self.auth(self.admin_id, "admin", timedelta(seconds=-10))).status_code, 401)
        headers = self.auth(self.admin_id, "admin")
        self.assertEqual(self.client.post("/api/v1/auth/logout", headers=headers).status_code, 200)
        self.assertEqual(self.client.get(path, headers=headers).status_code, 401)

    def test_all_private_routes_have_auth_and_admin_routes_require_admin(self):
        public = {"/api/v1/health", "/api/v1/auth/login", "/api/v1/auth/register", "/api/v1/auth/verify-email", "/api/v1/auth/resend-verification", "/api/v1/auth/forgot-password", "/api/v1/auth/reset-password", "/api/v1/reports/shared/{token}", "/api/v1/admin/google/callback"}
        def dependencies(node):
            return [node.call] + [call for child in node.dependencies for call in dependencies(child)]
        for route in app.routes:
            if not isinstance(route, APIRoute) or route.path in public:
                continue
            calls = dependencies(route.dependant)
            self.assertIn(get_current_user, calls, route.path)
            if route.path.startswith("/api/v1/admin/"):
                self.assertIn(require_admin, calls, route.path)

    def test_surveyor_grants_do_not_bypass_admin_role(self):
        with self.session() as db:
            db.add(UserPermission(user_id=self.surveyor_id, permission_code=PermissionCode.RESPONSES_VIEW.value, granted_by=self.admin_id))
            db.commit()
        self.assertEqual(self.client.get("/api/v1/admin/analytics/overview", headers=self.auth(self.surveyor_id)).status_code, 403)

    def test_password_reset_does_not_return_reset_token(self):
        with patch("app.routers.auth.send_password_reset_email") as send:
            result = self.client.post("/api/v1/auth/forgot-password", json={"email": "field@example.com"})
        self.assertEqual(result.status_code, 200)
        self.assertNotIn("dev_hint", result.json())
        self.assertNotIn(send.call_args.kwargs["raw_token"], result.text)

    def test_websocket_authorization_rechecks_revocation(self):
        token = self.auth(self.admin_id, "admin")["Authorization"].split(" ", 1)[1]
        socket = SimpleNamespace(state=SimpleNamespace(auth_token=token))
        with patch("app.services.ws_manager.SessionLocal", self.session):
            self.assertTrue(still_authorized(socket, admin=True))
            with self.session() as db:
                db.query(UserSession).filter_by(jti=f"session-{self.admin_id}").update({"revoked_at": datetime.now(timezone.utc)})
                db.commit()
            self.assertFalse(still_authorized(socket, admin=True))

    def test_surveyor_cannot_access_other_assignment_or_draft(self):
        headers = self.auth(self.surveyor_id)
        self.assertEqual(self.client.get(f"/api/v1/surveyor/assignments/{self.foreign_id}", headers=headers).status_code, 404)
        self.assertEqual(self.client.get(f"/api/v1/surveyor/surveys/{self.draft_id}/questions", headers=headers).status_code, 404)
        payload = {"visit_latitude": 30, "visit_longitude": 76, "capture_timestamp": datetime.now(timezone.utc).isoformat(), "answers": []}
        self.assertEqual(self.client.post(f"/api/v1/surveyor/responses/{self.first_id}", headers=headers, json=payload).status_code, 422)
        payload.update({"assignment_id": self.foreign_id, "field_session_id": 1})
        self.assertEqual(self.client.post(f"/api/v1/surveyor/responses/{self.first_id}", headers=headers, json=payload).status_code, 404)

    def test_uploads_require_owner_or_admin(self):
        settings = get_settings()
        old_dir = settings.UPLOAD_DIR
        try:
            with tempfile.TemporaryDirectory() as directory:
                settings.UPLOAD_DIR = directory
                (Path(directory) / "docs").mkdir()
                (Path(directory) / "docs" / "test.txt").write_text("private test document")
                with self.session() as db:
                    db.get(User, self.other_id).supporting_doc_path = "/uploads/docs/test.txt"
                    db.commit()
                path = "/uploads/docs/test.txt"
                self.assertEqual(self.client.get(path).status_code, 401)
                self.assertEqual(self.client.get(path, headers=self.auth(self.surveyor_id)).status_code, 404)
                self.assertEqual(self.client.get(path, headers=self.auth(self.other_id)).status_code, 200)
                self.assertEqual(self.client.get(path, headers=self.auth(self.admin_id, "admin")).status_code, 200)
        finally:
            settings.UPLOAD_DIR = old_dir
