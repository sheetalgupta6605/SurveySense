"""Shared filters for response lists and exports."""
from datetime import date, datetime, time, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import String, cast, func, or_

from app.models.assignment import SurveyAssignment
from app.models.response import Response
from app.models.survey import Survey
from app.models.user import User

IST = timezone(timedelta(hours=5, minutes=30))


def filtered_responses(db, *, survey_id=None, surveyor_id=None, search=None, district=None, date_from: date = None, date_to: date = None):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=422, detail="Start date must not be after end date.")
    if date_to == date.max:
        raise HTTPException(status_code=422, detail="End date is out of range.")
    query = (db.query(Response).join(Survey, Survey.id == Response.survey_id)
             .join(User, User.id == Response.surveyor_id)
             .outerjoin(SurveyAssignment, SurveyAssignment.id == Response.assignment_id))
    if survey_id is not None:
        query = query.filter(Response.survey_id == survey_id)
    if surveyor_id is not None:
        query = query.filter(Response.surveyor_id == surveyor_id)
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(or_(cast(Response.survey_id, String).like(term), Survey.title.ilike(term), User.full_name.ilike(term)))
    if district and district.strip():
        term = f"%{district.strip()}%"
        query = query.filter(func.coalesce(SurveyAssignment.assigned_area, Survey.target_area).ilike(term))
    if date_from:
        start = datetime.combine(date_from, time.min, IST).astimezone(timezone.utc).replace(tzinfo=None)
        query = query.filter(Response.submitted_at >= start)
    if date_to:
        end = datetime.combine(date_to + timedelta(days=1), time.min, IST).astimezone(timezone.utc).replace(tzinfo=None)
        query = query.filter(Response.submitted_at < end)
    return query
