from datetime import date, datetime, timezone
import json
import logging
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.core.database import get_db
from app.core.time_utils import as_utc
from app.core.deps import require_admin, require_approved_surveyor
from app.models.assignment import AssignmentStatus, SurveyAssignment
from app.models.question import QuestionType, SurveyOption, SurveyQuestion
from app.models.response import FieldSession, Response, ResponseAnswer, SessionLocationPoint
from app.models.survey import Survey, SurveyStatus
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.response import (
    AnswerRead,
    FieldSessionCreate,
    FieldSessionRead,
    LocationPoint,
    ResponseListResponse,
    ResponseRead,
    ResponseSubmit,
    SurveyResponseGroupListResponse,
    SurveyResponseGroupRead,
)
from app.services.activity_service import log_activity
from app.services.file_service import ALLOWED_IMAGE_EXTENSIONS, save_uploaded_file
from app.services.gps_service import save_location, session_details
from app.services.ws_manager import ws_manager
from app.services.response_filters import filtered_responses
from app.services.excel_export import build_survey_workbook
from app.services.response_numbers import response_numbers
from app.core.time_utils import IST

logger = logging.getLogger(__name__)

surveyor_router = APIRouter(prefix="/surveyor", tags=["Field Operations"])
admin_router = APIRouter(prefix="/admin", tags=["Admin Responses"])


# ─── Survey preview with questions (for surveyor) ───────────────────────────

@surveyor_router.get("/surveys/{survey_id}/questions")
def get_survey_questions_for_surveyor(
    survey_id: int,
    surveyor: User = Depends(require_approved_surveyor),
    db: Session = Depends(get_db),
):
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found.")
    if survey.status != SurveyStatus.PUBLISHED and not db.query(SurveyAssignment.id).filter(SurveyAssignment.survey_id == survey_id, SurveyAssignment.surveyor_id == surveyor.id, SurveyAssignment.status != AssignmentStatus.CANCELLED).first():
        raise HTTPException(status_code=404, detail="Survey not found.")
    questions = (
        db.query(SurveyQuestion)
        .filter(SurveyQuestion.survey_id == survey_id)
        .order_by(SurveyQuestion.order_index)
        .all()
    )
    from app.schemas.question import QuestionRead, SurveyWithQuestionsRead
    return SurveyWithQuestionsRead(
        id=survey.id,
        title=survey.title,
        description=survey.description,
        instructions=survey.instructions,
        category=survey.category,
        target_area=survey.target_area,
        status=survey.status.value,
        version=survey.version,
        created_by=survey.created_by,
        published_at=survey.published_at,
        created_at=survey.created_at,
        updated_at=survey.updated_at,
        questions=[QuestionRead.model_validate(q) for q in questions],
    )


# ─── Field Sessions ──────────────────────────────────────────────────────────

@surveyor_router.post("/field-sessions", response_model=FieldSessionRead, status_code=201)
async def start_field_session(
    payload: FieldSessionCreate,
    surveyor: User = Depends(require_approved_surveyor),
    db: Session = Depends(get_db),
):
    assignment = db.query(SurveyAssignment).filter(
        SurveyAssignment.id == payload.assignment_id,
        SurveyAssignment.surveyor_id == surveyor.id,
    ).with_for_update().first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found.")
    if assignment.status in (AssignmentStatus.CANCELLED, AssignmentStatus.COMPLETED):
        raise HTTPException(status_code=400, detail=f"Cannot start session for a {assignment.status.value} assignment.")

    existing = db.query(FieldSession).filter(
        FieldSession.assignment_id == payload.assignment_id,
        FieldSession.surveyor_id == surveyor.id,
        FieldSession.is_active == True,
    ).first()
    if existing:
        return FieldSessionRead.model_validate(existing)

    session = FieldSession(
        assignment_id=payload.assignment_id,
        surveyor_id=surveyor.id,
        start_latitude=payload.start_latitude,
        start_longitude=payload.start_longitude,
        is_active=True,
    )
    if assignment.status == AssignmentStatus.NOT_STARTED or assignment.status == AssignmentStatus.SCHEDULED:
        assignment.status = AssignmentStatus.IN_PROGRESS

    db.add(session)
    db.flush()
    db.add(SessionLocationPoint(session_id=session.id, latitude=payload.start_latitude, longitude=payload.start_longitude, accuracy=payload.start_accuracy))
    db.commit()
    db.refresh(session)

    log_activity(db, actor_id=surveyor.id, action="field_session_started",
                 entity_type="field_session", entity_id=session.id,
                 description=f"{surveyor.full_name} started a field session for assignment #{payload.assignment_id}.")
    await ws_manager.broadcast_location({"event": "session_changed", "session_id": session.id})
    return FieldSessionRead.model_validate(session)


