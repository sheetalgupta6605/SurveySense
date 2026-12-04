import importlib.util
from pathlib import Path
import unittest
from datetime import datetime, timezone

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, text
from app.models.response import Response, FieldSession
from tests.test_excel_export import ExcelExportTest


class PersistentNumbersTest(ExcelExportTest):
    def test_numbers_survive_deletion_and_new_sessions(self):
        with self.session() as db:
            first = db.query(Response).filter_by(survey_id=self.first_id).one()
            other = db.query(Response).filter_by(survey_id=self.second_id).one()
            session = db.query(FieldSession).one()
            self.assertEqual((first.response_number, other.response_number, session.session_number), (1, 1, 1))
            assignment_id = session.assignment_id
            new_session = FieldSession(assignment_id=assignment_id, surveyor_id=self.surveyor_id, is_active=False)
            db.add(new_session); db.flush()
            self.assertEqual(new_session.session_number, 2)
            new_response = Response(survey_id=self.first_id, surveyor_id=self.surveyor_id,
                                    field_session_id=new_session.id, capture_timestamp=datetime.now(timezone.utc))
            db.add(new_response); db.flush()
            self.assertEqual(new_response.response_number, 2)
            db.delete(first); db.flush()
            third = Response(survey_id=self.first_id, surveyor_id=self.surveyor_id, capture_timestamp=datetime.now(timezone.utc))
            db.add(third); db.flush()
            self.assertEqual((new_response.response_number, third.response_number), (2, 3))


class MigrationTest(unittest.TestCase):
    def test_existing_records_backfilled_and_ids_preserved(self):
        path = Path(__file__).resolve().parents[1] / "alembic/versions/0009_persistent_display_numbers.py"
        spec = importlib.util.spec_from_file_location("number_migration", path)
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        engine = create_engine("sqlite://")
        with engine.begin() as conn:
            for statement in [
                "CREATE TABLE surveys (id INTEGER PRIMARY KEY)",
                "CREATE TABLE survey_assignments (id INTEGER PRIMARY KEY)",
                "CREATE TABLE responses (id INTEGER PRIMARY KEY, survey_id INTEGER NOT NULL)",
                "CREATE TABLE field_sessions (id INTEGER PRIMARY KEY, assignment_id INTEGER NOT NULL)",
                "INSERT INTO surveys VALUES (1), (2)",
                "INSERT INTO survey_assignments VALUES (5), (6)",
                "INSERT INTO responses VALUES (10,1), (11,2), (12,1)",
                "INSERT INTO field_sessions VALUES (20,5), (21,6), (22,5)",
            ]: conn.execute(text(statement))
            module.op = Operations(MigrationContext.configure(conn))
            module.upgrade()
            self.assertEqual(conn.execute(text("SELECT id, response_number FROM responses ORDER BY id")).all(), [(10,1),(11,1),(12,2)])
            self.assertEqual(conn.execute(text("SELECT id, session_number FROM field_sessions ORDER BY id")).all(), [(20,1),(21,1),(22,2)])
            self.assertEqual(conn.execute(text("SELECT response_number_counter FROM surveys ORDER BY id")).scalars().all(), [2,1])
            self.assertEqual(conn.execute(text("SELECT session_number_counter FROM survey_assignments ORDER BY id")).scalars().all(), [2,1])
        engine.dispose()
