import unittest
from fastapi.testclient import TestClient
from app.core.config import Settings
from app.main import app


class CorsTest(unittest.TestCase):
    def test_configured_origins_are_normalized_and_deployed_frontend_is_included(self):
        settings = Settings(_env_file=None, CORS_ORIGINS="http://localhost:5173/, https://example.test/", FRONTEND_URL="https://custom.example.test/")
        self.assertIn("http://localhost:5173", settings.cors_origins_list)
        self.assertIn("https://custom.example.test", settings.cors_origins_list)
        self.assertIn("https://surveysense-frontend.onrender.com", settings.cors_origins_list)
        self.assertNotIn("*", settings.cors_origins_list)

    def test_login_preflight_allows_only_trusted_origins(self):
        client = TestClient(app)
        headers = {"Origin": "https://surveysense-frontend.onrender.com", "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "authorization,content-type"}
        allowed = client.options("/api/v1/auth/login", headers=headers)
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(allowed.headers.get("access-control-allow-origin"), headers["Origin"])
        self.assertEqual(allowed.headers.get("access-control-allow-credentials"), "true")
        headers["Origin"] = "https://untrusted.example"
        blocked = client.options("/api/v1/auth/login", headers=headers)
        self.assertEqual(blocked.status_code, 400)
        self.assertNotIn("access-control-allow-origin", blocked.headers)
        client.close()