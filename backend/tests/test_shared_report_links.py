from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from jose import jwt
from app.routers.analytics_reports import settings
from tests.test_excel_export import ExcelExportTest


class SharedReportLinkTest(ExcelExportTest):
    def test_public_pdf_and_seven_day_token(self):
        result = self.client.post(f"/api/v1/admin/reports/survey/{self.first_id}/share")
        self.assertEqual(result.status_code, 200)
        body = result.json()
        self.assertEqual(body["expires_in_days"], 7)
        claims = jwt.decode(body["share_token"], settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        expiry = datetime.fromtimestamp(claims["exp"], timezone.utc)
        self.assertTrue(timedelta(days=7, seconds=-5) <= expiry - datetime.now(timezone.utc) <= timedelta(days=7, seconds=5))
        public = self.client.get(body["share_url"])
        self.assertEqual(public.status_code, 200)
        self.assertEqual(public.headers["content-type"], "application/pdf")
        self.assertTrue(public.content.startswith(b"%PDF"))
        self.assertEqual(self.client.get("/api/v1/reports/shared/invalid").status_code, 401)
        expired = jwt.encode({"purpose": "report_share", "survey_id": self.first_id, "exp": datetime.now(timezone.utc) - timedelta(seconds=5)}, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
        self.assertEqual(self.client.get(f"/api/v1/reports/shared/{expired}").status_code, 401)

    def test_email_contains_backend_url(self):
        with patch.object(settings, "BACKEND_PUBLIC_URL", "https://surveysense-uhaw.onrender.com"), patch("app.routers.analytics_reports.send_email") as send:
            send.return_value.status = "sent"
            result = self.client.post(f"/api/v1/admin/reports/survey/{self.first_id}/email", json={"recipient_email":"recipient@example.com"})
            self.assertEqual(result.status_code, 200)
            self.assertIn("https://surveysense-uhaw.onrender.com/api/v1/reports/shared/", send.call_args.kwargs["body_text"])
