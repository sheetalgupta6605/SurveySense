from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class AssignmentCreateRequest(BaseModel):
    survey_id: int
    surveyor_id: int
    assigned_area: str = Field(..., min_length=2, max_length=255)
    start_at: Optional[datetime] = None
    deadline_at: Optional[datetime] = None
    visit_target: Optional[int] = None
    notes: Optional[str] = None


class AssignmentUpdateRequest(BaseModel):
    assigned_area: Optional[str] = Field(None, min_length=2, max_length=255)
    start_at: Optional[datetime] = None
    deadline_at: Optional[datetime] = None
    visit_target: Optional[int] = None
    notes: Optional[str] = None
    status: Optional[str] = None


class AssignmentRead(BaseModel):
    id: int
    survey_id: int
    survey_title: Optional[str] = None
    surveyor_id: int
    surveyor_name: Optional[str] = None
    assigned_area: str
    status: str
    notes: Optional[str] = None
    start_at: Optional[datetime] = None
    deadline_at: Optional[datetime] = None
    visit_target: Optional[int] = None
    response_count: Optional[int] = 0
    viewed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    model_config = {"from_attributes": True}


class AssignmentListResponse(BaseModel):
    items: List[AssignmentRead]
    total: int
    page: int
    page_size: int
