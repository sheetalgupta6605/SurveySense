import asyncio
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, get_db
from app.core.deps import authenticate_ws_token, require_admin
from app.models.assignment import SurveyAssignment
from app.models.permission import PermissionCode, UserPermission
from app.models.response import FieldSession, SessionLocationPoint
from app.models.survey import Survey
from app.models.user import ApprovalStatus, User, UserRole
from app.schemas.phase3 import LiveSurveyorPin, LiveTrailPoint
from app.services.ws_manager import ws_manager
from app.schemas.response import LocationPoint
from app.services.gps_service import save_location, session_details, session_details_many

router = APIRouter(tags=["Live Map & WebSockets"])


async def _websocket_token(websocket: WebSocket, legacy_token: str | None):
    """Authenticate new clients in the first message; keep old query clients working."""
    if legacy_token:
        return legacy_token, False
    await websocket.accept()
    try:
        message = await asyncio.wait_for(websocket.receive_json(), timeout=10)
        if not isinstance(message, dict) or message.get("type") != "authenticate" or not isinstance(message.get("token"), str):
            await websocket.close(code=4001)
            return None, True
        return message["token"], True
    except (asyncio.TimeoutError, WebSocketDisconnect, ValueError, TypeError):
        try:
            await websocket.close(code=4001)
        except RuntimeError:
            pass
        return None, True


@router.websocket("/ws/live-map")
async def ws_live_map(websocket: WebSocket, token: str | None = Query(None)):
    token, already_accepted = await _websocket_token(websocket, token)
    if not token:
        return
    db = SessionLocal()
    try:
        user = authenticate_ws_token(token, db)
        if not user:
            await websocket.close(code=4001)
            return
        allowed = user.role == UserRole.ADMIN
        if not allowed:
            await websocket.close(code=4003)
            return
    finally:
        db.close()

    websocket.state.auth_token = token
    await ws_manager.connect_admin_map(websocket, already_accepted=already_accepted)
    if already_accepted: await websocket.send_json({"type": "authenticated"})
    try:
        while True:
            # Keep-alive / ping-pong
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        ws_manager.disconnect_admin_map(websocket)


@router.websocket("/ws/surveyor-gps")
async def ws_surveyor_gps(websocket: WebSocket, token: str | None = Query(None)):
    token, already_accepted = await _websocket_token(websocket, token)
    if not token:
        return
    db = SessionLocal()
    try:
        user = authenticate_ws_token(token, db)
        if (
            not user
            or user.role != UserRole.SURVEYOR
            or not user.is_email_verified
            or user.approval_status != ApprovalStatus.APPROVED
        ):
            await websocket.close(code=4003)
            return
        surveyor_id = user.id
        surveyor_name = user.full_name
        surveyor_email = user.email
    finally:
        db.close()

    if not already_accepted: await websocket.accept()
    else: await websocket.send_json({"type": "authenticated"})
    try:
        while True:
            data = await websocket.receive_json()
            if isinstance(data, dict) and data.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
                continue
            session_id = data.get("session_id")
            lat = data.get("latitude")
            lng = data.get("longitude")
            acc = data.get("accuracy")
            if session_id is None or lat is None or lng is None:
                await websocket.send_json({"error": "session_id, latitude, longitude required"})
                continue

            db = SessionLocal()
            try:
                current = authenticate_ws_token(token, db)
                if not current or current.id != surveyor_id or current.role != UserRole.SURVEYOR or current.approval_status != ApprovalStatus.APPROVED or not current.is_email_verified:
                    await websocket.close(code=4003)
                    return
                session = (
                    db.query(FieldSession)
                    .filter(
                        FieldSession.id == int(session_id),
                        FieldSession.surveyor_id == surveyor_id,
                        FieldSession.is_active == True,
                    )
                    .first()
                )
                if not session:
                    await websocket.send_json({"error": "Active field session not found"})
                    continue

                try:
                    point = LocationPoint.model_validate({"latitude": lat, "longitude": lng, "accuracy": acc, "recorded_at": data.get("recorded_at")})
                    pt, created = save_location(db, session, point)
                except (ValidationError, HTTPException, ValueError, TypeError):
                    await websocket.send_json({"error": "GPS fix was invalid or unreliable."})
                    continue

                assignment = (
                    db.query(SurveyAssignment)
                    .filter(SurveyAssignment.id == session.assignment_id)
                    .first()
                )
                survey = (
                    db.query(Survey).filter(Survey.id == assignment.survey_id).first()
                    if assignment
                    else None
                )

                broadcast_payload = {
                    "event": "location_update",
                    "session_id": session.id,
                    "assignment_id": session.assignment_id,
                    "survey_id": survey.id if survey else None,
                    "survey_title": survey.title if survey else "Survey",
                    "assigned_area": assignment.assigned_area if assignment else "",
                    "surveyor_id": surveyor_id,
                    "surveyor_name": surveyor_name,
                    "surveyor_email": surveyor_email,
                    "latitude": pt.latitude,
                    "longitude": pt.longitude,
                    "accuracy": pt.accuracy,
                    "recorded_at": pt.recorded_at.isoformat(),
                }
            finally:
                db.close()

            await ws_manager.broadcast_location(broadcast_payload)
            await websocket.send_json({"status": "ok", "recorded_at": broadcast_payload["recorded_at"]})
    except WebSocketDisconnect:
        pass


