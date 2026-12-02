from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field, model_validator


class LoginRequest(BaseModel):
    identifier: Optional[str] = Field(default=None, min_length=1, max_length=255)
    email: Optional[str] = Field(default=None, min_length=1, max_length=255)
    password: str = Field(..., min_length=1)

    @model_validator(mode="after")
    def validate_identifier(self):
        raw = (self.identifier or self.email or "").strip()
        if not raw:
            raise ValueError("Please provide your registered email address or mobile number.")
        self.identifier = raw
        return self


class UserSummary(BaseModel):
    id: int
    full_name: str
    email: EmailStr
    phone_number: Optional[str] = None
    role: str
    approval_status: str
    rejection_reason: Optional[str] = None
    is_active: bool
    is_email_verified: bool
    address_city: Optional[str] = None
    skills_experience: Optional[str] = None
    profile_photo_path: Optional[str] = None
    supporting_doc_path: Optional[str] = None
    last_login_at: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserSummary


class VerifyEmailRequest(BaseModel):
    token: Optional[str] = None
    email: Optional[EmailStr] = None
    otp: Optional[str] = None


class ResendVerificationRequest(BaseModel):
    email: EmailStr


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=10)
    new_password: str = Field(..., min_length=8, max_length=128)


class MessageResponse(BaseModel):
    message: str
    dev_hint: Optional[dict] = None


class RegistrationResponse(BaseModel):
    message: str
    email_sent: bool
