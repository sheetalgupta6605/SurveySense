import base64
import json
from unittest.mock import patch
from urllib.error import HTTPError

from app.services import email_service
from app.models.email_outbox import EmailOutbox
from tests.test_excel_export import ExcelExportTest


class ReportEmailTest(ExcelExportTest):
    def setUp(self):
        super().setUp()
        self.providers = patch.multiple(email_service.settings, BREVO_API_KEY="", RESEND_API_KEY="")
        self.providers.start()
        self.addCleanup(self.providers.stop)

    def test_https_acceptance_attachment_and_link(self):
        captured = {}
        class Response:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self): return b'{"id":"provider-id"}'
        def open_request(req, timeout):
            captured.update(json.loads(req.data))
            return Response()
        with patch.object(email_service.settings, "RESEND_API_KEY", "test-key"), \
             patch.object(email_service.settings, "RESEND_FROM_EMAIL", "reports@example.com"), \
             patch.object(email_service.urlrequest, "urlopen", open_request):
            result = self.client.post(f"/api/v1/admin/reports/survey/{self.first_id}/email", json={"recipient_email":"reader@example.com"})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertIn("accepted", result.json()["message"])
        self.assertIn("/api/v1/reports/shared/", captured["text"])
        self.assertEqual(captured["attachments"][0]["filename"], f"survey_{self.first_id}_report.pdf")
        self.assertTrue(base64.b64decode(captured["attachments"][0]["content"]).startswith(b"%PDF"))
        with self.session() as db:
            self.assertEqual(db.query(EmailOutbox).filter_by(email_type="survey_report_pdf").order_by(EmailOutbox.id.desc()).first().status, "sent")

    def test_unconfigured_and_rejected_are_not_success(self):
        with patch.object(email_service.settings, "RESEND_API_KEY", ""), patch.object(email_service.settings, "SMTP_HOST", ""):
            result = self.client.post(f"/api/v1/admin/reports/survey/{self.first_id}/email", json={"recipient_email":"reader@example.com"})
        self.assertEqual(result.status_code, 503)
        self.assertIn("not configured", result.json()["detail"])
        def reject(req, timeout): raise HTTPError(req.full_url, 403, "rejected", {}, None)
        with patch.object(email_service.settings, "RESEND_API_KEY", "secret"), patch.object(email_service.settings, "RESEND_FROM_EMAIL", "reports@example.com"), patch.object(email_service.urlrequest, "urlopen", reject):
            result = self.client.post(f"/api/v1/admin/reports/survey/{self.first_id}/email", json={"recipient_email":"reader@example.com"})
        self.assertEqual(result.status_code, 503)
        self.assertIn("verified sender", result.json()["detail"])
        self.assertNotIn("secret", result.text)
        with self.session() as db:
            self.assertEqual(db.query(EmailOutbox).filter_by(email_type="survey_report_pdf").order_by(EmailOutbox.id.desc()).first().status, "failed")

    def test_smtp_attaches_pdf(self):
        captured = {}
        class SMTP:
            def __init__(self, *args, **kwargs): pass
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def ehlo(self): pass
            def starttls(self): pass
            def login(self, *args): pass
            def send_message(self, message): captured["message"] = message; return {}
        with patch.object(email_service.settings, "RESEND_API_KEY", ""), patch.object(email_service.settings, "SMTP_HOST", "smtp.example.com"), patch.object(email_service.settings, "SMTP_USER", "user"), patch.object(email_service.settings, "SMTP_PASSWORD", "pass"), patch.object(email_service.smtplib, "SMTP", SMTP):
            result = self.client.post(f"/api/v1/admin/reports/survey/{self.first_id}/email", json={"recipient_email":"reader@example.com"})
        self.assertEqual(result.status_code, 200, result.text)
        attachment = list(captured["message"].iter_attachments())[0]
        self.assertEqual(attachment.get_content_type(), "application/pdf")
        self.assertTrue(attachment.get_payload(decode=True).startswith(b"%PDF"))
