import io
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse
from unittest.mock import patch

from cryptography.fernet import Fernet
from openpyxl import load_workbook

from app.core.config import get_settings
from app.core.deps import get_current_jti, require_admin
from app.main import app
from app.models.google_connection import GoogleConnection
from app.models.token import UserSession
from app.models.user import User
from app.routers.google_sheets import SCOPE
from tests.test_excel_export import ExcelExportTest


class GoogleSheetsTest(ExcelExportTest):
    def setUp(self):
        super().setUp()
        self.settings = get_settings()
        self.names = ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REDIRECT_URI", "GOOGLE_TOKEN_ENCRYPTION_KEY")
        self.old = {name: getattr(self.settings, name) for name in self.names}
        self.settings.GOOGLE_CLIENT_ID = "client"
        self.settings.GOOGLE_CLIENT_SECRET = "secret"
        self.settings.GOOGLE_REDIRECT_URI = "http://testserver/api/v1/admin/google/callback"
        # testserver is not localhost; use a valid HTTPS callback for validation.
        self.settings.GOOGLE_REDIRECT_URI = "https://testserver/api/v1/admin/google/callback"
        self.settings.GOOGLE_TOKEN_ENCRYPTION_KEY = Fernet.generate_key().decode()
        app.dependency_overrides[get_current_jti] = lambda: "test-jti"
        with self.session() as db:
            db.add(UserSession(user_id=self.admin_id, jti="test-jti", expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
            db.commit()

    def tearDown(self):
        for name, value in self.old.items():
            setattr(self.settings, name, value)
        super().tearDown()

    def test_connect_export_and_security(self):
        class FakeResponse:
            status_code = 200
            def __init__(self, data): self.data = data
            def raise_for_status(self): pass
            def json(self): return self.data

        uploaded = []
        class GoogleClient:
            def __init__(self, **kwargs): pass
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def post(self, url, **kwargs):
                if "oauth2.googleapis.com" in url:
                    if kwargs["data"]["grant_type"] == "authorization_code":
                        return FakeResponse({"refresh_token": "private-refresh", "scope": SCOPE})
                    return FakeResponse({"access_token": "private-access"})
                uploaded.append((kwargs["headers"], b"".join(kwargs["content"])))
                return FakeResponse({"id": "real-returned-id", "webViewLink": "https://docs.google.com/spreadsheets/d/real-returned-id/edit"})

        self.assertEqual(self.client.get("/api/v1/admin/google/status").json(), {"configured": True, "connected": False})
        self.assertEqual(self.client.post("/api/v1/admin/google/export").status_code, 409)
        start = self.client.post("/api/v1/admin/google/connect")
        self.assertEqual(start.status_code, 200)
        query = parse_qs(urlparse(start.json()["authorization_url"]).query)
        self.assertEqual(query["scope"], [SCOPE])
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertEqual(query["login_hint"], ["admin@example.com"])
        self.assertNotIn("prompt", query)
        self.assertEqual(query["include_granted_scopes"], ["true"])
        cookie = start.cookies.get("survey_google_oauth")
        self.assertNotIn("private", cookie)
        with patch("app.routers.google_sheets.httpx.Client", GoogleClient):
            bad = self.client.get("/api/v1/admin/google/callback", params={"code": "code", "state": "wrong"}, cookies={"survey_google_oauth": cookie}, follow_redirects=False)
            self.assertIn("google=failed", bad.headers["location"])
            callback = self.client.get("/api/v1/admin/google/callback", params={"code": "code", "state": query["state"][0]}, cookies={"survey_google_oauth": cookie}, follow_redirects=False)
            self.assertIn("google=connected", callback.headers["location"])
            with self.session() as db:
                stored = db.get(GoogleConnection, self.admin_id).refresh_token_ciphertext
                self.assertNotIn("private-refresh", stored)
            result = self.client.post("/api/v1/admin/google/export", params={"survey_id": self.first_id, "district": "One"})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["url"], "https://docs.google.com/spreadsheets/d/real-returned-id/edit")
        headers, content = uploaded[0]
        self.assertEqual(int(headers["Content-Length"]), len(content))
        boundary = headers["Content-Type"].split("boundary=")[1].encode()
        workbook_bytes = content.split(b"\r\n\r\n", 2)[2].rsplit(b"\r\n--" + boundary, 1)[0]
        book = load_workbook(io.BytesIO(workbook_bytes))
        self.assertEqual(book.sheetnames, [" Survey Responses"])
        self.assertEqual(book[" Survey Responses"].max_row, 2)
        del app.dependency_overrides[require_admin]
        self.assertEqual(self.client.post("/api/v1/admin/google/export").status_code, 401)

    def test_consent_is_requested_only_when_needed(self):
        normal = self.client.post("/api/v1/admin/google/connect")
        self.assertNotIn("prompt", parse_qs(urlparse(normal.json()["authorization_url"]).query))
        retry = self.client.post("/api/v1/admin/google/connect", params={"force_consent": True})
        self.assertEqual(parse_qs(urlparse(retry.json()["authorization_url"]).query)["prompt"], ["consent"])
