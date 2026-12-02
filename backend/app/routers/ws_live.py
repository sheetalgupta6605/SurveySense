from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, get_db
from app.core.deps import authenticate_ws_token, require_permission
from app.models.assignment import SurveyAssignment
from app.models.permission import PermissionCode, UserPermission
from app.models.response import FieldSession, SessionLocationPoint
from app.models.survey import Survey
from app.models.user import ApprovalStatus, User, UserRole
from app.schemas.phase3 import LiveSurveyorPin, LiveTrailPoint
from app.services.ws_manager import ws_manager

router = APIRouter(tags=["Live Map & WebSockets"])


@router.websocket("/ws/live-map")
async def ws_live_map(websocket: WebSocket, token: str = Query(...)):
    db = SessionLocal()
    try:
        user = authenticate_ws_token(token, db)
        if not user:
            await websocket.close(code=4001)
            return
        allowed = user.role == UserRole.ADMIN or (
            db.query(UserPermission)
            .filter(
                UserPermission.user_id == user.id,
                UserPermission.permission_code == PermissionCode.LIVE_MAP_VIEW.value,
            )
            .first()
            is not None
        )
        if not allowed:
            await websocket.close(code=4003)
            return
    finally:
        db.close()

    await ws_manager.connect_admin_map(websocket)
    try:
        while True:
            # Keep-alive / ping-pong
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        ws_manager.disconnect_admin_map(websocket)


@router.websocket("/ws/surveyor-gps")
async def ws_surveyor_gps(websocket: WebSocket, token: str = Query(...)):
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

    await websocket.accept()
    try:
        while True:
            data = await websocket.receive_json()
            session_id = data.get("session_id")
            lat = data.get("latitude")
            lng = data.get("longitude")
            acc = data.get("accuracy")
            if session_id is None or lat is None or lng is None:
                await websocket.send_json({"error": "session_id, latitude, longitude required"})
                continue

            db = SessionLocal()
            try:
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

                pt = SessionLocationPoint(
                    session_id=session.id,
                    latitude=float(lat),
                    longitude=float(lng),
                    accuracy=float(acc) if acc is not None else None,
                )
                db.add(pt)
                db.commit()
                db.refresh(pt)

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
async def ws_notifications(websocket: WebSocket, token: str = Query(...)):
    db = SessionLocal()
    try:
        user = authenticate_ws_token(token, db)
        if not user:
            await websocket.close(code=4001)
            return
        user_id = user.id
    finally:
        db.close()

    await ws_manager.connect_user(user_id, websocket)
    try:
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        ws_manager.disconnect_user(user_id, websocket)


@router.get("/admin/live-map", response_model=List[LiveSurveyorPin])
def get_live_map_pins(
    user: User = Depends(require_permission(PermissionCode.LIVE_MAP_VIEW.value)),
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


@router.get("/admin/live-map/sessions/{session_id}/trail", response_model=List[LiveTrailPoint])
def get_session_trail(
    session_id: int,
    user: User = Depends(require_permission(PermissionCode.LIVE_MAP_VIEW.value)),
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
