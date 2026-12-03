import asyncio
import logging
from typing import Dict, List

from fastapi import WebSocket
from app.core.database import SessionLocal
from app.core.deps import authenticate_ws_token
from app.models.user import UserRole

logger = logging.getLogger(__name__)


def still_authorized(websocket: WebSocket, *, user_id: int | None = None, admin: bool = False) -> bool:
    db = SessionLocal()
    try:
        user = authenticate_ws_token(getattr(websocket.state, "auth_token", ""), db)
        return bool(user and (not admin or user.role == UserRole.ADMIN) and (user_id is None or user.id == user_id))
    finally:
        db.close()


class ConnectionManager:
    """Manages WebSocket connections for Live GPS Map (admins) and user notifications."""

    def __init__(self) -> None:
        self.admin_map_connections: List[WebSocket] = []
        self.user_connections: Dict[int, List[WebSocket]] = {}
        self._loop = None

    async def connect_admin_map(self, websocket: WebSocket, *, already_accepted: bool = False) -> None:
        if not already_accepted: await websocket.accept()
        self.admin_map_connections.append(websocket)

    def disconnect_admin_map(self, websocket: WebSocket) -> None:
        if websocket in self.admin_map_connections:
            self.admin_map_connections.remove(websocket)

    async def connect_user(self, user_id: int, websocket: WebSocket, *, already_accepted: bool = False) -> None:
        if not already_accepted: await websocket.accept()
        self._loop = asyncio.get_running_loop()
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
                if not still_authorized(ws, admin=True):
                    await ws.close(code=4001)
                    dead.append(ws)
                    continue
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
                if not still_authorized(ws, user_id=user_id):
                    await ws.close(code=4001)
                    dead.append(ws)
                    continue
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect_user(user_id, ws)

    def schedule_user_notification(self, user_id: int, payload: dict) -> None:
        """Fire-and-forget notification push from sync FastAPI routes."""
        if user_id not in self.user_connections:
            return
        loop = self._loop
        if not loop or not loop.is_running():
            return
        # FastAPI runs synchronous routes in worker threads; schedule delivery
        # on the event loop that owns the WebSocket instead of dropping it.
        try:
            loop.call_soon_threadsafe(lambda: loop.create_task(self.send_user_notification(user_id, payload)))
        except RuntimeError:
            pass  # The server is shutting down; the saved notification remains available.


ws_manager = ConnectionManager()
