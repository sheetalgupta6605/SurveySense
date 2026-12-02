from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_admin, require_approved_surveyor
from app.models.assignment import AssignmentStatus, SurveyAssignment
from app.models.question import QuestionType, SurveyOption, SurveyQuestion
from app.models.response import FieldSession, Response
from app.models.survey import Survey, SurveyStatus
from app.models.user import ApprovalStatus, User, UserRole
from app.schemas.auth import MessageResponse
from app.schemas.question import (
    QuestionCreate,
    QuestionRead,
    QuestionUpdate,
    SurveyWithQuestionsRead,
)

router = APIRouter(prefix="/admin/surveys", tags=["Survey Builder"])


def _load_questions(db: Session, survey_id: int) -> List[QuestionRead]:
    qs = (
        db.query(SurveyQuestion)
        .filter(SurveyQuestion.survey_id == survey_id)
        .order_by(SurveyQuestion.order_index)
        .all()
    )
    return [QuestionRead.model_validate(q) for q in qs]


def _survey_full(survey: Survey, db: Session) -> SurveyWithQuestionsRead:
    questions = _load_questions(db, survey.id)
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
        creator_name=survey.creator.full_name if survey.creator else None,
        published_at=survey.published_at,
        created_at=survey.created_at,
        updated_at=survey.updated_at,
        questions=questions,
    )


@router.get("/{survey_id}/questions", response_model=SurveyWithQuestionsRead)
def get_survey_with_questions(
    survey_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Survey not found.")
    return _survey_full(survey, db)


@router.post("/{survey_id}/questions", response_model=QuestionRead, status_code=status.HTTP_201_CREATED)
def add_question(
    survey_id: int,
    payload: QuestionCreate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Survey not found.")

    try:
        q_type = QuestionType(payload.question_type)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid question_type. Valid values: {[e.value for e in QuestionType]}",
        )

    question = SurveyQuestion(
        survey_id=survey_id,
        question_text=payload.question_text.strip(),
        question_type=q_type,
        order_index=payload.order_index,
        is_required=payload.is_required,
        min_rating=payload.min_rating,
        max_rating=payload.max_rating,
    )
    db.add(question)
    db.flush()

    for idx, opt in enumerate(payload.options or []):
        db.add(SurveyOption(
            question_id=question.id,
            option_text=opt.option_text.strip(),
            order_index=opt.order_index if opt.order_index is not None else idx,
        ))

    db.commit()
    db.refresh(question)
    return QuestionRead.model_validate(question)


@router.put("/{survey_id}/questions/{question_id}", response_model=QuestionRead)
def update_question(
    survey_id: int,
    question_id: int,
    payload: QuestionUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    question = (
        db.query(SurveyQuestion)
        .filter(SurveyQuestion.id == question_id, SurveyQuestion.survey_id == survey_id)
        .first()
    )
    if not question:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found.")

    if payload.question_text is not None:
        question.question_text = payload.question_text.strip()
    if payload.question_type is not None:
        try:
            question.question_type = QuestionType(payload.question_type)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid question_type.")
    if payload.order_index is not None:
        question.order_index = payload.order_index
    if payload.is_required is not None:
        question.is_required = payload.is_required
    if payload.min_rating is not None:
        question.min_rating = payload.min_rating
    if payload.max_rating is not None:
        question.max_rating = payload.max_rating

    if payload.options is not None:
        db.query(SurveyOption).filter(SurveyOption.question_id == question_id).delete()
        for idx, opt in enumerate(payload.options):
            db.add(SurveyOption(
                question_id=question_id,
                option_text=opt.option_text.strip(),
                order_index=opt.order_index if opt.order_index is not None else idx,
            ))

    db.commit()
    db.refresh(question)
    return QuestionRead.model_validate(question)


@router.delete("/{survey_id}/questions/{question_id}", response_model=MessageResponse)
def delete_question(
    survey_id: int,
    question_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    question = (
        db.query(SurveyQuestion)
        .filter(SurveyQuestion.id == question_id, SurveyQuestion.survey_id == survey_id)
        .first()
    )
    if not question:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found.")
    db.delete(question)
    db.commit()
    return MessageResponse(message="Question deleted.")


@router.post("/{survey_id}/questions/reorder", response_model=MessageResponse)
def reorder_questions(
    survey_id: int,
    order: List[dict],  # [{id: 1, order_index: 0}, ...]
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Survey not found.")
    for item in order:
        db.query(SurveyQuestion).filter(
            SurveyQuestion.id == item["id"],
            SurveyQuestion.survey_id == survey_id,
        ).update({"order_index": item["order_index"]})
    db.commit()
    return MessageResponse(message="Questions reordered.")
