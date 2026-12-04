"""Persist response numbers per survey and session numbers per assignment.

Revision ID: 0009_persistent_display_numbers
Revises: 0008_assignment_viewed
"""
from alembic import op
import sqlalchemy as sa

revision = "0009_persistent_display_numbers"
down_revision = "0008_assignment_viewed"
branch_labels = None
depends_on = None


def _backfill(conn, table, parent, number, parent_table, counter):
    rows = conn.execute(sa.text(f"SELECT id, {parent} FROM {table} ORDER BY {parent}, id")).all()
    counts = {}
    statement = sa.text(f"UPDATE {table} SET {number} = :number WHERE id = :id")
    for row_id, parent_id in rows:
        counts[parent_id] = counts.get(parent_id, 0) + 1
        conn.execute(statement, {"number": counts[parent_id], "id": row_id})
    statement = sa.text(f"UPDATE {parent_table} SET {counter} = :number WHERE id = :id")
    for parent_id, count in counts.items():
        conn.execute(statement, {"number": count, "id": parent_id})


def upgrade():
    op.add_column("surveys", sa.Column("response_number_counter", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("survey_assignments", sa.Column("session_number_counter", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("responses", sa.Column("response_number", sa.Integer(), nullable=True))
    op.add_column("field_sessions", sa.Column("session_number", sa.Integer(), nullable=True))
    conn = op.get_bind()
    _backfill(conn, "responses", "survey_id", "response_number", "surveys", "response_number_counter")
    _backfill(conn, "field_sessions", "assignment_id", "session_number", "survey_assignments", "session_number_counter")
    with op.batch_alter_table("responses") as batch:
        batch.alter_column("response_number", existing_type=sa.Integer(), nullable=False)
        batch.create_unique_constraint("uq_response_survey_number", ["survey_id", "response_number"])
    with op.batch_alter_table("field_sessions") as batch:
        batch.alter_column("session_number", existing_type=sa.Integer(), nullable=False)
        batch.create_unique_constraint("uq_field_session_assignment_number", ["assignment_id", "session_number"])


def downgrade():
    with op.batch_alter_table("field_sessions") as batch:
        batch.drop_constraint("uq_field_session_assignment_number", type_="unique")
        batch.drop_column("session_number")
    with op.batch_alter_table("responses") as batch:
        batch.drop_constraint("uq_response_survey_number", type_="unique")
        batch.drop_column("response_number")
    op.drop_column("survey_assignments", "session_number_counter")
    op.drop_column("surveys", "response_number_counter")
