import unittest
from sqlalchemy import event
from app.models.response import FieldSession
from app.services.gps_service import session_details, session_details_many
from tests import test_excel_export


class LiveMapBatchTest(unittest.TestCase):
    def setUp(self):
        test_excel_export.ExcelExportTest.setUp(self)

    def tearDown(self):
        test_excel_export.ExcelExportTest.tearDown(self)

    def test_batched_sessions_preserve_details_and_limit_queries(self):
        with self.session() as db:
            first = db.query(FieldSession).one()
            second = FieldSession(assignment_id=first.assignment_id, surveyor_id=first.surveyor_id,
                                  started_at=first.started_at, ended_at=first.ended_at,
                                  start_latitude=first.start_latitude, start_longitude=first.start_longitude,
                                  is_active=False, response_count=0)
            db.add(second)
            db.commit()
            sessions = db.query(FieldSession).order_by(FieldSession.id).all()
            expected = [session_details(db, session) for session in sessions]
            queries = []
            def count_queries(conn, cursor, statement, parameters, context, executemany):
                queries.append(statement)
            event.listen(self.engine, "before_cursor_execute", count_queries)
            try:
                result = session_details_many(db, sessions)
            finally:
                event.remove(self.engine, "before_cursor_execute", count_queries)
            self.assertEqual(result, expected)
            self.assertLessEqual(len(queries), 5)