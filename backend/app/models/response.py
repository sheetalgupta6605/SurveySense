from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, Boolean, Float, UniqueConstraint, event, select, update
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Response(Base):
    __tablename__ = "responses"
    __table_args__ = (UniqueConstraint("survey_id", "response_number", name="uq_response_survey_number"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    survey_id: Mapped[int] = mapped_column(ForeignKey("surveys.id", ondelete="RESTRICT"), nullable=False, index=True)
    response_number: Mapped[int] = mapped_column(Integer, nullable=False)
    survey_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    assignment_id: Mapped[int | None] = mapped_column(ForeignKey("survey_assignments.id", ondelete="SET NULL"), nullable=True, index=True)
    surveyor_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    field_session_id: Mapped[int | None] = mapped_column(ForeignKey("field_sessions.id", ondelete="SET NULL"), nullable=True, index=True)
    visit_latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    visit_longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    visit_accuracy: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    photo_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    capture_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    sync_id: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True, index=True)

    answers = relationship("ResponseAnswer", back_populates="response", cascade="all, delete-orphan")


class ResponseAnswer(Base):
    __tablename__ = "response_answers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    response_id: Mapped[int] = mapped_column(ForeignKey("responses.id", ondelete="CASCADE"), nullable=False, index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("survey_questions.id", ondelete="RESTRICT"), nullable=False, index=True)
    answer_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    selected_option_ids: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON list of option IDs
    number_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    boolean_value: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    rating_value: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_skipped: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    response = relationship("Response", back_populates="answers")


class FieldSession(Base):
    __tablename__ = "field_sessions"
    __table_args__ = (UniqueConstraint("assignment_id", "session_number", name="uq_field_session_assignment_number"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    assignment_id: Mapped[int] = mapped_column(ForeignKey("survey_assignments.id", ondelete="CASCADE"), nullable=False, index=True)
    surveyor_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    session_number: Mapped[int] = mapped_column(Integer, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    start_latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    start_longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    end_latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    end_longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    response_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    location_history = relationship("SessionLocationPoint", back_populates="session", cascade="all, delete-orphan")


class SessionLocationPoint(Base):
    __tablename__ = "session_location_points"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("field_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    accuracy: Mapped[float | None] = mapped_column(Float, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)

    session = relationship("FieldSession", back_populates="location_history")


def _next_number(connection, table, parent_id, counter):
    # UPDATE locks the parent row until commit, serializing concurrent allocations.
    connection.execute(update(table).where(table.c.id == parent_id).values({counter: table.c[counter] + 1}))
    return connection.execute(select(table.c[counter]).where(table.c.id == parent_id)).scalar_one()


@event.listens_for(Response, "before_insert")
def _assign_response_number(mapper, connection, target):
    if target.response_number is None:
        from app.models.survey import Survey
        target.response_number = _next_number(connection, Survey.__table__, target.survey_id, "response_number_counter")


@event.listens_for(FieldSession, "before_insert")
def _assign_session_number(mapper, connection, target):
    if target.session_number is None:
        from app.models.assignment import SurveyAssignment
        target.session_number = _next_number(connection, SurveyAssignment.__table__, target.assignment_id, "session_number_counter")
