from datetime import datetime, timedelta, timezone
import re
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import get_current_jti, get_current_user, require_admin
from app.core.security import (
    create_access_token,
    generate_otp,
    generate_secure_token,
    hash_password,
    hash_token,
    hash_verification_otp,
    verify_password,
)
from app.models.email_outbox import EmailOutbox
from app.models.token import AuthToken, TokenType, UserSession
from app.models.user import ApprovalStatus, User, UserRole
from app.schemas.auth import (
    AuthTokenResponse,
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    RegistrationResponse,
    ResendVerificationRequest,
    ResetPasswordRequest,
    UserSummary,
    VerifyEmailRequest,
)
from app.services.activity_service import log_activity
from app.services.email_service import send_password_reset_email, send_verification_email
from app.services.file_service import (
    ALLOWED_DOC_EXTENSIONS,
    ALLOWED_IMAGE_EXTENSIONS,
    save_uploaded_file,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])
settings = get_settings()


def _create_verification_token(db: Session, user: User) -> tuple[str, str]:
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
    return raw_token, otp


@router.post("/register", response_model=RegistrationResponse, status_code=status.HTTP_201_CREATED)
async def register_surveyor(
    full_name: str = Form(..., min_length=2, max_length=150),
    email: str = Form(...),
    phone_number: Optional[str] = Form(None, max_length=30),
    password: str = Form(..., min_length=8, max_length=128),
    address_city: Optional[str] = Form(None),
    skills_experience: Optional[str] = Form(None),
    profile_photo: Optional[UploadFile] = File(None),
    supporting_document: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
):
    normalized_email = email.strip().lower()
    if "@" not in normalized_email or "." not in normalized_email.split("@")[-1]:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid email address.")

    existing = db.query(User).filter(User.email == normalized_email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )

    photo_path = None
    if profile_photo and profile_photo.filename:
        photo_path = await save_uploaded_file(
            profile_photo, subfolder="photos", allowed_extensions=ALLOWED_IMAGE_EXTENSIONS
        )

    doc_path = None
    if supporting_document and supporting_document.filename:
        doc_path = await save_uploaded_file(
            supporting_document, subfolder="docs", allowed_extensions=ALLOWED_DOC_EXTENSIONS
        )

    cleaned_phone = phone_number.strip() if phone_number else None
    if cleaned_phone == "":
        cleaned_phone = None
    if cleaned_phone is not None and len(cleaned_phone) < 7:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Phone number must be at least 7 characters.",
        )

    user = User(
        full_name=full_name.strip(),
        email=normalized_email,
        phone_number=cleaned_phone,
        password_hash=hash_password(password),
        role=UserRole.SURVEYOR,
        approval_status=ApprovalStatus.PENDING_APPROVAL,
        is_active=True,
        is_email_verified=False,
        address_city=address_city.strip() if address_city else None,
        skills_experience=skills_experience.strip() if skills_experience else None,
        profile_photo_path=photo_path,
        supporting_doc_path=doc_path,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    raw_token, otp = _create_verification_token(db, user)
    outbox = send_verification_email(
        db,
        recipient_email=user.email,
        full_name=user.full_name,
        raw_token=raw_token,
        otp=otp,
    )
    log_activity(
        db,
        actor_id=user.id,
        action="surveyor_registered",
        entity_type="user",
        entity_id=user.id,
        description=f"Surveyor {user.full_name} ({user.email}) registered and awaits email verification & approval.",
    )

    return RegistrationResponse(
        message=("Registration successful. Please check your email for the verification OTP."
                 if outbox.status == "sent" else
                 "Registration successful, but the verification email could not be sent. Please use Resend on the verification page."),
        email_sent=outbox.status == "sent",
    )


def _normalize_phone_digits(raw: str) -> str:
    return re.sub(r"\D", "", raw)


def _find_user_by_identifier(db: Session, identifier: str) -> User | None:
    cleaned = identifier.strip()
    if "@" in cleaned:
        return db.query(User).filter(User.email == cleaned.lower()).first()

    # Exact stripped phone match first
    exact_matches = db.query(User).filter(User.phone_number == cleaned).all()
    if len(exact_matches) == 1:
        return exact_matches[0]
    if len(exact_matches) > 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Multiple accounts use this mobile number. Please sign in with your email address.",
        )

    # Normalized phone comparison (supports spaces, hyphens, country code variations like +91XXXXXXXXXX vs XXXXXXXXXX)
    norm_compact = re.sub(r"[\s\-\(\)\.]", "", cleaned)
    input_digits = _normalize_phone_digits(cleaned)
    if len(input_digits) < 7:
        return None

    candidates = db.query(User).filter(User.phone_number.is_not(None)).all()
    matched = []
    for candidate in candidates:
        stored = (candidate.phone_number or "").strip()
        if not stored:
            continue
        stored_compact = re.sub(r"[\s\-\(\)\.]", "", stored)
        stored_digits = _normalize_phone_digits(stored)
        if stored_compact == norm_compact or stored_digits == input_digits:
            matched.append(candidate)
        elif len(input_digits) == 10 and len(stored_digits) > 10 and stored_digits.endswith(input_digits):
            matched.append(candidate)
        elif len(stored_digits) == 10 and len(input_digits) > 10 and input_digits.endswith(stored_digits):
            matched.append(candidate)

    if len(matched) == 1:
        return matched[0]
    if len(matched) > 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Multiple accounts use this mobile number. Please sign in with your email address.",
        )
    return None


