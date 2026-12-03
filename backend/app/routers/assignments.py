from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.time_utils import as_utc
from app.core.deps import require_admin, require_approved_surveyor
from app.models.assignment import AssignmentStatus, SurveyAssignment
from app.models.response import FieldSession, Response
from app.models.survey import Survey, SurveyStatus
from app.models.user import ApprovalStatus, User, UserRole
from app.schemas.assignment import (
    AssignmentCreateRequest,
    AssignmentListResponse,
    AssignmentRead,
    AssignmentUpdateRequest,
)
from app.schemas.auth import MessageResponse
from app.models.notification import NotificationType
from app.services.activity_service import log_activity
from app.services.notification_service import create_notification

admin_router = APIRouter(prefix="/admin/assignments", tags=["Assignments Admin"])
surveyor_router = APIRouter(prefix="/surveyor/assignments", tags=["Assignments Surveyor"])


def _enrich(assignment: SurveyAssignment, db: Session) -> AssignmentRead:
    survey = db.query(Survey).filter(Survey.id == assignment.survey_id).first()
    surveyor = db.query(User).filter(User.id == assignment.surveyor_id).first()
    response_count = (
        db.query(Response).filter(Response.assignment_id == assignment.id).count()
        if assignment.id else 0
    )
    return AssignmentRead(
        id=assignment.id,
        survey_id=assignment.survey_id,
        survey_title=survey.title if survey else None,
        surveyor_id=assignment.surveyor_id,
        surveyor_name=surveyor.full_name if surveyor else None,
        assigned_area=assignment.assigned_area,
        status=assignment.status.value,
        notes=assignment.notes,
        start_at=assignment.start_at,
        deadline_at=assignment.deadline_at,
        visit_target=getattr(assignment, "visit_target", None),
        response_count=response_count,
        viewed_at=assignment.viewed_at,
        created_at=assignment.created_at,
        updated_at=assignment.updated_at,
    )