@router.websocket("/ws/notifications")
async def ws_notifications(websocket: WebSocket, token: str | None = Query(None)):
    token, already_accepted = await _websocket_token(websocket, token)
    if not token:
        return
    db = SessionLocal()
    try:
        user = authenticate_ws_token(token, db)
        if not user:
            await websocket.close(code=4001)
            return
        user_id = user.id
    finally:
        db.close()

    websocket.state.auth_token = token
    await ws_manager.connect_user(user_id, websocket, already_accepted=already_accepted)
    if already_accepted: await websocket.send_json({"type": "authenticated"})
    try:
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        ws_manager.disconnect_user(user_id, websocket)


@router.get("/admin/live-map", response_model=List[LiveSurveyorPin])
def get_live_map_pins(
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Return all active field sessions with their real latest GPS point & recent trail."""
    active_sessions = (
        db.query(FieldSession)
        .filter(FieldSession.is_active == True)
        .order_by(FieldSession.started_at.desc())
        .all()
    )
    pins: List[LiveSurveyorPin] = []
    for s in active_sessions:
        surveyor = db.query(User).filter(User.id == s.surveyor_id).first()
        assignment = db.query(SurveyAssignment).filter(SurveyAssignment.id == s.assignment_id).first()
        survey = db.query(Survey).filter(Survey.id == assignment.survey_id).first() if assignment else None
        points = (
            db.query(SessionLocationPoint)
            .filter(SessionLocationPoint.session_id == s.id)
            .order_by(SessionLocationPoint.recorded_at.asc())
            .all()
        )
        latest = points[-1] if points else None
        lat = latest.latitude if latest else s.start_latitude
        lng = latest.longitude if latest else s.start_longitude
        acc = latest.accuracy if latest else None
        last_ping = latest.recorded_at if latest else s.started_at

        pins.append(
            LiveSurveyorPin(
                session_id=s.id,
                session_number=s.session_number,
                assignment_id=s.assignment_id,
                survey_id=survey.id if survey else 0,
                survey_title=survey.title if survey else "Survey",
                assigned_area=assignment.assigned_area if assignment else "",
                surveyor_id=s.surveyor_id,
                surveyor_name=surveyor.full_name if surveyor else "Unknown",
                surveyor_email=surveyor.email if surveyor else "",
                latitude=lat,
                longitude=lng,
                accuracy=acc,
                started_at=s.started_at,
                last_ping_at=last_ping,
                trail=[
                    LiveTrailPoint(
                        latitude=p.latitude,
                        longitude=p.longitude,
                        accuracy=p.accuracy,
                        recorded_at=p.recorded_at,
                    )
                    for p in points[-50:]
                ],
            )
        )
    return pins


@router.get("/admin/live-map/sessions")
def list_tracking_sessions(active_only: bool = False, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    query = db.query(FieldSession)
    if active_only:
        query = query.filter(FieldSession.is_active == True)
    sessions = query.order_by(FieldSession.started_at.desc()).all()
    return session_details_many(db, sessions)


@router.get("/admin/live-map/sessions/{session_id}/details")
def get_tracking_session(session_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    session = db.get(FieldSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Field session not found.")
    return session_details(db, session)


@router.get("/admin/live-map/sessions/{session_id}/trail", response_model=List[LiveTrailPoint])
def get_session_trail(
    session_id: int,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    session = db.query(FieldSession).filter(FieldSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Field session not found.")
    points = (
        db.query(SessionLocationPoint)
        .filter(SessionLocationPoint.session_id == session_id)
        .order_by(SessionLocationPoint.recorded_at.asc())
        .all()
    )
    return [
        LiveTrailPoint(
            latitude=p.latitude,
            longitude=p.longitude,
            accuracy=p.accuracy,
            recorded_at=p.recorded_at,
        )
        for p in points
    ]
