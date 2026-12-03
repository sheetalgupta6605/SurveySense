from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import require_admin
from app.core.security import (
    generate_otp,
    generate_secure_token,
    hash_password,
    hash_token,
    hash_verification_otp,
)
from app.models.token import AuthToken, TokenType, UserSession
from app.models.user import ApprovalStatus, User, UserRole
from app.schemas.auth import MessageResponse
from app.schemas.user import (
    AdminCreateUserRequest,
    AdminSetPasswordRequest,
    AdminUpdateUserRequest,
    UserListResponse,
    UserRead,
)
from app.services.activity_service import log_activity
from app.services.email_service import send_admin_invitation_email, send_admin_password_changed_email, send_password_reset_email, send_verification_email

router = APIRouter(prefix="/admin/users", tags=["Admin Users"])
settings = get_settings()


@router.get("", response_model=UserListResponse)
def list_users(
    role: Optional[str] = Query(None),
    is_active: Optional[bool] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=100),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    # Do not expose Admin accounts in User Management list; show Surveyors only.
    query = db.query(User).filter(User.role == UserRole.SURVEYOR)
    if role and role not in ("all", UserRole.SURVEYOR.value):
        if role == UserRole.ADMIN.value:
            return UserListResponse(items=[], total=0, page=page, page_size=page_size)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid role filter.")

    if is_active is not None:
        query = query.filter(User.is_active == is_active)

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


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: AdminCreateUserRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    normalized_email = payload.email.strip().lower()
    if db.query(User).filter(User.email == normalized_email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email address already exists.")

    temp_password = payload.password or generate_secure_token(10)
    role_enum = UserRole(payload.role)
    if role_enum == UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator accounts can only be initialized via system setup.",
        )
    approval_status = (
        ApprovalStatus.APPROVED if payload.auto_approve else ApprovalStatus.PENDING_APPROVAL
    )

    user = User(
        full_name=payload.full_name.strip(),
        email=normalized_email,
        phone_number=payload.phone_number.strip() if payload.phone_number else None,
        password_hash=hash_password(temp_password),
        role=role_enum,
        approval_status=approval_status,
        is_active=True,
        is_email_verified=False if payload.send_invitation_email else True,
        address_city=payload.address_city.strip() if payload.address_city else None,
        skills_experience=payload.skills_experience.strip() if payload.skills_experience else None,
        approved_by=admin.id if approval_status == ApprovalStatus.APPROVED else None,
        approved_at=datetime.now(timezone.utc) if approval_status == ApprovalStatus.APPROVED else None,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    if payload.send_invitation_email:
        raw_token = generate_secure_token(32)
        otp = generate_otp(6)
        token_row = AuthToken(
            user_id=user.id,
            token_type=TokenType.EMAIL_VERIFICATION,
            token_hash=hash_token(raw_token),
            otp_hash=hash_verification_otp(otp),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
        )
        db.add(token_row)
        db.commit()

        send_admin_invitation_email(
            db,
            recipient_email=user.email,
            full_name=user.full_name,
            role=user.role.value,
            raw_token=raw_token,
            otp=otp,
            temporary_password=temp_password if not payload.password else None,
        )

    log_activity(
        db,
        actor_id=admin.id,
        action="admin_created_user",
        entity_type="user",
        entity_id=user.id,
        description=f"Admin {admin.full_name} created {user.role.value} account for {user.full_name} ({user.email}).",
    )
    return UserRead.model_validate(user)


@router.patch("/{user_id}", response_model=UserRead)
def update_user(
    user_id: int,
    payload: AdminUpdateUserRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    if user.role == UserRole.ADMIN and user.id != admin.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator accounts are protected.",
        )

    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.email is not None:
        normalized_email = payload.email.strip().lower()
        if normalized_email != user.email:
            if db.query(User).filter(User.email == normalized_email, User.id != user.id).first():
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Email address already exists.",
                )
            user.email = normalized_email
    if "phone_number" in payload.model_fields_set:
        user.phone_number = payload.phone_number.strip() if payload.phone_number else None
    if payload.address_city is not None:
        user.address_city = payload.address_city.strip()
    if payload.skills_experience is not None:
        user.skills_experience = payload.skills_experience.strip()
    if payload.role is not None:
        if user.role == UserRole.ADMIN and payload.role != UserRole.ADMIN.value:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Administrator role cannot be removed.",
            )
        if user.role != UserRole.ADMIN and payload.role == UserRole.ADMIN.value:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Administrator accounts can only be initialized via system setup.",
            )
        user.role = UserRole(payload.role)
    if payload.is_active is not None:
        if user.role == UserRole.ADMIN and not payload.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Administrator accounts are protected and cannot be deactivated.",
            )
        user.is_active = payload.is_active
        if not user.is_active:
            db.query(UserSession).filter(
                UserSession.user_id == user.id, UserSession.revoked_at.is_(None)
            ).update({"revoked_at": datetime.now(timezone.utc)})

    db.commit()
    db.refresh(user)

    log_activity(
        db,
        actor_id=admin.id,
        action="admin_updated_user",
        entity_type="user",
        entity_id=user.id,
        description=f"Admin {admin.full_name} updated profile for {user.full_name}.",
    )
    return UserRead.model_validate(user)


