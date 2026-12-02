from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field

from app.schemas.question import QuestionCreate


class SurveyCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=255)
    description: Optional[str] = None
    instructions: Optional[str] = None
    category: str = Field(..., min_length=2, max_length=120)
    target_area: str = Field(..., min_length=2, max_length=255)
    publish_now: bool = False
    questions: Optional[List[QuestionCreate]] = None


class SurveyUpdateRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=3, max_length=255)
    description: Optional[str] = None
    instructions: Optional[str] = None
    category: Optional[str] = Field(None, min_length=2, max_length=120)
    target_area: Optional[str] = Field(None, min_length=2, max_length=255)


class SurveyRead(BaseModel):
    id: int
    title: str
    description: Optional[str] = None
    instructions: Optional[str] = None
    category: str
    target_area: str
    status: str
    version: int
    created_by: int
    creator_name: Optional[str] = None
    published_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class SurveyListResponse(BaseModel):
    items: List[SurveyRead]
    total: int
    page: int
    page_size: int
