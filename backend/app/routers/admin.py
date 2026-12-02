from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_admin
from app.models.activity_log import ActivityLog
from app.models.assignment import AssignmentStatus, SurveyAssignment
from app.models.survey import Survey, SurveyStatus
from app.models.token import UserSession
from app.models.user import ApprovalStatus, User, UserRole
from app.schemas.auth import MessageResponse
from app.schemas.dashboard import ActivityRead, AdminDashboardStats
from app.schemas.user import RejectSurveyorRequest, UserListResponse, UserRead
from app.services.activity_service import log_activity
from app.services.email_service import send_approval_status_email

router = APIRouter(prefix="/admin", tags=["Admin"])


@router.get("/dashboard", response_model=AdminDashboardStats)
def get_admin_dashboard(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    total_users = db.query(User).count()
    approved_surveyors = (
        db.query(User)
        .filter(User.role == UserRole.SURVEYOR, User.approval_status == ApprovalStatus.APPROVED)
        .count()
    )
    pending_approvals = (
        db.query(User)
        .filter(User.role == UserRole.SURVEYOR, User.approval_status == ApprovalStatus.PENDING_APPROVAL)
        .count()
    )
    active_surveys = db.query(Survey).filter(Survey.status == SurveyStatus.PUBLISHED).count()
    total_surveys = db.query(Survey).count()
    assignments_count = db.query(SurveyAssignment).count()
    completed_assignments_count = (
        db.query(SurveyAssignment)
        .filter(SurveyAssignment.status == AssignmentStatus.COMPLETED)
        .count()
    )

    recent_regs = db.query(User).order_by(User.created_at.desc()).limit(6).all()
    recent_acts = db.query(ActivityLog).order_by(ActivityLog.created_at.desc()).limit(10).all()

    actor_ids = {a.actor_id for a in recent_acts if a.actor_id is not None}
    actor_map = {}
    if actor_ids:
        actors = db.query(User).filter(User.id.in_(actor_ids)).all()
        actor_map = {a.id: a.full_name for a in actors}

    activities_out = [
        ActivityRead(
            id=a.id,
            actor_id=a.actor_id,
            actor_name=actor_map.get(a.actor_id) if a.actor_id else "System",
            action=a.action,
            entity_type=a.entity_type,
            entity_id=a.entity_id,
            description=a.description,
            created_at=a.created_at,
        )
        for a in recent_acts
    ]

    return AdminDashboardStats(
        total_users=total_users,
        approved_surveyors=approved_surveyors,
        pending_approvals=pending_approvals,
        active_surveys=active_surveys,
        total_surveys=total_surveys,
        assignments_count=assignments_count,
        completed_assignments_count=completed_assignments_count,
        recent_registrations=[UserRead.model_validate(u) for u in recent_regs],
        recent_activities=activities_out,
    )


@router.get("/surveyor-requests", response_model=UserListResponse)
def list_surveyor_requests(
    approval_status: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=100),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = db.query(User).filter(User.role == UserRole.SURVEYOR)
    if approval_status and approval_status != "all":
        try:
            status_enum = ApprovalStatus(approval_status)
            query = query.filter(User.approval_status == status_enum)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid approval_status filter.")

    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                User.full_name.ilike(term),
                User.email.ilike(term),
                User.phone_number.ilike(term),
                User.address_city.ilike(term),
            )
        )

    total = query.count()
    items = (
        query.order_by(User.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return UserListResponse(
        items=[UserRead.model_validate(u) for u in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/surveyors/{user_id}/approve", response_model=UserRead)
def approve_surveyor(
    user_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id, User.role == UserRole.SURVEYOR).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Surveyor not found.")

    user.approval_status = ApprovalStatus.APPROVED
    user.rejection_reason = None
    user.approved_by = admin.id
    user.approved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)

    send_approval_status_email(
        db,
        recipient_email=user.email,
        full_name=user.full_name,
        approved=True,
    )
    log_activity(
        db,
        actor_id=admin.id,
        action="surveyor_approved",
        entity_type="user",
        entity_id=user.id,
        description=f"Admin {admin.full_name} approved surveyor {user.full_name} ({user.email}).",
    )
    return UserRead.model_validate(user)


@router.post("/surveyors/{user_id}/reject", response_model=UserRead)
def reject_surveyor(
    user_id: int,
    payload: RejectSurveyorRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id, User.role == UserRole.SURVEYOR).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Surveyor not found.")

    user.approval_status = ApprovalStatus.REJECTED
    user.rejection_reason = payload.reason.strip()
    db.query(UserSession).filter(
        UserSession.user_id == user.id, UserSession.revoked_at.is_(None)
    ).update({"revoked_at": datetime.now(timezone.utc)})
    db.commit()
    db.refresh(user)

    send_approval_status_email(
        db,
        recipient_email=user.email,
        full_name=user.full_name,
        approved=False,
        reason=user.rejection_reason,
    )
    log_activity(
        db,
        actor_id=admin.id,
        action="surveyor_rejected",
        entity_type="user",
        entity_id=user.id,
        description=f"Admin {admin.full_name} rejected surveyor {user.full_name}: {user.rejection_reason}",
    )
    return UserRead.model_validate(user)


@router.post("/surveyors/{user_id}/suspend", response_model=UserRead)
def suspend_surveyor(
    user_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id, User.role == UserRole.SURVEYOR).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Surveyor not found.")

    user.approval_status = ApprovalStatus.SUSPENDED
    db.query(UserSession).filter(
        UserSession.user_id == user.id, UserSession.revoked_at.is_(None)
    ).update({"revoked_at": datetime.now(timezone.utc)})
    db.commit()
    db.refresh(user)

    log_activity(
        db,
        actor_id=admin.id,
        action="surveyor_suspended",
        entity_type="user",
        entity_id=user.id,
        description=f"Admin {admin.full_name} suspended surveyor {user.full_name}.",
    )
    return UserRead.model_validate(user)


@router.post("/surveyors/{user_id}/reactivate", response_model=UserRead)
def reactivate_surveyor(
    user_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id, User.role == UserRole.SURVEYOR).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Surveyor not found.")

    user.approval_status = ApprovalStatus.APPROVED
    user.rejection_reason = None
    user.is_active = True
    user.approved_by = admin.id
    user.approved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)

    log_activity(
        db,
        actor_id=admin.id,
        action="surveyor_reactivated",
        entity_type="user",
        entity_id=user.id,
        description=f"Admin {admin.full_name} reactivated surveyor {user.full_name}.",
    )
    return UserRead.model_validate(user)