@router.post("/{user_id}/set-password", response_model=MessageResponse, response_model_exclude_none=True)
def admin_set_surveyor_password(
    user_id: int,
    payload: AdminSetPasswordRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id, User.role == UserRole.SURVEYOR).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Surveyor not found.")
    user.password_hash = hash_password(payload.new_password)
    now = datetime.now(timezone.utc)
    db.query(UserSession).filter(UserSession.user_id == user.id, UserSession.revoked_at.is_(None)).update({"revoked_at": now})
    db.query(AuthToken).filter(AuthToken.user_id == user.id, AuthToken.token_type == TokenType.PASSWORD_RESET, AuthToken.used_at.is_(None)).update({"used_at": now})
    db.commit()

    outbox = send_admin_password_changed_email(db, recipient_email=user.email, full_name=user.full_name, new_password=payload.new_password)
    log_activity(db, actor_id=admin.id, action="admin_changed_surveyor_password", entity_type="user", entity_id=user.id, description=f"Admin {admin.full_name} changed the password for {user.email}.")
    if outbox.status != "sent":
        return MessageResponse(message="Password changed, but the notification email could not be sent. Please arrange a secure way to notify the surveyor.")
    return MessageResponse(message="Password changed and emailed to the surveyor.")


@router.post("/{user_id}/toggle-active", response_model=UserRead)
def toggle_user_active(
    user_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    if user.role == UserRole.ADMIN and user.id != admin.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator accounts are protected.",
        )
    if user.id == admin.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot deactivate your own account.")

    user.is_active = not user.is_active
    if not user.is_active:
        db.query(UserSession).filter(
            UserSession.user_id == user.id, UserSession.revoked_at.is_(None)
        ).update({"revoked_at": datetime.now(timezone.utc)})
    db.commit()
    db.refresh(user)

    state = "activated" if user.is_active else "deactivated"
    log_activity(
        db,
        actor_id=admin.id,
        action=f"user_{state}",
        entity_type="user",
        entity_id=user.id,
        description=f"Admin {admin.full_name} {state} account {user.email}.",
    )
    return UserRead.model_validate(user)


@router.post("/{user_id}/send-verification", response_model=MessageResponse)
def admin_send_verification(
    user_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    if user.role == UserRole.ADMIN and user.id != admin.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator accounts are protected.",
        )
    if user.is_email_verified:
        return MessageResponse(message="User email is already verified.")

    raw_token = generate_secure_token(32)
    otp = generate_otp(6)
    token_row = AuthToken(
        user_id=user.id,
        token_type=TokenType.EMAIL_VERIFICATION,
        token_hash=hash_token(raw_token),
        otp_hash=hash_verification_otp(otp),
        expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
    )
    db.add(token_row)
    db.commit()

    outbox = send_verification_email(
        db,
        recipient_email=user.email,
        full_name=user.full_name,
        raw_token=raw_token,
        otp=otp,
    )
    if outbox.status != "sent":
        raise HTTPException(status_code=503, detail="Could not send the verification email. Please try again later.")
    return MessageResponse(message=f"Verification email sent to {user.email}.")


@router.post("/{user_id}/send-password-reset", response_model=MessageResponse)
def admin_send_password_reset(
    user_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    if user.role == UserRole.ADMIN and user.id != admin.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator accounts are protected.",
        )

    raw_token = generate_secure_token(32)
    token_row = AuthToken(
        user_id=user.id,
        token_type=TokenType.PASSWORD_RESET,
        token_hash=hash_token(raw_token),
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
    )
    db.add(token_row)
    db.commit()

    outbox = send_password_reset_email(
        db,
        recipient_email=user.email,
        full_name=user.full_name,
        raw_token=raw_token,
    )
    log_activity(
        db,
        actor_id=admin.id,
        action="admin_triggered_password_reset",
        entity_type="user",
        entity_id=user.id,
        description=f"Admin {admin.full_name} triggered password reset email for {user.email}.",
    )
    if outbox.status != "sent":
        raise HTTPException(status_code=503, detail="Could not send the password reset email. Please try again later.")
    return MessageResponse(message=f"Password reset email sent to {user.email}.")


@router.delete("/{user_id}", response_model=MessageResponse)
def delete_user(
    user_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    if user.role == UserRole.ADMIN and user.id != admin.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator accounts are protected.",
        )
    if user.id == admin.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot delete your own administrator account.",
        )

    deleted_email = user.email
    deleted_name = user.full_name
    try:
        db.delete(user)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete user with existing surveys, teams, or submitted responses. Deactivate the account instead.",
        )

    log_activity(
        db,
        actor_id=admin.id,
        action="admin_deleted_user",
        entity_type="user",
        entity_id=user_id,
        description=f"Admin {admin.full_name} deleted user {deleted_name} ({deleted_email}).",
    )
    return MessageResponse(message=f"User {deleted_email} deleted.")
