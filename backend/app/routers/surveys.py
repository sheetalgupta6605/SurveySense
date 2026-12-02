from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_admin, require_approved_surveyor
from app.models.assignment import AssignmentStatus, SurveyAssignment
from app.models.question import QuestionType, SurveyOption, SurveyQuestion
from app.models.survey import Survey, SurveyStatus
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.dashboard import SurveyorDashboardStats
from app.schemas.survey import (
    SurveyCreateRequest,
    SurveyListResponse,
    SurveyRead,
    SurveyUpdateRequest,
)
from app.services.activity_service import log_activity

admin_surveys_router = APIRouter(prefix="/admin/surveys", tags=["Admin Surveys"])
surveyor_router = APIRouter(prefix="/surveyor", tags=["Surveyor"])


def _to_survey_read(survey: Survey, creator_name: Optional[str] = None) -> SurveyRead:
    return SurveyRead(
        id=survey.id,
        title=survey.title,
        description=survey.description,
        instructions=survey.instructions,
        category=survey.category,
        target_area=survey.target_area,
        status=survey.status.value,
        version=survey.version,
        created_by=survey.created_by,
        creator_name=creator_name or (survey.creator.full_name if survey.creator else None),
        published_at=survey.published_at,
        created_at=survey.created_at,
        updated_at=survey.updated_at,
    )


