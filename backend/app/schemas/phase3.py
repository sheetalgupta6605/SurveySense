from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


# ─── Teams ───────────────────────────────────────────────────────────────────

class TeamCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    description: Optional[str] = None
    region: Optional[str] = Field(None, max_length=150)


class TeamUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=150)
    description: Optional[str] = None
    region: Optional[str] = Field(None, max_length=150)
    is_active: Optional[bool] = None


class TeamMemberAdd(BaseModel):
    user_id: int
    team_role: str = "member"


class TeamMemberRead(BaseModel):
    id: int
    team_id: int
    user_id: int
    user_name: str
    user_email: str
    user_role: str
    team_role: str
    joined_at: datetime


class TeamRead(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    region: Optional[str] = None
    is_active: bool
    created_by: int
    created_at: datetime
    members: List[TeamMemberRead] = []


# ─── Permissions & Collaborators ─────────────────────────────────────────────

class PermissionGrantRequest(BaseModel):
    permission_code: str


class UserPermissionRead(BaseModel):
    id: int
    user_id: int
    permission_code: str
    granted_by: int
    granted_at: datetime
    model_config = {"from_attributes": True}


class CollaboratorUpsertRequest(BaseModel):
    user_id: int
    can_edit: bool = False
    can_view_responses: bool = True
    can_verify_responses: bool = False


class CollaboratorRead(BaseModel):
    id: int
    survey_id: int
    user_id: int
    user_name: str
    user_email: str
    can_edit: bool
    can_view_responses: bool
    can_verify_responses: bool
    created_at: datetime


# ─── Notifications & Reminders ───────────────────────────────────────────────

class NotificationRead(BaseModel):
    id: int
    user_id: int
    title: str
    message: str
    notification_type: str
    entity_type: Optional[str] = None
    entity_id: Optional[int] = None
    email_sent: bool
    sms_status: Optional[str] = None
    is_read: bool
    read_at: Optional[datetime] = None
    created_at: datetime
    model_config = {"from_attributes": True}


class NotificationListResponse(BaseModel):
    items: List[NotificationRead]
    total: int
    unread_count: int


class ReminderTriggerRequest(BaseModel):
    assignment_ids: Optional[List[int]] = None
    custom_message: Optional[str] = None
    also_email: bool = True
    also_sms: bool = False


# ─── Live Map ────────────────────────────────────────────────────────────────

class LiveTrailPoint(BaseModel):
    latitude: float
    longitude: float
    accuracy: Optional[float] = None
    recorded_at: datetime


class LiveSurveyorPin(BaseModel):
    session_id: int
    session_number: int
    assignment_id: int
    survey_id: int
    survey_title: str
    assigned_area: str
    surveyor_id: int
    surveyor_name: str
    surveyor_email: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    accuracy: Optional[float] = None
    started_at: datetime
    last_ping_at: datetime
    trail: List[LiveTrailPoint] = []
