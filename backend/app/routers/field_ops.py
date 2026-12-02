from datetime import datetime, timezone
import json
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.time_utils import as_utc
from app.core.deps import require_admin, require_approved_surveyor
from app.models.assignment import AssignmentStatus, SurveyAssignment
from app.models.question import QuestionType, SurveyOption, SurveyQuestion
from app.models.response import FieldSession, Response, ResponseAnswer, SessionLocationPoint
from app.models.survey import Survey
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
def start_field_session(
    payload: FieldSessionCreate,
    surveyor: User = Depends(require_approved_surveyor),
    db: Session = Depends(get_db),
):
    assignment = db.query(SurveyAssignment).filter(
        SurveyAssignment.id == payload.assignment_id,
        SurveyAssignment.surveyor_id == surveyor.id,
    ).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found.")
    if assignment.status in (AssignmentStatus.CANCELLED, AssignmentStatus.COMPLETED):
        raise HTTPException(status_code=400, detail=f"Cannot start session for a {assignment.status.value} assignment.")

    # End any stale active sessions for this assignment
    db.query(FieldSession).filter(
        FieldSession.assignment_id == payload.assignment_id,
        FieldSession.surveyor_id == surveyor.id,
        FieldSession.is_active == True,
    ).update({"is_active": False, "ended_at": datetime.now(timezone.utc)})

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
    db.commit()
    db.refresh(session)

    log_activity(db, actor_id=surveyor.id, action="field_session_started",
                 entity_type="field_session", entity_id=session.id,
                 description=f"{surveyor.full_name} started a field session for assignment #{payload.assignment_id}.")
    return FieldSessionRead.model_validate(session)


@surveyor_router.post("/field-sessions/{session_id}/end", response_model=FieldSessionRead)
def end_field_session(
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
    return FieldSessionRead.model_validate(session)


@surveyor_router.post("/field-sessions/{session_id}/location", response_model=MessageResponse)
def record_location(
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

    db.add(SessionLocationPoint(
        session_id=session_id,
        latitude=point.latitude,
        longitude=point.longitude,
        accuracy=point.accuracy,
    ))
    db.commit()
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


# ─── Responses ───────────────────────────────────────────────────────────────

@surveyor_router.post("/responses/{survey_id}", response_model=ResponseRead, status_code=201)
def submit_response(
    survey_id: int,
    payload: ResponseSubmit,
    surveyor: User = Depends(require_approved_surveyor),
    db: Session = Depends(get_db),
):
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found.")

    # Duplicate prevention if sync_id provided
    if payload.sync_id:
        existing = db.query(Response).filter(Response.sync_id == payload.sync_id).first()
        if existing:
            return _build_response_read(existing, surveyor.full_name, db)

    # Validate assignment ownership
    if payload.assignment_id:
        assignment = db.query(SurveyAssignment).filter(
            SurveyAssignment.id == payload.assignment_id,
            SurveyAssignment.surveyor_id == surveyor.id,
        ).first()
        if not assignment:
            raise HTTPException(status_code=404, detail="Assignment not found.")
        if assignment.status == AssignmentStatus.CANCELLED:
            raise HTTPException(status_code=400, detail="Assignment is cancelled.")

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
    return ResponseListResponse(
        items=[_build_response_read(r, surveyor.full_name, db) for r in items],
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


def _build_response_read(r: Response, surveyor_name: str, db: Session) -> ResponseRead:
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

@admin_router.get("/responses/grouped-by-survey", response_model=SurveyResponseGroupListResponse)
def admin_list_responses_grouped_by_survey(
    survey_id: Optional[int] = Query(None),
    surveyor_id: Optional[int] = Query(None),
    search: Optional[str] = Query(None),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = db.query(Response)
    if survey_id:
        query = query.filter(Response.survey_id == survey_id)
    if surveyor_id:
        query = query.filter(Response.surveyor_id == surveyor_id)

    rows = query.order_by(Response.submitted_at.desc()).all()
    survey_ids = {r.survey_id for r in rows}
    surveyor_ids = {r.surveyor_id for r in rows}

    surveys_map = (
        {s.id: s for s in db.query(Survey).filter(Survey.id.in_(survey_ids)).all()}
        if survey_ids
        else {}
    )
    users_map = (
        {u.id: u.full_name for u in db.query(User).filter(User.id.in_(surveyor_ids)).all()}
        if surveyor_ids
        else {}
    )

    grouped: dict[tuple[int, int], dict] = {}
    for r in rows:
        sid = r.survey_id
        uid = r.surveyor_id
        key = (sid, uid)
        survey_obj = surveys_map.get(sid)
        survey_title = survey_obj.title if survey_obj else f"Survey #{sid}"
        surveyor_name = users_map.get(uid, f"Surveyor #{uid}")
        if key not in grouped:
            grouped[key] = {
                "survey_id": sid,
                "survey_title": survey_title,
                "surveyor_id": uid,
                "surveyor_name": surveyor_name,
                "surveyors": [surveyor_name],
                "total_responses": 0,
                "latest_submitted_at": r.submitted_at,
            }
        grp = grouped[key]
        grp["total_responses"] += 1
        if r.submitted_at > grp["latest_submitted_at"]:
            grp["latest_submitted_at"] = r.submitted_at

    items_all = list(grouped.values())
    if search and search.strip():
        q = search.strip().lower()
        items_all = [
            item
            for item in items_all
            if q in str(item["survey_id"])
            or q in item["survey_title"].lower()
            or q in item["surveyor_name"].lower()
        ]

    items_all.sort(key=lambda x: x["latest_submitted_at"], reverse=True)
    total = len(items_all)

    return SurveyResponseGroupListResponse(
        items=[SurveyResponseGroupRead(**item) for item in items_all],
        total=total,
        page=1,
        page_size=max(total, 1),
    )


@admin_router.get("/responses", response_model=ResponseListResponse)
def admin_list_responses(
    survey_id: Optional[int] = Query(None),
    surveyor_id: Optional[int] = Query(None),
    assignment_id: Optional[int] = Query(None),
    all_rows: bool = Query(False, alias="all"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=5000),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = db.query(Response)
    if survey_id:
        query = query.filter(Response.survey_id == survey_id)
    if surveyor_id:
        query = query.filter(Response.surveyor_id == surveyor_id)
    if assignment_id:
        query = query.filter(Response.assignment_id == assignment_id)

    total = query.count()
    ordered = query.order_by(Response.submitted_at.desc(), Response.id.desc())
    items = ordered.all() if all_rows else ordered.offset((page - 1) * page_size).limit(page_size).all()

    result = []
    for r in items:
        surveyor = db.query(User).filter(User.id == r.surveyor_id).first()
        result.append(_build_response_read(r, surveyor.full_name if surveyor else "Unknown", db))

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
