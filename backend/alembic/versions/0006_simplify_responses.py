"""simplify responses and resequence survey and response IDs from 1

Revision ID: 0006_simplify_responses
Revises: 0005_response_answer_is_skipped
Create Date: 2026-12-01 16:45:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "0006_simplify_responses"
down_revision = "0005_response_answer_is_skipped"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_index("ix_responses_verification_status", table_name="responses")
    op.drop_column("responses", "verification_status")
    op.drop_column("responses", "is_offline_submission")

    conn = op.get_bind()
    conn.execute(sa.text("SET FOREIGN_KEY_CHECKS=0"))

    # Resequence existing surveys starting from 1
    survey_rows = conn.execute(sa.text("SELECT id FROM surveys ORDER BY id ASC")).fetchall()
    for new_id, (old_id,) in enumerate(survey_rows, start=1):
        if old_id != new_id:
            conn.execute(sa.text("UPDATE survey_questions SET survey_id = :new_id WHERE survey_id = :old_id"), {"new_id": new_id, "old_id": old_id})
            conn.execute(sa.text("UPDATE survey_assignments SET survey_id = :new_id WHERE survey_id = :old_id"), {"new_id": new_id, "old_id": old_id})
            conn.execute(sa.text("UPDATE survey_collaborators SET survey_id = :new_id WHERE survey_id = :old_id"), {"new_id": new_id, "old_id": old_id})
            conn.execute(sa.text("UPDATE responses SET survey_id = :new_id WHERE survey_id = :old_id"), {"new_id": new_id, "old_id": old_id})
            conn.execute(sa.text("UPDATE surveys SET id = :new_id WHERE id = :old_id"), {"new_id": new_id, "old_id": old_id})
    next_survey_id = len(survey_rows) + 1
    conn.execute(sa.text(f"ALTER TABLE surveys AUTO_INCREMENT = {next_survey_id}"))

    # Resequence existing responses starting from 1
    response_rows = conn.execute(sa.text("SELECT id FROM responses ORDER BY id ASC")).fetchall()
    for new_id, (old_id,) in enumerate(response_rows, start=1):
        if old_id != new_id:
            conn.execute(sa.text("UPDATE response_answers SET response_id = :new_id WHERE response_id = :old_id"), {"new_id": new_id, "old_id": old_id})
            conn.execute(sa.text("UPDATE responses SET id = :new_id WHERE id = :old_id"), {"new_id": new_id, "old_id": old_id})
    next_resp_id = len(response_rows) + 1
    conn.execute(sa.text(f"ALTER TABLE responses AUTO_INCREMENT = {next_resp_id}"))

    conn.execute(sa.text("SET FOREIGN_KEY_CHECKS=1"))


def downgrade() -> None:
    op.add_column(
        "responses",
        sa.Column("is_offline_submission", sa.Boolean(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column(
        "responses",
        sa.Column(
            "verification_status",
            sa.Enum("verified", "unverified", "outside_assigned_area", "pending_review", name="visitverificationstatus"),
            nullable=False,
            server_default="unverified",
        ),
    )
    op.create_index("ix_responses_verification_status", "responses", ["verification_status"])
