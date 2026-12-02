from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.permission import PermissionCode, UserPermission
from app.models.user import ApprovalStatus, User, UserRole
from app.services.activity_service import log_activity

settings = get_settings()

DEFAULT_ADMIN_PERMISSIONS = (PermissionCode.LIVE_MAP_VIEW.value,)


def ensure_admin_default_permissions(db: Session, admin: User) -> None:
    """Ensure the Admin account has required default permissions in user_permissions."""
    existing_codes = {
        row[0]
        for row in db.query(UserPermission.permission_code)
        .filter(UserPermission.user_id == admin.id)
        .all()
    }
    added = False
    for code in DEFAULT_ADMIN_PERMISSIONS:
        if code not in existing_codes:
            db.add(
                UserPermission(
                    user_id=admin.id,
                    permission_code=code,
                    granted_by=admin.id,
                )
            )
            added = True
    if added:
        db.commit()


def seed_default_admin(db: Session) -> User:
    admin = db.query(User).filter(User.role == UserRole.ADMIN).first()
    if admin:
        ensure_admin_default_permissions(db, admin)
        return admin

    admin = User(
        full_name=settings.DEFAULT_ADMIN_NAME,
        email=settings.DEFAULT_ADMIN_EMAIL.strip().lower(),
        phone_number=settings.DEFAULT_ADMIN_PHONE,
        password_hash=hash_password(settings.DEFAULT_ADMIN_PASSWORD),
        role=UserRole.ADMIN,
        approval_status=ApprovalStatus.APPROVED,
        is_active=True,
        is_email_verified=True,
        approved_at=datetime.now(timezone.utc),
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    ensure_admin_default_permissions(db, admin)

    log_activity(
        db,
        actor_id=admin.id,
        action="admin_seeded",
        entity_type="user",
        entity_id=admin.id,
        description=f"Default administrator account ({admin.email}) initialized.",
    )
    return admin


if __name__ == "__main__":
    db = SessionLocal()
    try:
        seeded = seed_default_admin(db)
        print(f"Admin ready: {seeded.email}")
    finally:
        db.close()
