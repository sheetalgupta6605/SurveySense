"""GPS validation and summaries shared by live and historical fieldwork."""
from datetime import datetime, timedelta, timezone
from math import asin, cos, radians, sin, sqrt

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.time_utils import as_utc
from app.models.assignment import SurveyAssignment
from app.models.response import FieldSession, Response, SessionLocationPoint
from app.models.survey import Survey
from app.models.user import User
from app.services.response_numbers import ranked_responses, response_numbers


def distance_m(a_lat, a_lon, b_lat, b_lon):
    lat1, lat2 = radians(a_lat), radians(b_lat)
    dlat, dlon = lat2 - lat1, radians(b_lon - a_lon)
    value = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    return 12742000 * asin(sqrt(min(1, value)))


def save_location(db: Session, session: FieldSession, point):
    now = datetime.now(timezone.utc)
    captured = as_utc(point.recorded_at) if point.recorded_at else now
    if captured > now + timedelta(minutes=2) or captured < as_utc(session.started_at) - timedelta(minutes=2):
        raise HTTPException(status_code=422, detail="Invalid GPS timestamp.")
    last = (db.query(SessionLocationPoint).filter(SessionLocationPoint.session_id == session.id)
            .order_by(SessionLocationPoint.recorded_at.desc(), SessionLocationPoint.id.desc()).first())
    if last:
        seconds = (captured - as_utc(last.recorded_at)).total_seconds()
        if seconds <= 0:
            return last, False
        distance = distance_m(last.latitude, last.longitude, point.latitude, point.longitude)
        uncertainty = min(250, (last.accuracy or 0) + (point.accuracy or 0))
        if distance > max(100, seconds * 80 + uncertainty):
            raise HTTPException(status_code=422, detail="GPS movement is implausibly fast; waiting for a reliable fix.")
        if distance < max(3, min(25, uncertainty * 0.25)) and seconds < 30:
            return last, False
    saved = SessionLocationPoint(session_id=session.id, latitude=point.latitude, longitude=point.longitude, accuracy=point.accuracy, recorded_at=captured)
    db.add(saved)
    db.commit()
    db.refresh(saved)
    return saved, True


def session_details_many(db: Session, sessions):
    """Load related session data in batches so live updates do not issue queries per session."""
    from collections import defaultdict
    if not sessions:
        return []
    session_ids = [session.id for session in sessions]
    assignment_ids = {session.assignment_id for session in sessions}
    user_ids = {session.surveyor_id for session in sessions}
    assignments = {row.id: row for row in db.query(SurveyAssignment).filter(SurveyAssignment.id.in_(assignment_ids)).all()}
    survey_ids = {row.survey_id for row in assignments.values()}
    surveys = {row.id: row for row in db.query(Survey).filter(Survey.id.in_(survey_ids)).all()}
    users = {row.id: row for row in db.query(User).filter(User.id.in_(user_ids)).all()}
    points_by_session, responses_by_session = defaultdict(list), defaultdict(list)
    for row in db.query(SessionLocationPoint).filter(SessionLocationPoint.session_id.in_(session_ids)).order_by(SessionLocationPoint.session_id, SessionLocationPoint.recorded_at, SessionLocationPoint.id):
        points_by_session[row.session_id].append(row)
    numbers = {}
    ranked = ranked_responses(db, survey_ids)
    rows = (db.query(Response, ranked.c.number).join(ranked, ranked.c.id == Response.id)
            .filter(Response.field_session_id.in_(session_ids))
            .order_by(Response.field_session_id, Response.capture_timestamp, Response.id))
    for row, number in rows:
        responses_by_session[row.field_session_id].append(row)
        numbers[row.id] = number
    data = (assignments, surveys, users, points_by_session, responses_by_session, numbers)
    return [session_details(db, session, preloaded=data) for session in sessions]


def session_details(db: Session, session: FieldSession, *, preloaded=None):
    if preloaded is None:
        assignment = db.get(SurveyAssignment, session.assignment_id)
        survey = db.get(Survey, assignment.survey_id) if assignment else None
        surveyor = db.get(User, session.surveyor_id)
        points = (db.query(SessionLocationPoint).filter_by(session_id=session.id)
                  .order_by(SessionLocationPoint.recorded_at, SessionLocationPoint.id).all())
        responses = (db.query(Response).filter_by(field_session_id=session.id)
                     .order_by(Response.capture_timestamp, Response.id).all())
        numbers = response_numbers(db, responses)
    else:
        assignments, surveys, users, points_by_session, responses_by_session, numbers = preloaded
        assignment = assignments.get(session.assignment_id)
        survey = surveys.get(assignment.survey_id) if assignment else None
        surveyor = users.get(session.surveyor_id)
        points = points_by_session.get(session.id, [])
        responses = responses_by_session.get(session.id, [])
    route = [{"latitude": p.latitude, "longitude": p.longitude, "accuracy": p.accuracy, "recorded_at": p.recorded_at} for p in points]
    total = sum(distance_m(a.latitude, a.longitude, b.latitude, b.longitude) for a, b in zip(points, points[1:]))
    last = points[-1] if points else None
    last_at = as_utc(last.recorded_at) if last else as_utc(session.started_at)
    return {
        "session_id": session.id, "assignment_id": session.assignment_id,
        "surveyor_id": session.surveyor_id, "surveyor_name": surveyor.full_name if surveyor else "Unknown",
        "survey_id": survey.id if survey else None, "survey_title": survey.title if survey else "Survey",
        "assigned_area": assignment.assigned_area if assignment else "",
        "is_active": session.is_active, "online": bool(session.is_active and datetime.now(timezone.utc) - last_at < timedelta(seconds=90)),
        "started_at": session.started_at, "ended_at": session.ended_at,
        "start_latitude": session.start_latitude, "start_longitude": session.start_longitude,
        "end_latitude": session.end_latitude, "end_longitude": session.end_longitude,
        "latitude": last.latitude if last else session.start_latitude,
        "longitude": last.longitude if last else session.start_longitude,
        "last_ping_at": last.recorded_at if last else session.started_at,
        "accuracy": last.accuracy if last else None,
        "response_count": len(responses), "distance_m": round(total, 1), "trail": route,
        "responses": [{"id": r.id, "response_number": numbers.get(r.id), "survey_id": r.survey_id, "surveyor_id": r.surveyor_id,
                       "latitude": r.visit_latitude, "longitude": r.visit_longitude,
                       "accuracy": r.visit_accuracy, "capture_timestamp": r.capture_timestamp,
                       "submitted_at": r.submitted_at, "location_description": r.location_description}
                      for r in responses if r.visit_latitude is not None and r.visit_longitude is not None],
    }
