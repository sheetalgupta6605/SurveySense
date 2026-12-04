"""Stream an administrator's filtered response data into an Excel workbook."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from tempfile import SpooledTemporaryFile
import json
import re

from fastapi import HTTPException
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import func, or_
from sqlalchemy.orm import selectinload

from app.core.time_utils import as_utc
from app.models.assignment import SurveyAssignment
from app.models.question import SurveyOption, SurveyQuestion
from app.models.response import FieldSession, Response, SessionLocationPoint
from app.models.survey import Survey
from app.models.user import User
from app.services.response_filters import IST, filtered_responses
from app.services.response_numbers import response_numbers

MAX_DATA_ROWS = 1_048_575
MAX_COLUMNS = 16_384
HEADER_FILL = PatternFill("solid", fgColor="205A48")
ALT_FILL = PatternFill("solid", fgColor="EDF5F0")
HEADER_FONT = Font(name="Arial", size=10, bold=True, color="FFFFFF")
BODY_FONT = Font(name="Arial", size=10, color="243B32")
DATE_FORMAT = "dd mmm yyyy hh:mm:ss"


def local_datetime(value):
    return as_utc(value).astimezone(IST).replace(tzinfo=None) if value else None


def distance_m(a, b):
    from math import asin, cos, radians, sin, sqrt
    lat1, lat2 = radians(a.latitude), radians(b.latitude)
    dlat, dlon = lat2 - lat1, radians(b.longitude - a.longitude)
    h = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    return 12_742_000 * asin(sqrt(min(1, h)))


def answer_value(answer, options):
    if answer.is_skipped:
        return "Skipped"
    if answer.selected_option_ids:
        try:
            ids = json.loads(answer.selected_option_ids)
            if isinstance(ids, list):
                return ", ".join(options.get(oid, f"[Option #{oid}]") for oid in ids)
        except (TypeError, ValueError):
            return answer.selected_option_ids
    if answer.answer_text is not None:
        return answer.answer_text
    if answer.number_value is not None:
        return answer.number_value
    if answer.boolean_value is not None:
        return "Yes" if answer.boolean_value else "No"
    return answer.rating_value


class SheetWriter:
    def __init__(self, workbook, name, headers, samples=()):
        if len(headers) > MAX_COLUMNS:
            raise HTTPException(status_code=413, detail="Too many survey questions for a single Excel sheet. Filter to fewer surveys.")
        self.ws = workbook.create_sheet(name)
        self.ws.freeze_panes = "A2"
        self.ws.sheet_view.showGridLines = False
        self.count = 0
        self.columns = len(headers)
        for index, label in enumerate(headers):
            values = [str(label)] + [str(row[index]) for row in samples if index < len(row) and row[index] is not None]
            self.ws.column_dimensions[get_column_letter(index + 1)].width = min(55, max(13, max(len(value) for value in values) + 2))
        cells = []
        for value in headers:
            value = ILLEGAL_CHARACTERS_RE.sub("", str(value))
            if len(value) > 32767:
                raise HTTPException(status_code=413, detail="A survey question exceeds Excel's cell length limit.")
            cell = WriteOnlyCell(self.ws, value=value)
            cell.data_type = "s"
            cell.font = HEADER_FONT
            cell.fill = HEADER_FILL
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cells.append(cell)
        self.ws.append(cells)

    def append(self, values, *, coordinate_columns=(), duration_columns=()):
        self.count += 1
        if self.count > MAX_DATA_ROWS:
            raise HTTPException(status_code=413, detail="The export exceeds Excel's row limit. Narrow the filters and try again.")
        cells = []
        for index, value in enumerate(values):
            if isinstance(value, str):
                value = ILLEGAL_CHARACTERS_RE.sub("", value)
                if len(value) > 32767:
                    raise HTTPException(status_code=413, detail="A response exceeds Excel's cell length limit.")
                # Mark every source string as text so Excel never interprets answers as formulas.
                cell = WriteOnlyCell(self.ws, value=value)
                cell.data_type = "s"
            else:
                cell = WriteOnlyCell(self.ws, value=value)
            cell.font = BODY_FONT
            cell.alignment = Alignment(vertical="top", wrap_text=isinstance(value, str) and (len(value) > 45 or "\n" in value))
            if self.count % 2 == 0:
                cell.fill = ALT_FILL
            if isinstance(value, datetime):
                cell.number_format = DATE_FORMAT
            elif index in coordinate_columns and value is not None:
                cell.number_format = "0.0000000"
            elif index in duration_columns and value is not None:
                cell.number_format = "[h]:mm:ss"
            cells.append(cell)
        self.ws.append(cells)

    def finish(self):
        self.ws.auto_filter.ref = f"A1:{get_column_letter(self.columns)}{self.count + 1}"


def _legacy_response_workbook(db, **filters):
    query = filtered_responses(db, **filters)
    count = query.count()
    if count > MAX_DATA_ROWS:
        raise HTTPException(status_code=413, detail="The export exceeds Excel's row limit. Narrow the filters and try again.")

    survey_ids = query.with_entities(Response.survey_id).distinct().subquery()
    session_ids = query.filter(Response.field_session_id.is_not(None)).with_entities(Response.field_session_id).distinct().subquery()
    selected_survey = db.get(Survey, filters["survey_id"]) if filters.get("survey_id") else None
    if filters.get("survey_id") and not selected_survey:
        raise HTTPException(status_code=404, detail="Survey not found.")
    question_scope = SurveyQuestion.survey_id.in_(survey_ids.select())
    survey_scope = Survey.id.in_(survey_ids.select())
    if selected_survey:
        question_scope = or_(question_scope, SurveyQuestion.survey_id == selected_survey.id)
        survey_scope = or_(survey_scope, Survey.id == selected_survey.id)
    questions = (db.query(SurveyQuestion).filter(question_scope)
                 .order_by(SurveyQuestion.survey_id, SurveyQuestion.order_index, SurveyQuestion.id).all())
    option_rows = (db.query(SurveyOption.id, SurveyOption.option_text)
                   .join(SurveyQuestion, SurveyQuestion.id == SurveyOption.question_id)
                   .filter(question_scope).all())
    options = dict(option_rows)
    survey_names = dict(db.query(Survey.id, Survey.title).filter(survey_scope).all())
    question_headers = [f"Survey #{q.survey_id} · Q{q.id}: {q.question_text}" for q in questions]

    summary_query = (query.with_entities(Survey.id, Survey.title, Survey.category, Survey.target_area,
                    func.count(Response.id), func.min(Response.submitted_at), func.max(Response.submitted_at))
                    .group_by(Survey.id, Survey.title, Survey.category, Survey.target_area).order_by(Survey.id))
    surveyor_query = (query.with_entities(User.id, User.full_name, Survey.id, Survey.title,
                     SurveyAssignment.id, SurveyAssignment.assigned_area, func.count(Response.id))
                     .group_by(User.id, User.full_name, Survey.id, Survey.title, SurveyAssignment.id, SurveyAssignment.assigned_area)
                     .order_by(User.full_name, Survey.id, SurveyAssignment.id))
    summary_sample = summary_query.limit(50).all()
    surveyor_sample = surveyor_query.limit(50).all()

    sample = query.order_by(Response.id).limit(25).all()
    sample_names = dict(db.query(User.id, User.full_name).filter(User.id.in_({r.surveyor_id for r in sample})).all()) if sample else {}
    sample_ids = {r.assignment_id for r in sample if r.assignment_id is not None}
    sample_areas = dict(db.query(SurveyAssignment.id, SurveyAssignment.assigned_area).filter(SurveyAssignment.id.in_(sample_ids)).all()) if sample_ids else {}
    response_samples = [(r.id, r.survey_id, survey_names.get(r.survey_id), r.survey_version, r.surveyor_id, sample_names.get(r.surveyor_id),
                         r.assignment_id, sample_areas.get(r.assignment_id), r.field_session_id, local_datetime(r.submitted_at),
                         local_datetime(r.capture_timestamp), r.location_description, r.photo_path) for r in sample]

    workbook = Workbook(write_only=True)
    summary = SheetWriter(workbook, "Survey Summary", ["Survey ID", "Survey title", "Category", "Target area", "Total responses", "First response (IST)", "Last response (IST)"], summary_sample)
    response_sheet = SheetWriter(workbook, "Responses", ["Response Number", "Survey ID", "Survey title", "Survey version", "Surveyor ID", "Surveyor name", "Assignment ID", "Assigned area", "Field session number", "Submitted at (IST)", "Captured at (IST)", "Location description", "Photo path"] + question_headers,
                                 response_samples)
    surveyors = SheetWriter(workbook, "Surveyor Details", ["Surveyor ID", "Surveyor name", "Survey ID", "Assigned survey", "Assignment ID", "Assigned area", "Response count"], surveyor_sample)
    locations = SheetWriter(workbook, "GPS Locations", ["Response Number", "Survey ID", "Surveyor ID", "Session Number", "Latitude", "Longitude", "GPS accuracy (m)", "Captured at (IST)", "Submitted at (IST)"])
    tracking = SheetWriter(workbook, "Fieldwork Tracking", ["Session Number", "Assignment ID", "Surveyor ID", "Survey ID", "Start latitude", "Start longitude", "End latitude", "End longitude", "Start time (IST)", "End time (IST)", "Duration", "Distance (m)", "Route point time (IST)", "Route latitude", "Route longitude", "Route accuracy (m)"])
    for sid, title, category, area, total, first, last in summary_query.yield_per(500):
        summary.append([sid, title, category, area, total, local_datetime(first), local_datetime(last)])
    if selected_survey and count == 0:
        summary.append([selected_survey.id, selected_survey.title, selected_survey.category, selected_survey.target_area, 0, None, None])
    for row in surveyor_query.yield_per(500):
        surveyors.append(list(row))

    last_id = 0
    while True:
        batch = (query.options(selectinload(Response.answers)).filter(Response.id > last_id)
                 .order_by(Response.id).limit(200).all())
        if not batch:
            break
        user_ids = {r.surveyor_id for r in batch}
        assignment_ids = {r.assignment_id for r in batch if r.assignment_id is not None}
        names = dict(db.query(User.id, User.full_name).filter(User.id.in_(user_ids)).all())
        areas = dict(db.query(SurveyAssignment.id, SurveyAssignment.assigned_area).filter(SurveyAssignment.id.in_(assignment_ids)).all()) if assignment_ids else {}
        session_ids_in_batch = {r.field_session_id for r in batch if r.field_session_id is not None}
        session_numbers = dict(db.query(FieldSession.id, FieldSession.session_number).filter(FieldSession.id.in_(session_ids_in_batch)).all()) if session_ids_in_batch else {}
        for response in batch:
            answers = {answer.question_id: answer_value(answer, options) for answer in response.answers}
            values = [answers.get(q.id) if q.survey_id == response.survey_id else None for q in questions]
            response_sheet.append([response.response_number, response.survey_id, survey_names.get(response.survey_id), response.survey_version,
                                   response.surveyor_id, names.get(response.surveyor_id), response.assignment_id, areas.get(response.assignment_id),
                                   session_numbers.get(response.field_session_id), local_datetime(response.submitted_at), local_datetime(response.capture_timestamp),
                                   response.location_description, response.photo_path] + values)
            locations.append([response.response_number, response.survey_id, response.surveyor_id, session_numbers.get(response.field_session_id),
                              response.visit_latitude, response.visit_longitude, response.visit_accuracy,
                              local_datetime(response.capture_timestamp), local_datetime(response.submitted_at)], coordinate_columns=(4, 5))
        last_id = batch[-1].id
        db.expunge_all()

    sessions = (db.query(FieldSession, SurveyAssignment.survey_id).join(SurveyAssignment, SurveyAssignment.id == FieldSession.assignment_id)
                .filter(FieldSession.id.in_(session_ids.select())).order_by(FieldSession.id).all())
    session_map = {session.id: (session, survey_id) for session, survey_id in sessions}
    point_query = (db.query(SessionLocationPoint).filter(SessionLocationPoint.session_id.in_(session_ids.select()))
                   .order_by(SessionLocationPoint.session_id, SessionLocationPoint.recorded_at, SessionLocationPoint.id))
    distances = defaultdict(float)
    point_counts = defaultdict(int)
    previous = None
    for point in point_query.yield_per(1000):
        point_counts[point.session_id] += 1
        if previous is not None and previous.session_id == point.session_id:
            distances[point.session_id] += distance_m(previous, point)
        previous = point
    seen = set()
    def append_tracking(session, survey_id, point):
        duration = as_utc(session.ended_at) - as_utc(session.started_at) if session.ended_at else None
        tracking.append([session.session_number, session.assignment_id, session.surveyor_id, survey_id,
                         session.start_latitude, session.start_longitude, session.end_latitude, session.end_longitude,
                         local_datetime(session.started_at), local_datetime(session.ended_at), duration,
                         round(distances[session.id], 1) if point_counts[session.id] >= 2 else None, local_datetime(point.recorded_at) if point else None,
                         point.latitude if point else None, point.longitude if point else None, point.accuracy if point else None],
                        coordinate_columns=(4, 5, 6, 7, 13, 14), duration_columns=(10,))
    for point in point_query.yield_per(1000):
        entry = session_map.get(point.session_id)
        if entry:
            seen.add(point.session_id)
            append_tracking(*entry, point)
    for session, survey_id in sessions:
        if session.id not in seen:
            append_tracking(session, survey_id, None)

    for sheet in (summary, response_sheet, surveyors, locations, tracking):
        sheet.finish()
    file = SpooledTemporaryFile(max_size=8 * 1024 * 1024, mode="w+b")
    try:
        workbook.save(file)
        file.seek(0)
        return file
    except Exception:
        file.close()
        raise


def build_response_workbook(db, **filters):
    """Export one row per response, combining identical questions across surveys."""
    query = filtered_responses(db, **filters)
    if query.count() > MAX_DATA_ROWS:
        raise HTTPException(status_code=413, detail="The export exceeds Excel's row limit. Narrow the filters and try again.")
    selected_survey = db.get(Survey, filters["survey_id"]) if filters.get("survey_id") else None
    if filters.get("survey_id") and not selected_survey:
        raise HTTPException(status_code=404, detail="Survey not found.")
    survey_ids = query.with_entities(Response.survey_id).distinct().subquery()
    scope = SurveyQuestion.survey_id.in_(survey_ids.select())
    if selected_survey:
        scope = or_(scope, SurveyQuestion.survey_id == selected_survey.id)
    questions = (db.query(SurveyQuestion).filter(scope)
                 .order_by(SurveyQuestion.survey_id, SurveyQuestion.order_index, SurveyQuestion.id).all())
    # Repeated wording in different surveys represents the same export column.
    # Repeated wording within one survey remains distinct so answers are never lost.
    headers, question_indexes, positions = [], {}, {}
    per_survey = defaultdict(lambda: defaultdict(int))
    for question in questions:
        label = " ".join((question.question_text or "").split()) or f"Question {question.id}"
        if re.search(r"\b(passwords?|passcodes?|otp|otps|one[ -]?time (?:passwords?|codes?))\b", label, re.IGNORECASE):
            continue
        normalized = label.casefold()
        per_survey[question.survey_id][normalized] += 1
        occurrence = per_survey[question.survey_id][normalized]
        key = (normalized, occurrence)
        if key not in positions:
            positions[key] = len(headers)
            headers.append(label if occurrence == 1 else f"{label} ({occurrence})")
        question_indexes[question.id] = positions[key]
    options = dict(db.query(SurveyOption.id, SurveyOption.option_text)
                   .join(SurveyQuestion, SurveyQuestion.id == SurveyOption.question_id).filter(scope).all())
    survey_names = dict(db.query(Survey.id, Survey.title).filter(Survey.id.in_(survey_ids.select())).all())
    sample = query.order_by(Response.id).limit(25).all()
    sample_names = dict(db.query(User.id, User.full_name).filter(User.id.in_({r.surveyor_id for r in sample})).all()) if sample else {}
    assignment_ids = {r.assignment_id for r in sample if r.assignment_id is not None}
    sample_areas = dict(db.query(SurveyAssignment.id, SurveyAssignment.assigned_area).filter(SurveyAssignment.id.in_(assignment_ids)).all()) if assignment_ids else {}
    samples = [(r.response_number, survey_names.get(r.survey_id), sample_names.get(r.surveyor_id),
                r.location_description or sample_areas.get(r.assignment_id), local_datetime(r.submitted_at),
                r.visit_latitude, r.visit_longitude) for r in sample]
    workbook = Workbook(write_only=True)
    sheet = SheetWriter(workbook, " Survey Responses", ["Response Number", "Survey Title", "Surveyor Name", "Village/Location",
                        "Submission Date & Time (IST)", "GPS Latitude", "GPS Longitude"] + headers, samples)
    last_id = 0
    while True:
        batch = (query.options(selectinload(Response.answers)).filter(Response.id > last_id)
                 .order_by(Response.id).limit(200).all())
        if not batch:
            break
        names = dict(db.query(User.id, User.full_name).filter(User.id.in_({r.surveyor_id for r in batch})).all())
        ids = {r.assignment_id for r in batch if r.assignment_id is not None}
        areas = dict(db.query(SurveyAssignment.id, SurveyAssignment.assigned_area).filter(SurveyAssignment.id.in_(ids)).all()) if ids else {}
        for response in batch:
            values = [None] * len(headers)
            for answer in response.answers:
                if answer.question_id in question_indexes:
                    values[question_indexes[answer.question_id]] = answer_value(answer, options)
            sheet.append([response.response_number, survey_names.get(response.survey_id), names.get(response.surveyor_id),
                          response.location_description or areas.get(response.assignment_id), local_datetime(response.submitted_at),
                          response.visit_latitude, response.visit_longitude] + values, coordinate_columns=(5, 6))
        last_id = batch[-1].id
        db.expunge_all()
    sheet.finish()
    file = SpooledTemporaryFile(max_size=8 * 1024 * 1024, mode="w+b")
    try:
        workbook.save(file)
        file.seek(0)
        return file
    except Exception:
        file.close()
        raise


def build_survey_workbook(db, survey_ids=None, **filters):
    """Create an individually filtered worksheet for each selected survey."""
    base_survey = filters.pop("survey_id", None)
    ids = list(dict.fromkeys(survey_ids or ([base_survey] if base_survey else [])))
    if base_survey and ids and any(sid != base_survey for sid in ids):
        raise HTTPException(status_code=422, detail="Selected surveys must match the active survey filter.")
    if not ids:
        ids = [row[0] for row in filtered_responses(db, **filters).with_entities(Response.survey_id).distinct().order_by(Response.survey_id).all()]
    surveys = db.query(Survey.id, Survey.title).filter(Survey.id.in_(ids)).all() if ids else []
    names = dict(surveys)
    if len(names) != len(ids):
        raise HTTPException(status_code=404, detail="A selected survey was not found.")
    workbook = Workbook(write_only=True)
    used_names = set()
    if not ids:
        sheet = SheetWriter(workbook, "Survey Responses", ["Response Number", "Survey Title", "Surveyor Name", "Village/Location", "Submission Date & Time (IST)", "GPS Latitude", "GPS Longitude"])
        sheet.finish()
    for sid in ids:
        title = re.sub(r"[\\/*?:\[\]\x00-\x1f]", " ", names[sid]).strip().strip("'") or f"Survey {sid}"
        title = title[:31]
        candidate, suffix = title, 1
        while candidate.casefold() in used_names:
            suffix += 1
            ending = f" ({suffix})"
            candidate = title[:31-len(ending)] + ending
        used_names.add(candidate.casefold())
        query = filtered_responses(db, survey_id=sid, **filters)
        if query.count() > MAX_DATA_ROWS:
            raise HTTPException(status_code=413, detail="The export exceeds Excel's row limit. Narrow the filters and try again.")
        questions = (db.query(SurveyQuestion).filter_by(survey_id=sid).order_by(SurveyQuestion.order_index, SurveyQuestion.id).all())
        headers, indexes, seen = [], {}, defaultdict(int)
        for question in questions:
            label = " ".join((question.question_text or "").split()) or f"Question {question.id}"
            if re.search(r"\b(passwords?|passcodes?|otp|otps|one[ -]?time (?:passwords?|codes?))\b", label, re.IGNORECASE):
                continue
            seen[label.casefold()] += 1
            indexes[question.id] = len(headers)
            headers.append(label if seen[label.casefold()] == 1 else f"{label} ({seen[label.casefold()]})")
        options = dict(db.query(SurveyOption.id, SurveyOption.option_text).join(SurveyQuestion, SurveyQuestion.id == SurveyOption.question_id).filter(SurveyQuestion.survey_id == sid).all())
        sample = query.order_by(Response.id).limit(25).all()
        sample_names = dict(db.query(User.id, User.full_name).filter(User.id.in_({r.surveyor_id for r in sample})).all()) if sample else {}
        sample_ids = {r.assignment_id for r in sample if r.assignment_id is not None}
        sample_areas = dict(db.query(SurveyAssignment.id, SurveyAssignment.assigned_area).filter(SurveyAssignment.id.in_(sample_ids)).all()) if sample_ids else {}
        samples = [(r.id, names[sid], sample_names.get(r.surveyor_id), r.location_description or sample_areas.get(r.assignment_id), local_datetime(r.submitted_at), r.visit_latitude, r.visit_longitude) for r in sample]
        sheet = SheetWriter(workbook, candidate, ["Response Number", "Survey Title", "Surveyor Name", "Village/Location", "Submission Date & Time (IST)", "GPS Latitude", "GPS Longitude"] + headers, samples)
        last_id = 0
        while True:
            batch = query.options(selectinload(Response.answers)).filter(Response.id > last_id).order_by(Response.id).limit(200).all()
            if not batch:
                break
            surveyors = dict(db.query(User.id, User.full_name).filter(User.id.in_({r.surveyor_id for r in batch})).all())
            assignment_ids = {r.assignment_id for r in batch if r.assignment_id is not None}
            areas = dict(db.query(SurveyAssignment.id, SurveyAssignment.assigned_area).filter(SurveyAssignment.id.in_(assignment_ids)).all()) if assignment_ids else {}
            numbers = response_numbers(db, batch)
            for response in batch:
                answers = [None] * len(headers)
                for answer in response.answers:
                    if answer.question_id in indexes:
                        answers[indexes[answer.question_id]] = answer_value(answer, options)
                sheet.append([numbers[response.id], names[sid], surveyors.get(response.surveyor_id), response.location_description or areas.get(response.assignment_id), local_datetime(response.submitted_at), response.visit_latitude, response.visit_longitude] + answers, coordinate_columns=(5, 6))
            last_id = batch[-1].id
            db.expunge_all()
        sheet.finish()
    file = SpooledTemporaryFile(max_size=8 * 1024 * 1024, mode="w+b")
    try:
        workbook.save(file)
        file.seek(0)
        return file
    except Exception:
        file.close()
        raise