@router.post("/login", response_model=AuthTokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = _find_user_by_identifier(db, payload.identifier or "")
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email/mobile number or password.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is deactivated. Please contact an administrator.",
        )

    if not user.is_email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email address is not verified. Please verify your email first.",
        )

    jti = uuid.uuid4().hex
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    session = UserSession(
        user_id=user.id,
        jti=jti,
        expires_at=expires_at,
        user_agent=request.headers.get("user-agent", "")[:300],
        ip_address=request.client.host if request.client else None,
    )
    user.last_login_at = datetime.now(timezone.utc)
    db.add(session)
    db.commit()
    db.refresh(user)

    token = create_access_token(
        subject=str(user.id),
        role=user.role.value,
        session_id=jti,
    )
    return AuthTokenResponse(access_token=token, user=UserSummary.model_validate(user))


@router.post("/logout", response_model=MessageResponse)
def logout(
    current_user: User = Depends(get_current_user),
    jti: Optional[str] = Depends(get_current_jti),
    db: Session = Depends(get_db),
):
    if jti:
        session = (
            db.query(UserSession)
            .filter(UserSession.jti == jti, UserSession.user_id == current_user.id)
            .first()
        )
        if session and session.revoked_at is None:
            session.revoked_at = datetime.now(timezone.utc)
            db.commit()
    return MessageResponse(message="Logged out successfully.")


@router.get("/me", response_model=UserSummary)
def get_me(current_user: User = Depends(get_current_user)):
    return UserSummary.model_validate(current_user)


