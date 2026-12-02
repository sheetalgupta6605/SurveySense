"""make users.phone_number nullable for admin user creation

Revision ID: 0004_optional_user_phone
Revises: 0003_phase3_live_teams
Create Date: 2026-11-30 16:26:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "0004_optional_user_phone"
down_revision = "0003_phase3_live_teams"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "users",
        "phone_number",
        existing_type=sa.String(length=30),
        nullable=True,
    )


def downgrade() -> None:
    op.execute("UPDATE users SET phone_number = '' WHERE phone_number IS NULL")
    op.alter_column(
        "users",
        "phone_number",
        existing_type=sa.String(length=30),
        nullable=False,
    )
