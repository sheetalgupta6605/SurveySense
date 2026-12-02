import asyncio
import logging
from typing import Dict, List

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    """Manages WebSocket connections for Live GPS Map (admins) and user notifications."""

    def __init__(self) -> None:
        self.admin_map_connections: List[WebSocket] = []
        self.user_connections: Dict[int, List[WebSocket]] = {}

    async def connect_admin_map(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.admin_map_connections.append(websocket)

    def disconnect_admin_map(self, websocket: WebSocket) -> None:
        if websocket in self.admin_map_connections:
            self.admin_map_connections.remove(websocket)

    async def connect_user(self, user_id: int, websocket: WebSocket) -> None:
        await websocket.accept()
        self.user_connections.setdefault(user_id, []).append(websocket)

    def disconnect_user(self, user_id: int, websocket: WebSocket) -> None:
        conns = self.user_connections.get(user_id, [])
        if websocket in conns:
            conns.remove(websocket)
        if not conns and user_id in self.user_connections:
            del self.user_connections[user_id]

    async def broadcast_location(self, payload: dict) -> None:
        dead: List[WebSocket] = []
        for ws in list(self.admin_map_connections):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect_admin_map(ws)

    async def send_user_notification(self, user_id: int, payload: dict) -> None:
        conns = list(self.user_connections.get(user_id, []))
        dead: List[WebSocket] = []
        for ws in conns:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect_user(user_id, ws)

    def schedule_user_notification(self, user_id: int, payload: dict) -> None:
        """Fire-and-forget notification push from sync FastAPI routes."""
        if user_id not in self.user_connections:
            return
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(self.send_user_notification(user_id, payload))
        except RuntimeError:
            pass


ws_manager = ConnectionManager()