@router.post("/verify-email", response_model=MessageResponse)
def verify_email(payload: VerifyEmailRequest, db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    token_row = None

    if payload.token:
        token_row = (
            db.query(AuthToken)
            .filter(
                AuthToken.token_type == TokenType.EMAIL_VERIFICATION,
                AuthToken.token_hash == hash_token(payload.token.strip()),
                AuthToken.used_at.is_(None),
            )
            .first()
        )
    elif payload.email and payload.otp:
        user = db.query(User).filter(User.email == payload.email.strip().lower()).first()
        if user:
            token_row = (
                db.query(AuthToken)
                .filter(
                    AuthToken.user_id == user.id,
                    AuthToken.token_type == TokenType.EMAIL_VERIFICATION,
                    AuthToken.otp_hash.in_([hash_verification_otp(payload.otp.strip()), hash_token(payload.otp.strip())]),
                    AuthToken.used_at.is_(None),
                )
                .order_by(AuthToken.created_at.desc())
                .first()
            )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either a verification token or both email and OTP.",
        )

    if not token_row:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or already used verification token/OTP.",
        )

    expires_at = token_row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification token has expired. Please request a new one.",
        )

    user = db.query(User).filter(User.id == token_row.user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    db.query(AuthToken).filter(
        AuthToken.user_id == user.id,
        AuthToken.token_type == TokenType.EMAIL_VERIFICATION,
        AuthToken.used_at.is_(None),
    ).update({"used_at": now}, synchronize_session=False)
    user.is_email_verified = True
    db.commit()

    log_activity(
        db,
        actor_id=user.id,
        action="email_verified",
        entity_type="user",
        entity_id=user.id,
        description=f"{user.full_name} ({user.email}) verified their email address.",
    )
    return MessageResponse(message="Email verified successfully. You may now log in.")


@router.post("/resend-verification", response_model=MessageResponse, response_model_exclude_none=True)
def resend_verification(payload: ResendVerificationRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.strip().lower()).with_for_update().first()
    if not user:
        return MessageResponse(message="If an unverified account exists, a verification email has been sent.")
    if user.is_email_verified:
        return MessageResponse(message="This email address is already verified.")

    now = datetime.now(timezone.utc)
    recent = (db.query(AuthToken).filter(
        AuthToken.user_id == user.id,
        AuthToken.token_type == TokenType.EMAIL_VERIFICATION,
        AuthToken.created_at >= now - timedelta(hours=1),
    ).order_by(AuthToken.created_at.desc()).all())
    if recent:
        latest = recent[0].created_at
        if latest.tzinfo is None:
            latest = latest.replace(tzinfo=timezone.utc)
        if now - latest < timedelta(seconds=60) or len(recent) >= 5:
            raise HTTPException(status_code=429, detail="Too many verification requests. Please wait before trying again.")
    raw_token, otp = _create_verification_token(db, user)
    outbox = send_verification_email(
        db,
        recipient_email=user.email,
        full_name=user.full_name,
        raw_token=raw_token,
        otp=otp,
    )
    if outbox.status != "sent":
        raise HTTPException(status_code=503, detail="We could not send the verification email. Please try Resend again later.")
    return MessageResponse(message="Verification email sent. Please check your inbox.")


@router.post("/forgot-password", response_model=MessageResponse)
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.strip().lower()).first()
    dev_hint = None
    if user and user.is_active:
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
        if settings.ENVIRONMENT == "development":
            dev_hint = outbox.dev_metadata

    return MessageResponse(
        message="If an account with that email exists, a password reset link has been sent.",
        dev_hint=dev_hint,
    )


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    token_row = (
        db.query(AuthToken)
        .filter(
            AuthToken.token_type == TokenType.PASSWORD_RESET,
            AuthToken.token_hash == hash_token(payload.token.strip()),
            AuthToken.used_at.is_(None),
        )
        .first()
    )
    if not token_row:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or already used password reset token.",
        )

    expires_at = token_row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password reset token has expired.",
        )

    user = db.query(User).filter(User.id == token_row.user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    token_row.used_at = now
    user.password_hash = hash_password(payload.new_password)
    db.query(UserSession).filter(
        UserSession.user_id == user.id, UserSession.revoked_at.is_(None)
    ).update({"revoked_at": now})
    db.commit()

    log_activity(
        db,
        actor_id=user.id,
        action="password_reset",
        entity_type="user",
        entity_id=user.id,
        description=f"{user.full_name} ({user.email}) reset their password.",
    )
    return MessageResponse(message="Password has been reset successfully. Please log in with your new password.")


@router.get("/dev-outbox")
def get_dev_outbox(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if settings.ENVIRONMENT != "development":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not available.")
    rows = db.query(EmailOutbox).order_by(EmailOutbox.created_at.desc()).limit(25).all()
    return [
        {
            "id": r.id,
            "recipient_email": r.recipient_email,
            "subject": r.subject,
            "email_type": r.email_type,
            "status": r.status,
            "dev_metadata": None if r.email_type in {"email_verification", "admin_invitation"} else r.dev_metadata,
            "created_at": r.created_at,
        }
        for r in rows
    ]
