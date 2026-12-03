from datetime import datetime, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models.permission import UserPermission
from app.models.token import UserSession
from app.models.user import ApprovalStatus, User, UserRole

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
        )

    payload = decode_access_token(credentials.credentials)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        )

    user_id = payload.get("sub")
    jti = payload.get("jti")
    if not user_id or not jti:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload.",
        )

    try:
        numeric_user_id = int(user_id)
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token subject.",
        )

    session = (
        db.query(UserSession)
        .filter(UserSession.jti == jti, UserSession.user_id == numeric_user_id)
        .first()
    )
    now = datetime.now(timezone.utc)
    if not session or session.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has been revoked or does not exist.",
        )

    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has expired.",
        )

    user = db.query(User).filter(User.id == numeric_user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your account is deactivated. Please contact an administrator.",
        )

    return user


def get_current_jti(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str | None:
    if not credentials:
        return None
    payload = decode_access_token(credentials.credentials)
    return payload.get("jti") if payload else None


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges are required.",
        )
    return current_user


def require_approved_surveyor(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != UserRole.SURVEYOR:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Surveyor role is required.",
        )
    if not current_user.is_email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please verify your email address before accessing surveyor features.",
        )
    if current_user.approval_status != ApprovalStatus.APPROVED:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Surveyor account is '{current_user.approval_status.value}' and cannot access field survey features.",
        )
    return current_user


def require_permission(permission_code: str):
    """Allow Admin automatically or any active user granted the specified permission_code."""
    def _dep(
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        if current_user.role == UserRole.ADMIN:
            return current_user
        if current_user.role != UserRole.SURVEYOR or not current_user.is_email_verified or current_user.approval_status != ApprovalStatus.APPROVED:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="An approved, verified account is required.")
        perm = (
            db.query(UserPermission)
            .filter(
                UserPermission.user_id == current_user.id,
                UserPermission.permission_code == permission_code,
            )
            .first()
        )
        if not perm:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {permission_code}",
            )
        return current_user

    return _dep


def authenticate_ws_token(token: str, db: Session) -> User | None:
    """Validate JWT + active JTI session for WebSocket connections."""
    if not token:
        return None
    payload = decode_access_token(token)
    if not payload:
        return None
    user_id = payload.get("sub")
    jti = payload.get("jti")
    if not user_id or not jti:
        return None
    try:
        numeric_user_id = int(user_id)
    except (TypeError, ValueError):
        return None

    session = (
        db.query(UserSession)
        .filter(UserSession.jti == jti, UserSession.user_id == numeric_user_id)
        .first()
    )
    now = datetime.now(timezone.utc)
    if not session or session.revoked_at is not None:
        return None
    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        return None

    user = db.query(User).filter(User.id == numeric_user_id, User.is_active == True).first()
    return user
