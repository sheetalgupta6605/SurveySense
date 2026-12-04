import re
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.deps import require_admin
from app.core.security import hash_password, verify_password
from app.main import app
from app.models.email_outbox import EmailOutbox
from app.models.token import AuthToken, TokenType, UserSession
from app.models.user import ApprovalStatus, User, UserRole
from app.services import email_service


class VerificationDeliveryTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(bind=self.engine, expire_on_commit=False)
        def override_db():
            db = self.session()
            try:
                yield db
            finally:
                db.close()
        app.dependency_overrides[get_db] = override_db
        self.client = TestClient(app)
        self.sent = []
        sent = self.sent
        class SMTP:
            def __init__(self, *args, **kwargs): pass
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def ehlo(self): pass
            def starttls(self): pass
            def login(self, *args): pass
            def send_message(self, message): sent.append(message)
        self.providers = patch.multiple(email_service.settings, BREVO_API_KEY="", RESEND_API_KEY="")
        self.providers.start()
        self.addCleanup(self.providers.stop)
        self.smtp = patch.object(email_service.smtplib, "SMTP", SMTP)
        self.configured = patch.object(email_service, "_smtp_configured", return_value=True)
        self.smtp.start()
        self.configured.start()

    def tearDown(self):
        self.smtp.stop()
        self.configured.stop()
        app.dependency_overrides.clear()
        self.client.close()
        self.engine.dispose()

    def register(self):
        return self.client.post("/api/v1/auth/register", data={"full_name": "Test Surveyor", "email": "test@example.com", "password": "StrongPass123!"})

    def test_registration_verification_login_and_resend_limits(self):
        response = self.register()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json(), {"message": "Registration successful. Please check your email for the verification OTP.", "email_sent": True})
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.sent[0]["To"], "test@example.com")
        otp = re.search(r"verification OTP: (\d{6})", self.sent[0].get_body(preferencelist=("plain",)).get_content()).group(1)
        self.assertNotIn(otp, response.text)
        with self.session() as db:
            outbox = db.query(EmailOutbox).one()
            self.assertNotIn(otp, outbox.body_text)
            self.assertIsNone(outbox.dev_metadata)
            self.assertNotEqual(db.query(AuthToken).one().otp_hash, otp)
        self.assertEqual(self.client.post("/api/v1/auth/login", json={"identifier": "test@example.com", "password": "StrongPass123!"}).status_code, 403)
        self.assertEqual(self.client.post("/api/v1/auth/resend-verification", json={"email": "test@example.com"}).status_code, 429)
        self.assertEqual(self.client.post("/api/v1/auth/verify-email", json={"email": "test@example.com", "otp": otp}).status_code, 200)
        self.assertEqual(self.client.post("/api/v1/auth/verify-email", json={"email": "test@example.com", "otp": otp}).status_code, 400)
        self.assertEqual(self.client.post("/api/v1/auth/login", json={"identifier": "test@example.com", "password": "StrongPass123!"}).status_code, 200)

    def test_delivery_failure_allows_later_resend(self):
        with patch.object(email_service, "_smtp_configured", return_value=False):
            response = self.register()
        self.assertEqual(response.status_code, 201)
        self.assertFalse(response.json()["email_sent"])
        self.assertIn("Resend", response.json()["message"])
        with self.session() as db:
            db.query(AuthToken).one().created_at = datetime.now(timezone.utc) - timedelta(minutes=2)
            db.commit()
        response = self.client.post("/api/v1/auth/resend-verification", json={"email": "test@example.com"})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("dev_hint", response.json())
        self.assertEqual(len(self.sent), 1)

    def test_expired_otp_is_rejected(self):
        self.register()
        otp = re.search(r"verification OTP: (\d{6})", self.sent[0].get_body(preferencelist=("plain",)).get_content()).group(1)
        with self.session() as db:
            db.query(AuthToken).one().expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
            db.commit()
        self.assertEqual(self.client.post("/api/v1/auth/verify-email", json={"email": "test@example.com", "otp": otp}).status_code, 400)

    def test_admin_password_change_revokes_sessions_and_sends_email(self):
        with self.session() as db:
            admin = User(full_name="Admin", email="admin@example.com", password_hash=hash_password("AdminPass123!"), role=UserRole.ADMIN, approval_status=ApprovalStatus.APPROVED, is_active=True, is_email_verified=True)
            user = User(full_name="Surveyor", email="person@example.com", password_hash=hash_password("OldPass123!"), role=UserRole.SURVEYOR, approval_status=ApprovalStatus.APPROVED, is_active=True, is_email_verified=True)
            db.add_all([admin, user])
            db.commit()
            admin_id, user_id = admin.id, user.id
            db.add(UserSession(user_id=user_id, jti="test-session", expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
            db.add(AuthToken(user_id=user_id, token_type=TokenType.PASSWORD_RESET, token_hash="old-reset", expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
            db.commit()
        endpoint = f"/api/v1/admin/users/{user_id}/set-password"
        self.assertEqual(self.client.post(endpoint, json={"new_password": "NewPass123!"}).status_code, 401)
        app.dependency_overrides[require_admin] = lambda: self.session().get(User, admin_id)
        response = self.client.post(endpoint, json={"new_password": "NewPass123!"})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("NewPass123!", response.text)
        self.assertEqual(self.sent[-1]["To"], "person@example.com")
        self.assertIn("NewPass123!", self.sent[-1].get_body(preferencelist=("plain",)).get_content())
        with self.session() as db:
            stored = db.get(User, user_id)
            self.assertTrue(verify_password("NewPass123!", stored.password_hash))
            self.assertFalse(verify_password("OldPass123!", stored.password_hash))
            self.assertIsNotNone(db.query(UserSession).filter_by(user_id=user_id).one().revoked_at)
            self.assertIsNotNone(db.query(AuthToken).filter_by(user_id=user_id).one().used_at)
            self.assertNotIn("NewPass123!", db.query(EmailOutbox).one().body_text)
        self.assertEqual(self.client.post(f"/api/v1/admin/users/{admin_id}/set-password", json={"new_password": "NewPass123!"}).status_code, 404)

    def test_password_change_reports_email_failure(self):
        with self.session() as db:
            admin = User(full_name="Admin", email="admin@example.com", password_hash=hash_password("AdminPass123!"), role=UserRole.ADMIN, approval_status=ApprovalStatus.APPROVED, is_active=True, is_email_verified=True)
            user = User(full_name="Surveyor", email="person@example.com", password_hash=hash_password("OldPass123!"), role=UserRole.SURVEYOR, approval_status=ApprovalStatus.APPROVED, is_active=True, is_email_verified=True)
            db.add_all([admin, user])
            db.commit()
            admin_id, user_id = admin.id, user.id
        app.dependency_overrides[require_admin] = lambda: self.session().get(User, admin_id)
        with patch.object(email_service, "_smtp_configured", return_value=False):
            response = self.client.post(f"/api/v1/admin/users/{user_id}/set-password", json={"new_password": "NewPass123!"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("could not be sent", response.json()["message"])


if __name__ == "__main__":
    unittest.main()
