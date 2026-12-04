from datetime import datetime
from typing import List, Optional, Any
from pydantic import BaseModel, Field


class AnswerSubmit(BaseModel):
    question_id: int
    answer_text: Optional[str] = None
    selected_option_ids: Optional[List[int]] = None
    number_value: Optional[float] = None
    boolean_value: Optional[bool] = None
    rating_value: Optional[int] = None
    is_skipped: bool = False


class ResponseSubmit(BaseModel):
    assignment_id: Optional[int] = None
    field_session_id: Optional[int] = None
    visit_latitude: float = Field(..., ge=-90, le=90, allow_inf_nan=False)
    visit_longitude: float = Field(..., ge=-180, le=180, allow_inf_nan=False)
    visit_accuracy: Optional[float] = Field(None, ge=0, allow_inf_nan=False)
    location_description: Optional[str] = Field(None, max_length=500)
    capture_timestamp: datetime
    answers: List[AnswerSubmit] = Field(..., min_length=0)
    sync_id: Optional[str] = None


class AnswerRead(BaseModel):
    id: int
    question_id: int
    question_text: Optional[str] = None
    question_type: Optional[str] = None
    answer_text: Optional[str] = None
    selected_option_ids: Optional[str] = None
    selected_option_texts: List[str] = []
    number_value: Optional[float] = None
    boolean_value: Optional[bool] = None
    rating_value: Optional[int] = None
    is_skipped: bool = False
    model_config = {"from_attributes": True}


class ResponseRead(BaseModel):
    id: int
    response_number: Optional[int] = None
    survey_id: int
    survey_title: Optional[str] = None
    survey_version: int
    assignment_id: Optional[int] = None
    surveyor_id: int
    surveyor_name: Optional[str] = None
    field_session_id: Optional[int] = None
    visit_latitude: Optional[float] = None
    visit_longitude: Optional[float] = None
    visit_accuracy: Optional[float] = None
    location_description: Optional[str] = None
    capture_timestamp: datetime
    submitted_at: datetime
    sync_id: Optional[str] = None
    answers: List[AnswerRead] = []
    model_config = {"from_attributes": True}


class ResponseListResponse(BaseModel):
    items: List[ResponseRead]
    total: int
    page: int
    page_size: int


class SurveyResponseGroupRead(BaseModel):
    survey_id: int
    survey_title: str
    surveyor_id: int
    surveyor_name: str
    surveyors: List[str] = []
    total_responses: int
    latest_submitted_at: datetime


class SurveyResponseGroupListResponse(BaseModel):
    items: List[SurveyResponseGroupRead]
    total: int
    page: int
    page_size: int


class FieldSessionCreate(BaseModel):
    assignment_id: int
    start_latitude: float = Field(..., ge=-90, le=90, allow_inf_nan=False)
    start_longitude: float = Field(..., ge=-180, le=180, allow_inf_nan=False)
    start_accuracy: Optional[float] = Field(None, ge=0, allow_inf_nan=False)


class LocationPoint(BaseModel):
    latitude: float = Field(..., ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(..., ge=-180, le=180, allow_inf_nan=False)
    accuracy: Optional[float] = Field(None, ge=0, allow_inf_nan=False)
    recorded_at: Optional[datetime] = None


class FieldSessionRead(BaseModel):
    id: int
    session_number: int
    assignment_id: int
    surveyor_id: int
    started_at: datetime
    ended_at: Optional[datetime] = None
    start_latitude: Optional[float] = None
    start_longitude: Optional[float] = None
    end_latitude: Optional[float] = None
    end_longitude: Optional[float] = None
    is_active: bool
    response_count: int
    model_config = {"from_attributes": True}
