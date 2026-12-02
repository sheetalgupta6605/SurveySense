from datetime import datetime, timezone
import enum

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class PermissionCode(str, enum.Enum):
    SURVEYS_CREATE = "surveys:create"
    SURVEYS_EDIT = "surveys:edit"
    SURVEYS_PUBLISH = "surveys:publish"
    ASSIGNMENTS_MANAGE = "assignments:manage"
    RESPONSES_VIEW = "responses:view"
    RESPONSES_VERIFY = "responses:verify"
    TEAMS_MANAGE = "teams:manage"
    LIVE_MAP_VIEW = "live_map:view"
    AUDIT_LOGS_VIEW = "audit_logs:view"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class UserPermission(Base):
    __tablename__ = "user_permissions"
    __table_args__ = (UniqueConstraint("user_id", "permission_code", name="uq_user_perm"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    permission_code: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    granted_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class SurveyCollaborator(Base):
    __tablename__ = "survey_collaborators"
    __table_args__ = (UniqueConstraint("survey_id", "user_id", name="uq_survey_collab"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    survey_id: Mapped[int] = mapped_column(ForeignKey("surveys.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    can_edit: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    can_view_responses: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    can_verify_responses: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    added_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
