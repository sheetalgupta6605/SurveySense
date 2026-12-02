from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.security import hash_password, verify_password
from app.models.user import User, UserRole
from app.schemas.auth import MessageResponse
from app.schemas.user import ChangePasswordRequest, ProfileUpdateRequest, UserRead
from app.services.activity_service import log_activity
from app.services.file_service import ALLOWED_IMAGE_EXTENSIONS, save_uploaded_file

router = APIRouter(prefix="/profile", tags=["Profile"])
settings = get_settings()


@router.get("", response_model=UserRead)
def get_profile(current_user: User = Depends(get_current_user)):
    return UserRead.model_validate(current_user)


@router.patch("", response_model=UserRead)
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.email is not None:
        normalized_email = payload.email.strip().lower()
        if normalized_email != current_user.email:
            if current_user.role != UserRole.ADMIN:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Only administrators can change their email address.",
                )
            existing = (
                db.query(User)
                .filter(User.email == normalized_email, User.id != current_user.id)
                .first()
            )
            if existing:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Email address is already in use.",
                )
            current_user.email = normalized_email
    if "phone_number" in payload.model_fields_set:
        current_user.phone_number = payload.phone_number.strip() if payload.phone_number else None
    if payload.address_city is not None:
        current_user.address_city = payload.address_city.strip()
    if payload.skills_experience is not None:
        current_user.skills_experience = payload.skills_experience.strip()

    db.commit()
    db.refresh(current_user)

    log_activity(
        db,
        actor_id=current_user.id,
        action="profile_updated",
        entity_type="user",
        entity_id=current_user.id,
        description=f"{current_user.full_name} updated their profile details.",
    )
    return UserRead.model_validate(current_user)


@router.post("/change-password", response_model=MessageResponse)
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )

    current_user.password_hash = hash_password(payload.new_password)
    db.commit()

    log_activity(
        db,
        actor_id=current_user.id,
        action="password_changed",
        entity_type="user",
        entity_id=current_user.id,
        description=f"{current_user.full_name} changed their password.",
    )
    return MessageResponse(message="Password changed successfully.")


@router.post("/photo", response_model=UserRead)
async def upload_profile_photo(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    photo_path = await save_uploaded_file(
        file, subfolder="photos", allowed_extensions=ALLOWED_IMAGE_EXTENSIONS
    )
    current_user.profile_photo_path = photo_path
    db.commit()
    db.refresh(current_user)

    log_activity(
        db,
        actor_id=current_user.id,
        action="profile_photo_updated",
        entity_type="user",
        entity_id=current_user.id,
        description=f"{current_user.full_name} updated their profile photograph.",
    )
    return UserRead.model_validate(current_user)


@router.delete("/photo", response_model=UserRead)
def remove_profile_photo(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.profile_photo_path:
        rel = current_user.profile_photo_path.lstrip("/")
        if rel.startswith("uploads/"):
            rel = rel[len("uploads/"):]
        upload_root = settings.upload_path.resolve()
        candidate = (upload_root / Path(rel)).resolve()
        if candidate.is_relative_to(upload_root):
            candidate.unlink(missing_ok=True)

        current_user.profile_photo_path = None
        db.commit()
        db.refresh(current_user)

        log_activity(
            db,
            actor_id=current_user.id,
            action="profile_photo_removed",
            entity_type="user",
            entity_id=current_user.id,
            description=f"{current_user.full_name} removed their profile photograph.",
        )
    return UserRead.model_validate(current_user)