@surveyor_router.post("/field-sessions/{session_id}/end", response_model=FieldSessionRead)
async def end_field_session(
    session_id: int,
    location: Optional[LocationPoint] = None,
    surveyor: User = Depends(require_approved_surveyor),
    db: Session = Depends(get_db),
):
    session = db.query(FieldSession).filter(
        FieldSession.id == session_id,
        FieldSession.surveyor_id == surveyor.id,
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail="Field session not found.")

    if not session.is_active:
        return FieldSessionRead.model_validate(session)
    if not location:
        raise HTTPException(status_code=422, detail="A final GPS location is required to end fieldwork.")
    save_location(db, session, location)

    session.is_active = False
    session.ended_at = datetime.now(timezone.utc)
    if location:
        session.end_latitude = location.latitude
        session.end_longitude = location.longitude

    db.commit()
    db.refresh(session)
    log_activity(db, actor_id=surveyor.id, action="field_session_ended",
                 entity_type="field_session", entity_id=session.id,
                 description=f"{surveyor.full_name} ended field session #{session.id}.")
    await ws_manager.broadcast_location({"event": "session_changed", "session_id": session.id})
    return FieldSessionRead.model_validate(session)


@surveyor_router.post("/field-sessions/{session_id}/location", response_model=MessageResponse)
async def record_location(
    session_id: int,
    point: LocationPoint,
    surveyor: User = Depends(require_approved_surveyor),
    db: Session = Depends(get_db),
):
    session = db.query(FieldSession).filter(
        FieldSession.id == session_id,
        FieldSession.surveyor_id == surveyor.id,
        FieldSession.is_active == True,
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail="Active field session not found.")

    saved, created = save_location(db, session, point)
    if created:
        await ws_manager.broadcast_location({"event": "location_update", "session_id": session_id})
    return MessageResponse(message="Location recorded.")


@surveyor_router.get("/field-sessions", response_model=list)
def list_my_sessions(
    assignment_id: Optional[int] = Query(None),
    surveyor: User = Depends(require_approved_surveyor),
    db: Session = Depends(get_db),
):
    query = db.query(FieldSession).filter(FieldSession.surveyor_id == surveyor.id)
    if assignment_id:
        query = query.filter(FieldSession.assignment_id == assignment_id)
    sessions = query.order_by(FieldSession.started_at.desc()).limit(50).all()
    return [FieldSessionRead.model_validate(s) for s in sessions]


@surveyor_router.get("/field-sessions/history")
def get_my_fieldwork_history(surveyor: User = Depends(require_approved_surveyor), db: Session = Depends(get_db)):
    sessions = (db.query(FieldSession).filter(FieldSession.surveyor_id == surveyor.id, FieldSession.is_active == False)
                .order_by(FieldSession.started_at.desc()).all())
    return [session_details(db, session) for session in sessions]


