import logging
import unittest
from unittest.mock import patch
from starlette.websockets import WebSocketDisconnect
from app.main import RedactWebSocketTokens
from app.services.ws_manager import ws_manager
from tests import test_access_control


class WebSocketAuthTest(unittest.TestCase):
    def setUp(self):
        self.fixture = test_access_control.AccessControlTest("test_private_endpoints_and_revoked_session")
        self.fixture.setUp()
        self.patches = [patch("app.routers.ws_live.SessionLocal", self.fixture.session), patch("app.services.ws_manager.SessionLocal", self.fixture.session)]
        for item in self.patches: item.start()

    def tearDown(self):
        for item in self.patches: item.stop()
        self.fixture.tearDown()

    def token(self, admin=False):
        uid = self.fixture.admin_id if admin else self.fixture.surveyor_id
        return self.fixture.auth(uid, "admin" if admin else "surveyor")["Authorization"].split(" ", 1)[1]

    def test_new_handshake_heartbeat_and_cleanup(self):
        for path, admin, gps in [("live-map", True, False), ("notifications", False, False), ("surveyor-gps", False, True)]:
            with self.subTest(path=path):
                with self.fixture.client.websocket_connect(f"/api/v1/ws/{path}") as socket:
                    socket.send_json({"type": "authenticate", "token": self.token(admin)})
                    self.assertEqual(socket.receive_json(), {"type": "authenticated"})
                    if gps:
                        socket.send_json({"type": "ping"})
                        self.assertEqual(socket.receive_json(), {"type": "pong"})
                    else:
                        socket.send_text("ping")
                        self.assertEqual(socket.receive_text(), "pong")
        self.assertFalse(ws_manager.admin_map_connections)
        self.assertFalse(ws_manager.user_connections)

    def test_notification_is_delivered_from_sync_thread(self):
        with self.fixture.client.websocket_connect("/api/v1/ws/notifications") as socket:
            socket.send_json({"type": "authenticate", "token": self.token()})
            self.assertEqual(socket.receive_json(), {"type": "authenticated"})
            ws_manager.schedule_user_notification(self.fixture.surveyor_id, {"event": "notification", "id": 17})
            self.assertEqual(socket.receive_json(), {"event": "notification", "id": 17})
    def test_old_clients_and_invalid_token(self):
        with self.fixture.client.websocket_connect(f"/api/v1/ws/notifications?token={self.token()}") as socket:
            socket.send_text("ping")
            self.assertEqual(socket.receive_text(), "pong")
        with self.fixture.client.websocket_connect("/api/v1/ws/notifications") as socket:
            socket.send_json({"type": "authenticate", "token": "invalid"})
            with self.assertRaises(WebSocketDisconnect): socket.receive_json()

    def test_tokens_redacted_from_server_logs(self):
        token = "sensitive.jwt.value"
        for message in (f"WebSocket /api/v1/ws/notifications?token={token}", f'frame {{"type":"authenticate","token":"{token}"}}'):
            record = logging.LogRecord("uvicorn.error", logging.INFO, "", 0, message, (), None)
            RedactWebSocketTokens().filter(record)
            self.assertNotIn(token, record.getMessage())