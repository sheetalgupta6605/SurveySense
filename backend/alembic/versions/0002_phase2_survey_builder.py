"""Phase 2 - survey builder, assignments, responses, field sessions

Revision ID: 0002_phase2_survey_builder
Revises: 0001_phase1_initial
Create Date: 2026-11-30 15:05:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_phase2_survey_builder"
down_revision: Union[str, None] = "0001_phase1_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- survey_questions ---
    op.create_table(
        "survey_questions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("survey_id", sa.Integer(), nullable=False),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column(
            "question_type",
            sa.Enum(
                "single_choice", "multiple_choice", "checkbox",
                "short_text", "long_text", "number", "yes_no", "rating",
                name="questiontype",
            ),
            nullable=False,
        ),
        sa.Column("order_index", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_required", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("min_rating", sa.Integer(), nullable=True),
        sa.Column("max_rating", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["survey_id"], ["surveys.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_survey_questions_id", "survey_questions", ["id"])
    op.create_index("ix_survey_questions_survey_id", "survey_questions", ["survey_id"])

    # --- survey_options ---
    op.create_table(
        "survey_options",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("question_id", sa.Integer(), nullable=False),
        sa.Column("option_text", sa.String(length=500), nullable=False),
        sa.Column("order_index", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["question_id"], ["survey_questions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_survey_options_id", "survey_options", ["id"])
    op.create_index("ix_survey_options_question_id", "survey_options", ["question_id"])

    # Update survey_assignments to full Phase 2 spec (add visit_target)
    op.add_column("survey_assignments", sa.Column("visit_target", sa.Integer(), nullable=True))

    # --- field_sessions ---
    op.create_table(
        "field_sessions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("assignment_id", sa.Integer(), nullable=False),
        sa.Column("surveyor_id", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("start_latitude", sa.Float(), nullable=True),
        sa.Column("start_longitude", sa.Float(), nullable=True),
        sa.Column("end_latitude", sa.Float(), nullable=True),
        sa.Column("end_longitude", sa.Float(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("response_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.ForeignKeyConstraint(["assignment_id"], ["survey_assignments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["surveyor_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_field_sessions_id", "field_sessions", ["id"])
    op.create_index("ix_field_sessions_assignment_id", "field_sessions", ["assignment_id"])
    op.create_index("ix_field_sessions_surveyor_id", "field_sessions", ["surveyor_id"])
    op.create_index("ix_field_sessions_is_active", "field_sessions", ["is_active"])

    # --- session_location_points ---
    op.create_table(
        "session_location_points",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("accuracy", sa.Float(), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["field_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_session_location_points_id", "session_location_points", ["id"])
    op.create_index("ix_session_location_points_session_id", "session_location_points", ["session_id"])
    op.create_index("ix_session_location_points_recorded_at", "session_location_points", ["recorded_at"])

    # --- responses ---
    op.create_table(
        "responses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("survey_id", sa.Integer(), nullable=False),
        sa.Column("survey_version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("assignment_id", sa.Integer(), nullable=True),
        sa.Column("surveyor_id", sa.Integer(), nullable=False),
        sa.Column("field_session_id", sa.Integer(), nullable=True),
        sa.Column("visit_latitude", sa.Float(), nullable=True),
        sa.Column("visit_longitude", sa.Float(), nullable=True),
        sa.Column("visit_accuracy", sa.Float(), nullable=True),
        sa.Column("location_description", sa.String(length=500), nullable=True),
        sa.Column("photo_path", sa.String(length=500), nullable=True),
        sa.Column("capture_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_offline_submission", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("sync_id", sa.String(length=64), nullable=True),
        sa.Column(
            "verification_status",
            sa.Enum(
                "verified", "unverified", "outside_assigned_area", "pending_review",
                name="visitverificationstatus",
            ),
            nullable=False,
            server_default="unverified",
        ),
        sa.ForeignKeyConstraint(["assignment_id"], ["survey_assignments.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["field_session_id"], ["field_sessions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["survey_id"], ["surveys.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["surveyor_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sync_id"),
    )
    op.create_index("ix_responses_id", "responses", ["id"])
    op.create_index("ix_responses_survey_id", "responses", ["survey_id"])
    op.create_index("ix_responses_assignment_id", "responses", ["assignment_id"])
    op.create_index("ix_responses_surveyor_id", "responses", ["surveyor_id"])
    op.create_index("ix_responses_field_session_id", "responses", ["field_session_id"])
    op.create_index("ix_responses_verification_status", "responses", ["verification_status"])

    # --- response_answers ---
    op.create_table(
        "response_answers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("response_id", sa.Integer(), nullable=False),
        sa.Column("question_id", sa.Integer(), nullable=False),
        sa.Column("answer_text", sa.Text(), nullable=True),
        sa.Column("selected_option_ids", sa.Text(), nullable=True),
        sa.Column("number_value", sa.Float(), nullable=True),
        sa.Column("boolean_value", sa.Boolean(), nullable=True),
        sa.Column("rating_value", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["question_id"], ["survey_questions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["response_id"], ["responses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_response_answers_id", "response_answers", ["id"])
    op.create_index("ix_response_answers_response_id", "response_answers", ["response_id"])
    op.create_index("ix_response_answers_question_id", "response_answers", ["question_id"])


def downgrade() -> None:
    op.drop_table("response_answers")
    op.drop_table("responses")
    op.drop_table("session_location_points")
    op.drop_table("field_sessions")
    op.drop_column("survey_assignments", "visit_target")
    op.drop_table("survey_options")
    op.drop_table("survey_questions")
