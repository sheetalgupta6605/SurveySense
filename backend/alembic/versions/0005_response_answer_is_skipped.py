"""add is_skipped to response_answers

Revision ID: 0005_response_answer_is_skipped
Revises: 0004_optional_user_phone
Create Date: 2026-12-01 15:40:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "0005_response_answer_is_skipped"
down_revision = "0004_optional_user_phone"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "response_answers",
        sa.Column("is_skipped", sa.Boolean(), nullable=False, server_default=sa.text("0")),
    )


def downgrade() -> None:
    op.drop_column("response_answers", "is_skipped")
