import io
import unittest
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.deps import get_current_user, require_admin
from app.core.security import hash_password
from app.main import app
from app.models.assignment import AssignmentStatus, SurveyAssignment
from app.models.question import QuestionType, SurveyOption, SurveyQuestion
from app.models.response import FieldSession, Response, ResponseAnswer, SessionLocationPoint
from app.models.survey import Survey, SurveyStatus
from app.models.user import ApprovalStatus, User, UserRole
from app.services.gps_service import session_details
from app.schemas.response import ResponseSubmit
from pydantic import ValidationError


class ExcelExportTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(bind=self.engine, expire_on_commit=False)
        def override_db():
            db = self.session()
            try:
                yield db
            finally:
                db.close()
        app.dependency_overrides[get_db] = override_db
        self.client = TestClient(app)
        with self.session() as db:
            admin = User(full_name="Admin", email="admin@example.com", password_hash=hash_password("Password123!"), role=UserRole.ADMIN, approval_status=ApprovalStatus.APPROVED, is_active=True, is_email_verified=True)
            surveyor = User(full_name="Field Worker", email="field@example.com", password_hash=hash_password("Password123!"), role=UserRole.SURVEYOR, approval_status=ApprovalStatus.APPROVED, is_active=True, is_email_verified=True)
            db.add_all([admin, surveyor]); db.flush()
            self.admin_id, self.surveyor_id = admin.id, surveyor.id
            first = Survey(title="Water Survey", category="Health", target_area="District One", status=SurveyStatus.PUBLISHED, created_by=admin.id)
            second = Survey(title="Road Survey", category="Roads", target_area="District Two", status=SurveyStatus.PUBLISHED, created_by=admin.id)
            db.add_all([first, second]); db.flush()
            self.first_id, self.second_id = first.id, second.id
            q1 = SurveyQuestion(survey_id=first.id, question_text="Comment", question_type=QuestionType.SHORT_TEXT, order_index=0)
            q2 = SurveyQuestion(survey_id=second.id, question_text="Choices", question_type=QuestionType.CHECKBOX, order_index=0)
            db.add_all([q1, q2]); db.flush()
            self.q1, self.q2 = q1.id, q2.id
            option1 = SurveyOption(question_id=q2.id, option_text="Paved", order_index=0)
            option2 = SurveyOption(question_id=q2.id, option_text="Lit", order_index=1)
            db.add_all([option1, option2]); db.flush()
            assignment = SurveyAssignment(survey_id=first.id, surveyor_id=surveyor.id, assigned_area="District One", status=AssignmentStatus.COMPLETED)
            db.add(assignment); db.flush()
            start = datetime(2026, 12, 1, 18, 30, tzinfo=timezone.utc)
            session = FieldSession(assignment_id=assignment.id, surveyor_id=surveyor.id, started_at=start, ended_at=start + timedelta(hours=1), start_latitude=30.1, start_longitude=76.1, end_latitude=30.2, end_longitude=76.2, is_active=False, response_count=1)
            db.add(session); db.flush()
            db.add_all([SessionLocationPoint(session_id=session.id, latitude=30.1, longitude=76.1, accuracy=5, recorded_at=start), SessionLocationPoint(session_id=session.id, latitude=30.2, longitude=76.2, accuracy=6, recorded_at=start + timedelta(minutes=30))])
            r1 = Response(survey_id=first.id, survey_version=1, assignment_id=assignment.id, surveyor_id=surveyor.id, field_session_id=session.id, visit_latitude=30.1234567, visit_longitude=76.7654321, visit_accuracy=5, capture_timestamp=start, submitted_at=start)
            r2 = Response(survey_id=second.id, survey_version=1, surveyor_id=surveyor.id, capture_timestamp=start + timedelta(days=2), submitted_at=start + timedelta(days=2))
            db.add_all([r1, r2]); db.flush()
            db.add_all([ResponseAnswer(response_id=r1.id, question_id=q1.id, answer_text="=2+2", is_skipped=False), ResponseAnswer(response_id=r2.id, question_id=q2.id, selected_option_ids=f"[{option1.id}, {option2.id}]", is_skipped=False)])
            db.commit()
        app.dependency_overrides[require_admin] = lambda: self.session().get(User, self.admin_id)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.client.close()
        self.engine.dispose()

    def workbook(self, params=None):
        response = self.client.get("/api/v1/admin/responses/export.xlsx", params=params or {})
        self.assertEqual(response.status_code, 200, response.text if response.status_code != 200 else "")
        self.assertIn("attachment;", response.headers["content-disposition"])
        return load_workbook(io.BytesIO(response.content), data_only=False)

    def test_all_surveys_dynamic_answers_and_routes(self):
        workbook = self.workbook()
        self.assertEqual(workbook.sheetnames, ["Water Survey", "Road Survey"])
        sheet = workbook["Water Survey"]
        rows = list(sheet.values)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0][7:], ("Comment",))
        self.assertEqual(rows[1][7], "=2+2")
        self.assertEqual(sheet.cell(2, 8).data_type, "s")
        self.assertEqual(list(workbook["Road Survey"].values)[1][7], "Paved, Lit")
        self.assertEqual(sheet.freeze_panes, "A2")
        self.assertTrue(sheet.auto_filter.ref)
        self.assertAlmostEqual(sheet.cell(2, 6).value, 30.1234567)

    def test_response_numbers_are_per_survey_and_unaffected_by_filters(self):
        with self.session() as db:
            timestamp = datetime(2026, 12, 4, tzinfo=timezone.utc)
            extra = Response(survey_id=self.first_id, survey_version=1, surveyor_id=self.surveyor_id,
                             capture_timestamp=timestamp, submitted_at=timestamp)
            db.add(extra)
            db.commit()
            extra_id = extra.id
        response = self.client.get("/api/v1/admin/responses", params={"survey_id": self.first_id, "date_from": "2026-12-04"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([(r["id"], r["response_number"]) for r in response.json()["items"]], [(extra_id, 2)])
        workbook = self.workbook({"survey_ids": [self.first_id, self.second_id]})
        self.assertEqual([row[0] for row in list(workbook["Water Survey"].values)[1:]], [1, 2])
        self.assertEqual(list(workbook["Road Survey"].values)[1][0], 1)
        filtered = self.workbook({"survey_id": self.first_id, "date_from": "2026-12-04"})
        self.assertEqual(list(filtered["Water Survey"].values)[1][0], 2)

    def test_filters_and_empty_results(self):
        workbook = self.workbook({"survey_id": self.first_id, "surveyor_id": self.surveyor_id, "search": "Water", "district": "One", "date_from": "2026-12-02", "date_to": "2026-12-02"})
        self.assertEqual(workbook["Water Survey"].max_row, 2)
        groups = self.client.get("/api/v1/admin/responses/grouped-by-survey", params={"district": "One", "date_from": "2026-12-02", "date_to": "2026-12-02"}).json()
        self.assertEqual(sum(row["total_responses"] for row in groups["items"]), 1)
        self.assertEqual(self.workbook({"district": "No matching area"})["Survey Responses"].max_row, 1)
        empty_selected = self.workbook({"survey_id": self.first_id, "district": "No matching area"})
        self.assertEqual(empty_selected["Water Survey"].max_row, 1)
        self.assertEqual(self.client.get("/api/v1/admin/responses/export.xlsx", params={"survey_id": 999999}).status_code, 404)
        self.assertEqual(self.client.get("/api/v1/admin/responses/export.xlsx", params={"date_from": "2026-12-05", "date_to": "2026-12-02"}).status_code, 422)

    def test_export_requires_admin(self):
        del app.dependency_overrides[require_admin]
        self.assertEqual(self.client.get("/api/v1/admin/responses/export.xlsx").status_code, 401)
        app.dependency_overrides[get_current_user] = lambda: self.session().get(User, self.surveyor_id)
        self.assertEqual(self.client.get("/api/v1/admin/responses/export.xlsx").status_code, 403)

    def test_identical_questions_across_surveys_share_one_column(self):
        with self.session() as db:
            question = SurveyQuestion(survey_id=self.second_id, question_text=" Comment ", question_type=QuestionType.SHORT_TEXT, order_index=1)
            db.add(question)
            db.flush()
            response = db.query(Response).filter_by(survey_id=self.second_id).one()
            db.add(ResponseAnswer(response_id=response.id, question_id=question.id, answer_text="Second answer", is_skipped=False))
            db.commit()
        rows = list(self.workbook()["Road Survey"].values)
        self.assertEqual(rows[0].count("Comment"), 1)
        self.assertEqual(rows[1][rows[0].index("Comment")], "Second answer")

    def test_completed_session_preserves_route_and_response_locations(self):
        with self.session() as db:
            session = db.query(FieldSession).one()
            details = session_details(db, session)
            self.assertFalse(details["is_active"])
            self.assertEqual(len(details["trail"]), 2)
            self.assertLess(details["trail"][0]["recorded_at"], details["trail"][1]["recorded_at"])
            self.assertAlmostEqual(details["responses"][0]["latitude"], 30.1234567)
            self.assertIsNotNone(details["responses"][0]["submitted_at"])
            self.assertGreater(details["distance_m"], 0)

    def test_response_requires_valid_gps(self):
        with self.assertRaises(ValidationError):
            ResponseSubmit(capture_timestamp=datetime.now(timezone.utc), answers=[])
        with self.assertRaises(ValidationError):
            ResponseSubmit(visit_latitude=91, visit_longitude=76, capture_timestamp=datetime.now(timezone.utc), answers=[])

    def test_credential_questions_are_not_exported(self):
        with self.session() as db:
            db.add(SurveyQuestion(survey_id=self.first_id, question_text="Account password", question_type=QuestionType.SHORT_TEXT, order_index=4))
            db.commit()
        headers = next(self.workbook()["Water Survey"].values)
        self.assertNotIn("Account password", headers)

    def test_explicit_survey_selection_and_filtering(self):
        workbook = self.workbook([("survey_ids", self.second_id), ("survey_ids", self.first_id), ("district", "One")])
        self.assertEqual(workbook.sheetnames, ["Road Survey", "Water Survey"])
        self.assertEqual(workbook["Road Survey"].max_row, 1)
        self.assertEqual(workbook["Water Survey"].max_row, 2)
        self.assertEqual(self.client.get("/api/v1/admin/responses/export.xlsx", params=[("survey_ids", self.first_id), ("survey_ids", 999999)]).status_code, 404)

    def test_sheet_names_are_valid_and_unique(self):
        with self.session() as db:
            db.get(Survey, self.first_id).title = "Same / title with a very long name beyond 31 characters"
            db.get(Survey, self.second_id).title = "Same : title with a very long name beyond 31 characters"
            db.commit()
        workbook = self.workbook([("survey_ids", self.first_id), ("survey_ids", self.second_id)])
        self.assertEqual(len(workbook.sheetnames), 2)
        self.assertNotEqual(workbook.sheetnames[0].casefold(), workbook.sheetnames[1].casefold())
        self.assertTrue(all(len(name) <= 31 and "/" not in name and ":" not in name for name in workbook.sheetnames))


if __name__ == "__main__":
    unittest.main()
