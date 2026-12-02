from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator


class UserRead(BaseModel):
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
    approved_by: Optional[int] = None
    approved_at: Optional[datetime] = None
    last_login_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class UserListResponse(BaseModel):
    items: List[UserRead]
    total: int
    page: int
    page_size: int


class AdminCreateUserRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    email: EmailStr
    phone_number: Optional[str] = Field(None, min_length=7, max_length=30)
    password: Optional[str] = Field(None, min_length=8, max_length=128)
    role: str = Field("surveyor", pattern="^(admin|surveyor)$")
    address_city: Optional[str] = Field(None, max_length=255)
    skills_experience: Optional[str] = None
    auto_approve: bool = True
    send_invitation_email: bool = True

    @field_validator("phone_number", mode="before")
    @classmethod
    def empty_phone_to_none(cls, v):
        if isinstance(v, str) and not v.strip():
            return None
        return v


class AdminUpdateUserRequest(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=150)
    email: Optional[EmailStr] = None
    phone_number: Optional[str] = Field(None, min_length=7, max_length=30)
    address_city: Optional[str] = Field(None, max_length=255)
    skills_experience: Optional[str] = None
    role: Optional[str] = Field(None, pattern="^(admin|surveyor)$")
    is_active: Optional[bool] = None

    @field_validator("phone_number", mode="before")
    @classmethod
    def empty_phone_to_none(cls, v):
        if isinstance(v, str) and not v.strip():
            return None
        return v


class AdminSetPasswordRequest(BaseModel):
    new_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_password_bytes(cls, value):
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password must be no more than 72 UTF-8 bytes.")
        return value


class RejectSurveyorRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=150)
    email: Optional[EmailStr] = None
    phone_number: Optional[str] = Field(None, min_length=7, max_length=30)
    address_city: Optional[str] = Field(None, max_length=255)
    skills_experience: Optional[str] = None

    @field_validator("phone_number", mode="before")
    @classmethod
    def empty_phone_to_none(cls, v):
        if isinstance(v, str) and not v.strip():
            return None
        return v


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=8, max_length=128)
