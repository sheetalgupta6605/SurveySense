import base64
import json
import io
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from app.models.email_outbox import EmailOutbox
from app.models.notification import NotificationType
from app.services.notification_service import create_notification
from app.services import email_service
from tests.test_excel_export import ExcelExportTest


class BrevoEmailTest(ExcelExportTest):
    def setUp(self):
        super().setUp()
        self.provider = patch.multiple(email_service.settings, BREVO_API_KEY="test-api-key", BREVO_FROM_EMAIL="sender@example.com")
        self.provider.start()
        self.addCleanup(self.provider.stop)

    def test_report_attachment_and_backend_link(self):
        captured = {}
        class Response:
            status = 201
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self): return b'{"messageId":"provider-id"}'
        def send(request, timeout):
            captured["body"] = json.loads(request.data)
            captured["url"] = request.full_url
            return Response()
        with patch.object(email_service.urlrequest, "urlopen", send):
            result = self.client.post(f"/api/v1/admin/reports/survey/{self.first_id}/email", json={"recipient_email":"reader@example.com"})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(captured["url"], "https://api.brevo.com/v3/smtp/email")
        body = captured["body"]
        self.assertEqual(body["sender"]["email"], "sender@example.com")
        self.assertEqual(body["to"][0]["email"], "reader@example.com")
        self.assertIn("/api/v1/reports/shared/", body["textContent"])
        self.assertIn("<html>", body["htmlContent"])
        self.assertTrue(base64.b64decode(body["attachment"][0]["content"]).startswith(b"%PDF"))
        with self.session() as db:
            self.assertEqual(db.query(EmailOutbox).filter_by(email_type="survey_report_pdf").order_by(EmailOutbox.id.desc()).first().status, "sent")

    def test_verification_reset_and_notification(self):
        sent = []
        class Response:
            status = 201
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self): return b'{"messageId":"provider-id"}'
        def send(request, timeout): sent.append(json.loads(request.data)); return Response()
        with self.session() as db, patch.object(email_service.urlrequest, "urlopen", send):
            verification = email_service.send_verification_email(db, recipient_email="reader@example.com", full_name="User", raw_token="token", otp="123456")
            reset = email_service.send_password_reset_email(db, recipient_email="reader@example.com", full_name="User", raw_token="reset-token")
            notice = email_service.send_approval_status_email(db, recipient_email="reader@example.com", full_name="User", approved=True)
            self.assertEqual([verification.status, reset.status, notice.status], ["sent"] * 3)
            self.assertNotIn("123456", verification.body_text)
        self.assertIn("123456", sent[0]["textContent"])
        self.assertIn("/reset-password?token=reset-token", sent[1]["textContent"])
        self.assertIn("approved", sent[2]["textContent"])

    def test_failures_are_recorded_and_no_fallback_duplicates(self):
        for code in (400, 401, 403, 429, 500):
            def reject(req, timeout): raise HTTPError(req.full_url, code, "rejected", {}, None)
            with patch.object(email_service.urlrequest, "urlopen", reject), patch.object(email_service.smtplib, "SMTP") as smtp:
                response = self.client.post(f"/api/v1/admin/reports/survey/{self.first_id}/email", json={"recipient_email":"reader@example.com"})
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("test-api-key", response.text)
            smtp.assert_not_called()
        with patch.object(email_service.urlrequest, "urlopen", side_effect=URLError("offline")):
            response = self.client.post(f"/api/v1/admin/reports/survey/{self.first_id}/email", json={"recipient_email":"reader@example.com"})
        self.assertEqual(response.status_code, 503)
        with self.session() as db:
            self.assertEqual(db.query(EmailOutbox).filter_by(email_type="survey_report_pdf").order_by(EmailOutbox.id.desc()).first().status, "failed")

    def test_assignment_notification_reports_actual_delivery(self):
        class Response:
            status = 201
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self): return b'{"messageId":"provider-id"}'
        with self.session() as db, patch.object(email_service.urlrequest, "urlopen", return_value=Response()):
            item = create_notification(db, user_id=self.surveyor_id, title="New assignment", message="Survey assigned", notification_type=NotificationType.ASSIGNMENT_CREATED, also_email=True)
            self.assertTrue(item.email_sent)
        with self.session() as db, patch.object(email_service.urlrequest, "urlopen", side_effect=URLError("offline")):
            item = create_notification(db, user_id=self.surveyor_id, title="New assignment", message="Survey assigned", notification_type=NotificationType.ASSIGNMENT_CREATED, also_email=True)
            self.assertFalse(item.email_sent)

    def test_resend_secondary_supports_non_report_emails(self):
        class Response:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self): return b'{"id":"resend-id"}'
        captured = []
        def send(req, timeout): captured.append(req.full_url); return Response()
        with self.session() as db, patch.multiple(email_service.settings, BREVO_API_KEY="", RESEND_API_KEY="resend-key", RESEND_FROM_EMAIL="sender@example.com"), patch.object(email_service.urlrequest, "urlopen", send):
            delivery = email_service.send_password_reset_email(db, recipient_email="reader@example.com", full_name="User", raw_token="reset-token")
            self.assertEqual(delivery.status, "sent")
        self.assertEqual(captured, ["https://api.resend.com/emails"])

    def test_brevo_http_error_is_sanitized(self):
        payload = {"code":"invalid_parameter", "message":"Sender reader@example.com rejected; api-key: test-api-key, OTP 123456, https://example.com/reset/secret"}
        def reject(req, timeout):
            data = io.BytesIO(json.dumps(payload).encode())
            raise HTTPError(req.full_url, 400, "Bad Request", {}, data)
        with patch.object(email_service.urlrequest, "urlopen", reject):
            response = self.client.post(f"/api/v1/admin/reports/survey/{self.first_id}/email", json={"recipient_email":"reader@example.com"})
        self.assertEqual(response.status_code, 503)
        message = response.json()["detail"]
        self.assertIn("HTTP 400", message)
        self.assertIn("invalid_parameter", message)
        self.assertIn("rejected", message)
        for secret in ("reader@example.com", "test-api-key", "123456", "https://example.com"):
            self.assertNotIn(secret, message)

    def test_plain_text_is_safely_converted_to_html(self):
        captured = {}
        class Response:
            status = 201
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self): return b'{"messageId":"provider-id"}'
        def send(request, timeout):
            captured.update(json.loads(request.data))
            self.assertEqual(request.get_header("Api-key"), "test-api-key")
            return Response()
        with self.session() as db, patch.object(email_service.urlrequest, "urlopen", send):
            result = email_service.send_email(db, recipient_email="reader@example.com", subject="Subject", body_text="Hello <script>alert(1)</script>", email_type="system_alert")
            self.assertEqual(result.status, "sent")
        self.assertIn("&lt;script&gt;", captured["htmlContent"])
        self.assertNotIn("<script>", captured["htmlContent"])

    def test_missing_sender_and_malformed_success_fail(self):
        with patch.object(email_service.settings, "BREVO_FROM_EMAIL", ""):
            response = self.client.post(f"/api/v1/admin/reports/survey/{self.first_id}/email", json={"recipient_email":"reader@example.com"})
        self.assertEqual(response.status_code, 503)
        self.assertIn("BREVO_FROM_EMAIL", response.text)
        class Response:
            status = 201
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self): return b'{}'
        with patch.object(email_service.urlrequest, "urlopen", return_value=Response()):
            response = self.client.post(f"/api/v1/admin/reports/survey/{self.first_id}/email", json={"recipient_email":"reader@example.com"})
        self.assertEqual(response.status_code, 503)
