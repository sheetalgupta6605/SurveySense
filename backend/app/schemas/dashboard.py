from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel

from app.schemas.user import UserRead


class ActivityRead(BaseModel):
    id: int
    actor_id: Optional[int] = None
    actor_name: Optional[str] = None
    action: str
    entity_type: str
    entity_id: Optional[int] = None
    description: str
    created_at: datetime

    model_config = {"from_attributes": True}


class AdminDashboardStats(BaseModel):
    total_users: int
    approved_surveyors: int
    pending_approvals: int
    active_surveys: int
    total_surveys: int
    assignments_count: int
    completed_assignments_count: int
    recent_registrations: List[UserRead]
    recent_activities: List[ActivityRead]


class SurveyorDashboardStats(BaseModel):
    approval_status: str
    is_email_verified: bool
    published_surveys_count: int
    assigned_count: int
    completed_assignments_count: int