@admin_router.get("", response_model=AssignmentListResponse)
def list_assignments(
    surveyor_id: Optional[int] = Query(None),
    survey_id: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(15, ge=1, le=100),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = db.query(SurveyAssignment)
    if surveyor_id:
        query = query.filter(SurveyAssignment.surveyor_id == surveyor_id)
    if survey_id:
        query = query.filter(SurveyAssignment.survey_id == survey_id)
    if status_filter and status_filter != "all":
        try:
            query = query.filter(SurveyAssignment.status == AssignmentStatus(status_filter))
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid status filter.")

    total = query.count()
    items = query.order_by(SurveyAssignment.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return AssignmentListResponse(
        items=[_enrich(a, db) for a in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@admin_router.post("", response_model=AssignmentRead, status_code=status.HTTP_201_CREATED)
def create_assignment(
    payload: AssignmentCreateRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    survey = db.query(Survey).filter(Survey.id == payload.survey_id).first()
    if not survey or survey.status != SurveyStatus.PUBLISHED:
        raise HTTPException(status_code=400, detail="Survey must be published to create an assignment.")

    surveyor = db.query(User).filter(
        User.id == payload.surveyor_id,
        User.role == UserRole.SURVEYOR,
        User.approval_status == ApprovalStatus.APPROVED,
    ).first()
    if not surveyor:
        raise HTTPException(status_code=404, detail="Approved surveyor not found.")

    now = datetime.now(timezone.utc)
    start = as_utc(payload.start_at) if payload.start_at else now
    initial_status = AssignmentStatus.SCHEDULED if start > now else AssignmentStatus.NOT_STARTED

    assignment = SurveyAssignment(
        survey_id=payload.survey_id,
        surveyor_id=payload.surveyor_id,
        assigned_area=payload.assigned_area.strip(),
        status=initial_status,
        notes=payload.notes,
        start_at=start,
        deadline_at=as_utc(payload.deadline_at) if payload.deadline_at else None,
        visit_target=payload.visit_target,
    )
    db.add(assignment)
    db.commit()
    db.refresh(assignment)

    log_activity(
        db,
        actor_id=admin.id,
        action="assignment_created",
        entity_type="assignment",
        entity_id=assignment.id,
        description=f"Admin assigned survey '{survey.title}' to {surveyor.full_name}.",
    )
    create_notification(
        db,
        user_id=surveyor.id,
        title=f"New Assignment: {survey.title}",
        message=f"You have been assigned to '{survey.title}' in area '{assignment.assigned_area}'.",
        notification_type=NotificationType.ASSIGNMENT_CREATED,
        entity_type="assignment",
        entity_id=assignment.id,
        also_email=True,
    )
    return _enrich(assignment, db)


@admin_router.patch("/{assignment_id}", response_model=AssignmentRead)
def update_assignment(
    assignment_id: int,
    payload: AssignmentUpdateRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    assignment = db.query(SurveyAssignment).filter(SurveyAssignment.id == assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found.")

    if payload.assigned_area is not None:
        assignment.assigned_area = payload.assigned_area.strip()
    if payload.start_at is not None:
        assignment.start_at = as_utc(payload.start_at)
    if payload.deadline_at is not None:
        assignment.deadline_at = as_utc(payload.deadline_at)
    if payload.visit_target is not None:
        assignment.visit_target = payload.visit_target
    if payload.notes is not None:
        assignment.notes = payload.notes
    if payload.status is not None:
        try:
            assignment.status = AssignmentStatus(payload.status)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid assignment status.")

    db.commit()
    db.refresh(assignment)

    log_activity(
        db,
        actor_id=admin.id,
        action="assignment_updated",
        entity_type="assignment",
        entity_id=assignment.id,
        description=f"Admin updated assignment #{assignment.id}.",
    )
    return _enrich(assignment, db)


@admin_router.post("/{assignment_id}/cancel", response_model=AssignmentRead)
def cancel_assignment(
    assignment_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    assignment = db.query(SurveyAssignment).filter(SurveyAssignment.id == assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found.")
    assignment.status = AssignmentStatus.CANCELLED
    db.commit()
    db.refresh(assignment)
    log_activity(db, actor_id=admin.id, action="assignment_cancelled",
                 entity_type="assignment", entity_id=assignment.id,
                 description=f"Admin cancelled assignment #{assignment.id}.")
    return _enrich(assignment, db)


@admin_router.post("/{assignment_id}/pause", response_model=AssignmentRead)
def pause_assignment(
    assignment_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    assignment = db.query(SurveyAssignment).filter(SurveyAssignment.id == assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found.")
    assignment.status = AssignmentStatus.PAUSED
    db.commit()
    db.refresh(assignment)
    return _enrich(assignment, db)


@admin_router.post("/{assignment_id}/resume", response_model=AssignmentRead)
def resume_assignment(
    assignment_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    assignment = db.query(SurveyAssignment).filter(SurveyAssignment.id == assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found.")
    assignment.status = AssignmentStatus.IN_PROGRESS
    db.commit()
    db.refresh(assignment)
    return _enrich(assignment, db)


# --- Surveyor side ---

@surveyor_router.get("", response_model=AssignmentListResponse)
def get_my_assignments(
    status_filter: Optional[str] = Query(None, alias="status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    surveyor: User = Depends(require_approved_surveyor),
    db: Session = Depends(get_db),
):
    query = db.query(SurveyAssignment).filter(SurveyAssignment.surveyor_id == surveyor.id)
    if status_filter and status_filter != "all":
        try:
            query = query.filter(SurveyAssignment.status == AssignmentStatus(status_filter))
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid status filter.")

    total = query.count()
    items = query.order_by(SurveyAssignment.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return AssignmentListResponse(
        items=[_enrich(a, db) for a in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@surveyor_router.get("/unseen-count")
def get_unseen_assignment_count(surveyor: User = Depends(require_approved_surveyor), db: Session = Depends(get_db)):
    count = db.query(SurveyAssignment).filter(SurveyAssignment.surveyor_id == surveyor.id, SurveyAssignment.viewed_at.is_(None), SurveyAssignment.status != AssignmentStatus.CANCELLED).count()
    return {"count": count}


@surveyor_router.post("/{assignment_id}/viewed", response_model=MessageResponse)
def mark_assignment_viewed(assignment_id: int, surveyor: User = Depends(require_approved_surveyor), db: Session = Depends(get_db)):
    assignment = db.query(SurveyAssignment).filter(SurveyAssignment.id == assignment_id, SurveyAssignment.surveyor_id == surveyor.id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found.")
    if assignment.viewed_at is None:
        assignment.viewed_at = datetime.now(timezone.utc)
        db.commit()
    return MessageResponse(message="Assignment marked as viewed.")


@surveyor_router.get("/{assignment_id}", response_model=AssignmentRead)
def get_my_assignment_detail(
    assignment_id: int,
    surveyor: User = Depends(require_approved_surveyor),
    db: Session = Depends(get_db),
):
    assignment = db.query(SurveyAssignment).filter(
        SurveyAssignment.id == assignment_id,
        SurveyAssignment.surveyor_id == surveyor.id,
    ).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found.")
    return _enrich(assignment, db)


@surveyor_router.post("/{assignment_id}/submit", response_model=AssignmentRead)
def submit_final_fieldwork(
    assignment_id: int,
    surveyor: User = Depends(require_approved_surveyor),
    db: Session = Depends(get_db),
):
    assignment = db.query(SurveyAssignment).filter(
        SurveyAssignment.id == assignment_id,
        SurveyAssignment.surveyor_id == surveyor.id,
    ).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found.")
    if assignment.status in (AssignmentStatus.CANCELLED, AssignmentStatus.COMPLETED):
        raise HTTPException(
            status_code=400,
            detail=f"Assignment is already {assignment.status.value}.",
        )

    response_count = db.query(Response).filter(Response.assignment_id == assignment.id).count()
    if response_count < 1:
        raise HTTPException(
            status_code=400,
            detail="Please collect at least one response before final submission.",
        )

    now = datetime.now(timezone.utc)
    db.query(FieldSession).filter(
        FieldSession.assignment_id == assignment.id,
        FieldSession.surveyor_id == surveyor.id,
        FieldSession.is_active == True,
    ).update({"is_active": False, "ended_at": now})

    assignment.status = AssignmentStatus.COMPLETED
    db.commit()
    db.refresh(assignment)

    survey = db.query(Survey).filter(Survey.id == assignment.survey_id).first()
    survey_title = survey.title if survey else f"Survey #{assignment.survey_id}"

    log_activity(
        db,
        actor_id=surveyor.id,
        action="assignment_final_submitted",
        entity_type="assignment",
        entity_id=assignment.id,
        description=(
            f"{surveyor.full_name} completed final submission for '{survey_title}' "
            f"({assignment.assigned_area}) with {response_count} response(s)."
        ),
    )

    admins = db.query(User).filter(User.role == UserRole.ADMIN, User.is_active == True).all()
    for admin in admins:
        create_notification(
            db,
            user_id=admin.id,
            title=f"Final Submission: {survey_title}",
            message=(
                f"{surveyor.full_name} submitted completed fieldwork for '{survey_title}' "
                f"in {assignment.assigned_area} ({response_count} response(s))."
            ),
            notification_type=NotificationType.SYSTEM_ALERT,
            entity_type="assignment",
            entity_id=assignment.id,
        )

    return _enrich(assignment, db)