@surveyor_router.get("/field-sessions/{session_id}/details")
def get_my_session_details(session_id: int, surveyor: User = Depends(require_approved_surveyor), db: Session = Depends(get_db)):
    session = db.query(FieldSession).filter(FieldSession.id == session_id, FieldSession.surveyor_id == surveyor.id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Field session not found.")
    return session_details(db, session)


# ─── Responses ───────────────────────────────────────────────────────────────

@surveyor_router.post("/responses/{survey_id}", response_model=ResponseRead, status_code=201)
async def submit_response(
    survey_id: int,
    payload: ResponseSubmit,
    surveyor: User = Depends(require_approved_surveyor),
    db: Session = Depends(get_db),
):
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found.")

    if not payload.assignment_id or not payload.field_session_id:
        raise HTTPException(status_code=422, detail="An assigned field session is required for a survey response.")

    # Duplicate prevention if sync_id provided
    if payload.sync_id:
        existing = db.query(Response).filter(Response.sync_id == payload.sync_id).first()
        if existing:
            if existing.surveyor_id != surveyor.id or existing.survey_id != survey_id:
                raise HTTPException(status_code=409, detail="Response identifier already in use.")
            return _build_response_read(existing, surveyor.full_name, db)

    # Validate assignment ownership
    if payload.assignment_id:
        assignment = db.query(SurveyAssignment).filter(
            SurveyAssignment.id == payload.assignment_id,
            SurveyAssignment.surveyor_id == surveyor.id,
        ).first()
        if not assignment:
            raise HTTPException(status_code=404, detail="Assignment not found.")
        if assignment.survey_id != survey_id:
            raise HTTPException(status_code=400, detail="Survey does not match the assignment.")
        if assignment.status == AssignmentStatus.CANCELLED:
            raise HTTPException(status_code=400, detail="Assignment is cancelled.")

    if payload.field_session_id:
        session = db.query(FieldSession).filter(
            FieldSession.id == payload.field_session_id,
            FieldSession.surveyor_id == surveyor.id,
            FieldSession.assignment_id == payload.assignment_id,
        ).first()
        if not session:
            raise HTTPException(status_code=404, detail="Field session not found for this assignment.")

    response = Response(
        survey_id=survey_id,
        survey_version=survey.version,
        assignment_id=payload.assignment_id,
        surveyor_id=surveyor.id,
        field_session_id=payload.field_session_id,
        visit_latitude=payload.visit_latitude,
        visit_longitude=payload.visit_longitude,
        visit_accuracy=payload.visit_accuracy,
        location_description=payload.location_description,
        capture_timestamp=as_utc(payload.capture_timestamp),
        sync_id=payload.sync_id,
    )
    db.add(response)
    db.flush()

    for ans in payload.answers:
        question = db.query(SurveyQuestion).filter(
            SurveyQuestion.id == ans.question_id,
            SurveyQuestion.survey_id == survey_id,
        ).first()
        if not question:
            continue

        cleaned_text = ans.answer_text.strip() if isinstance(ans.answer_text, str) and ans.answer_text.strip() else None
        has_actual_answer = (
            cleaned_text is not None
            or (ans.selected_option_ids is not None and len(ans.selected_option_ids) > 0)
            or ans.number_value is not None
            or ans.boolean_value is not None
            or ans.rating_value is not None
        )
        is_skipped = bool(ans.is_skipped) or not has_actual_answer

        db.add(ResponseAnswer(
            response_id=response.id,
            question_id=ans.question_id,
            answer_text=None if is_skipped else cleaned_text,
            selected_option_ids=None if is_skipped else (json.dumps(ans.selected_option_ids) if ans.selected_option_ids else None),
            number_value=None if is_skipped else ans.number_value,
            boolean_value=None if is_skipped else ans.boolean_value,
            rating_value=None if is_skipped else ans.rating_value,
            is_skipped=is_skipped,
        ))

    # Update field session response count
    if payload.field_session_id:
        db.query(FieldSession).filter(
            FieldSession.id == payload.field_session_id
        ).update({"response_count": FieldSession.response_count + 1})

    db.commit()
    db.refresh(response)

    log_activity(db, actor_id=surveyor.id, action="response_submitted",
                 entity_type="response", entity_id=response.id,
                 description=f"{surveyor.full_name} submitted response for survey #{survey_id}.")

    if response.field_session_id:
        await ws_manager.broadcast_location({"event": "session_changed", "session_id": response.field_session_id})

    return _build_response_read(response, surveyor.full_name, db)


@surveyor_router.get("/responses", response_model=ResponseListResponse)
def get_my_responses(
    assignment_id: Optional[int] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    surveyor: User = Depends(require_approved_surveyor),
    db: Session = Depends(get_db),
):
    query = db.query(Response).filter(Response.surveyor_id == surveyor.id)
    if assignment_id:
        query = query.filter(Response.assignment_id == assignment_id)
    total = query.count()
    items = query.order_by(Response.submitted_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    numbers = response_numbers(db, items)
    return ResponseListResponse(
        items=[_build_response_read(r, surveyor.full_name, db, numbers.get(r.id)) for r in items],
        total=total, page=page, page_size=page_size,
    )


def _resolve_option_texts(selected_option_ids_json: Optional[str], option_map: dict[int, str]) -> list[str]:
    if not selected_option_ids_json:
        return []
    try:
        ids = json.loads(selected_option_ids_json)
        return [option_map[oid] for oid in ids if oid in option_map]
    except Exception:
        return []


def _build_response_read(r: Response, surveyor_name: str, db: Session, number: Optional[int] = None) -> ResponseRead:
    survey = db.query(Survey).filter(Survey.id == r.survey_id).first()
    questions = (
        db.query(SurveyQuestion)
        .filter(SurveyQuestion.survey_id == r.survey_id)
        .order_by(SurveyQuestion.order_index.asc())
        .all()
    )
    q_ids = [q.id for q in questions]
    option_map = {}
    if q_ids:
        for opt in db.query(SurveyOption).filter(SurveyOption.question_id.in_(q_ids)).all():
            option_map[opt.id] = opt.option_text

    answer_by_q = {a.question_id: a for a in r.answers}
    answers_out = []
    for q in questions:
        a = answer_by_q.get(q.id)
        if a:
            answers_out.append(AnswerRead(
                id=a.id,
                question_id=q.id,
                question_text=q.question_text,
                question_type=q.question_type.value,
                answer_text=a.answer_text,
                selected_option_ids=a.selected_option_ids,
                selected_option_texts=_resolve_option_texts(a.selected_option_ids, option_map),
                number_value=a.number_value,
                boolean_value=a.boolean_value,
                rating_value=a.rating_value,
                is_skipped=a.is_skipped,
            ))
        else:
            answers_out.append(AnswerRead(
                id=0,
                question_id=q.id,
                question_text=q.question_text,
                question_type=q.question_type.value,
                is_skipped=True,
            ))

    return ResponseRead(
        id=r.id,
        response_number=number if number is not None else response_numbers(db, [r]).get(r.id),
        survey_id=r.survey_id,
        survey_title=survey.title if survey else f"Survey #{r.survey_id}",
        survey_version=r.survey_version,
        assignment_id=r.assignment_id,
        surveyor_id=r.surveyor_id,
        surveyor_name=surveyor_name,
        field_session_id=r.field_session_id,
        visit_latitude=r.visit_latitude,
        visit_longitude=r.visit_longitude,
        visit_accuracy=r.visit_accuracy,
        location_description=r.location_description,
        capture_timestamp=r.capture_timestamp,
        submitted_at=r.submitted_at,
        sync_id=r.sync_id,
        answers=answers_out,
    )


# ─── Admin response management ───────────────────────────────────────────────

@admin_router.get("/responses/export.xlsx")
def export_responses_excel(
    survey_id: Optional[int] = Query(None, gt=0),
    survey_ids: Optional[list[int]] = Query(None),
    surveyor_id: Optional[int] = Query(None, gt=0),
    search: Optional[str] = Query(None, max_length=255),
    district: Optional[str] = Query(None, max_length=255),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    try:
        workbook = build_survey_workbook(db, survey_ids=survey_ids, survey_id=survey_id, surveyor_id=surveyor_id,
                                            search=search, district=district, date_from=date_from, date_to=date_to)
    except HTTPException:
        raise
    except Exception:
        logger.exception("Excel export failed for admin %s", admin.id)
        raise HTTPException(status_code=500, detail="Unable to generate the Excel export. Please try again or narrow the filters.")

    def stream():
        try:
            while chunk := workbook.read(64 * 1024):
                yield chunk
        finally:
            workbook.close()

    filename = f"SurveySense_Responses_{datetime.now(IST):%Y-%m-%d}.xlsx"
    return StreamingResponse(stream(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"})

@admin_router.get("/responses/grouped-by-survey", response_model=SurveyResponseGroupListResponse)
def admin_list_responses_grouped_by_survey(
    survey_id: Optional[int] = Query(None),
    surveyor_id: Optional[int] = Query(None),
    search: Optional[str] = Query(None),
    district: Optional[str] = Query(None),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = filtered_responses(db, survey_id=survey_id, surveyor_id=surveyor_id, search=search, district=district, date_from=date_from, date_to=date_to)
    rows = (query.with_entities(Response.survey_id, Survey.title, Response.surveyor_id, User.full_name,
                                func.count(Response.id), func.max(Response.submitted_at))
            .group_by(Response.survey_id, Survey.title, Response.surveyor_id, User.full_name)
            .order_by(func.max(Response.submitted_at).desc()).all())
    items_all = [SurveyResponseGroupRead(survey_id=sid, survey_title=title, surveyor_id=uid,
                 surveyor_name=name, surveyors=[name], total_responses=count, latest_submitted_at=latest)
                 for sid, title, uid, name, count, latest in rows]
    total = len(items_all)

    return SurveyResponseGroupListResponse(
        items=items_all,
        total=total,
        page=1,
        page_size=max(total, 1),
    )


@admin_router.get("/responses", response_model=ResponseListResponse)
def admin_list_responses(
    survey_id: Optional[int] = Query(None),
    surveyor_id: Optional[int] = Query(None),
    assignment_id: Optional[int] = Query(None),
    search: Optional[str] = Query(None),
    district: Optional[str] = Query(None),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    all_rows: bool = Query(False, alias="all"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=5000),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = filtered_responses(db, survey_id=survey_id, surveyor_id=surveyor_id, search=search, district=district, date_from=date_from, date_to=date_to)
    if assignment_id:
        query = query.filter(Response.assignment_id == assignment_id)

    total = query.count()
    ordered = query.order_by(Response.submitted_at.desc(), Response.id.desc())
    items = ordered.all() if all_rows else ordered.offset((page - 1) * page_size).limit(page_size).all()

    result = []
    numbers = response_numbers(db, items)
    for r in items:
        surveyor = db.query(User).filter(User.id == r.surveyor_id).first()
        result.append(_build_response_read(r, surveyor.full_name if surveyor else "Unknown", db, numbers.get(r.id)))

    return ResponseListResponse(items=result, total=total, page=page, page_size=page_size)


@admin_router.get("/responses/{response_id}", response_model=ResponseRead)
def admin_get_response(
    response_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    r = db.query(Response).filter(Response.id == response_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Response not found.")
    surveyor = db.query(User).filter(User.id == r.surveyor_id).first()
    return _build_response_read(r, surveyor.full_name if surveyor else "Unknown", db)
