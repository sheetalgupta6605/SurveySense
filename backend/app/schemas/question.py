from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class OptionCreate(BaseModel):
    option_text: str = Field(..., min_length=1, max_length=500)
    order_index: int = 0


class OptionRead(BaseModel):
    id: int
    option_text: str
    order_index: int
    model_config = {"from_attributes": True}


class QuestionCreate(BaseModel):
    question_text: str = Field(..., min_length=1)
    question_type: str
    order_index: int = 0
    is_required: bool = False
    min_rating: Optional[int] = None
    max_rating: Optional[int] = None
    options: List[OptionCreate] = []


class QuestionUpdate(BaseModel):
    question_text: Optional[str] = None
    question_type: Optional[str] = None
    order_index: Optional[int] = None
    is_required: Optional[bool] = None
    min_rating: Optional[int] = None
    max_rating: Optional[int] = None
    options: Optional[List[OptionCreate]] = None


class QuestionRead(BaseModel):
    id: int
    survey_id: int
    question_text: str
    question_type: str
    order_index: int
    is_required: bool
    min_rating: Optional[int] = None
    max_rating: Optional[int] = None
    options: List[OptionRead] = []
    created_at: datetime
    model_config = {"from_attributes": True}


class SurveyWithQuestionsRead(BaseModel):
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
    questions: List[QuestionRead] = []
    model_config = {"from_attributes": True}
