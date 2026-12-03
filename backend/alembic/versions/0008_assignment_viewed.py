"""Track newly assigned work until the surveyor opens it.

Revision ID: 0008_assignment_viewed
Revises: 0007_google_connections
"""
from alembic import op
import sqlalchemy as sa

revision = "0008_assignment_viewed"
down_revision = "0007_google_connections"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("survey_assignments", sa.Column("viewed_at", sa.DateTime(timezone=True), nullable=True))
    # Existing assignments predate this feature and should not all appear new.
    op.execute("UPDATE survey_assignments SET viewed_at = created_at WHERE viewed_at IS NULL")


def downgrade():
    op.drop_column("survey_assignments", "viewed_at")