@admin_surveys_router.get("", response_model=SurveyListResponse)
def list_surveys(
    status_filter: Optional[str] = Query(None, alias="status"),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=100),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = db.query(Survey)
    if status_filter and status_filter != "all":
        try:
            query = query.filter(Survey.status == SurveyStatus(status_filter))
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid survey status filter.")

    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Survey.title.ilike(term),
                Survey.category.ilike(term),
                Survey.target_area.ilike(term),
            )
        )

    total = query.count()
    items = (
        query.order_by(Survey.updated_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return SurveyListResponse(
        items=[_to_survey_read(s) for s in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@admin_surveys_router.post("", response_model=SurveyRead, status_code=status.HTTP_201_CREATED)
def create_survey(
    payload: SurveyCreateRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    validated_questions = []
    if payload.questions is not None:
        if payload.publish_now and len(payload.questions) == 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Please add at least one question before publishing.",
            )
        for idx, q in enumerate(payload.questions):
            q_text = (q.question_text or "").strip()
            if not q_text:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Question {idx + 1} text is required.",
                )
            try:
                q_type = QuestionType(q.question_type)
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Invalid question_type for question {idx + 1}.",
                )
            cleaned_options = [
                (opt.option_text or "").strip()
                for opt in (q.options or [])
                if (opt.option_text or "").strip()
            ]
            if q_type in (QuestionType.SINGLE_CHOICE, QuestionType.MULTIPLE_CHOICE, QuestionType.CHECKBOX):
                if len(cleaned_options) < 2:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail=f"Question {idx + 1} requires at least 2 options.",
                    )
            validated_questions.append((q_text, q_type, q.is_required, q.min_rating, q.max_rating, cleaned_options))

    now = datetime.now(timezone.utc)
    survey = Survey(
        title=payload.title.strip(),
        description=payload.description.strip() if payload.description else None,
        instructions=payload.instructions.strip() if payload.instructions else None,
        category=payload.category.strip(),
        target_area=payload.target_area.strip(),
        status=SurveyStatus.PUBLISHED if payload.publish_now else SurveyStatus.DRAFT,
        version=1,
        created_by=admin.id,
        published_at=now if payload.publish_now else None,
    )
    db.add(survey)
    db.flush()

    for idx, (q_text, q_type, is_req, min_r, max_r, opts) in enumerate(validated_questions):
        question = SurveyQuestion(
            survey_id=survey.id,
            question_text=q_text,
            question_type=q_type,
            order_index=idx,
            is_required=is_req,
            min_rating=min_r,
            max_rating=max_r,
        )
        db.add(question)
        db.flush()
        for opt_idx, opt_text in enumerate(opts):
            db.add(SurveyOption(question_id=question.id, option_text=opt_text, order_index=opt_idx))

    db.commit()
    db.refresh(survey)

    log_activity(
        db,
        actor_id=admin.id,
        action="survey_created",
        entity_type="survey",
        entity_id=survey.id,
        description=f"Admin {admin.full_name} created survey '{survey.title}' ({survey.status.value}).",
    )
    return _to_survey_read(survey, admin.full_name)


@admin_surveys_router.get("/{survey_id}", response_model=SurveyRead)
def get_survey(
    survey_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Survey not found.")
    return _to_survey_read(survey)


@admin_surveys_router.put("/{survey_id}", response_model=SurveyRead)
def update_survey(
    survey_id: int,
    payload: SurveyUpdateRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Survey not found.")

    if payload.title is not None:
        survey.title = payload.title.strip()
    if payload.description is not None:
        survey.description = payload.description.strip()
    if payload.instructions is not None:
        survey.instructions = payload.instructions.strip()
    if payload.category is not None:
        survey.category = payload.category.strip()
    if payload.target_area is not None:
        survey.target_area = payload.target_area.strip()

    db.commit()
    db.refresh(survey)

    log_activity(
        db,
        actor_id=admin.id,
        action="survey_updated",
        entity_type="survey",
        entity_id=survey.id,
        description=f"Admin {admin.full_name} updated survey '{survey.title}'.",
    )
    return _to_survey_read(survey)


@admin_surveys_router.post("/{survey_id}/publish", response_model=SurveyRead)
def publish_survey(
    survey_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Survey not found.")

    survey.status = SurveyStatus.PUBLISHED
    survey.published_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(survey)

    log_activity(
        db,
        actor_id=admin.id,
        action="survey_published",
        entity_type="survey",
        entity_id=survey.id,
        description=f"Admin {admin.full_name} published survey '{survey.title}'.",
    )
    return _to_survey_read(survey)


@admin_surveys_router.post("/{survey_id}/draft", response_model=SurveyRead)
def save_survey_as_draft(
    survey_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Survey not found.")

    survey.status = SurveyStatus.DRAFT
    db.commit()
    db.refresh(survey)

    log_activity(
        db,
        actor_id=admin.id,
        action="survey_saved_draft",
        entity_type="survey",
        entity_id=survey.id,
        description=f"Admin {admin.full_name} moved survey '{survey.title}' to draft.",
    )
    return _to_survey_read(survey)


@admin_surveys_router.delete("/{survey_id}", response_model=MessageResponse)
def delete_draft_survey(
    survey_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Survey not found.")
    if survey.status != SurveyStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only draft surveys can be deleted.",
        )

    title = survey.title
    db.delete(survey)
    db.commit()

    log_activity(
        db,
        actor_id=admin.id,
        action="survey_deleted",
        entity_type="survey",
        entity_id=survey_id,
        description=f"Admin {admin.full_name} deleted draft survey '{title}'.",
    )
    return MessageResponse(message=f"Draft survey '{title}' deleted.")


@surveyor_router.get("/dashboard", response_model=SurveyorDashboardStats)
def get_surveyor_dashboard(
    surveyor: User = Depends(require_approved_surveyor),
    db: Session = Depends(get_db),
):
    published_surveys_count = db.query(Survey).filter(Survey.status == SurveyStatus.PUBLISHED).count()
    assigned_count = (
        db.query(SurveyAssignment).filter(SurveyAssignment.surveyor_id == surveyor.id).count()
    )
    completed_assignments_count = (
        db.query(SurveyAssignment)
        .filter(
            SurveyAssignment.surveyor_id == surveyor.id,
            SurveyAssignment.status == AssignmentStatus.COMPLETED,
        )
        .count()
    )
    return SurveyorDashboardStats(
        approval_status=surveyor.approval_status.value,
        is_email_verified=surveyor.is_email_verified,
        published_surveys_count=published_surveys_count,
        assigned_count=assigned_count,
        completed_assignments_count=completed_assignments_count,
    )


@surveyor_router.get("/surveys", response_model=SurveyListResponse)
def list_published_surveys_for_surveyor(
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=100),
    surveyor: User = Depends(require_approved_surveyor),
    db: Session = Depends(get_db),
):
    query = db.query(Survey).filter(Survey.status == SurveyStatus.PUBLISHED)
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Survey.title.ilike(term),
                Survey.category.ilike(term),
                Survey.target_area.ilike(term),
            )
        )

    total = query.count()
    items = (
        query.order_by(Survey.published_at.desc(), Survey.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return SurveyListResponse(
        items=[_to_survey_read(s) for s in items],
        total=total,
        page=page,
        page_size=page_size,
    )
