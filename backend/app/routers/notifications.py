from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.time_utils import as_ist
from app.core.deps import get_current_user, require_admin, require_permission
from app.models.activity_log import ActivityLog
from app.models.assignment import AssignmentStatus, SurveyAssignment
from app.models.notification import Notification, NotificationType
from app.models.permission import PermissionCode
from app.models.survey import Survey
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.dashboard import ActivityRead
from app.schemas.phase3 import (
    NotificationListResponse,
    NotificationRead,
    ReminderTriggerRequest,
)
from app.services.activity_service import log_activity
from app.services.notification_service import create_notification

router = APIRouter(tags=["Notifications, Reminders & Audit Logs"])


# ─── User Notifications ──────────────────────────────────────────────────────

@router.get("/notifications", response_model=NotificationListResponse)
def list_my_notifications(
    limit: int = Query(30, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Notification).filter(Notification.user_id == current_user.id)
    total = q.count()
    unread_count = q.filter(Notification.is_read == False).count()
    items = q.order_by(Notification.created_at.desc()).limit(limit).all()
    return NotificationListResponse(
        items=[NotificationRead.model_validate(n) for n in items],
        total=total,
        unread_count=unread_count,
    )


@router.patch("/notifications/{notification_id}/read", response_model=NotificationRead)
def mark_notification_read(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notif = (
        db.query(Notification)
        .filter(Notification.id == notification_id, Notification.user_id == current_user.id)
        .first()
    )
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found.")
    if not notif.is_read:
        notif.is_read = True
        notif.read_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(notif)
    return NotificationRead.model_validate(notif)


@router.post("/notifications/read-all", response_model=MessageResponse)
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    db.query(Notification).filter(
        Notification.user_id == current_user.id,
        Notification.is_read == False,
    ).update({"is_read": True, "read_at": now})
    db.commit()
    return MessageResponse(message="All notifications marked as read.")


# ─── Assignment Reminders (Admin) ────────────────────────────────────────────

@router.post("/admin/reminders/send")
def send_assignment_reminders(
    payload: ReminderTriggerRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Send in-app + optional email/SMS reminders for active or selected assignments."""
    q = db.query(SurveyAssignment).filter(
        SurveyAssignment.status.in_([
            AssignmentStatus.SCHEDULED,
            AssignmentStatus.NOT_STARTED,
            AssignmentStatus.IN_PROGRESS,
            AssignmentStatus.OVERDUE,
        ])
    )
    if payload.assignment_ids:
        q = q.filter(SurveyAssignment.id.in_(payload.assignment_ids))

    assignments = q.all()
    sent_count = 0
    for a in assignments:
        survey = db.query(Survey).filter(Survey.id == a.survey_id).first()
        survey_title = survey.title if survey else f"Survey #{a.survey_id}"
        deadline_str = as_ist(a.deadline_at).strftime("%d-%m-%Y %I:%M %p IST") if a.deadline_at else "No deadline"
        msg = payload.custom_message or (
            f"Reminder: Assignment for '{survey_title}' in area '{a.assigned_area}' "
            f"is currently '{a.status.value}'. Deadline: {deadline_str}."
        )
        create_notification(
            db,
            user_id=a.surveyor_id,
            title=f"Assignment Reminder: {survey_title}",
            message=msg,
            notification_type=NotificationType.ASSIGNMENT_REMINDER,
            entity_type="assignment",
            entity_id=a.id,
            also_email=payload.also_email,
            also_sms=payload.also_sms,
        )
        sent_count += 1

    log_activity(
        db,
        actor_id=admin.id,
        action="reminders_sent",
        entity_type="assignment",
        entity_id=None,
        description=f"Admin sent {sent_count} assignment reminder(s).",
    )
    return {"sent_count": sent_count, "message": f"Sent {sent_count} reminder(s)."}


# ─── Audit Logs (Admin / audit_logs:view) ────────────────────────────────────

@router.get("/admin/audit-logs")
def list_audit_logs(
    action: Optional[str] = Query(None),
    entity_type: Optional[str] = Query(None),
    actor_id: Optional[int] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    user: User = Depends(require_permission(PermissionCode.AUDIT_LOGS_VIEW.value)),
    db: Session = Depends(get_db),
):
    q = db.query(ActivityLog)
    if action:
        q = q.filter(ActivityLog.action == action)
    if entity_type:
        q = q.filter(ActivityLog.entity_type == entity_type)
    if actor_id:
        q = q.filter(ActivityLog.actor_id == actor_id)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(or_(ActivityLog.description.ilike(like), ActivityLog.action.ilike(like)))

    total = q.count()
    rows = q.order_by(ActivityLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()

    items = []
    for row in rows:
        actor = db.query(User).filter(User.id == row.actor_id).first() if row.actor_id else None
        items.append(
            ActivityRead(
                id=row.id,
                actor_id=row.actor_id,
                actor_name=actor.full_name if actor else "System",
                action=row.action,
                entity_type=row.entity_type,
                entity_id=row.entity_id,
                description=row.description,
                created_at=row.created_at,
            )
        )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


class DeleteAuditLogsRequest(BaseModel):
    ids: Optional[List[int]] = None
    delete_all: bool = False
    entity_type: Optional[str] = None
    search: Optional[str] = None


@router.delete("/admin/audit-logs")
def delete_audit_logs(
    payload: DeleteAuditLogsRequest = Body(...),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if payload.delete_all:
        q = db.query(ActivityLog)
        if payload.entity_type:
            q = q.filter(ActivityLog.entity_type == payload.entity_type)
        if payload.search:
            like = f"%{payload.search.strip()}%"
            q = q.filter(or_(ActivityLog.description.ilike(like), ActivityLog.action.ilike(like)))
        deleted_count = q.delete(synchronize_session=False)
        db.commit()
        return {"message": f"Deleted {deleted_count} audit log(s).", "deleted_count": deleted_count}

    clean_ids = [int(i) for i in (payload.ids or []) if i is not None]
    if not clean_ids:
        raise HTTPException(status_code=400, detail="Select at least one audit log or choose Delete All.")

    deleted_count = (
        db.query(ActivityLog)
        .filter(ActivityLog.id.in_(clean_ids))
        .delete(synchronize_session=False)
    )
    db.commit()
    return {"message": f"Deleted {deleted_count} audit log(s).", "deleted_count": deleted_count}
