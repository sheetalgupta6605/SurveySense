"""Store encrypted Google credentials per administrator.

Revision ID: 0007_google_connections
Revises: 0006_simplify_responses
"""
from alembic import op
import sqlalchemy as sa

revision = "0007_google_connections"
down_revision = "0006_simplify_responses"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("google_connections", sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True), sa.Column("refresh_token_ciphertext", sa.Text(), nullable=False))


def downgrade():
    op.drop_table("google_connections")
